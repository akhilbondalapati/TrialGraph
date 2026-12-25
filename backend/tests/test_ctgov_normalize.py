import copy
import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.text import normalize_name
from app.ingestion.ctgov.normalize import (
    content_hash,
    normalize_study,
    parse_partial_date,
    strip_pii,
)
from app.ingestion.ctgov.schema import Study

FIXTURES = Path(__file__).parent / "fixtures" / "ctgov"


def load(nct: str) -> dict:
    return json.loads((FIXTURES / f"{nct}.json").read_text())


def norm(payload: dict):
    payload = strip_pii(payload)
    return normalize_study(Study.model_validate(payload), content_hash_value=content_hash(payload))


def test_sotorasib_trial_core_fields() -> None:
    n = norm(load("NCT03600883"))
    t = n.trial
    assert t["nct_id"] == "NCT03600883"
    assert t["phases"] == ["PHASE1", "PHASE2"]
    assert t["study_type"] == "INTERVENTIONAL"
    assert "sotorasib" in [m["term"].lower() for m in n.mesh_terms if m["kind"] == "intervention"]
    assert t["start_date"] is not None
    assert t["dates_raw"]["start"]["type"] in {"ACTUAL", "ESTIMATED"}
    assert len(n.locations) == 25  # fixture truncated to 25
    assert all(loc["nct_id"] == "NCT03600883" for loc in n.locations)
    assert n.references, "registry references with PMIDs are extracted"
    lead = [s for s in n.sponsors if s["role"] == "lead"]
    assert len(lead) == 1
    assert lead[0]["name"] == "Amgen"


def test_keynote_trial_interventions_and_denormalized_names() -> None:
    n = norm(load("NCT02142738"))
    names = {iv["name_norm"] for iv in n.interventions}
    assert "pembrolizumab" in names
    assert "Pembrolizumab" in n.trial["intervention_names"] or "pembrolizumab" in {
        normalize_name(x) for x in n.trial["intervention_names"]
    }
    assert n.trial["phases"] == ["PHASE3"]
    assert n.trial["mesh_terms"], "direct MeSH condition/intervention terms denormalized"
    outcome_types = {o["outcome_type"] for o in n.outcomes}
    assert "primary" in outcome_types


def test_observational_trial_without_phase() -> None:
    n = norm(load("NCT07557849"))
    assert n.trial["study_type"] == "OBSERVATIONAL"
    assert n.trial["phases"] == []
    assert n.trial["countries"] == ["China"]


def test_pii_is_stripped_recursively() -> None:
    raw = load("NCT07557849")
    raw["protocolSection"]["contactsLocationsModule"]["centralContacts"] = [
        {"name": "X", "email": "x@example.org", "phone": "123"}
    ]
    raw["protocolSection"]["contactsLocationsModule"]["locations"][0]["contacts"] = [
        {"name": "Y", "email": "y@example.org"}
    ]
    cleaned = json.dumps(strip_pii(raw))
    assert "example.org" not in cleaned
    assert "centralContacts" not in cleaned


def test_content_hash_ignores_daily_version_stamp_but_not_content() -> None:
    a = load("NCT03600883")
    b = copy.deepcopy(a)
    b["derivedSection"]["miscInfoModule"]["versionHolder"] = "2099-01-01"
    assert content_hash(a) == content_hash(b)
    b["protocolSection"]["statusModule"]["overallStatus"] = "TERMINATED"
    assert content_hash(a) != content_hash(b)


def test_duplicate_interventions_are_merged() -> None:
    raw = load("NCT03600883")
    ivs = raw["protocolSection"]["armsInterventionsModule"]["interventions"]
    dup = copy.deepcopy(ivs[0])
    dup["name"] = dup["name"].upper() + " "
    dup["otherNames"] = ["EXTRA-NAME"]
    ivs.append(dup)
    n = norm(raw)
    matching = [iv for iv in n.interventions if iv["name_norm"] == normalize_name(ivs[0]["name"])]
    assert len(matching) == 1
    assert "EXTRA-NAME" in matching[0]["other_names"]
    assert "duplicate_intervention_merged" in n.warnings


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2020", date(2020, 1, 1)),
        ("2020-05", date(2020, 5, 1)),
        ("2020-05-14", date(2020, 5, 14)),
        ("2020-02-30", None),
        ("May 2020", None),
        (None, None),
    ],
)
def test_parse_partial_date(raw, expected) -> None:
    assert parse_partial_date(raw) == expected


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p["protocolSection"]["identificationModule"].update(nctId="NCT123"),
        lambda p: p["protocolSection"]["identificationModule"].pop("briefTitle"),
        lambda p: p["protocolSection"].pop("statusModule"),
        lambda p: p["protocolSection"]["designModule"]["enrollmentInfo"].update(count="many"),
    ],
)
def test_malformed_payloads_fail_validation(mutate) -> None:
    raw = load("NCT03600883")
    mutate(raw)
    with pytest.raises(ValidationError):
        Study.model_validate(raw)


def test_unknown_fields_are_ignored() -> None:
    raw = load("NCT07557849")
    raw["protocolSection"]["brandNewModule"] = {"x": 1}
    Study.model_validate(raw)
