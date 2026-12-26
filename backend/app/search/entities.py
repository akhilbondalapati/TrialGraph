"""Entity-aware ranking (M7): recognize entities in the query, then rank trials linked to them.

Recognition is exact alias lookup on query n-grams (longest match first, no overlaps), with
the same caution about gene symbols as entity resolution (docs/adr/0005): a letters-only
target alias can be an ordinary word ("met", "great", "delta"). Ambiguous n-grams resolve to
the best alias tier only, and are dropped if that still leaves more than two entities.

The entity signal is a ranked list of trials, fused by rank with the list produced by the
search mode (lexical, semantic or hybrid), so it behaves the same in every mode and goes
through the same filters. Two kinds of evidence put a trial on the list:

- direct: the trial is linked to a recognized entity (condition, intervention or gene
  mention), weighted by the link's resolution confidence;
- graph: the trial tests a drug that, per ChEMBL mechanisms in Open Targets, targets a
  recognized gene (target <- targets - drug <- tests - trial), weighted at half the link
  confidence because it is one inference step removed from the query.
"""

import re
from dataclasses import dataclass, field

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.text import normalize_name
from app.models import Trial
from app.search.filters import SearchFilters, filter_clauses

MAX_NGRAM = 6
MAX_ENTITIES_PER_SPAN = 2
GRAPH_WEIGHT = 0.5

# Letters-only target aliases (3-8 letters) that are also English words: the intersection of
# the target aliases with /usr/share/dict/words (web2), generated 2026-12-25 from the full
# corpus (188k trials, 2,413 targets) by scripts/english_collisions.py; rerun it after
# `enrich entities`. A listed word typed in lower case only counts as
# a gene if it is the gene's approved symbol and has at least four letters ("kras" yes,
# "met" no); typed in upper case ("MET") it always counts.
ENGLISH_COLLISIONS = frozenset(
    {
        "abo",
        "acca",
        "ace",
        "ach",
        "ache",
        "activin",
        "ada",
        "adar",
        "ado",
        "aga",
        "ager",
        "ago",
        "agrin",
        "aho",
        "aim",
        "aku",
        "alas",
        "alk",
        "all",
        "amigo",
        "amp",
        "amt",
        "angie",
        "apa",
        "ape",
        "apex",
        "april",
        "ara",
        "aria",
        "ark",
        "aro",
        "asp",
        "ass",
        "ata",
        "ate",
        "aura",
        "babs",
        "baff",
        "bah",
        "bar",
        "bark",
        "best",
        "bis",
        "boo",
        "cab",
        "cad",
        "calla",
        "camel",
        "camp",
        "cap",
        "caper",
        "car",
        "cardinal",
        "cash",
        "casper",
        "cava",
        "chit",
        "chymase",
        "cig",
        "clan",
        "clip",
        "clove",
        "cope",
        "cot",
        "cramp",
        "crom",
        "cut",
        "dap",
        "dar",
        "delta",
        "dieter",
        "diva",
        "dop",
        "dor",
        "eat",
        "egma",
        "elastin",
        "eld",
        "elk",
        "end",
        "enigma",
        "enos",
        "era",
        "erg",
        "eta",
        "exodus",
        "fad",
        "fat",
        "fell",
        "fels",
        "fils",
        "fix",
        "flame",
        "flap",
        "flip",
        "fop",
        "frap",
        "gable",
        "gala",
        "gam",
        "gas",
        "gasp",
        "gif",
        "git",
        "glut",
        "great",
        "gud",
        "hal",
        "hap",
        "hare",
        "heed",
        "hep",
        "hip",
        "his",
        "ice",
        "ich",
        "ide",
        "ido",
        "ila",
        "imp",
        "impact",
        "indy",
        "insulin",
        "iota",
        "iris",
        "jab",
        "jos",
        "kaf",
        "killer",
        "kit",
        "kop",
        "kor",
        "kras",
        "kua",
        "lac",
        "lactase",
        "lad",
        "lag",
        "lak",
        "lam",
        "lama",
        "lamna",
        "lao",
        "lap",
        "lard",
        "lex",
        "light",
        "lum",
        "mae",
        "mag",
        "mal",
        "mam",
        "marc",
        "mas",
        "masa",
        "mass",
        "matins",
        "mel",
        "mer",
        "merlin",
        "met",
        "mib",
        "mice",
        "mig",
        "mona",
        "mop",
        "mor",
        "mucin",
        "musculin",
        "musk",
        "nag",
        "nan",
        "nat",
        "nef",
        "nep",
        "net",
        "next",
        "nod",
        "oes",
        "orca",
        "osc",
        "oxy",
        "pah",
        "pais",
        "pang",
        "pap",
        "parkin",
        "ped",
        "pia",
        "pilar",
        "pim",
        "plap",
        "plat",
        "poh",
        "pole",
        "prat",
        "pst",
        "rage",
        "ran",
        "raptor",
        "reh",
        "rel",
        "renin",
        "ret",
        "rho",
        "rick",
        "rig",
        "rip",
        "ron",
        "sage",
        "sak",
        "samp",
        "sap",
        "scar",
        "sea",
        "secretin",
        "sele",
        "sell",
        "sert",
        "set",
        "ship",
        "sil",
        "simp",
        "sin",
        "sis",
        "sky",
        "slack",
        "slim",
        "sma",
        "snap",
        "sod",
        "spa",
        "spak",
        "spat",
        "spot",
        "star",
        "sting",
        "sup",
        "sur",
        "syd",
        "sync",
        "tam",
        "task",
        "tau",
        "tax",
        "tec",
        "thank",
        "themis",
        "theta",
        "tic",
        "til",
        "tim",
        "toll",
        "topi",
        "tora",
        "tramp",
        "trance",
        "trap",
        "trek",
        "tuberin",
        "tymp",
        "type",
        "ust",
        "vim",
        "was",
        "wasp",
        "whim",
        "whistle",
        "yap",
        "yes",
        "zeta",
    }
)


