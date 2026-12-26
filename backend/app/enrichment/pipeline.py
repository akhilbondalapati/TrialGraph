"""Entity enrichment from Open Targets for the conditions, interventions and genes in trials.

Steps (one ingestion run, source ``opentargets``):

1. Collect what trials say: condition MeSH descriptors, condition names of trials without
   MeSH, drug/biological intervention names and other names, intervention MeSH terms and
   gene-symbol-shaped tokens in titles and keywords.
2. Get candidates for each distinct term with ``mapIds`` (search-backed, so candidates are
   verified against each entity's own names in step 3). Raw answers go to
   ``resolution_cache`` per release, so re-runs only query new terms.
3. Fetch candidate entities and apply the rules in ``resolution.py``.
4. Rebuild entities, aliases, xrefs, trial-entity links and source-asserted relations
   (drug -targets-> target from ChEMBL mechanisms; target -associated_with-> disease from
   Open Targets direct association scores, restricted to diseases linked to trials and to
   associations with at least one datasource beyond text mining / clinical precedence).
5. Link publications to entities through their own MeSH descriptors.

The rebuild of links and relations is wholesale and transactional, which keeps the
pipeline idempotent: running it twice gives the same rows.
"""

import logging
import time
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.enrichment.opentargets import OpenTargetsClient, chunks
from app.enrichment.resolution import (
    CONFIDENCE,
    PROVISIONAL_SYMBOL_METHODS,
    SYNONYM_VALIDATION_MIN_TRIALS,
    Decision,
    collapse_to_parent,
    decide_disease,
    decide_drug,
    decide_symbol,
    decide_unique,
    drug_name_variants,
    is_non_drug,
    split_combination,
    symbol_candidates,
    term_norm,
    verify_hits,
)
from app.models import (
    DataSource,
    Entity,
    EntityAlias,
    EntityRelation,
    EntityXref,
    IngestionRun,
    PublicationEntityLink,
    ResolutionCache,
    TrialEntityLink,
)

log = logging.getLogger(__name__)

DRUG_INTERVENTION_TYPES = ("DRUG", "BIOLOGICAL", "COMBINATION_PRODUCT")
# Association evidence that is not independent of a trial graph: literature co-mention text
# mining, and clinical precedence (derived in part from trial records). An association backed
# only by these is not stored (ADR 0005).
NON_INDEPENDENT_DATASOURCES = frozenset({"europepmc", "clinical_precedence"})
MAX_ALIASES = 60  # per entity; some drugs have hundreds of salt/code synonyms
MAX_XREFS = 60


def uninvert_mesh(term: str) -> str | None:
    """'Arthritis, Rheumatoid' -> 'Rheumatoid Arthritis' (MeSH headings are often inverted)."""
    if term.count(",") != 1:
        return None
    head, mod = (p.strip() for p in term.split(","))
    return f"{mod} {head}" if head and mod else None


@dataclass
class LinkCandidate:
    nct_id: str
    role: str
    source_field: str
    source_value: str
    decision: Decision
    entity_type: str


@dataclass
class EnrichStats:
    release: str = ""
    terms: dict[str, int] = field(default_factory=dict)
    terms_queried: dict[str, int] = field(default_factory=dict)
    decisions: dict[str, dict[str, int]] = field(default_factory=dict)
    unresolved_top: dict[str, list[tuple[str, int, str]]] = field(default_factory=dict)
    entities: dict[str, int] = field(default_factory=dict)
    entities_pruned: dict[str, int] = field(default_factory=dict)
    links: dict[str, int] = field(default_factory=dict)
    relations: dict[str, int] = field(default_factory=dict)
    publication_links: int = 0
    requests: int = 0
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


