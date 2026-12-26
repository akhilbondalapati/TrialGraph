"""Knowledge graph build, traversal and API (M7) on a hand-made graph with known answers.

    T1 ─tests─ A ─targets─ G1 ─associated_with(0.5)─ D2 ─studies─ T3 ─mentions─ G1
    │          │
    studies    tests
    │          │
    D1 ─studies─ T2 ─tests─ B ─targets─ G2 ─associated_with(0.2)─ D1
    │
    about ─ P1 ─cited by─ T1                                   T4: no links

Inferred (derived): A investigated_for D1 (T1, T2), B investigated_for D1 (T2).
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.graph.build import build_graph
from app.graph.traverse import EdgeFilter, shortest_paths
from app.ingestion.ctgov.loader import load_page
from app.models import (
    Entity,
    EntityAlias,
    EntityRelation,
    EntityXref,
    GraphBuild,
    GraphEdge,
    GraphNode,
    Publication,
    PublicationEntityLink,
    TrialEntityLink,
    TrialReference,
)
from tests.factories import study

pytestmark = pytest.mark.db

OT, MESH = 3, 4  # data_sources ids seeded by migration 0002 / 0006

T1, T2, T3, T4 = "NCT00000101", "NCT00000102", "NCT00000103", "NCT00000104"
A, B = "drug:CHEMBL_A", "drug:CHEMBL_B"
G1, G2 = "target:ENSG_1", "target:ENSG_2"
D1, D2 = "disease:EFO_1", "disease:MESH:D000002"
P1 = "publication:9001"


@pytest.fixture
def graph(db: Session) -> Session:
    load_page(
        db,
        [
            study(T1, "Drug A in disease one"),
            study(T2, "Drugs A and B in disease one"),
            study(T3, "G1 mutant disease two"),
            study(T4, "Unlinked behavioural study"),
        ],
        run_id=None,
        source_version=None,
    )

    def entity(etype: str, cid: str, name: str, src: int = OT) -> Entity:
        e = Entity(entity_type=etype, canonical_id=cid, name=name, source_id=src)
        db.add(e)
        db.flush()
        return e

    a = entity("drug", "CHEMBL_A", "DRUGAMAB")
    b = entity("drug", "CHEMBL_B", "BETATINIB")
    g1 = entity("target", "ENSG_1", "GENE1")
    g2 = entity("target", "ENSG_2", "GENE2")
    d1 = entity("disease", "EFO_1", "disease one")
    d2 = entity("disease", "MESH:D000002", "Disease Two", src=MESH)
    db.add_all(
        [
            EntityAlias(entity_id=a.id, alias_norm="drugamab", alias="DRUGAMAB", kind="name"),
            EntityAlias(entity_id=a.id, alias_norm="brandix", alias="Brandix", kind="trade_name"),
            EntityAlias(entity_id=g1.id, alias_norm="gene1", alias="GENE1", kind="symbol"),
            EntityXref(entity_id=d1.id, xref="MESH:D000001"),
        ]
    )

    def link(nct: str, e: Entity, role: str, method: str, conf: float) -> None:
        db.add(
            TrialEntityLink(
                nct_id=nct,
                entity_id=e.id,
                role=role,
                method=method,
                confidence=conf,
                source_field="test.field",
                source_value=e.name,
            )
        )

    link(T1, a, "intervention", "name_unique", 0.8)
    link(T2, a, "intervention", "name_unique", 0.8)
    link(T2, b, "intervention", "name_split_unique", 0.7)
    link(T1, d1, "condition", "mesh_xref", 1.0)
    link(T2, d1, "condition", "mesh_xref", 1.0)
    link(T3, d2, "condition", "mesh_entity", 0.9)
    link(T3, g1, "mentioned_target", "symbol_corroborated", 0.75)

    def rel(s: Entity, p: str, o: Entity, attrs: dict[str, Any], ev: list[Any]) -> None:
        db.add(
            EntityRelation(
                subject_id=s.id,
                predicate=p,
                object_id=o.id,
                attributes=attrs,
                evidence=ev,
                source_id=OT,
                source_release="26.09",
            )
        )

    dup = [{"source": "PubMed", "ids": ["11", "22", "11"], "urls": []}]
    rel(a, "targets", g1, {"action_types": ["INHIBITOR"]}, dup)
    rel(b, "targets", g2, {"action_types": ["ANTAGONIST"]}, [])
    rel(g1, "associated_with", d2, {"score": 0.5}, [])
    rel(g2, "associated_with", d1, {"score": 0.2}, [])

    db.add(Publication(pmid=9001, title="A trial report", content_hash="x", databank_nct_ids=[T1]))
    db.flush()
    db.add(TrialReference(nct_id=T1, pmid=9001, reference_type="RESULT"))
    db.add(PublicationEntityLink(pmid=9001, entity_id=d1.id, mesh_ui="D000001", major_topic=True))
    db.flush()
    build_graph(db)
    return db


def edges(db: Session) -> dict[tuple[str, str, str], dict[str, Any]]:
    rows = db.execute(text("SELECT * FROM graph_edges")).mappings()
    return {(r["src"], r["predicate"], r["dst"]): dict(r) for r in rows}


# --------------------------------------------------------------------------- build


def test_build_derives_every_edge_with_provenance(graph: Session) -> None:
    e = edges(graph)
    assert len(e) == 15
    by_pred: dict[str, int] = {}
    for _, p, _ in e:
        by_pred[p] = by_pred.get(p, 0) + 1
    assert by_pred == {
        "studies": 3,
        "tests": 3,
        "mentions": 1,
        "cites": 1,
        "about": 1,
        "targets": 2,
        "associated_with": 2,
        "investigated_for": 2,
    }
    t = e[(f"trial:{T2}", "tests", B)]
    assert (t["source_key"], t["method"], t["confidence"], t["inferred"]) == (
        "ctgov",
        "name_split_unique",
        0.7,
        False,
    )
    assert t["provenance"]["source_value"] == "BETATINIB"
    assert t["provenance"]["resolved_against"] == "opentargets"
    assert e[(f"trial:{T3}", "studies", D2)]["provenance"]["resolved_against"] == "mesh"

    assoc = e[(G1, "associated_with", D2)]
    assert (assoc["weight"], assoc["source_release"], assoc["confidence"]) == (0.5, "26.09", 1.0)
    # duplicate ids repeated inside one source reference are kept once
    assert sorted(e[(A, "targets", G1)]["evidence"][0]["ids"]) == ["11", "22"]

    cites = e[(f"trial:{T1}", "cites", P1)]
    assert cites["attributes"] == {"reference_type": "RESULT", "listed_in_pubmed_databank": True}
    assert e[(P1, "about", D1)]["attributes"] == {"major_topic": True}


def test_inferred_edges_are_labelled_registry_facts(graph: Session) -> None:
    e = edges(graph)
    inferred = {k: v for k, v in e.items() if v["inferred"]}
    assert set(inferred) == {(A, "investigated_for", D1), (B, "investigated_for", D1)}
    a = inferred[(A, "investigated_for", D1)]
    assert a["source_key"] == "trialgraph"
    assert a["weight"] == 2
    assert a["evidence"] == [T1, T2]
    assert a["confidence"] == 0.8  # max over trials of min(link confidences)
    assert "not evidence of efficacy" in a["provenance"]["rule"]
    assert inferred[(B, "investigated_for", D1)]["confidence"] == 0.7


def test_nodes_degrees_and_isolated_trials(graph: Session) -> None:
    rows = graph.execute(text("SELECT key, degree, degree_all FROM graph_nodes")).all()
    deg = {k: (d, a) for k, d, a in rows}
    assert deg[D1] == (4, 6)  # T1, T2, G2, P1 + two inferred
    assert deg[f"trial:{T4}"] == (0, 0)
    last = graph.scalars(select(GraphBuild).order_by(GraphBuild.id.desc())).first()
    assert last is not None
    assert last.status == "succeeded"
    assert last.stats["isolated_nodes"] == {"trial": 1}


def test_rebuild_replaces_the_graph(graph: Session) -> None:
    before = edges(graph)
    r = build_graph(graph)
    after = edges(graph)
    assert set(before) == set(after)
    assert {v["build_id"] for v in after.values()} == {r.build_id}


# --------------------------------------------------------------------------- traversal


def test_shortest_path_goes_through_biology_when_only_biology_connects(graph: Session) -> None:
    p = shortest_paths(graph, A, D2, EdgeFilter(), max_depth=4, limit=5, max_explored=10_000)
    assert p.length == 2
    assert p.total_paths == 1
    assert p.exhaustive
    assert p.paths[0][0] == [A, G1, D2]


def test_inferred_edges_only_when_asked(graph: Session) -> None:
    direct = shortest_paths(graph, A, D1, EdgeFilter(), max_depth=4, limit=5, max_explored=10_000)
    assert direct.length == 2
    assert direct.total_paths == 2
    assert {tuple(n) for n, _ in direct.paths} == {(A, f"trial:{T1}", D1), (A, f"trial:{T2}", D1)}
    inf = shortest_paths(
        graph, A, D1, EdgeFilter(include_inferred=True), max_depth=4, limit=5, max_explored=10_000
    )
    assert inf.length == 1
    assert inf.paths[0][0] == [A, D1]


def test_all_shortest_paths_are_counted_through_shared_nodes(graph: Session) -> None:
    # B-T2-A-T1, B-T2-D1-T1, B-G2-D1-T1: D1 is reached from two parents at the same level
    p = shortest_paths(
        graph, B, f"trial:{T1}", EdgeFilter(), max_depth=4, limit=10, max_explored=10_000
    )
    assert p.length == 3
    assert p.total_paths == 3
    assert {tuple(n) for n, _ in p.paths} == {
        (B, f"trial:{T2}", A, f"trial:{T1}"),
        (B, f"trial:{T2}", D1, f"trial:{T1}"),
        (B, G2, D1, f"trial:{T1}"),
    }


def test_depth_limit_and_disconnection_are_reported(graph: Session) -> None:
    f = EdgeFilter()
    short = shortest_paths(graph, B, D2, f, max_depth=3, limit=5, max_explored=10_000)
    assert short.length is None
    assert short.reason == "no_path_within_max_depth"
    assert short.exhaustive
    long = shortest_paths(graph, B, D2, f, max_depth=4, limit=5, max_explored=10_000)
    assert long.length == 4  # B - T2 - A - G1 - D2
    assert long.paths[0][0] == [B, f"trial:{T2}", A, G1, D2]

    alone = shortest_paths(graph, f"trial:{T4}", D1, f, max_depth=6, limit=5, max_explored=10_000)
    assert alone.reason == "disconnected"
    assert alone.exhaustive

    typed = EdgeFilter(node_types=("target",))
    t = shortest_paths(graph, A, D1, typed, max_depth=6, limit=5, max_explored=10_000)
    assert t.reason == "disconnected"  # A's only target (G1) is not associated with D1


def test_budget_exhaustion_is_not_reported_as_no_path(graph: Session) -> None:
    p = shortest_paths(graph, B, D2, EdgeFilter(), max_depth=6, limit=5, max_explored=2)
    assert p.length is None
    assert not p.exhaustive
    assert p.reason == "budget_exhausted"


def test_same_node_path(graph: Session) -> None:
    p = shortest_paths(graph, A, A, EdgeFilter(), max_depth=4, limit=5, max_explored=10)
    assert p.length == 0
    assert p.paths == [([A], [])]


# --------------------------------------------------------------------------- API


def test_neighbours_filters_and_groups(client: TestClient, graph: Session) -> None:
    r = client.get("/api/v1/graph/neighbors", params={"node": D1})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["total"] == 4
    assert {n["node"]["key"] for n in j["neighbours"]} == {f"trial:{T1}", f"trial:{T2}", G2, P1}
    assert all(not n["edge"]["inferred"] for n in j["neighbours"])

    j = client.get("/api/v1/graph/neighbors", params={"node": D1, "include_inferred": True}).json()
    assert j["total"] == 6
    assert {
        "predicate": "investigated_for",
        "node_type": "drug",
        "inferred": True,
        "count": 2,
    } in j["groups"]

    j = client.get("/api/v1/graph/neighbors", params={"node": D1, "node_type": "trial"}).json()
    assert j["total"] == 2
    j = client.get(
        "/api/v1/graph/neighbors", params={"node": D1, "predicate": "associated_with"}
    ).json()
    assert [n["node"]["key"] for n in j["neighbours"]] == [G2]
    assert j["neighbours"][0]["edge"]["weight"] == 0.2

    page = client.get("/api/v1/graph/neighbors", params={"node": D1, "limit": 3, "offset": 3})
    assert len(page.json()["neighbours"]) == 1
    assert page.json()["total"] == 4


def test_neighbour_edges_are_best_first_and_carry_provenance(
    client: TestClient, graph: Session
) -> None:
    j = client.get("/api/v1/graph/neighbors", params={"node": A}).json()
    confs = [n["edge"]["confidence"] for n in j["neighbours"]]
    assert confs == sorted(confs, reverse=True)
    target = next(n for n in j["neighbours"] if n["node"]["key"] == G1)
    assert target["edge"]["provenance"]["source"] == "opentargets"
    assert target["edge"]["provenance"]["method"] == "chembl_mechanism"
    assert target["node"]["source_url"] == "https://platform.opentargets.org/target/ENSG_1"


def test_subgraph_limits_are_reported(client: TestClient, graph: Session) -> None:
    r = client.get("/api/v1/graph/subgraph", params={"node": D1, "depth": 1, "per_node": 2})
    j = r.json()
    assert len(j["nodes"]) == 3
    assert j["depth_of"][D1] == 0
    assert j["limits"]["capped"] == {D1: 4}

    j = client.get("/api/v1/graph/subgraph", params={"node": D1, "max_nodes": 2}).json()
    assert len(j["nodes"]) == 2
    assert j["limits"]["truncated_nodes"]

    j = client.get("/api/v1/graph/subgraph", params={"node": A, "depth": 3}).json()
    keys = {n["key"] for n in j["nodes"]}
    assert {D1, D2, G1, B, f"trial:{T3}"} <= keys
    # the T3 - G1 edge closes a cycle; it is included once, without revisiting nodes
    pairs = [(e["source"], e["target"]) for e in j["edges"]]
    assert pairs.count((f"trial:{T3}", G1)) == 1
    assert len(pairs) == len(set(pairs))


def test_path_endpoint(client: TestClient, graph: Session) -> None:
    j = client.get("/api/v1/graph/path", params={"source": A, "target": D2}).json()
    assert j["found"]
    assert j["length"] == 2
    assert j["exhaustive"]
    path = j["paths"][0]
    assert path["nodes"] == [A, G1, D2]
    assert path["all_direct"]
    assert path["strength"] == 0.5  # 1.0 * 1.0 * association score 0.5
    assert {e["predicate"] for e in j["edges"]} == {"targets", "associated_with"}

    j = client.get(
        "/api/v1/graph/path", params={"source": A, "target": D1, "include_inferred": True}
    ).json()
    assert j["length"] == 1
    assert not j["paths"][0]["all_direct"]

    j = client.get(
        "/api/v1/graph/path", params={"source": f"trial:{T4.lower()}", "target": D1}
    ).json()
    assert not j["found"]
    assert j["reason"] == "disconnected"


def test_graph_errors(client: TestClient, graph: Session) -> None:
    r = client.get("/api/v1/graph/neighbors", params={"node": "drug"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_node_key"
    r = client.get("/api/v1/graph/neighbors", params={"node": "drug:NOPE"})
    assert r.status_code == 404
    r = client.get("/api/v1/graph/neighbors", params={"node": A, "node_type": "gene"})
    assert r.status_code == 422
    r = client.get("/api/v1/graph/subgraph", params={"node": A, "depth": 9})
    assert r.status_code == 422


def test_graph_stats(client: TestClient, graph: Session) -> None:
    j = client.get("/api/v1/graph/stats").json()
    assert j["edges"]["investigated_for"] == 2
    assert j["inferred_edges"] == 2
    assert j["nodes"]["trial"] == 4


def test_entity_search(client: TestClient, graph: Session) -> None:
    def top(q: str, **kw: Any) -> dict[str, Any]:
        r = client.get("/api/v1/entities", params={"q": q, **kw})
        assert r.status_code == 200, r.text
        return r.json()["results"][0]

    hit = top("brandix")
    assert (hit["key"], hit["match"], hit["match_kind"]) == (A, "exact", "trade_name")
    assert hit["trial_count"] == 2
    assert top("drugam")["match"] == "prefix"
    assert top("MESH:D000001")["key"] == D1  # cross-reference
    assert top("chembl_b")["key"] == B  # canonical id, case-insensitive
    assert top("drugamb")["match"] == "fuzzy"
    r = client.get("/api/v1/entities", params={"q": "gene1", "type": "drug"})
    assert r.json()["results"] == []


def test_entity_detail_trials_and_publications(client: TestClient, graph: Session) -> None:
    d = client.get("/api/v1/entities/drug/CHEMBL_A").json()
    assert d["trial_links"] == {"intervention": 2}
    assert d["relation_counts"] == {"targets": 1}
    assert [a["alias"] for a in d["aliases"]] == ["DRUGAMAB", "Brandix"]
    assert d["source"]["key"] == "opentargets"

    t = client.get("/api/v1/entities/drug/CHEMBL_A/trials").json()
    assert t["total"] == 2
    assert {i["trial"]["nct_id"] for i in t["items"]} == {T1, T2}
    assert t["items"][0]["link"]["method"] == "name_unique"

    p = client.get("/api/v1/entities/disease/EFO_1/publications").json()
    assert p["total"] == 1
    assert p["items"][0]["major_topic"]

    d2 = client.get("/api/v1/entities/disease/MESH:D000002").json()
    assert d2["source_url"] == "https://meshb.nlm.nih.gov/record/ui?ui=D000002"
    assert client.get("/api/v1/entities/drug/CHEMBL_NOPE").status_code == 404
    assert client.get("/api/v1/entities/gene/X1").status_code == 422


def test_trial_entities_and_publication_detail(client: TestClient, graph: Session) -> None:
    j = client.get(f"/api/v1/trials/{T2}/entities").json()
    assert [(i["entity"]["key"], i["link"]["role"]) for i in j["items"]] == [
        (D1, "condition"),
        (A, "intervention"),
        (B, "intervention"),
    ]
    assert client.get("/api/v1/trials/NCT09999999/entities").status_code == 404

    p = client.get("/api/v1/publications/9001").json()
    assert p["cited_by_trials"] == [T1]
    assert [e["key"] for e in p["entities"]] == [D1]
    assert client.get("/api/v1/publications/1").status_code == 404


def test_statistics_cover_entities_links_and_graph(client: TestClient, graph: Session) -> None:
    r = client.get("/api/v1/statistics")
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["coverage"] == {
        "trials": 4,
        "with_condition_entity": 3,
        "with_intervention_entity": 2,
        "with_any_entity": 3,
        "with_pubmed_reference": 1,
        "with_stored_publication": 1,
        "with_results": 0,
    }
    assert s["counts"]["drugs"] == 2
    assert s["counts"]["entity_relations"] == 4
    drugs = {b["key"]: (b["count"], b["ref"]) for b in s["top_drugs"]}
    assert drugs == {"DRUGAMAB": (2, A), "BETATINIB": (1, B)}
    # GENE1: T3 mentions it, T1 and T2 test DRUGAMAB, which targets it
    targets = {b["key"]: (b["count"], b["ref"]) for b in s["top_targets"]}
    assert targets == {"GENE1": (3, G1), "GENE2": (1, G2)}
    edges = {b["key"]: b["count"] for b in s["graph_edges"]}
    assert edges["investigated_for*"] == 2
    assert "investigated_for" not in edges
    assert s["counts"]["graph_edges"] == sum(edges.values())
    assert sum(b["count"] for b in s["enrollment_distribution"]) == 4
    assert {b["key"] for b in s["link_methods"]} >= {"intervention · name_split_unique"}


def test_fan_out_interleaves_relationship_types(client: TestClient, graph: Session) -> None:
    """A hub whose strongest edges are all one kind still shows its other kinds."""
    build_id = graph.execute(text("SELECT max(id) FROM graph_builds")).scalar_one()
    for i in (3, 4, 5):
        graph.add(
            GraphNode(key=f"disease:EFO_{i}", node_type="disease", label=f"d{i}", build_id=build_id)
        )
    graph.flush()
    for i in (3, 4, 5):
        graph.add(
            GraphEdge(
                src=G1, src_type="target", predicate="associated_with", dst=f"disease:EFO_{i}",
                dst_type="disease", confidence=1.0, weight=0.9, source_key="opentargets",
                build_id=build_id,
            )
        )  # fmt: skip
    graph.flush()
    j = client.get("/api/v1/graph/subgraph", params={"node": G1, "depth": 1, "per_node": 3}).json()
    kinds = {e["predicate"] for e in j["edges"] if G1 in (e["source"], e["target"])}
    # by strength alone the three 0.9 associations would fill all three slots
    assert kinds == {"associated_with", "targets", "mentions"}
    assert j["limits"]["capped"] == {G1: 6}


def test_statistics_are_reused_until_the_database_changes(
    client: TestClient, graph: Session, monkeypatch
) -> None:
    from app.api.v1 import stats

    fingerprint = ["a"]
    computed: list[int] = []
    real = stats.compute_statistics
    monkeypatch.setattr(stats, "write_fingerprint", lambda db: fingerprint[0])
    monkeypatch.setattr(stats, "compute_statistics", lambda db: computed.append(1) or real(db))
    first = client.get("/api/v1/statistics").json()
    second = client.get("/api/v1/statistics").json()
    assert len(computed) == 1
    assert first == second
    fingerprint[0] = "b"
    third = client.get("/api/v1/statistics").json()
    assert len(computed) == 2
    assert third["generated_at"] > first["generated_at"]


def test_write_fingerprint_reads_table_counters(graph: Session) -> None:
    from app.api.v1.stats import write_fingerprint

    total, tables = write_fingerprint(graph).split("/")
    assert int(total) >= 0
    assert int(tables) > 10