# Alias trust when one n-gram matches several entities; lower is better.
def _tier(kind: str, source: str | None, is_approved: bool) -> int:
    if kind == "name" or (kind == "symbol" and is_approved):
        return 0
    if kind == "symbol" and source == "HGNC":
        return 1
    if kind == "trade_name":
        return 2
    if kind in ("synonym", "mesh_term"):
        return 3
    return 4


_TOKEN = re.compile(r"[^\s,;()]+")
_ALPHA = re.compile(r"^[a-z]+$")


@dataclass
class QueryEntity:
    entity_id: int
    key: str
    entity_type: str
    name: str
    matched: str  # the query text that matched
    alias_kind: str
    span: tuple[int, int] = (0, 0)  # token positions in the query


# Words that carry no topic of their own. They do not count against coverage: "EGFR
# inhibitor" is fully explained by EGFR (graph expansion covers the drug class), while
# "EGFR exon 20 insertion" is only a quarter explained.
NEUTRAL_WORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "in",
        "of",
        "for",
        "with",
        "to",
        "and",
        "or",
        "on",
        "at",
        "by",
        "from",
        "vs",
        "versus",
        "plus",
        "after",
        "before",
        "as",
        "that",
        "which",
        "who",
        "what",
        "new",
        "novel",
        "emerging",
        "experimental",
        "clinical",
        "trial",
        "trials",
        "study",
        "studies",
        "treatment",
        "treatments",
        "therapy",
        "therapies",
        "drug",
        "drugs",
        "patients",
        "patient",
        "people",
        "adults",
        "inhibitor",
        "inhibitors",
        "agonist",
        "agonists",
        "antagonist",
        "antagonists",
        "antibody",
        "antibodies",
        "targeted",
        "targeting",
        "therapeutic",
        "agent",
        "agents",
    }
)


def query_tokens(q: str) -> list[str]:
    q = _DESCRIPTIVE_SUFFIX.sub(r" \1", q)
    return [m.group(0) for m in _TOKEN.finditer(q)]


def coverage(q: str, entities: list[QueryEntity]) -> float:
    """Share of the query's topical tokens that recognized entities account for (0..1)."""
    toks = query_tokens(q)
    covered = {i for e in entities for i in range(*e.span)}
    topical = [i for i, t in enumerate(toks) if normalize_name(t) not in NEUTRAL_WORDS]
    if not topical:
        return 1.0 if covered else 0.0
    return sum(1 for i in topical if i in covered) / len(topical)


@dataclass
class EntityHit:
    nct_id: str
    covered: set[int] = field(default_factory=set)  # recognized entities this trial matches
    weight: float = 0.0
    reasons: list[str] = field(default_factory=list)


# "HER2-targeted", "EGFR-mutant": the suffix describes the entity, it is not part of its name.
_DESCRIPTIVE_SUFFIX = re.compile(
    r"-(targeted|targeting|positive|negative|low|high|mutant|mutated|mutation|driven|"
    r"expressing|amplified|directed|based|related|associated|specific|inhibiting)\b",
    re.IGNORECASE,
)


def _ngrams(q: str) -> list[tuple[int, int, str, str]]:
    toks = query_tokens(q)
    out = []
    for n in range(min(MAX_NGRAM, len(toks)), 0, -1):
        for i in range(len(toks) - n + 1):
            raw = " ".join(toks[i : i + n])
            norm = normalize_name(raw)
            if norm:
                out.append((i, i + n, raw, norm))
    return out


def _accept(raw: str, alias_norm: str, entity_type: str, kind: str, approved: bool) -> bool:
    if len(alias_norm) < 3 and not any(c.isdigit() for c in alias_norm):
        return False
    if entity_type != "target" or not _ALPHA.match(alias_norm):
        return True
    if raw.strip(".,;:'\"").isupper():
        return True
    if alias_norm in ENGLISH_COLLISIONS:
        return approved and len(alias_norm) >= 4
    return len(alias_norm) >= 4


