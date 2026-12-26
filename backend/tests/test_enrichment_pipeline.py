"""Entity enrichment against an in-memory stand-in for the Open Targets GraphQL API."""

from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.core.text import normalize_name
from app.enrichment.pipeline import run_enrichment
from app.ingestion.ctgov.loader import load_page
from app.models import (
    Entity,
    EntityRelation,
    Publication,
    PublicationEntityLink,
    ResolutionCache,
    TrialEntityLink,
)
from tests.factories import CORPUS, study

EXTRA = [
    study(
        "NCT00000007",
        "Rare thing study",
        conditions=["Rare Thing"],
        condition_mesh=[("D999999", "Rare Thing")],
    ),
    study(
        "NCT00000008",
        "Odd thing study",
        conditions=["Odd Thing"],
        condition_mesh=[("D000111", "Thing, Odd")],
    ),
    study(
        "NCT00000010",
        "Gemzar study",
        conditions=["Pancreatic Cancer"],
        interventions=[("DRUG", "Gemzar 1000 mg/m2")],
    ),
    # letters-only token without corroboration (CPAP) vs a digit-bearing synonym (HER2)
    study("NCT00000011", "CPAP or HER2 study", conditions=["Sleep"]),
    # the only candidate for the MeSH term is a measurement, not a condition
    study(
        "NCT00000012",
        "MS study",
        conditions=["Multiple Sclerosis"],
        condition_mesh=[("D009103", "Multiple Sclerosis")],
    ),
    # one bispecific molecule: never split into its two target names
    study("NCT00000013", "Bispecific study", interventions=[("BIOLOGICAL", "PD-L1/CTLA4 BsAb")]),
    # a combination part that is a gene name is not a drug, even outside a bispecific
    study(
        "NCT00000014",
        "HER2 combination study",
        interventions=[("DRUG", "HER2 + sotorasib")],
    ),
    # synonym validation: HER2 -> ERBB2 is mechanism-confirmed in two trastuzumab trials, so
    # it is kept elsewhere (also spelt HER-2); CD30 -> TNFRSF8 is confirmed in one trial only;
    # the product code CT120 is a synonym of an unrelated gene and is never confirmed
    study(
        "NCT00000015",
        "Trastuzumab in HER2-positive cancer",
        interventions=[("DRUG", "Trastuzumab")],
    ),
    study("NCT00000016", "Trastuzumab for HER2 tumours", interventions=[("DRUG", "Trastuzumab")]),
    study("NCT00000017", "A Study of CT120 in Lymphoma"),
    # IL-2 is the approved symbol IL2 written with a hyphen
    study("NCT00000018", "IL-2 and HER-2 study"),
    study("NCT00000019", "Brentuximab in CD30 lymphoma", interventions=[("DRUG", "Brentuximab")]),
    study("NCT00000020", "CD30 expression study"),
    study(
        "NCT00000009",
        "Unmapped name study",
        conditions=["Unmapped"],
        condition_mesh=[("D000222", "Unmapped Name")],
    ),
]


def h(i: str, entity: str) -> dict[str, Any]:
    return {"id": i, "name": i, "entity": entity, "score": 1.0}


