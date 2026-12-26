"""Identifier-first entity resolution rules (pure functions, no I/O).

The candidate generator is Open Targets ``mapIds``. Despite the name it is search-backed:
"Pembrolizumab" also returns nivolumab and toripalimab, "Cisplatin" returns carboplatin
(observed 2026-12-25). Its hits are therefore only *candidates*. A candidate counts as a
match only if the query, after the light normalisation below, equals the entity's own name,
synonym, trade name or symbol in the entity record, or (for diseases) the entity lists the
trial's MeSH id among its cross-references. There is no similarity-threshold fuzzy matching.

Methods and confidences (stored on every link):

=================  ====  ===========================================================
method             conf  rule
=================  ====  ===========================================================
mesh_xref          1.00  disease hit whose dbXRefs contain the trial's own MeSH id
mesh_name_unique   0.85  MeSH preferred term equals the name/exact synonym of exactly one
                         disease; no xref
                         confirmation (the source simply lacks the MeSH xref)
mesh_entity        0.90  no Open Targets match: entity keyed by the MeSH id itself
name_unique        0.80  registered name or synonym maps to exactly one entity
name_split_unique  0.70  a combination name ("A + B") split into parts, each part
                         mapping to exactly one entity
symbol_exact       0.60  token with a digit that equals a target's approved symbol
                         (hyphens ignored: IL-2 is IL2), not on the stop list
symbol_synonym     0.50  token with a digit that equals a symbol synonym, kept only when
                         drug-mechanism evidence confirms the same synonym -> target
                         mapping in other trials
=================  ====  ===========================================================
"""

import re
from dataclasses import dataclass
from typing import Any

from app.core.text import normalize_name

CONFIDENCE = {
    "mesh_xref": 1.0,
    "mesh_entity": 0.9,
    "mesh_name_unique": 0.85,
    "name_unique": 0.8,
    "name_split_unique": 0.7,
    # gene-symbol mentions in titles and keywords (see decide_symbol and the pipeline's
    # corroboration step); letters-only tokens never survive without corroboration
    "symbol_corroborated": 0.75,
    "symbol_exact": 0.6,
    "symbol_synonym": 0.5,
}

# Provisional symbol methods: resolved to symbol_corroborated (or, for a synonym, to
# symbol_synonym) or deleted after relations are known. They are never left in the links table.
PROVISIONAL_SYMBOL_METHODS = (
    "symbol_letters_approved",
    "symbol_letters_synonym",
    "symbol_synonym_pending",
)

# A synonym that has a digit (HER2, PD-L1, CT120) becomes symbol_synonym when ChEMBL
# mechanism evidence confirms the same synonym -> target mapping in at least this many
# trials: a drug linked to the trial has the target as its mechanism target. Product
# codes, trial acronyms and stages that happen to be gene synonyms (CT120, CISS2, FIGO IB2)
# never get that evidence. Chosen before the audit as "more than one trial", not tuned.
SYNONYM_VALIDATION_MIN_TRIALS = 2

# Interventions that are never a drug entity, whatever a resolver says.
NON_DRUG_TERMS = frozenset(
    {
        "placebo",
        "placebos",
        "saline",
        "normal saline",
        "standard of care",
        "standard care",
        "usual care",
        "best supportive care",
        "observation",
        "no intervention",
        "control",
        "vehicle",
        "sham",
        "chemotherapy",
        "radiotherapy",
        "surgery",
        "experimental",
    }
)

_DOSE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:mg|mcg|µg|ug|g|ml|iu|units?|mg/kg|mg/m2|mg/m²|%)(?:/\w+)?\b",
    re.IGNORECASE,
)
_FORM = re.compile(
    r"\b(?:oral|iv|intravenous|subcutaneous|sc|tablets?|capsules?|injection|infusion|"
    r"solution|suspension|cream|gel|patch|inhaler|dose|doses|low|high|arm)\b",
    re.IGNORECASE,
)
_PAREN = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_SPLIT = re.compile(
    r"\s*(?:\+|/|,|;|\band\b|\bplus\b|\bwith\b|\bcombined with\b)\s*", re.IGNORECASE
)


def term_norm(term: str) -> str:
    """Cache key and comparison form: lower-case, punctuation-collapsed."""
    return normalize_name(term)


def drug_name_variants(name: str) -> list[str]:
    """The registered name plus a cleaned form without dose, route/form words or brackets.

    "Pembrolizumab 200 mg IV" -> ["Pembrolizumab 200 mg IV", "Pembrolizumab"].
    The original always comes first; variants are only tried if it does not resolve.
    """
    out = [name.strip()]
    cleaned = _FORM.sub(" ", _DOSE.sub(" ", _PAREN.sub(" ", name)))
    cleaned = " ".join(cleaned.split()).strip(" -,;:")
    if cleaned and term_norm(cleaned) != term_norm(name) and len(cleaned) >= 3:
        out.append(cleaned)
    return out