def recognize(session: Session, q: str) -> list[QueryEntity]:
    grams = _ngrams(q)
    if not grams:
        return []
    rows = session.execute(
        text(
            "SELECT a.alias_norm, a.kind, a.source, e.id, e.entity_type, e.canonical_id, e.name, "
            "coalesce(lower(e.attributes ->> 'approved_symbol') = a.alias_norm, false) AS approved "
            "FROM entity_aliases a JOIN entities e ON e.id = a.entity_id "
            "WHERE a.alias_norm = ANY(:g) "
            "UNION "
            "SELECT lower(e.name), 'name', NULL, e.id, e.entity_type, e.canonical_id, e.name, "
            "false FROM entities e WHERE lower(e.name) = ANY(:g)"
        ),
        {"g": sorted({g[3] for g in grams})},
    ).all()
    by_norm: dict[str, list[tuple[int, QueryEntity]]] = {}
    seen: set[tuple[str, int]] = set()
    raw_of = {g[3]: g[2] for g in grams}
    for alias_norm, kind, source, eid, etype, cid, name, approved in rows:
        if (alias_norm, eid) in seen:
            continue
        if not _accept(raw_of.get(alias_norm, alias_norm), alias_norm, etype, kind, approved):
            continue
        seen.add((alias_norm, eid))
        qe = QueryEntity(eid, f"{etype}:{cid}", etype, name, raw_of.get(alias_norm, ""), kind)
        by_norm.setdefault(alias_norm, []).append((_tier(kind, source, approved), qe))

    taken = [False] * (max(g[1] for g in grams) + 1)
    found: list[QueryEntity] = []
    for start, end, _raw, norm in grams:  # longest n-grams first
        if norm not in by_norm or any(taken[start:end]):
            continue
        cands = by_norm[norm]
        best = min(t for t, _ in cands)
        keep = {qe.entity_id: qe for t, qe in cands if t == best}
        if len(keep) > MAX_ENTITIES_PER_SPAN:
            continue  # too ambiguous to help ranking
        for i in range(start, end):
            taken[i] = True
        for k in sorted(keep):
            keep[k].span = (start, end)
            found.append(keep[k])
    return sorted(found, key=lambda e: (e.span, e.entity_id))  # query order


def entity_ranking(
    session: Session,
    entities: list[QueryEntity],
    filters: SearchFilters,
    limit: int,
    *,
    base_rank: dict[str, int] | None = None,
    graph: bool = True,
) -> list[EntityHit]:
    """Trials linked to recognized entities, best first.

    Order: number of recognized entities the trial covers; then, among equals, trials the
    search mode already ranked keep that order and come first (the entity list reinforces
    the mode's ranking rather than replacing it); then summed evidence weight; then most
    recently updated.
    """
    if not entities:
        return []
    ids = [e.entity_id for e in entities]
    target_ids = [e.entity_id for e in entities if e.entity_type == "target"] if graph else []
    by_id = {e.entity_id: e for e in entities}
    hits: dict[str, EntityHit] = {}
    rows = session.execute(
        text(
            "SELECT l.nct_id, l.entity_id, l.role, l.confidence, NULL AS via, NULL AS via_name "
            "FROM trial_entity_links l WHERE l.entity_id = ANY(:ids) "
            "UNION ALL "
            "SELECT l.nct_id, r.object_id, 'graph', l.confidence, r.subject_id, d.name "
            "FROM entity_relations r "
            "JOIN trial_entity_links l ON l.entity_id = r.subject_id AND l.role = 'intervention' "
            "JOIN entities d ON d.id = r.subject_id "
            "WHERE r.predicate = 'targets' AND r.object_id = ANY(:tids)"
        ),
        {"ids": ids, "tids": target_ids},
    ).all()
    best: dict[tuple[str, int], tuple[float, str]] = {}
    for nct, eid, role, conf, _via, via_name in rows:
        e = by_id[eid]
        if role == "graph":
            w = GRAPH_WEIGHT * conf
            why = f"tests {via_name}, which targets {e.name} (query: '{e.matched}')"
        else:
            w = conf
            why = f"{role} linked to {e.name} (query: '{e.matched}', confidence {conf:.2f})"
        k = (nct, eid)
        if k not in best or w > best[k][0]:
            best[k] = (w, why)
    for (nct, eid), (w, why) in best.items():
        h = hits.setdefault(nct, EntityHit(nct))
        h.covered.add(eid)
        h.weight += w
        h.reasons.append(why)
    if not hits:
        return []

    allowed = session.execute(
        select(Trial.nct_id, Trial.last_update_posted_date).where(
            Trial.nct_id.in_(list(hits)), *filter_clauses(filters)
        )
    ).all()
    recency = {n: d.toordinal() if d else 0 for n, d in allowed}
    base = base_rank or {}
    unranked = len(base) + 1
    ranked = sorted(
        (hits[n] for n in recency),
        key=lambda h: (
            -len(h.covered),
            base.get(h.nct_id, unranked),
            -round(h.weight, 6),
            -recency[h.nct_id],
            h.nct_id,
        ),
    )
    return ranked[:limit]