class FakeOT:
    MAP = {
        "disease": {
            "pancreatic neoplasms": [h("MONDO_A", "disease"), h("MONDO_B", "disease")],
            "non-small cell lung cancer": [h("EFO_NSCLC", "disease")],
            "alzheimer disease": [h("MONDO_AD1", "disease"), h("MONDO_AD2", "disease")],
            "multiple sclerosis": [h("EFO_MS_MEASURE", "disease")],
            "odd thing": [h("MONDO_ODD", "disease")],
        },
        "drug": {
            "sotorasib": [h("CHEMBL_SOTO", "drug")],
            "gemcitabine": [h("CHEMBL_GEM", "drug")],
            # search-backed resolver: a related drug is returned as a candidate too
            "pembrolizumab": [h("CHEMBL_NIVO", "drug"), h("CHEMBL_PEMBRO", "drug")],
            "gemzar": [h("CHEMBL_GEM_HCL", "drug")],
            "pd-l1": [h("CHEMBL_PDL1", "drug")],
            "her2": [h("CHEMBL_PDL1", "drug")],  # stand-in for a protein-named ChEMBL entry
            "trastuzumab": [h("CHEMBL_TRAS", "drug")],
            "brentuximab": [h("CHEMBL_BREN", "drug")],
        },
        "target": {
            "kras": [h("ENSG_KRAS", "target"), h("ENSG_DECOY", "target")],
            "cpap": [h("ENSG_CPAP", "target")],
            "her2": [h("ENSG_ERBB2", "target")],
            "her-2": [h("ENSG_ERBB2", "target")],
            "ct120": [h("ENSG_TLCD3A", "target")],
            "il-2": [h("ENSG_IL2", "target")],
            "cd30": [h("ENSG_TNFRSF8", "target")],
        },
    }
    DISEASES = {
        "MONDO_A": {
            "id": "MONDO_A",
            "name": "pancreatic neoplasm",
            "dbXRefs": ["MESH:D010190", "MESH:D000222"],
            "synonyms": [{"relation": "hasExactSynonym", "terms": ["pancreas tumor"]}],
            "therapeuticAreas": [{"id": "MONDO_0045024", "name": "cancer"}],
        },
        "MONDO_B": {"id": "MONDO_B", "name": "other pancreatic thing", "dbXRefs": []},
        "EFO_NSCLC": {
            "id": "EFO_NSCLC",
            "name": "non-small cell lung carcinoma",
            "dbXRefs": [],
            "synonyms": [{"relation": "hasExactSynonym", "terms": ["Non-small Cell Lung Cancer"]}],
        },
        # two diseases genuinely sharing the exact name: must stay unresolved
        "MONDO_AD1": {"id": "MONDO_AD1", "name": "alzheimer disease", "dbXRefs": []},
        "MONDO_AD2": {
            "id": "MONDO_AD2",
            "name": "ad two",
            "dbXRefs": [],
            "synonyms": [{"relation": "hasExactSynonym", "terms": ["Alzheimer Disease"]}],
        },
        "MONDO_ODD": {"id": "MONDO_ODD", "name": "odd thing", "dbXRefs": ["MESH:D000111"]},
        "EFO_MS_MEASURE": {
            "id": "EFO_MS_MEASURE",
            "name": "multiple sclerosis symptom measurement",
            "dbXRefs": [],
            "synonyms": [{"relation": "hasExactSynonym", "terms": ["multiple sclerosis"]}],
            "therapeuticAreas": [{"id": "EFO_0001444", "name": "measurement"}],
        },
    }
    DRUGS = {
        "CHEMBL_TRAS": {
            "id": "CHEMBL_TRAS",
            "name": "TRASTUZUMAB",
            "mechanismsOfAction": {
                "rows": [
                    {
                        "mechanismOfAction": "Receptor protein-tyrosine kinase erbB-2 inhibitor",
                        "actionType": "INHIBITOR",
                        "targets": [{"id": "ENSG_ERBB2", "approvedSymbol": "ERBB2"}],
                        "references": [],
                    }
                ]
            },
        },
        "CHEMBL_BREN": {
            "id": "CHEMBL_BREN",
            "name": "BRENTUXIMAB",
            "mechanismsOfAction": {
                "rows": [
                    {
                        "mechanismOfAction": "Tumor necrosis factor receptor superfamily 8 binder",
                        "actionType": "BINDING AGENT",
                        "targets": [{"id": "ENSG_TNFRSF8", "approvedSymbol": "TNFRSF8"}],
                        "references": [],
                    }
                ]
            },
        },
        "CHEMBL_SOTO": {
            "id": "CHEMBL_SOTO",
            "name": "SOTORASIB",
            "drugType": "Small molecule",
            "synonyms": [{"label": "AMG-510", "source": "ChEMBL"}],
            "tradeNames": [{"label": "Lumakras", "source": "ChEMBL"}],
            "crossReferences": [{"source": "drugbank", "ids": ["DB15569"]}],
            "mechanismsOfAction": {
                "rows": [
                    {
                        "mechanismOfAction": "GTPase KRas inhibitor",
                        "actionType": "INHIBITOR",
                        "targets": [{"id": "ENSG_KRAS", "approvedSymbol": "KRAS"}],
                        "references": [{"source": "PubMed", "ids": ["32568546"], "urls": []}],
                    }
                ]
            },
        },
        "CHEMBL_NIVO": {
            "id": "CHEMBL_NIVO",
            "name": "NIVOLUMAB",
            # observed in Open Targets 26.09: a wrong, trial-derived synonym
            "synonyms": [{"label": "pembrolizumab", "source": "AACT"}],
            "mechanismsOfAction": {"rows": []},
        },
        "CHEMBL_PDL1": {
            "id": "CHEMBL_PDL1",
            "name": "PROGRAMMED CELL DEATH 1 LIGAND 1",
            "synonyms": [
                {"label": "PD-L1", "source": "ChEMBL"},
                {"label": "HER2", "source": "ChEMBL"},
            ],
            "mechanismsOfAction": {"rows": []},
        },
        "CHEMBL_GEM_HCL": {
            "id": "CHEMBL_GEM_HCL",
            "name": "GEMCITABINE HYDROCHLORIDE",
            "tradeNames": [{"label": "Gemzar", "source": "ChEMBL"}],
            "parentMolecule": {"id": "CHEMBL_GEM"},
            "mechanismsOfAction": {"rows": []},
        },
        "CHEMBL_GEM": {
            "id": "CHEMBL_GEM",
            "name": "GEMCITABINE",
            "mechanismsOfAction": {"rows": []},
        },
        "CHEMBL_PEMBRO": {
            "id": "CHEMBL_PEMBRO",
            "name": "PEMBROLIZUMAB",
            "mechanismsOfAction": {
                "rows": [
                    {
                        "mechanismOfAction": "PD-1 inhibitor",
                        "actionType": "INHIBITOR",
                        "targets": [{"id": "ENSG_PDCD1", "approvedSymbol": "PDCD1"}],
                        "references": [],
                    }
                ]
            },
        },
    }
    TARGETS = {
        "ENSG_TLCD3A": {
            "id": "ENSG_TLCD3A",
            "approvedSymbol": "TLCD3A",
            "symbolSynonyms": [{"label": "CT120", "source": "HGNC"}],
            "dbXrefs": [],
        },
        "ENSG_IL2": {
            "id": "ENSG_IL2",
            "approvedSymbol": "IL2",
            "symbolSynonyms": [{"label": "IL-2", "source": "HGNC"}],
            "dbXrefs": [],
        },
        "ENSG_TNFRSF8": {
            "id": "ENSG_TNFRSF8",
            "approvedSymbol": "TNFRSF8",
            "symbolSynonyms": [{"label": "CD30", "source": "HGNC"}],
            "dbXrefs": [],
        },
        "ENSG_KRAS": {
            "id": "ENSG_KRAS",
            "approvedSymbol": "KRAS",
            "approvedName": "KRAS proto-oncogene",
            "biotype": "protein_coding",
            "symbolSynonyms": [{"label": "KRAS2", "source": "HGNC"}],
            "dbXrefs": [{"id": "6407", "source": "HGNC"}],
        },
        "ENSG_PDCD1": {
            "id": "ENSG_PDCD1",
            "approvedSymbol": "PDCD1",
            "symbolSynonyms": [],
            "dbXrefs": [],
        },
        "ENSG_CPAP": {"id": "ENSG_CPAP", "approvedSymbol": "CPAP", "dbXrefs": []},
        "ENSG_ERBB2": {
            "id": "ENSG_ERBB2",
            "approvedSymbol": "ERBB2",
            "symbolSynonyms": [
                {"label": "HER2", "source": "HGNC"},
                {"label": "HER-2", "source": "HGNC"},
            ],
            "dbXrefs": [],
        },
        "ENSG_DECOY": {
            "id": "ENSG_DECOY",
            "approvedSymbol": "DECOY",
            "symbolSynonyms": [],
            "dbXrefs": [],
        },
    }

    def __init__(self) -> None:
        self.http = SimpleNamespace(request_count=0)
        self.mapped_terms: list[str] = []

    def release(self) -> str:
        return "26.09"

    def map_ids(self, terms: list[str], kinds: list[str]) -> dict[str, list[dict[str, Any]]]:
        self.mapped_terms.extend(terms)
        return {t: self.MAP[kinds[0]].get(normalize_name(t), []) for t in terms}

    def diseases(self, ids: list[str]) -> list[dict[str, Any]]:
        return [self.DISEASES[i] for i in ids if i in self.DISEASES]

    def drugs(self, ids: list[str]) -> list[dict[str, Any]]:
        return [self.DRUGS[i] for i in ids if i in self.DRUGS]

    def targets(self, ids: list[str]) -> list[dict[str, Any]]:
        return [self.TARGETS[i] for i in ids if i in self.TARGETS]

    def associations(self, target_id: str, disease_ids: list[str]) -> list[dict[str, Any]]:
        if target_id == "ENSG_KRAS" and "MONDO_A" in disease_ids:
            return [
                {
                    "disease": {"id": "MONDO_A"},
                    "score": 0.41,
                    "datasourceScores": [{"id": "cancer_gene_census", "score": 0.6}],
                }
            ]
        if target_id == "ENSG_PDCD1" and "EFO_NSCLC" in disease_ids:
            # literature co-mention only: not independent evidence, must be dropped
            return [
                {
                    "disease": {"id": "EFO_NSCLC"},
                    "score": 0.02,
                    "datasourceScores": [{"id": "europepmc", "score": 0.1}],
                }
            ]
        return []