# A bispecific or a conjugate is one molecule: "PD-L1/CTLA4 BsAb" must not split into
# "PD-L1" and "CTLA4".
_SINGLE_MOLECULE = re.compile(
    r"\b(bsab|bispecific|bi-specific|conjugate|adc|car-?t)\b", re.IGNORECASE
)


def split_combination(name: str) -> list[str]:
    """Parts of a combination name; [] if it is not a combination of >= 2 parts."""
    if _SINGLE_MOLECULE.search(name):
        return []
    parts = [p.strip(" -") for p in _SPLIT.split(_PAREN.sub(" ", name)) if p and p.strip(" -")]
    parts = [p for p in parts if len(p) >= 3]
    return parts if len(parts) >= 2 else []


def is_non_drug(term: str) -> bool:
    return term_norm(term) in NON_DRUG_TERMS


@dataclass(frozen=True)
class Decision:
    entity_id: str | None  # resolver id (MONDO_..., CHEMBL..., ENSG...) or None
    method: str | None
    reason: str  # human-readable, kept in stats for audit

    @property
    def confidence(self) -> float:
        return CONFIDENCE.get(self.method or "", 0.0)


def _ids(hits: list[dict[str, Any]], entity: str) -> list[str]:
    seen: list[str] = []
    for h in hits:
        if h.get("entity") == entity and h.get("id") and h["id"] not in seen:
            seen.append(h["id"])
    return seen


def verify_hits(
    term: str, hits: list[dict[str, Any]], names: dict[str, set[str]]
) -> list[dict[str, Any]]:
    """Keep candidates whose own names/synonyms contain the query exactly (normalised)."""
    n = term_norm(term)
    return [h for h in hits if n in names.get(h.get("id", ""), set())]


