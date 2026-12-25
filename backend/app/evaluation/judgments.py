"""Rule-based graded relevance judgments over the whole corpus (see benchmarks/eval/queries.json).

Judging every trial (not only pooled results) makes Recall@k exact and avoids pool bias from
the systems being compared. Criteria only read structured registry fields, never the
retrieval indexes. Manual overrides (with rationale) are applied on top.
"""

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

FIELDS_SQL = """
SELECT t.nct_id,
       t.brief_title, coalesce(t.official_title, '') AS official_title,
       coalesce(t.brief_summary, '') AS brief_summary,
       array_to_string(t.keywords, ' | ') AS keywords,
       array_to_string(t.condition_names, ' | ') AS condition_names,
       array_to_string(t.phases, ' ') AS phases, t.overall_status,
       array_to_string(t.countries, ' | ') AS countries,
       coalesce((SELECT string_agg(m.term, ' | ') FROM trial_mesh_terms m
                 WHERE m.nct_id = t.nct_id AND m.kind = 'condition'
                   AND NOT m.is_ancestor), '') AS cond_mesh,
       coalesce((SELECT string_agg(m.term, ' | ') FROM trial_mesh_terms m
                 WHERE m.nct_id = t.nct_id AND m.kind = 'intervention'
                   AND NOT m.is_ancestor), '') AS iv_mesh,
       coalesce((SELECT string_agg(i.name || ' | ' || array_to_string(i.other_names, ' | '), ' | ')
                 FROM trial_interventions i WHERE i.nct_id = t.nct_id), '') AS iv_names,
       coalesce((SELECT string_agg(DISTINCT i.intervention_type, ' ') FROM trial_interventions i
                 WHERE i.nct_id = t.nct_id), '') AS iv_types,
       coalesce((SELECT string_agg(DISTINCT l.state, ' | ') FROM trial_locations l
                 WHERE l.nct_id = t.nct_id AND l.state IS NOT NULL), '') AS states
FROM trials t
"""


def uninvert(terms: str) -> str:
    """'Arthritis, Rheumatoid | Carcinoma, Non-Small-Cell Lung' -> adds 'Rheumatoid Arthritis', ...

    MeSH headings are often inverted; criteria are written in natural word order.
    """
    out = []
    for term in terms.split("|"):
        term = term.strip()
        if term.count(",") == 1:
            head, mod = (p.strip() for p in term.split(","))
            out.append(f"{mod} {head}")
    return " | ".join(out)


@dataclass
class JudgeDoc:
    nct_id: str
    fields: dict[str, list[str]]


def load_docs(session: Session) -> list[JudgeDoc]:
    docs = []
    for r in session.execute(text(FIELDS_SQL)).mappings():
        conditions = (
            f"{r['condition_names']} | {r['cond_mesh']} | "
            f"{uninvert(r['condition_names'])} | {uninvert(r['cond_mesh'])}"
        )
        interventions = f"{r['iv_names']} | {r['iv_mesh']}"
        docs.append(
            JudgeDoc(
                r["nct_id"],
                {
                    "conditions": [conditions],
                    "interventions": [interventions],
                    "text": [
                        r["brief_title"],
                        r["official_title"],
                        r["brief_summary"],
                        r["keywords"],
                        conditions,
                        interventions,
                    ],
                    "phase": r["phases"].split(),
                    "status": [r["overall_status"]],
                    "state": [s.strip() for s in r["states"].split("|") if s.strip()],
                    "country": [c.strip() for c in r["countries"].split("|") if c.strip()],
                    "intervention_type": r["iv_types"].split(),
                },
            )
        )
    return docs


def _clause_holds(doc: JudgeDoc, clause: dict[str, Any], cache: dict[str, re.Pattern[str]]) -> bool:
    values = doc.fields[clause["field"]]
    for pattern in clause["any"]:
        rx = cache.setdefault(pattern, re.compile(pattern, re.IGNORECASE))
        if any(rx.search(v) for v in values):
            return True
    return False


def judge(docs: list[JudgeDoc], query: dict[str, Any]) -> dict[str, int]:
    cache: dict[str, re.Pattern[str]] = {}
    out: dict[str, int] = {}
    for doc in docs:
        if all(_clause_holds(doc, c, cache) for c in query["grade2"]):
            out[doc.nct_id] = 2
        elif query.get("grade1") and all(_clause_holds(doc, c, cache) for c in query["grade1"]):
            out[doc.nct_id] = 1
    return out


def apply_overrides(qrels: dict[str, dict[str, int]], overrides: list[dict[str, Any]]) -> int:
    n = 0
    for o in overrides:
        qrels.setdefault(o["query_id"], {})
        if o["grade"] == 0:
            qrels[o["query_id"]].pop(o["nct_id"], None)
        else:
            qrels[o["query_id"]][o["nct_id"]] = int(o["grade"])
        n += 1
    return n