@pytest.fixture
def enriched(db: Session) -> tuple[Session, FakeOT]:
    load_page(db, CORPUS + EXTRA, run_id=None, source_version=None)
    db.add(
        Publication(
            pmid=555,
            title="t",
            content_hash="x",
            mesh_headings=[{"ui": "D010190", "name": "Pancreatic Neoplasms", "major": True}],
        )
    )
    db.add(
        Entity(entity_type="drug", canonical_id="CHEMBL_STALE", name="from an old run", source_id=1)
    )
    db.flush()
    fake = FakeOT()
    run = run_enrichment(db, fake)  # type: ignore[arg-type]
    assert run.status == "succeeded", run.error
    return db, fake


def ent(db: Session, etype: str) -> set[str]:
    return set(db.scalars(select(Entity.canonical_id).where(Entity.entity_type == etype)))


def links(db: Session, nct: str) -> dict[tuple[str, str], str]:
    rows = db.execute(
        select(Entity.canonical_id, TrialEntityLink.role, TrialEntityLink.method)
        .join(Entity, Entity.id == TrialEntityLink.entity_id)
        .where(TrialEntityLink.nct_id == nct)
    )
    return {(cid, role): method for cid, role, method in rows}


@pytest.mark.db
def test_entities_are_only_what_trials_link_to(enriched: tuple[Session, FakeOT]) -> None:
    db, _ = enriched
    assert ent(db, "disease") == {
        "MONDO_A",
        "EFO_NSCLC",
        "MONDO_ODD",
        "MESH:D999999",
        "MESH:D009103",
    }
    # the stale entity from an earlier run is pruned
    assert ent(db, "drug") == {
        "CHEMBL_SOTO",
        "CHEMBL_GEM",
        "CHEMBL_PEMBRO",
        "CHEMBL_TRAS",
        "CHEMBL_BREN",
    }
    # mechanism targets plus surviving symbol mentions; the decoy resolver candidate and
    # the targets whose only mentions (CPAP, CT120) were dropped are not stored
    assert ent(db, "target") == {
        "ENSG_KRAS",
        "ENSG_PDCD1",
        "ENSG_ERBB2",
        "ENSG_IL2",
        "ENSG_TNFRSF8",
    }


