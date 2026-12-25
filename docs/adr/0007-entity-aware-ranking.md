# ADR 0007: Entity-aware ranking as a rank-fused, coverage-scaled signal

- Status: accepted
- Date: 2026-12-25
- Milestone: M7

## Context

The M5 evaluation showed every mode losing on queries where the registry text does not use
the query's words: brand names ("Keytruda"), drug classes ("PD-1 inhibitors") and lay terms.
M6 then produced entity links with resolution methods and confidences, plus ChEMBL
drug → target mechanisms. The M5 test split had already been used once, so any ranking
change needed a new held-out query set.

## Decision

1. **Query entity recognition.** Exact alias lookup on query n-grams (up to six tokens),
   longest match first, with no overlaps. It applies the same caution about gene symbols as
   ADR 0005:
   - A letters-only target alias typed in lower case must have at least four letters.
   - If that alias is also an English word (97 known collisions in the current entity set),
     it must also be the gene's approved symbol.
   - Symbols typed in upper case are accepted.
   - When an n-gram matches several entities, only the best alias tier is kept: names and
     approved symbols, then HGNC symbols, then trade names, then synonyms. If more than
     two entities remain, the n-gram is dropped.
   - Descriptive suffixes are split off ("HER2-targeted" → "HER2 targeted").
2. **An entity list, not a score boost.** Trials linked to the recognized entities form a
   ranked list:
   - Order: number of query entities covered, then the mode's own rank, then evidence
     weight, then recency.
   - Evidence weight: a direct link counts its resolution confidence.
   - Graph expansion: for a recognized gene, trials that test a drug which, per ChEMBL,
     targets that gene also qualify, at half weight (one inference step).
   - The list goes through the same filters as every mode.
3. **Fusion by rank.** The final score is `1/(60 + r_mode) + w·c/(60 + r_entity)`, with
   `w = 1` and `c` the share of the query's topical tokens that the entities account for.
   Stopwords and generic words such as "inhibitor", "therapy" or "trial" do not count. So
   "EGFR" contributes fully to "EGFR inhibitor" but only a quarter to "EGFR exon 20
   insertion". The same formula applies to lexical, semantic and hybrid modes.
4. **Explanations.** Recognized entities and coverage are reported in the query
   interpretation on every request. Each result lists the links that put it on the entity
   list (for example "tests NIVOLUMAB, which targets PDCD1 (query: 'PD-1')").
5. **On by default** (`entities=true`). This was decided *after* the test split was
   scored. No decision rule was written down beforehand, so treat this as a judgement on
   the results below, not a pre-registered criterion:
   - a significant gain in every mode on the new held-out split;
   - no significant change on the original queries;
   - about 1–2 ms of extra latency.
   `entities=false` gives the previous ranking.

## How it was decided

Protocol, in commit order:
1. New query set `benchmarks/eval/v2` (30 queries, 8 dev / 22 test), committed before any
   system was run on it (3f973d5).
2. Design iterations on dev only. The first version injected every entity-linked trial, and
   lost on partial-entity queries on the M5 dev split ("EGFR exon 20 insertion" 0.958 →
   0.687). Base-rank ordering and coverage scaling came from that failure.
3. Weight sweep on dev (0.5–3): differences ≤ 0.04 nDCG@10, so the simplest value (1) was
   kept. The implementation was frozen and committed (8435c11).
4. Blind review of the test pool and labels committed (71e0eff), then the test split was
   scored once.

Held-out v2 test (22 queries), nDCG@10:

| mode | without | with | Δ | p | wins / losses / ties |
|---|---|---|---|---|---|
| lexical | 0.661 | 0.791 | +0.130 | 0.007 | 11 / 2 / 9 |
| hybrid MiniLM | 0.668 | 0.803 | +0.134 | < 0.001 | 13 / 3 / 6 |
| hybrid BGE-small | 0.677 | 0.805 | +0.128 | 0.002 | 14 / 2 / 6 |

- **Graph expansion** (lexical, with vs without): +0.036 nDCG@10, 5 wins and 0 losses, but
  p = 0.061. Its contribution is suggestive, not established.
- **Original M5 queries**: dev −0.009 to +0.007; test −0.004 to −0.008, all p > 0.4. This
  test split had been used once before, so it is a no-regression check, not a held-out
  result.

Full tables: docs/BENCHMARKS.md, section 1b.

## Consequences

- **Biggest gain**: brand and code names (test nDCG@10 0.59 → 0.95 lexical), which the
  registry text often lacks.
- **Drug classes** gain less (0.57 → 0.62 lexical, 0.60 → 0.69 hybrid). Class words without
  a gene alias ("anti-amyloid", "tyrosine kinase") are not recognized.
- **Known losses**: "SGLT2 inhibitor heart failure" (−0.12 lexical) and "EGFR tyrosine
  kinase inhibitor lung cancer" (−0.01).
- **Control queries** (exercise, diet, caregiving, quality of life) were not hurt.
- **Query-set bias**: v2 over-represents the query types the feature targets. On the
  general M5 set the effect is neutral.
- **Label provenance**: labels are rule-based plus AI review (Claude), not expert-reviewed.
  Entity links derive from the same registry fields the rules read; the criteria were
  written independently of the alias tables, but this shared source is a limitation.
- **Cost**: recognition and fusion add about 1–2 ms (p50 and p95, HTTP, concurrency 1).
