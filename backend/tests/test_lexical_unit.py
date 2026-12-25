from app.search.lexical import Term, _quote_lexeme, candidate_condition


def _cand_query(cond) -> str:
    return cond.compile().params["cand_q"]


def test_large_corpus_uses_only_selective_terms_for_candidates() -> None:
    terms = [Term("cancer", 5000, 0.5), Term("kras", 100, 4.0), Term("pancreat", 900, 2.4)]
    assert _cand_query(candidate_condition(terms, 10_000)) == "'kras' | 'pancreat'"


def test_all_common_terms_fall_back_to_conjunction() -> None:
    terms = [Term("breast", 3000, 1.0), Term("cancer", 5000, 0.5)]
    assert _cand_query(candidate_condition(terms, 10_000)) == "'breast' & 'cancer'"


def test_small_corpus_uses_all_terms() -> None:
    terms = [Term("cancer", 5, 0.1), Term("kras", 1, 1.0)]
    assert _cand_query(candidate_condition(terms, 6)) == "'cancer' | 'kras'"


def test_lexeme_quoting_escapes_quotes() -> None:
    assert _quote_lexeme("alzheimer's") == "'alzheimer''s'"