@pytest.mark.db
def test_link_methods(enriched: tuple[Session, FakeOT]) -> None:
    db, _ = enriched
    assert links(db, "NCT00000001") == {
        ("MONDO_A", "condition"): "mesh_xref",
        ("CHEMBL_SOTO", "intervention"): "name_unique",
        # sotorasib, linked to the same trial, has KRAS as its mechanism target
        ("ENSG_KRAS", "mentioned_target"): "symbol_corroborated",
    }
    assert links(db, "NCT00000011") == {("ENSG_ERBB2", "mentioned_target"): "symbol_synonym"}
    assert links(db, "NCT00000012") == {("MESH:D009103", "condition"): "mesh_entity"}
    for nct in ("NCT00000015", "NCT00000016"):
        assert links(db, nct) == {
            ("CHEMBL_TRAS", "intervention"): "name_unique",
            ("ENSG_ERBB2", "mentioned_target"): "symbol_corroborated",
        }
    assert links(db, "NCT00000017") == {}  # CT120: never confirmed by mechanism evidence
    assert links(db, "NCT00000018") == {
        ("ENSG_IL2", "mentioned_target"): "symbol_exact",
        ("ENSG_ERBB2", "mentioned_target"): "symbol_synonym",  # HER-2, hyphen ignored
    }
    assert links(db, "NCT00000019")[("ENSG_TNFRSF8", "mentioned_target")] == ("symbol_corroborated")
    assert links(db, "NCT00000020") == {}  # CD30 is confirmed in one trial only
    assert links(db, "NCT00000013") == {}
    assert links(db, "NCT00000014") == {
        ("CHEMBL_SOTO", "intervention"): "name_split_unique",
        ("ENSG_ERBB2", "mentioned_target"): "symbol_synonym",
    }
    assert links(db, "NCT00000003") == {
        ("EFO_NSCLC", "condition"): "name_unique",
        # nivolumab candidate rejected despite its AACT "pembrolizumab" synonym
        ("CHEMBL_PEMBRO", "intervention"): "name_unique",
    }
    # trade name of a salt form resolves to the parent molecule, after dose stripping
    assert links(db, "NCT00000010")[("CHEMBL_GEM", "intervention")] == "name_unique"
    # ambiguous condition name and unknown drug: nothing is linked rather than guessed
    assert links(db, "NCT00000005") == {}
    assert links(db, "NCT00000007") == {("MESH:D999999", "condition"): "mesh_entity"}
    assert links(db, "NCT00000008") == {("MONDO_ODD", "condition"): "mesh_xref"}  # via uninvert
    # MeSH fallback merged into the disease that lists the MeSH id among its xrefs
    assert links(db, "NCT00000009") == {("MONDO_A", "condition"): "mesh_xref"}
    # behavioural intervention never becomes a drug
    assert all(role != "intervention" for _, role in links(db, "NCT00000004"))


