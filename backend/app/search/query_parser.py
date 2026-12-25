"""Deterministic query understanding: pull structured constraints out of natural language.

"Recruiting Phase II immunotherapy trials for NSCLC in California" becomes
    text="immunotherapy for NSCLC", phases=[PHASE2], statuses=[RECRUITING],
    states=[California], countries=[United States]

Only unambiguous patterns are extracted, every extraction is reported back to the caller
(so the UI can show and undo it), and the remaining free text goes to retrieval. No LLM: the
rules are small, testable and predictable.
"""

import re
from dataclasses import dataclass, field

_ROMAN = {
    "i": "1",
    "ii": "2",
    "iii": "3",
    "iv": "4",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
}
_PHASE_NUM = r"(?:[1-4]|iv|i{1,3}|one|two|three|four)"
PHASE_RE = re.compile(
    rf"\b(early\s+)?phase\s*({_PHASE_NUM})(?:\s*(?:/|-|to|and|or)\s*(?:phase\s*)?({_PHASE_NUM}))?\b",
    re.IGNORECASE,
)

# Phrase -> registry status codes. Ordered longest-first so "not yet recruiting" wins.
STATUS_PHRASES: list[tuple[str, list[str]]] = [
    ("not yet recruiting", ["NOT_YET_RECRUITING"]),
    ("active not recruiting", ["ACTIVE_NOT_RECRUITING"]),
    ("enrolling by invitation", ["ENROLLING_BY_INVITATION"]),
    ("currently recruiting", ["RECRUITING"]),
    ("recruiting", ["RECRUITING"]),
    ("completed", ["COMPLETED"]),
    ("terminated", ["TERMINATED"]),
    ("withdrawn", ["WITHDRAWN"]),
    ("suspended", ["SUSPENDED"]),
]

US_STATES = [
    "Alabama",
    "Alaska",
    "Arizona",
    "Arkansas",
    "California",
    "Colorado",
    "Connecticut",
    "Delaware",
    "Florida",
    "Georgia",
    "Hawaii",
    "Idaho",
    "Illinois",
    "Indiana",
    "Iowa",
    "Kansas",
    "Kentucky",
    "Louisiana",
    "Maine",
    "Maryland",
    "Massachusetts",
    "Michigan",
    "Minnesota",
    "Mississippi",
    "Missouri",
    "Montana",
    "Nebraska",
    "Nevada",
    "New Hampshire",
    "New Jersey",
    "New Mexico",
    "New York",
    "North Carolina",
    "North Dakota",
    "Ohio",
    "Oklahoma",
    "Oregon",
    "Pennsylvania",
    "Rhode Island",
    "South Carolina",
    "South Dakota",
    "Tennessee",
    "Texas",
    "Utah",
    "Vermont",
    "Virginia",
    "Washington",
    "West Virginia",
    "Wisconsin",
    "Wyoming",
    "District of Columbia",
]
# Names that are also common biomedical words or other countries' states: only matched after
# an explicit locative ("in Georgia"), never bare.
_AMBIGUOUS_PLACES = {"georgia", "washington", "jordan", "chad", "turkey"}
COUNTRY_ALIASES = {
    "usa": "United States",
    "us": "United States",
    "u.s.": "United States",
    "united states of america": "United States",
    "uk": "United Kingdom",
    "england": "United Kingdom",
    "south korea": "Korea, Republic of",
    "korea": "Korea, Republic of",
}

# Words that describe the *kind of result* rather than its content.
QUERY_STOPWORDS = {
    "trial",
    "trials",
    "study",
    "studies",
    "clinical",
    "find",
    "show",
    "list",
    "search",
    "me",
    "all",
    "any",
}


@dataclass
class Extraction:
    kind: str  # phase | status | state | country
    text: str  # span as typed by the user
    values: list[str]


@dataclass
class ParsedQuery:
    raw: str
    text: str
    phases: list[str] = field(default_factory=list)
    statuses: list[str] = field(default_factory=list)
    states: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    extractions: list[Extraction] = field(default_factory=list)


def _phase_code(token: str) -> str:
    return "PHASE" + _ROMAN.get(token.lower(), token)


def _remove(text: str, start: int, end: int) -> str:
    return text[:start] + " " + text[end:]


def parse_query(raw: str, countries: list[str] | None = None) -> ParsedQuery:
    """Extract constraints. ``countries``: known country names (e.g. from the trials table)."""
    text = " " + raw.strip() + " "
    pq = ParsedQuery(raw=raw, text="")

    # Phases
    for m in reversed(list(PHASE_RE.finditer(text))):
        early, first, second = m.group(1), m.group(2), m.group(3)
        if early:
            codes = ["EARLY_PHASE1"]
        else:
            lo, hi = int(_phase_code(first)[-1]), int(_phase_code(second or first)[-1])
            codes = [f"PHASE{i}" for i in range(min(lo, hi), max(lo, hi) + 1)]
        pq.phases = sorted(set(pq.phases) | set(codes))
        pq.extractions.append(Extraction("phase", m.group(0).strip(), codes))
        text = _remove(text, m.start(), m.end())

    # Statuses
    for phrase, codes in STATUS_PHRASES:
        pattern = re.compile(r"\b" + phrase.replace(" ", r"[\s,_-]+") + r"\b", re.IGNORECASE)
        sm = pattern.search(text)
        if sm:
            pq.statuses = sorted(set(pq.statuses) | set(codes))
            pq.extractions.append(Extraction("status", sm.group(0).strip(), codes))
            text = _remove(text, sm.start(), sm.end())

    # Places: longest names first; ambiguous names require a preceding locative.
    places: list[tuple[str, str, str]] = [(s, "state", s) for s in US_STATES]
    places += [(c, "country", c) for c in countries or []]
    places += [(alias, "country", canon) for alias, canon in COUNTRY_ALIASES.items()]
    places.sort(key=lambda p: -len(p[0]))
    for name, kind, canon in places:
        locative = r"\b(?:in|at|near|from|within)\s+(?:the\s+)?"
        bare_ok = name.lower() not in _AMBIGUOUS_PLACES and len(name) > 3
        pattern = re.compile(
            (f"(?:{locative})?" if bare_ok else locative) + re.escape(name) + r"\b", re.IGNORECASE
        )
        pm = pattern.search(text)
        if not pm:
            continue
        # Short aliases ("US", "UK") must be upper-case as typed: "in us veterans" is not a place.
        if len(name) <= 3 and not pm.group(0).strip().split()[-1].isupper():
            continue
        if kind == "state":
            pq.states.append(canon)
            if "United States" not in pq.countries:
                pq.countries.append("United States")
        elif canon not in pq.countries:
            pq.countries.append(canon)
        pq.extractions.append(Extraction(kind, pm.group(0).strip(), [canon]))
        text = _remove(text, pm.start(), pm.end())

    words = [w for w in re.split(r"\s+", text) if w and w.lower() not in QUERY_STOPWORDS]
    # Drop dangling connectives left behind by removals ("trials of X in" -> "X").
    connectives = {"for", "in", "of", "and", "or", "with", "the", "at", "on"}
    while words and words[-1].lower() in connectives:
        words.pop()
    while words and words[0].lower() in connectives:
        words.pop(0)
    pq.text = " ".join(words)
    return pq
