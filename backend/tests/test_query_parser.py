import pytest

from app.search.query_parser import parse_query


@pytest.mark.parametrize(
    ("query", "phases"),
    [
        ("Phase II immunotherapy", ["PHASE2"]),
        ("phase 2/3 trials", ["PHASE2", "PHASE3"]),
        ("Phase I-III melanoma", ["PHASE1", "PHASE2", "PHASE3"]),
        ("early phase 1 CAR-T", ["EARLY_PHASE1"]),
        ("phase iv statins", ["PHASE4"]),
        ("multiphase imaging", []),
    ],
)
def test_phase_extraction(query: str, phases: list[str]) -> None:
    assert parse_query(query).phases == phases


def test_status_and_state_extraction() -> None:
    p = parse_query("Recruiting Alzheimer's disease trials in California")
    assert p.statuses == ["RECRUITING"]
    assert p.states == ["California"]
    assert p.countries == ["United States"]
    assert p.text == "Alzheimer's disease"
    assert {e.kind for e in p.extractions} == {"status", "state"}


def test_not_yet_recruiting_wins_over_recruiting() -> None:
    assert parse_query("not yet recruiting asthma").statuses == ["NOT_YET_RECRUITING"]


def test_country_from_gazetteer_and_alias() -> None:
    p = parse_query("semaglutide studies in Germany", countries=["Germany"])
    assert p.countries == ["Germany"]
    assert p.text == "semaglutide"
    assert parse_query("asthma in the UK").countries == ["United Kingdom"]


def test_lowercase_us_is_not_a_country() -> None:
    p = parse_query("trials for us veterans with PTSD")
    assert p.countries == []
    assert "veterans" in p.text


def test_short_state_names_are_matched() -> None:
    assert parse_query("asthma trials in Ohio").states == ["Ohio"]


def test_ambiguous_place_needs_locative() -> None:
    assert parse_query("georgia variant analysis").states == []
    assert parse_query("diabetes in Georgia").states == ["Georgia"]


def test_plain_biomedical_query_is_untouched() -> None:
    p = parse_query("KRAS inhibitors for pancreatic cancer")
    assert p.text == "KRAS inhibitors for pancreatic cancer"
    assert not p.extractions