@pytest.mark.db
def test_relations_carry_source_attributes(enriched: tuple[Session, FakeOT]) -> None:
    db, _ = enriched
    subj, obj = aliased(Entity), aliased(Entity)
    rels = {
        (s, p, o): (a, e)
        for s, p, o, a, e in db.execute(
            select(
                subj.canonical_id,
                EntityRelation.predicate,
                obj.canonical_id,
                EntityRelation.attributes,
                EntityRelation.evidence,
            )
            .join(subj, subj.id == EntityRelation.subject_id)
            .join(obj, obj.id == EntityRelation.object_id)
        )
    }
    attrs, evidence = rels[("CHEMBL_SOTO", "targets", "ENSG_KRAS")]
    assert attrs["action_types"] == ["INHIBITOR"]
    assert evidence == [{"source": "PubMed", "ids": ["32568546"], "urls": []}]
    assoc, _ = rels[("ENSG_KRAS", "associated_with", "MONDO_A")]
    assert assoc["score"] == 0.41
    assert assoc["datasource_scores"] == {"cancer_gene_census": 0.6}
    assert ("CHEMBL_PEMBRO", "targets", "ENSG_PDCD1") in rels
    assert ("CHEMBL_TRAS", "targets", "ENSG_ERBB2") in rels
    assert ("CHEMBL_BREN", "targets", "ENSG_TNFRSF8") in rels
    assert len(rels) == 5  # the europepmc-only association was not stored


@pytest.mark.db
def test_publication_linked_through_its_mesh(enriched: tuple[Session, FakeOT]) -> None:
    db, _ = enriched
    rows = db.execute(
        select(
            PublicationEntityLink.pmid, Entity.canonical_id, PublicationEntityLink.major_topic
        ).join(Entity, Entity.id == PublicationEntityLink.entity_id)
    ).all()
    assert [tuple(r) for r in rows] == [(555, "MONDO_A", True)]


@pytest.mark.db
def test_rerun_is_idempotent_and_uses_cache(enriched: tuple[Session, FakeOT]) -> None:
    db, fake = enriched

    def counts() -> tuple[int, ...]:
        return tuple(
            db.scalar(select(func.count()).select_from(m))
            for m in (Entity, TrialEntityLink, EntityRelation, PublicationEntityLink)
        )

    before = counts()
    cached = db.scalar(select(func.count()).select_from(ResolutionCache))
    fake.mapped_terms.clear()
    run = run_enrichment(db, fake)  # type: ignore[arg-type]
    assert run.status == "succeeded"
    assert counts() == before
    assert fake.mapped_terms == []  # every term answered from resolution_cache
    assert db.scalar(select(func.count()).select_from(ResolutionCache)) == cached
    assert run.stats["decisions"]["condition:conditions"]["ambiguous"] >= 1
    assert run.stats["relations"]["associations_dropped_text_mining_or_trial_only"] == 1
    sym = run.stats["decisions"]["mentioned_target:title/keywords"]
    assert sym["dropped_letters_only_uncorroborated"] == 1  # CPAP