class TermResolver:
    """mapIds with a per-release cache in ``resolution_cache``."""

    def __init__(self, session: Session, client: OpenTargetsClient, release: str):
        self.session, self.client, self.release = session, client, release
        self.queried: Counter[str] = Counter()

    def resolve(self, terms: Iterable[str], kind: str) -> dict[str, list[dict[str, Any]]]:
        by_norm: dict[str, str] = {}
        for t in terms:
            if t and t.strip():
                by_norm.setdefault(term_norm(t), t.strip())
        out: dict[str, list[dict[str, Any]]] = {}
        for batch in chunks(list(by_norm), 5000):
            for row in self.session.execute(
                select(ResolutionCache.term_norm, ResolutionCache.hits).where(
                    ResolutionCache.entity_kind == kind,
                    ResolutionCache.source_release == self.release,
                    ResolutionCache.term_norm.in_(batch),
                )
            ):
                out[row.term_norm] = row.hits
        missing = [by_norm[n] for n in by_norm if n not in out]
        if missing:
            self.queried[kind] += len(missing)
            fetched = self.client.map_ids(missing, [kind])
            rows = []
            for term, hits in fetched.items():
                n = term_norm(term)
                slim = [
                    {
                        "id": h["id"],
                        "name": h.get("name"),
                        "entity": h["entity"],
                        "score": h.get("score"),
                    }
                    for h in hits
                ]
                out[n] = slim
                rows.append(
                    {
                        "term_norm": n,
                        "entity_kind": kind,
                        "source_release": self.release,
                        "term": term,
                        "hits": slim,
                    }
                )
            for batch_rows in chunks(rows, 1000):
                self.session.execute(
                    insert(ResolutionCache).values(batch_rows).on_conflict_do_nothing()
                )
            self.session.commit()
        return out

    def hits(self, cache: dict[str, list[dict[str, Any]]], term: str) -> list[dict[str, Any]]:
        return cache.get(term_norm(term), [])


def _q(session: Session, sql: str) -> list[Any]:
    return list(session.execute(text(sql)))


def collect_inputs(session: Session) -> dict[str, list[Any]]:
    return {
        "condition_mesh": _q(
            session,
            """
            SELECT nct_id, mesh_id, term FROM trial_mesh_terms
            WHERE kind = 'condition' AND NOT is_ancestor""",
        ),
        "condition_names": _q(
            session,
            """
            SELECT t.nct_id, c AS name FROM trials t, unnest(t.condition_names) c
            WHERE NOT EXISTS (SELECT 1 FROM trial_mesh_terms m WHERE m.nct_id = t.nct_id
                              AND m.kind = 'condition' AND NOT m.is_ancestor)""",
        ),
        "interventions": list(
            session.execute(
                text("""
            SELECT nct_id, name, other_names FROM trial_interventions
            WHERE intervention_type = ANY(:types)"""),
                {"types": list(DRUG_INTERVENTION_TYPES)},
            )
        ),
        "intervention_mesh": _q(
            session,
            """
            SELECT nct_id, mesh_id, term FROM trial_mesh_terms
            WHERE kind = 'intervention' AND NOT is_ancestor""",
        ),
        "text": _q(
            session,
            """
            SELECT nct_id, concat_ws(' ', brief_title, official_title, acronym,
                                     array_to_string(keywords, ' ; ')) AS txt FROM trials""",
        ),
    }


def _disease_names(d: dict[str, Any]) -> set[str]:
    out = {term_norm(d.get("name") or "")}
    for syn in d.get("synonyms") or []:
        if syn.get("relation") == "hasExactSynonym":
            out.update(term_norm(t) for t in syn.get("terms") or [])
    return out - {""}


# Drug synonyms that Open Targets imports from AACT are derived from ClinicalTrials.gov
# intervention text and are unreliable for identity: in release 26.09 NIVOLUMAB lists
# "pembrolizumab" and CISPLATIN lists "carboplatin" as AACT synonyms. They are also circular
# for a graph built from the same registry, so they are neither matched nor stored.
EXCLUDED_SYNONYM_SOURCES = frozenset({"AACT"})

MEASUREMENT_AREA = "EFO_0001444"  # Open Targets therapeutic area "measurement"