def collapse_to_parent(hits: list[dict[str, Any]], parent: dict[str, str]) -> list[dict[str, Any]]:
    """Salt forms and other child molecules count as their ChEMBL parent (one drug)."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for h in hits:
        pid = parent.get(h["id"], h["id"])
        if pid not in seen:
            seen.add(pid)
            out.append({**h, "id": pid})
    return out


def decide_disease(
    hits: list[dict[str, Any]],
    mesh_id: str | None,
    xrefs: dict[str, list[str]],
    names: dict[str, set[str]] | None = None,
    term: str | None = None,
) -> Decision:
    """Disease from a condition. ``xrefs`` maps disease id -> its dbXRefs (e.g. MESH:D010190).

    With a MeSH id, an xref-confirmed hit always wins, even among several hits; this is what
    makes resolution identifier-first rather than name-first.
    """
    all_ids = _ids(hits, "disease")
    if names is not None and term is not None:
        hits = verify_hits(term, hits, names)
    ids = _ids(hits, "disease")
    if mesh_id:
        want = f"MESH:{mesh_id}"
        # identifier confirmation is checked over every candidate, verified by name or not
        confirmed = [i for i in all_ids if want in xrefs.get(i, [])]
        if len(confirmed) == 1:
            return Decision(confirmed[0], "mesh_xref", "MeSH id confirmed by dbXRefs")
        if len(confirmed) > 1:
            return Decision(None, None, f"ambiguous: {len(confirmed)} diseases share {want}")
        if len(ids) == 1:
            return Decision(ids[0], "mesh_name_unique", "single exact name match, no MeSH xref")
        if not ids:
            return Decision(None, None, "no exact match")
        return Decision(None, None, f"ambiguous: {len(ids)} exact matches, none MeSH-confirmed")
    if len(ids) == 1:
        return Decision(ids[0], "name_unique", "single exact name match")
    return Decision(None, None, "no exact match" if not ids else f"ambiguous: {len(ids)} matches")


def decide_unique(hits: list[dict[str, Any]], entity: str) -> Decision:
    ids = _ids(hits, entity)
    if len(ids) == 1:
        return Decision(ids[0], "name_unique", "single exact name/synonym match")
    return Decision(None, None, "no exact match" if not ids else f"ambiguous: {len(ids)} matches")


def decide_drug(name_hits: list[list[dict[str, Any]]]) -> Decision:
    """Drug from one intervention: hits for its name variants and other names, in order.

    Accept only if every name that resolved points to the same single drug. Conflicting
    names (e.g. a name and an "other name" resolving to two different molecules) are left
    unresolved rather than guessed.
    """
    found: set[str] = set()
    for hits in name_hits:
        ids = _ids(hits, "drug")
        if len(ids) > 1:
            return Decision(None, None, f"ambiguous: one name matches {len(ids)} drugs")
        found.update(ids)
    if len(found) == 1:
        return Decision(next(iter(found)), "name_unique", "names agree on one drug")
    if not found:
        return Decision(None, None, "no exact match")
    return Decision(None, None, f"conflict: names resolve to {len(found)} different drugs")


# Upper-case tokens that look like gene symbols but in trial text are almost always
# something else. Extend when a manual audit finds a false positive; never shrink silently.
SYMBOL_STOPLIST = frozenset(
    {
        "AD",
        "ALL",
        "AML",
        "ARM",
        "BMI",
        "CAR",
        "CI",
        "CLL",
        "CML",
        "COPD",
        "COVID",
        "CRC",
        "CT",
        "DNA",
        "ECG",
        "EEG",
        "FDA",
        "GVHD",
        "HCC",
        "HF",
        "HIV",
        "HPV",
        "ICU",
        "II",
        "III",
        "IV",
        "MDS",
        "MET",
        "MRI",
        "MS",
        "NHL",
        "NSCLC",
        "PET",
        "PK",
        "QOL",
        "RA",
        "RCT",
        "RNA",
        "SCLC",
        "SLE",
        "TB",
        "TNBC",
        "UK",
        "US",
        "USA",
        "WHO",
        "IGF",
        "PD",
        "OS",
        "PFS",
        "ORR",
        "DFS",
        "AE",
        "SAE",
        "IL",
        "GI",
        "UC",
        "CD",
        "IBD",
        "MI",
        "CKD",
        "ESRD",
        "DM",
        "T2DM",
        "T1DM",
        "NASH",
        "MASH",
        "NAFLD",
        "MASLD",
        "HER",
        "ER",
        "PR",
        "HR",
        "TKI",
        "ADC",
        "MAB",
        "ICI",
        "IO",
        "SOC",
        "BSC",
        "ECOG",
        "RECIST",
        "MTD",
        "DLT",
        "RP2D",
        "BID",
        "QD",
        "TID",
        "PO",
        "SC",
        "IM",
        "LDH",
        "ALT",
        "AST",
        "CRP",
        "PSA",
        "CEA",
        "AFP",
        "TSH",
        "ACE",
        "ARB",
        "SGLT2",
        "GLP",
        "DPP",
        "NK",
        "TIL",
        "CTL",
        "LAG",
        "TIM",
        "ACT",
        "CAT",
        "MAX",
        "MIN",
        "PIK",
    }
)
_SYMBOL_TOKEN = re.compile(r"\b([A-Z][A-Z0-9]{1,9}(?:-[A-Z0-9]{1,4})?)\b")


def symbol_candidates(text: str) -> set[str]:
    """Upper-case gene-symbol-shaped tokens with at least one letter and length >= 3."""
    out = set()
    for tok in _SYMBOL_TOKEN.findall(text or ""):
        if len(tok) >= 3 and tok not in SYMBOL_STOPLIST and not tok.isdigit():
            out.add(tok)
    return out


def decide_symbol(
    token: str,
    hits: list[dict[str, Any]],
    symbols: dict[str, set[str]],
    approved: dict[str, str] | None = None,
) -> Decision:
    """Resolve a symbol-shaped token from a title or keyword.

    ``symbols`` maps target id -> {approved symbol, symbol synonyms} (upper-case) and
    ``approved`` maps target id -> approved symbol. Letters-only tokens (MCI, FDG, CPAP, BET)
    collide with clinical abbreviations far more often than tokens with a digit (HER2,
    PD-L1, IL-6), so they only get a provisional method that the pipeline confirms or drops
    once mechanism and association evidence for the same trial is known. Synonyms with a
    digit are provisional too: at full scale they collided with product codes and trial
    acronyms (CT120, CISS2), so the pipeline keeps them only when drug-mechanism evidence
    confirms the mapping (``SYNONYM_VALIDATION_MIN_TRIALS``). A hyphenated spelling of the
    approved symbol (IL-2, IGF-1) is the approved symbol.
    """
    approved = approved or {}
    ids = [i for i in _ids(hits, "target") if token in symbols.get(i, set())]
    if not ids:
        return Decision(None, None, "no symbol match")
    if len(ids) > 1:
        return Decision(None, None, f"ambiguous: symbol of {len(ids)} targets")
    tid = ids[0]
    is_approved = _bare(token) == _bare(approved.get(tid, ""))
    if not any(ch.isdigit() for ch in token):
        method = "symbol_letters_approved" if is_approved else "symbol_letters_synonym"
        return Decision(tid, method, "letters-only token: needs corroboration")
    if is_approved:
        return Decision(tid, "symbol_exact", "token equals the approved symbol")
    if sum(ch.isalpha() for ch in token) < 2:
        return Decision(None, None, "synonym too short to be specific")  # A14, Q10, U100
    return Decision(tid, "symbol_synonym_pending", "symbol synonym: needs mechanism evidence")


def _bare(symbol: str) -> str:
    return symbol.replace("-", "").upper()
