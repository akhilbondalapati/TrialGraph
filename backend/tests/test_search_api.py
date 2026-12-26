import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ingestion.ctgov.loader import load_page
from app.search.lexical import refresh_lexeme_stats
from tests.factories import CORPUS

pytestmark = pytest.mark.db


@pytest.fixture
def corpus(db: Session) -> None:
    load_page(db, CORPUS, run_id=None, source_version=None)
    refresh_lexeme_stats(db)


def ids(resp) -> list[str]:
    return [r["trial"]["nct_id"] for r in resp.json()["results"]]


def test_lexical_ranks_specific_terms_above_common_ones(client: TestClient, corpus) -> None:
    r = client.get("/api/v1/search", params={"q": "KRAS pancreatic cancer", "mode": "lexical"})
    assert r.status_code == 200, r.text
    got = ids(r)
    assert got[0] == "NCT00000001"
    # IDF: the doc repeating only "cancer" must not outrank pancreatic-cancer trials
    assert got.index("NCT00000002") < got.index("NCT00000006")


def test_or_semantics_tolerates_words_absent_from_corpus(client: TestClient, corpus) -> None:
    r = client.get(
        "/api/v1/search", params={"q": "emerging donanemab treatments", "mode": "lexical"}
    )
    assert ids(r)[0] == "NCT00000005"


def test_extracted_constraints_are_applied_and_reported(client: TestClient, corpus) -> None:
    r = client.get(
        "/api/v1/search", params={"q": "recruiting cancer trials in California", "mode": "lexical"}
    )
    body = r.json()
    assert ids(r) == ["NCT00000001"]
    kinds = {e["kind"] for e in body["query"]["extracted"]}
    assert kinds == {"status", "state"}
    assert body["query"]["applied_filters"]["statuses"] == ["RECRUITING"]


def test_explicit_filters_override_and_parse_can_be_disabled(client: TestClient, corpus) -> None:
    r = client.get(
        "/api/v1/search", params={"q": "phase 3 cancer", "mode": "lexical", "parse": "false"}
    )
    assert r.json()["query"]["extracted"] == []
    r = client.get("/api/v1/search", params={"q": "cancer", "mode": "lexical", "phase": "PHASE3"})
    assert ids(r) == ["NCT00000002"]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"country": "Germany"}, {"NCT00000002"}),
        ({"state": "texas"}, {"NCT00000003"}),
        ({"status": "completed"}, {"NCT00000002", "NCT00000004"}),
        ({"intervention": "Pembrolizumab"}, {"NCT00000003"}),
        ({"condition": "pancreatic neoplasms"}, {"NCT00000001", "NCT00000002"}),
        ({"sponsor": "test spon"}, {f"NCT0000000{i}" for i in range(1, 7)}),
        ({"start_from": "2020-01-01", "condition": "Alzheimer Disease"}, set()),
    ],
)
def test_filters_without_query(client: TestClient, corpus, params, expected) -> None:
    r = client.get("/api/v1/search", params={"mode": "lexical", **params})
    assert r.status_code == 200, r.text
    assert set(ids(r)) == expected
    assert r.json()["total"] == len(expected)


def test_exact_nct_id_lookup(client: TestClient, corpus) -> None:
    r = client.get("/api/v1/search", params={"q": "nct00000004", "mode": "lexical"})
    assert ids(r)[0] == "NCT00000004"
    assert "exact NCT identifier match" in r.json()["results"][0]["explanation"]["signals"]


def test_explanations_list_matched_fields(client: TestClient, corpus) -> None:
    r = client.get("/api/v1/search", params={"q": "sotorasib", "mode": "lexical"})
    exp = r.json()["results"][0]["explanation"]
    assert exp["lexical_rank"] == 1
    terms = {m["term"]: m["fields"] for m in exp["matched_terms"]}
    assert "title" in terms["sotorasib"]


def test_pagination_is_stable_and_bounded(client: TestClient, corpus) -> None:
    p1 = ids(
        client.get("/api/v1/search", params={"q": "cancer", "mode": "lexical", "page_size": 2})
    )
    p2 = ids(
        client.get(
            "/api/v1/search", params={"q": "cancer", "mode": "lexical", "page_size": 2, "page": 2}
        )
    )
    assert len(p1) == 2
    assert not set(p1) & set(p2)
    r = client.get("/api/v1/search", params={"q": "x", "page": 60, "page_size": 20})
    assert r.status_code == 422


def test_empty_results_and_facets(client: TestClient, corpus) -> None:
    r = client.get("/api/v1/search", params={"q": "xylophone", "mode": "lexical"})
    assert r.status_code == 200
    assert r.json()["results"] == []
    assert r.json()["total"] == 0
    f = client.get("/api/v1/search", params={"q": "cancer", "mode": "lexical"}).json()["facets"]
    assert f["status"]["COMPLETED"] >= 1


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": "x" * 301},
        {"q": "a", "page": 0},
        {"q": "a", "page_size": 101},
        {"q": "a", "mode": "magic"},
        {"start_from": "2024-01-01", "start_to": "2020-01-01"},
    ],
)
def test_invalid_parameters_use_error_envelope(client: TestClient, params) -> None:
    r = client.get("/api/v1/search", params=params)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_trial_detail_and_list(client: TestClient, corpus) -> None:
    r = client.get("/api/v1/trials/nct00000001")
    assert r.status_code == 200
    d = r.json()
    assert d["lead_sponsor"] == "Test Sponsor"
    assert d["source_url"] == "https://clinicaltrials.gov/study/NCT00000001"
    assert d["locations"][0]["state"] == "California"
    assert client.get("/api/v1/trials/NCT99999999").json()["error"]["code"] == "not_found"
    assert client.get("/api/v1/trials/abc").status_code == 422
    lst = client.get("/api/v1/trials", params={"phase": "PHASE3"}).json()
    assert lst["total"] == 2


def test_statistics_are_real_counts(client: TestClient, corpus) -> None:
    s = client.get("/api/v1/statistics").json()
    assert s["counts"]["trials"] == 6
    assert sum(d["count"] for d in s["status_distribution"]) == 6
    assert {src["key"] for src in s["sources"]} >= {"ctgov", "pubmed", "opentargets"}


def test_no_phase_facet_and_filter_agree(client: TestClient, db: Session) -> None:
    from tests.factories import study

    observational = study("NCT00000091", "Registry of heart failure outcomes")
    del observational["protocolSection"]["designModule"]["phases"]
    load_page(
        db,
        [observational, study("NCT00000092", "Device for heart failure", phases=["NA"])],
        run_id=None,
        source_version=None,
    )
    refresh_lexeme_stats(db)
    r = client.get("/api/v1/search", params={"q": "heart failure", "mode": "lexical"}).json()
    assert r["facets"]["phase"] == {"NONE": 1, "NA": 1}
    for value, expected in (("NONE", ["NCT00000091"]), ("NA", ["NCT00000092"])):
        got = client.get(
            "/api/v1/search", params={"q": "heart failure", "mode": "lexical", "phase": value}
        )
        assert ids(got) == expected


def test_database_plans_for_ssd_storage(db: Session) -> None:
    # set by migration 0008; applies to new sessions of the migrated database
    from sqlalchemy import text

    assert db.execute(text("SHOW random_page_cost")).scalar_one() == "1.1"