def _curated(labels: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [x for x in labels or [] if x.get("source") not in EXCLUDED_SYNONYM_SOURCES]


def _drug_names(d: dict[str, Any]) -> set[str]:
    out = {term_norm(d.get("name") or "")}
    out.update(term_norm(x.get("label") or "") for x in _curated(d.get("synonyms")))
    out.update(term_norm(x.get("label") or "") for x in _curated(d.get("tradeNames")))
    return out - {""}


def _symbols(target: dict[str, Any]) -> set[str]:
    out = {(target.get("approvedSymbol") or "").upper()}
    out.update((s.get("label") or "").upper().strip() for s in target.get("symbolSynonyms") or [])
    return {s for s in out if s}


def run_enrichment(session: Session, client: OpenTargetsClient) -> IngestionRun:
    source = session.execute(select(DataSource).where(DataSource.key == "opentargets")).scalar_one()
    mesh_source = session.execute(select(DataSource).where(DataSource.key == "mesh")).scalar_one()
    t0 = time.perf_counter()
    release = client.release()
    run = IngestionRun(
        source_id=source.id,
        mode="enrich",
        status="running",
        params={"release": release},
        checkpoint={},
        stats={},
    )
    session.add(run)
    session.commit()
    stats = EnrichStats(release=release)
    try:
        _run(session, client, run, source, mesh_source, release, stats)
    except Exception as exc:
        session.rollback()
        run.status, run.error = "failed", f"{type(exc).__name__}: {exc}"[:2000]
        run.finished_at = datetime.now(UTC)
        run.stats = stats.as_dict()
        session.commit()
        raise
    stats.requests = client.http.request_count
    stats.seconds = round(time.perf_counter() - t0, 1)
    run.status, run.finished_at, run.stats = "succeeded", datetime.now(UTC), stats.as_dict()
    session.commit()
    return run


def _run(
    session: Session,
    client: OpenTargetsClient,
    run: IngestionRun,
    source: DataSource,
    mesh_source: DataSource,
    release: str,
    stats: EnrichStats,
) -> None:
    inp = collect_inputs(session)
    resolver = TermResolver(session, client, release)

    # --- 1-2. terms and exact-match resolution -------------------------------------------
    mesh_terms = {r.mesh_id: r.term for r in inp["condition_mesh"]}
    disease_terms: set[str] = set(mesh_terms.values()) | {r.name for r in inp["condition_names"]}
    disease_terms |= {u for t in mesh_terms.values() if (u := uninvert_mesh(t))}
    drug_terms: set[str] = set()
    for r in inp["interventions"]:
        for name in [r.name, *(r.other_names or [])]:
            if is_non_drug(name):
                continue
            drug_terms.update(drug_name_variants(name))
            drug_terms.update(split_combination(name))
    drug_terms |= {r.term for r in inp["intervention_mesh"]}
    symbol_by_trial = {r.nct_id: symbol_candidates(r.txt) for r in inp["text"]}
    symbol_terms = set().union(*symbol_by_trial.values()) if symbol_by_trial else set()
    stats.terms = {
        "disease": len(disease_terms),
        "drug": len(drug_terms),
        "target": len(symbol_terms),
    }

    dcache = resolver.resolve(disease_terms, "disease")
    rcache = resolver.resolve(drug_terms, "drug")
    tcache = resolver.resolve(symbol_terms, "target")
    stats.terms_queried = dict(resolver.queried)

    # --- 3. candidate entity details --------------------------------------------------------
    def cand_ids(cache: dict[str, list[dict[str, Any]]], kind: str) -> list[str]:
        return sorted({h["id"] for hits in cache.values() for h in hits if h["entity"] == kind})

    # Measurements and traits ("multiple sclerosis symptom measurement", "body weight") are
    # not conditions: they are never candidates for a trial's condition.
    diseases = {
        d["id"]: d
        for d in client.diseases(cand_ids(dcache, "disease"))
        if not any(t.get("id") == MEASUREMENT_AREA for t in d.get("therapeuticAreas") or [])
    }

    def disease_hits(term: str) -> list[dict[str, Any]]:
        return [h for h in resolver.hits(dcache, term) if h["id"] in diseases]

    xrefs = {i: d.get("dbXRefs") or [] for i, d in diseases.items()}
    disease_names = {i: _disease_names(d) for i, d in diseases.items()}
    # Drug candidates: fetch all, verify names against each record, collapse to parents.
    drugs = {d["id"]: d for d in client.drugs(cand_ids(rcache, "drug"))}
    parent = {
        i: d["parentMolecule"]["id"]
        for i, d in drugs.items()
        if (d.get("parentMolecule") or {}).get("id")
    }
    missing_parents = sorted(set(parent.values()) - set(drugs))
    drugs.update({d["id"]: d for d in client.drugs(missing_parents)})
    drug_names = {i: _drug_names(d) for i, d in drugs.items()}

    def drug_hits(term: str) -> list[dict[str, Any]]:
        return collapse_to_parent(
            verify_hits(term, resolver.hits(rcache, term), drug_names), parent
        )

    sym_targets = {t["id"]: t for t in client.targets(cand_ids(tcache, "target"))}
    symbols = {i: _symbols(t) for i, t in sym_targets.items()}
    approved = {i: t.get("approvedSymbol") or "" for i, t in sym_targets.items()}
    target_symbols: set[str] = set().union(*symbols.values()) if symbols else set()

    cands: list[LinkCandidate] = []
    for r in inp["condition_mesh"]:
        hits = disease_hits(r.term)
        if u := uninvert_mesh(r.term):
            hits = hits + [h for h in disease_hits(u) if h not in hits]
        verified = verify_hits(r.term, hits, disease_names)
        if u:
            verified += [h for h in verify_hits(u, hits, disease_names) if h not in verified]
        d = decide_disease(hits, r.mesh_id, xrefs)
        if d.method != "mesh_xref" and "share" not in d.reason:
            d = decide_disease(verified, r.mesh_id, xrefs)
        if d.entity_id is None:
            d = Decision(f"MESH:{r.mesh_id}", "mesh_entity", f"fallback to MeSH id ({d.reason})")
        cands.append(
            LinkCandidate(
                r.nct_id,
                "condition",
                "conditionBrowse.meshes",
                f"{r.mesh_id} {r.term}",
                d,
                "disease",
            )
        )
    for r in inp["condition_names"]:
        d = decide_disease(disease_hits(r.name), None, xrefs, disease_names, r.name)
        cands.append(LinkCandidate(r.nct_id, "condition", "conditions", r.name, d, "disease"))
    for r in inp["interventions"]:
        names = [n for n in [r.name, *(r.other_names or [])] if not is_non_drug(n)]
        if not names:
            continue
        d = decide_drug([drug_hits(v) for n in names for v in drug_name_variants(n)])
        if d.entity_id is not None:
            cands.append(
                LinkCandidate(
                    r.nct_id,
                    "intervention",
                    "interventions.name",
                    " | ".join(names)[:500],
                    d,
                    "drug",
                )
            )
            continue
        # A part that is a gene/protein name ("PD-L1", "GM-CSF") names a target, not one
        # molecule: several products match it, so it is not resolved as a drug.
        parts = [p for p in split_combination(r.name) if p.upper() not in target_symbols]
        part_decisions = [decide_unique(drug_hits(p), "drug") for p in parts]
        resolved = [(p, pd) for p, pd in zip(parts, part_decisions, strict=True) if pd.entity_id]
        for p, pd in resolved:
            cands.append(
                LinkCandidate(
                    r.nct_id,
                    "intervention",
                    "interventions.name",
                    p,
                    Decision(pd.entity_id, "name_split_unique", f"part of '{r.name[:80]}'"),
                    "drug",
                )
            )
        if not resolved:
            cands.append(
                LinkCandidate(
                    r.nct_id,
                    "intervention",
                    "interventions.name",
                    " | ".join(names)[:500],
                    d,
                    "drug",
                )
            )
    for r in inp["intervention_mesh"]:
        d = decide_unique(drug_hits(r.term), "drug")
        cands.append(
            LinkCandidate(
                r.nct_id,
                "intervention",
                "interventionBrowse.meshes",
                f"{r.mesh_id} {r.term}",
                d,
                "drug",
            )
        )
    for nct_id, toks in symbol_by_trial.items():
        for tok in sorted(toks):
            d = decide_symbol(tok, resolver.hits(tcache, tok), symbols, approved)
            if d.entity_id is not None:  # unresolved tokens are not worth reporting per trial
                cands.append(
                    LinkCandidate(nct_id, "mentioned_target", "title/keywords", tok, d, "target")
                )

    # decision summary and the most frequent unresolved inputs, for the quality report
    summ: dict[str, Counter[str]] = defaultdict(Counter)
    unresolved: dict[str, Counter[tuple[str, str]]] = defaultdict(Counter)
    for c in cands:
        key = f"{c.role}:{c.source_field}"
        summ[key][
            c.decision.method
            or (
                "ambiguous"
                if "ambig" in c.decision.reason or "conflict" in c.decision.reason
                else "unresolved"
            )
        ] += 1
        if c.decision.entity_id is None:
            unresolved[key][(c.source_value[:120], c.decision.reason)] += 1
    stats.decisions = {k: dict(v) for k, v in summ.items()}
    stats.unresolved_top = {
        k: [(v, n, why) for (v, why), n in c.most_common(25)] for k, c in unresolved.items()
    }

    # --- drugs and their mechanism targets --------------------------------------------------
    drug_ids = sorted(
        {c.decision.entity_id for c in cands if c.entity_type == "drug" and c.decision.entity_id}
    )
    drugs = {i: drugs[i] for i in drug_ids if i in drugs}  # only linked drugs become entities
    moa_target_ids = sorted(
        {
            t["id"]
            for d in drugs.values()
            for row in (d.get("mechanismsOfAction") or {}).get("rows") or []
            for t in row.get("targets") or []
        }
    )
    # Target entities: mechanism targets of linked drugs, plus targets a trial names by
    # symbol. Other resolver candidates are not stored.
    mentioned = {
        c.decision.entity_id for c in cands if c.entity_type == "target" and c.decision.entity_id
    }
    need = [t for t in moa_target_ids if t not in sym_targets]
    targets = {t["id"]: t for t in client.targets(need)}
    targets.update({i: t for i, t in sym_targets.items() if i in mentioned or i in moa_target_ids})

    # --- identifier-first merge: MeSH fallback entities shadowed by a fetched OT disease ----
    by_mesh_xref: dict[str, list[str]] = defaultdict(list)
    linked_disease_ids = {c.decision.entity_id for c in cands if c.entity_type == "disease"}
    for did in linked_disease_ids:
        for x in xrefs.get(did or "", []):
            if x.startswith("MESH:"):
                by_mesh_xref[x].append(did or "")
    for c in cands:
        if (
            c.decision.method == "mesh_entity"
            and len(by_mesh_xref.get(c.decision.entity_id or "", [])) == 1
        ):
            c.decision = Decision(
                by_mesh_xref[c.decision.entity_id or ""][0],
                "mesh_xref",
                "MeSH id found in dbXRefs of a disease resolved elsewhere",
            )

    # --- 4. rebuild entities, links, relations ----------------------------------------------
    session.execute(delete(TrialEntityLink))
    session.execute(delete(PublicationEntityLink))
    session.execute(delete(EntityRelation))
    linked = {(c.entity_type, c.decision.entity_id) for c in cands if c.decision.entity_id}
    ent_rows: list[dict[str, Any]] = []
    aliases: dict[tuple[str, str], list[tuple[str, str, str | None]]] = defaultdict(list)
    xref_rows: dict[tuple[str, str], set[str]] = defaultdict(set)

    def add(
        etype: str,
        cid: str,
        name: str,
        desc: str | None,
        attrs: dict[str, Any],
        src: DataSource,
        rel: str | None,
    ) -> None:
        ent_rows.append(
            {
                "entity_type": etype,
                "canonical_id": cid,
                "name": name or cid,
                "description": desc,
                "attributes": attrs,
                "source_id": src.id,
                "source_release": rel,
                "ingestion_run_id": run.id,
            }
        )

    for etype, cid in sorted(linked, key=lambda x: (x[0], x[1] or "")):
        if cid is None:
            continue
        ekey = (etype, cid)
        if etype == "disease" and cid.startswith("MESH:"):
            term = mesh_terms.get(cid[5:], cid)
            add(etype, cid, term, None, {"mesh_id": cid[5:]}, mesh_source, None)
            aliases[ekey].append((term, "mesh_term", "MeSH"))
            xref_rows[ekey].add(cid)
        elif etype == "disease" and cid in diseases:
            info = diseases[cid]
            add(
                etype,
                cid,
                info["name"],
                info.get("description"),
                {"therapeutic_areas": [t["name"] for t in info.get("therapeuticAreas") or []]},
                source,
                release,
            )
            aliases[ekey].append((info["name"], "name", "Open Targets"))
            for s in info.get("synonyms") or []:
                if s.get("relation") == "hasExactSynonym":
                    aliases[ekey].extend(
                        (t, "synonym", "Open Targets") for t in s.get("terms") or []
                    )
            xref_rows[ekey].update(info.get("dbXRefs") or [])
        elif etype == "drug" and cid in drugs:
            info = drugs[cid]
            add(
                etype,
                cid,
                info["name"],
                info.get("description"),
                {
                    "drug_type": info.get("drugType"),
                    "maximum_clinical_stage": info.get("maximumClinicalStage"),
                    "parent_molecule": (info.get("parentMolecule") or {}).get("id"),
                },
                source,
                release,
            )
            aliases[ekey].append((info["name"], "name", "ChEMBL"))
            aliases[ekey].extend(
                (s["label"], "trade_name", s.get("source"))
                for s in _curated(info.get("tradeNames"))
            )
            aliases[ekey].extend(
                (s["label"], "synonym", s.get("source")) for s in _curated(info.get("synonyms"))
            )
            for x in info.get("crossReferences") or []:
                xref_rows[ekey].update(f"{x['source'].upper()}:{i}" for i in x.get("ids") or [])
    for tid, t in sorted(targets.items()):
        ekey = ("target", tid)
        add(
            "target",
            tid,
            t.get("approvedSymbol") or tid,
            t.get("approvedName"),
            {"approved_symbol": t.get("approvedSymbol"), "biotype": t.get("biotype")},
            source,
            release,
        )
        aliases[ekey].append((t.get("approvedSymbol") or tid, "symbol", "Open Targets"))
        aliases[ekey].extend(
            (s["label"], "symbol", s.get("source")) for s in t.get("symbolSynonyms") or []
        )
        if t.get("approvedName"):
            aliases[ekey].append((t["approvedName"], "name", "Open Targets"))
        xref_rows[ekey].update(f"{x['source']}:{x['id']}" for x in t.get("dbXrefs") or [])

    ids = _upsert_entities(session, ent_rows)
    _replace_aliases_xrefs(session, ids, aliases, xref_rows)
    stats.entities = dict(Counter(r["entity_type"] for r in ent_rows))

    best: dict[tuple[str, int, str], LinkCandidate] = {}
    for c in cands:
        if not c.decision.entity_id:
            continue
        eid = ids.get((c.entity_type, c.decision.entity_id))
        if eid is None:
            continue  # entity details were not returned by the source
        k = (c.nct_id, eid, c.role)
        if k not in best or c.decision.confidence > best[k].decision.confidence:
            best[k] = c
    link_rows: list[dict[str, Any]] = [
        {
            "nct_id": n,
            "entity_id": e,
            "role": role,
            "method": c.decision.method,
            "confidence": c.decision.confidence,
            "source_field": c.source_field,
            "source_value": c.source_value,
            "ingestion_run_id": run.id,
        }
        for (n, e, role), c in best.items()
    ]
    for batch in chunks(link_rows, 5000):
        session.execute(insert(TrialEntityLink).values(batch))
    stats.links = dict(Counter(r["role"] for r in link_rows))

    rel_rows = _drug_target_relations(drugs, ids, source, release, run.id)
    linked_eids = {r["entity_id"] for r in link_rows}
    disease_ot_ids = sorted(
        cid
        for (et, cid), eid in ids.items()
        if et == "disease" and not cid.startswith("MESH:") and eid in linked_eids
    )
    session.commit()  # entities and links are durable before the slow association step
    dropped_assoc = 0
    for tid in sorted(targets):
        for row in client.associations(tid, disease_ot_ids):
            dis_eid = ids.get(("disease", row["disease"]["id"]))
            if dis_eid is None:
                continue
            sources = {x["id"] for x in row.get("datasourceScores") or []}
            if not sources - NON_INDEPENDENT_DATASOURCES:
                dropped_assoc += 1
                continue
            rel_rows.append(
                {
                    "subject_id": ids[("target", tid)],
                    "predicate": "associated_with",
                    "object_id": dis_eid,
                    "attributes": {
                        "score": row["score"],
                        "datasource_scores": {
                            s["id"]: s["score"] for s in row.get("datasourceScores") or []
                        },
                        "association": "direct",
                    },
                    "evidence": [],
                    "source_id": source.id,
                    "source_release": release,
                    "ingestion_run_id": run.id,
                }
            )
    for batch in chunks(rel_rows, 2000):
        session.execute(insert(EntityRelation).values(batch))
    stats.relations = dict(Counter(r["predicate"] for r in rel_rows))
    stats.relations["associations_dropped_text_mining_or_trial_only"] = dropped_assoc
    _corroborate_symbol_mentions(session, stats)
    _prune_unlinked_entities(session, stats)

    # --- 5. publications -> entities through their own MeSH descriptors ---------------------
    res = session.execute(
        text("""
        INSERT INTO publication_entity_links (pmid, entity_id, mesh_ui, major_topic)
        SELECT DISTINCT ON (p.pmid, x.entity_id) p.pmid, x.entity_id, h->>'ui',
               coalesce((h->>'major')::boolean, false)
        FROM publications p
        CROSS JOIN LATERAL jsonb_array_elements(p.mesh_headings) h
        JOIN entity_xrefs x ON x.xref = 'MESH:' || (h->>'ui')
        ORDER BY p.pmid, x.entity_id, coalesce((h->>'major')::boolean, false) DESC""")
    )
    stats.publication_links = res.rowcount  # type: ignore[attr-defined]
    session.commit()


def _corroborate_symbol_mentions(session: Session, stats: EnrichStats) -> None:
    """Confirm or drop gene-symbol mentions using evidence from the same trial.

    A mention is corroborated if the target is a mechanism-of-action target of a drug linked
    to the same trial, or if the token is the target's approved symbol and the target has a
    stored association with a condition of the same trial. A synonym with a digit that is
    not corroborated is kept as ``symbol_synonym`` if the same synonym -> target mapping
    (hyphens ignored) is mechanism-corroborated in at least
    ``SYNONYM_VALIDATION_MIN_TRIALS`` trials. Every other provisional mention is deleted.
    """
    upgraded = session.execute(
        text("""
        UPDATE trial_entity_links l SET method = 'symbol_corroborated', confidence = :c
        WHERE l.role = 'mentioned_target' AND (
          EXISTS (SELECT 1 FROM trial_entity_links d
                  JOIN entity_relations r ON r.subject_id = d.entity_id
                   AND r.predicate = 'targets' AND r.object_id = l.entity_id
                  WHERE d.nct_id = l.nct_id AND d.role = 'intervention')
          OR (l.method IN ('symbol_exact', 'symbol_letters_approved') AND EXISTS (
                  SELECT 1 FROM trial_entity_links d
                  JOIN entity_relations r ON r.object_id = d.entity_id
                   AND r.predicate = 'associated_with' AND r.subject_id = l.entity_id
                  WHERE d.nct_id = l.nct_id AND d.role = 'condition')))"""),
        {"c": CONFIDENCE["symbol_corroborated"]},
    ).rowcount  # type: ignore[attr-defined]
    validated = session.execute(
        text("""
        WITH v AS (  -- synonym -> target mappings confirmed by a linked drug's mechanism
          SELECT replace(upper(l.source_value), '-', '') AS tok, l.entity_id
          FROM trial_entity_links l
          WHERE l.role = 'mentioned_target' AND l.method = 'symbol_corroborated'
            AND EXISTS (SELECT 1 FROM trial_entity_links d
                        JOIN entity_relations r ON r.subject_id = d.entity_id
                         AND r.predicate = 'targets' AND r.object_id = l.entity_id
                        WHERE d.nct_id = l.nct_id AND d.role = 'intervention')
          GROUP BY 1, 2 HAVING count(DISTINCT l.nct_id) >= :k)
        UPDATE trial_entity_links l SET method = 'symbol_synonym', confidence = :c
        FROM v
        WHERE l.role = 'mentioned_target' AND l.method = 'symbol_synonym_pending'
          AND v.entity_id = l.entity_id AND v.tok = replace(upper(l.source_value), '-', '')"""),
        {"k": SYNONYM_VALIDATION_MIN_TRIALS, "c": CONFIDENCE["symbol_synonym"]},
    ).rowcount  # type: ignore[attr-defined]
    dropped = Counter(
        session.scalars(
            text("""DELETE FROM trial_entity_links
                    WHERE role = 'mentioned_target' AND method = ANY(:m) RETURNING method"""),
            {"m": list(PROVISIONAL_SYMBOL_METHODS)},
        )
    )
    key = "mentioned_target:title/keywords"
    stats.decisions.setdefault(key, {})
    stats.decisions[key]["corroborated_after_relations"] = upgraded
    stats.decisions[key]["synonym_validated_by_other_trials"] = validated
    stats.decisions[key]["dropped_letters_only_uncorroborated"] = (
        dropped["symbol_letters_approved"] + dropped["symbol_letters_synonym"]
    )
    stats.decisions[key]["dropped_synonym_unvalidated"] = dropped["symbol_synonym_pending"]


def _prune_unlinked_entities(session: Session, stats: EnrichStats) -> None:
    """Delete entities that no trial links to and that are no linked drug's mechanism target.

    Covers entities left by earlier runs and targets whose only mention was dropped.
    Aliases, xrefs and relations cascade.
    """
    rows = session.execute(
        text("""
        DELETE FROM entities e
        WHERE NOT EXISTS (SELECT 1 FROM trial_entity_links l WHERE l.entity_id = e.id)
          AND NOT EXISTS (SELECT 1 FROM entity_relations r JOIN trial_entity_links d
                            ON d.entity_id = r.subject_id
                          WHERE r.predicate = 'targets' AND r.object_id = e.id)
        RETURNING e.entity_type""")
    ).all()
    stats.entities_pruned = dict(Counter(r.entity_type for r in rows))
    counts = session.execute(text("SELECT entity_type, count(*) FROM entities GROUP BY 1")).all()
    stats.entities = {r[0]: r[1] for r in counts}
    stats.links = dict(
        session.execute(text("SELECT role, count(*) FROM trial_entity_links GROUP BY 1")).all()
    )
    stats.relations.update(
        session.execute(text("SELECT predicate, count(*) FROM entity_relations GROUP BY 1")).all()
    )


def _upsert_entities(session: Session, rows: list[dict[str, Any]]) -> dict[tuple[str, str], int]:
    ids: dict[tuple[str, str], int] = {}
    for batch in chunks(rows, 1000):
        base = insert(Entity).values(batch)
        stmt = base.on_conflict_do_update(
            constraint="uq_entities_entity_type_canonical_id",
            set_={
                c: base.excluded[c]
                for c in (
                    "name",
                    "description",
                    "attributes",
                    "source_id",
                    "source_release",
                    "ingestion_run_id",
                )
            }
            | {"updated_at": text("now()")},
        ).returning(Entity.id, Entity.entity_type, Entity.canonical_id)
        for eid, et, cid in session.execute(stmt):
            ids[(et, cid)] = eid
    return ids


def _replace_aliases_xrefs(
    session: Session,
    ids: dict[tuple[str, str], int],
    aliases: dict[tuple[str, str], list[tuple[str, str, str | None]]],
    xrefs: dict[tuple[str, str], set[str]],
) -> None:
    eids = list(ids.values())
    for batch in chunks(eids, 5000):
        session.execute(delete(EntityAlias).where(EntityAlias.entity_id.in_(batch)))
        session.execute(delete(EntityXref).where(EntityXref.entity_id.in_(batch)))
    arows: list[dict[str, Any]] = []
    xrows: list[dict[str, Any]] = []
    for key, items in aliases.items():
        if key not in ids:
            continue
        seen: set[str] = set()
        for alias, kind, src in items:
            n = term_norm(alias or "")
            if not n or n in seen or len(n) > 300:
                continue
            seen.add(n)
            arows.append(
                {
                    "entity_id": ids[key],
                    "alias_norm": n,
                    "alias": alias.strip(),
                    "kind": kind,
                    "source": (src or "")[:40] or None,
                }
            )
            if len(seen) >= MAX_ALIASES:
                break
    for key, xs in xrefs.items():
        if key in ids:
            xrows.extend({"entity_id": ids[key], "xref": x[:80]} for x in sorted(xs)[:MAX_XREFS])
    for batch in chunks(arows, 5000):
        session.execute(insert(EntityAlias).values(batch).on_conflict_do_nothing())
    for batch in chunks(xrows, 5000):
        session.execute(insert(EntityXref).values(batch).on_conflict_do_nothing())


def _drug_target_relations(
    drugs: dict[str, dict[str, Any]],
    ids: dict[tuple[str, str], int],
    source: DataSource,
    release: str,
    run_id: int,
) -> list[dict[str, Any]]:
    merged: dict[tuple[int, int], dict[str, Any]] = {}
    for did, d in drugs.items():
        if ("drug", did) not in ids:
            continue
        for row in (d.get("mechanismsOfAction") or {}).get("rows") or []:
            for t in row.get("targets") or []:
                if ("target", t["id"]) not in ids:
                    continue
                k = (ids[("drug", did)], ids[("target", t["id"])])
                rel = merged.setdefault(k, {"mechanisms": [], "action_types": [], "evidence": []})
                if row.get("mechanismOfAction") not in rel["mechanisms"]:
                    rel["mechanisms"].append(row.get("mechanismOfAction"))
                if row.get("actionType") and row["actionType"] not in rel["action_types"]:
                    rel["action_types"].append(row["actionType"])
                for ref in row.get("references") or []:
                    e = {
                        "source": ref.get("source"),
                        "ids": (ref.get("ids") or [])[:20],
                        "urls": (ref.get("urls") or [])[:5],
                    }
                    if e not in rel["evidence"]:
                        rel["evidence"].append(e)
    return [
        {
            "subject_id": s,
            "predicate": "targets",
            "object_id": o,
            "attributes": {
                "mechanisms": v["mechanisms"],
                "action_types": v["action_types"],
                "curation": "ChEMBL mechanism of action",
            },
            "evidence": v["evidence"],
            "source_id": source.id,
            "source_release": release,
            "ingestion_run_id": run_id,
        }
        for (s, o), v in merged.items()
    ]
