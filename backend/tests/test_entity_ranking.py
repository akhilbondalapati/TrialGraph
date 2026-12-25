"""Entity-aware ranking (M7): query entity recognition, coverage, fusion, filters.

Reuses the hand-made graph from test_graph.py: drug A (trade name "Brandix") is tested by
T1 and T2 and targets gene G1; T3 mentions G1.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ingestion.ctgov.loader import load_page
from app.models import Entity, EntityAlias, TrialEntityLink
from app.search.engine import search
from app.search.entities import coverage, recognize
from app.search.filters import SearchFilters
from app.search.lexical import refresh_lexeme_stats
from tests.factories import study
from tests.test_graph import OT, T1, T2, T3, graph  # noqa: F401 - fixture

pytestmark = pytest.mark.db

T5 = "NCT00000105"


@pytest.fixture
def ranked(graph: Session) -> Session:  # noqa: F811 - pytest fixture injection
    db = graph
    load_page(
        db,
        [study(T5, "Late-phase extension study", phases=["PHASE3"])],
        run_id=None,
        source_version=None,
    )
    a = db.query(Entity).filter_by(canonical_id="CHEMBL_A").one()
    db.add(
        TrialEntityLink(
            nct_id=T5,
            entity_id=a.id,
            role="intervention",
            method="name_unique",
            confidence=0.8,
            source_field="test.field",
            source_value="Brandix",
        )
    )
    met = Entity(
        entity_type="target",
        canonical_id="ENSG_MET",
        name="MET",
        source_id=OT,
        attributes={"approved_symbol": "MET"},
    )
    great = Entity(entity_type="target", canonical_id="ENSG_GREAT", name="RXFP2", source_id=OT)
    db.add_all([met, great])
    db.flush()
    db.add_all(
        [
            EntityAlias(entity_id=met.id, alias_norm="met", alias="MET", kind="symbol"),
            EntityAlias(entity_id=great.id, alias_norm="great", alias="GREAT", kind="symbol"),
        ]
    )
    # one alias shared by three entities of the same tier: too ambiguous to use
    for i in range(3):
        e = Entity(entity_type="disease", canonical_id=f"EFO_AMB{i}", name=f"amb {i}", source_id=OT)
        db.add(e)
        db.flush()
        db.add(EntityAlias(entity_id=e.id, alias_norm="ambiguoma", alias="x", kind="synonym"))
    db.flush()
    refresh_lexeme_stats(db)
    return db


def keys(db: Session, q: str) -> list[str]:
    return [e.key for e in recognize(db, q)]


def test_recognition_uses_aliases_longest_first(ranked: Session) -> None:
    assert keys(ranked, "Brandix for disease one") == ["drug:CHEMBL_A", "disease:EFO_1"]
    assert keys(ranked, "GENE1-targeted therapy") == ["target:ENSG_1"]


def test_gene_symbols_that_are_english_words(ranked: Session) -> None:
    assert keys(ranked, "unmet need: met with patients") == []  # lower-case word
    assert keys(ranked, "MET exon 14") == ["target:ENSG_MET"]  # typed as a symbol
    assert keys(ranked, "a great trial") == []  # not the approved symbol either
    assert keys(ranked, "GREAT") == ["target:ENSG_GREAT"]


def test_ambiguous_aliases_are_not_used(ranked: Session) -> None:
    assert keys(ranked, "ambiguoma") == []


def test_coverage_ignores_neutral_words(ranked: Session) -> None:
    def cov(q: str) -> float:
        return coverage(q, recognize(ranked, q))

    assert cov("GENE1 inhibitor") == 1.0
    assert cov("Brandix in disease one") == 1.0
    assert cov("GENE1 exon 20 insertion") == 0.25


def test_entity_signal_finds_trials_the_text_does_not_mention(ranked: Session) -> None:
    off = search(ranked, "Brandix", SearchFilters(), mode="lexical", with_facets=False)
    assert off.results == []
    assert [e.key for e in off.query.entities] == ["drug:CHEMBL_A"]  # reported anyway

    on = search(
        ranked, "Brandix", SearchFilters(), mode="lexical", with_facets=False, entities=True
    )
    got = [r.trial.nct_id for r in on.results]
    assert set(got) == {T1, T2, T5}
    exp = on.results[0].explanation
    assert exp.entity_rank == 1
    assert "intervention linked to DRUGAMAB" in exp.entity_matches[0]
    assert on.query.entity_coverage == 1.0


def test_graph_expansion_reaches_trials_of_drugs_that_target_a_gene(ranked: Session) -> None:
    r = search(
        ranked,
        "GENE1 inhibitor",
        SearchFilters(),
        mode="lexical",
        with_facets=False,
        entities=True,
    )
    by_id = {x.trial.nct_id: x.explanation for x in r.results}
    assert T3 in by_id  # mentions GENE1 directly
    assert T1 in by_id  # tests DRUGAMAB, which targets GENE1
    assert any("which targets GENE1" in m for m in by_id[T1].entity_matches)

    direct = search(
        ranked,
        "GENE1 inhibitor",
        SearchFilters(),
        mode="lexical",
        with_facets=False,
        entities=True,
        entity_graph=False,
    )
    assert T1 not in {x.trial.nct_id for x in direct.results}


def test_entity_signal_obeys_filters(ranked: Session) -> None:
    r = search(
        ranked,
        "Brandix",
        SearchFilters(phases=["PHASE3"]),
        mode="lexical",
        with_facets=False,
        entities=True,
    )
    assert [x.trial.nct_id for x in r.results] == [T5]


def test_api_flag_and_interpretation(client: TestClient, ranked: Session) -> None:
    off = {"q": "Brandix", "mode": "lexical", "entities": "false"}
    r = client.get("/api/v1/search", params=off)
    assert r.status_code == 200, r.text
    assert r.json()["results"] == []
    assert r.json()["query"]["entities"][0]["alias_kind"] == "trade_name"
    r = client.get("/api/v1/search", params={"q": "Brandix", "mode": "lexical"})  # default on
    assert len(r.json()["results"]) == 3
