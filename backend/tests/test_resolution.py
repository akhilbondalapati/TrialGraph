from app.enrichment.pipeline import uninvert_mesh
from app.enrichment.resolution import (
    PROVISIONAL_SYMBOL_METHODS,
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
    verify_hits,
)


def hit(i: str, entity: str) -> dict:
    return {"id": i, "name": i, "entity": entity, "score": 1}


def test_drug_name_variants_strip_dose_route_and_brackets() -> None:
    assert drug_name_variants("Pembrolizumab 200 mg IV") == [
        "Pembrolizumab 200 mg IV",
        "Pembrolizumab",
    ]
    assert drug_name_variants("Olaparib tablets (300 mg BID)") == [
        "Olaparib tablets (300 mg BID)",
        "Olaparib",
    ]
    assert drug_name_variants("Sotorasib") == ["Sotorasib"]


def test_split_combination_only_for_real_combinations() -> None:
    assert split_combination("Nivolumab + Ipilimumab") == ["Nivolumab", "Ipilimumab"]
    assert split_combination("Carboplatin and Paclitaxel") == ["Carboplatin", "Paclitaxel"]
    assert split_combination("Sotorasib") == []
    assert split_combination("5-FU") == []


def test_non_drug_terms() -> None:
    assert is_non_drug("Placebo")
    assert is_non_drug(" Standard of Care ")
    assert not is_non_drug("Placebo-matched olaparib")


def test_mesh_xref_wins_over_multiple_name_hits() -> None:
    hits = [hit("MONDO_A", "disease"), hit("MONDO_B", "disease"), hit("MONDO_C", "disease")]
    xrefs = {"MONDO_B": ["MESH:D010190", "UMLS:C1"], "MONDO_A": ["UMLS:C2"]}
    d = decide_disease(hits, "D010190", xrefs)
    assert (d.entity_id, d.method, d.confidence) == ("MONDO_B", "mesh_xref", 1.0)


def test_disease_ambiguity_is_not_guessed() -> None:
    hits = [hit("MONDO_A", "disease"), hit("MONDO_B", "disease")]
    d = decide_disease(hits, "D000001", {})
    assert d.entity_id is None
    assert "ambiguous" in d.reason
    single = decide_disease([hit("MONDO_A", "disease")], "D000001", {})
    assert single.method == "mesh_name_unique"
    assert single.confidence == 0.85
    assert decide_disease([], "D000001", {}).entity_id is None
    assert decide_disease([hit("MONDO_A", "disease")], None, {}).method == "name_unique"


def test_two_diseases_claiming_same_mesh_id_is_ambiguous() -> None:
    hits = [hit("MONDO_A", "disease"), hit("MONDO_B", "disease")]
    xrefs = {"MONDO_A": ["MESH:D1"], "MONDO_B": ["MESH:D1"]}
    assert decide_disease(hits, "D1", xrefs).entity_id is None


def test_drug_names_must_agree() -> None:
    agree = decide_drug([[hit("CHEMBL1", "drug")], [], [hit("CHEMBL1", "drug")]])
    assert (agree.entity_id, agree.method) == ("CHEMBL1", "name_unique")
    conflict = decide_drug([[hit("CHEMBL1", "drug")], [hit("CHEMBL2", "drug")]])
    assert conflict.entity_id is None
    assert "conflict" in conflict.reason
    ambiguous = decide_drug([[hit("CHEMBL1", "drug"), hit("CHEMBL2", "drug")]])
    assert ambiguous.entity_id is None
    assert decide_drug([[]]).entity_id is None
    # hits of another entity type never count
    assert decide_drug([[hit("ENSG1", "target")]]).entity_id is None


def test_decide_unique() -> None:
    assert decide_unique([hit("CHEMBL1", "drug")], "drug").entity_id == "CHEMBL1"
    assert decide_unique([hit("CHEMBL1", "drug"), hit("CHEMBL2", "drug")], "drug").entity_id is None


def test_symbol_candidates_apply_stoplist_and_shape() -> None:
    text = "Olaparib in BRCA1 or BRCA2 mutated TNBC: a phase II RCT (KRAS G12C, PD-1, AD, HER2)"
    got = symbol_candidates(text)
    assert {"BRCA1", "BRCA2", "KRAS", "G12C", "PD-1", "HER2"} <= got
    assert not {"TNBC", "II", "RCT", "AD"} & got


def test_symbol_must_be_an_approved_or_synonym_symbol() -> None:
    hits = [hit("ENSG_PDCD1", "target"), hit("ENSG_OTHER", "target"), hit("CHEMBL9", "drug")]
    symbols = {"ENSG_PDCD1": {"PDCD1", "PD-1", "PD1"}, "ENSG_OTHER": {"OTHER1"}}
    approved = {"ENSG_PDCD1": "PDCD1", "ENSG_OTHER": "OTHER1"}
    d = decide_symbol("PD-1", hits, symbols, approved)
    assert (d.entity_id, d.method) == ("ENSG_PDCD1", "symbol_synonym_pending")
    d = decide_symbol("OTHER1", hits, symbols, approved)
    assert (d.entity_id, d.method) == ("ENSG_OTHER", "symbol_exact")
    assert decide_symbol("G12C", [hit("ENSG_X", "target")], {"ENSG_X": {"X"}}).entity_id is None


def test_hyphenated_approved_symbol_is_the_approved_symbol() -> None:
    t = [hit("ENSG_IL2", "target")]
    symbols, approved = {"ENSG_IL2": {"IL2", "IL-2", "TCGF"}}, {"ENSG_IL2": "IL2"}
    assert decide_symbol("IL-2", t, symbols, approved).method == "symbol_exact"
    assert decide_symbol("IL2", t, symbols, approved).method == "symbol_exact"


def test_digit_synonyms_are_provisional() -> None:
    t = [hit("ENSG_TLCD3A", "target")]
    symbols, approved = {"ENSG_TLCD3A": {"TLCD3A", "CT120"}}, {"ENSG_TLCD3A": "TLCD3A"}
    d = decide_symbol("CT120", t, symbols, approved)
    assert d.method == "symbol_synonym_pending"
    assert d.method in PROVISIONAL_SYMBOL_METHODS
    assert d.confidence == 0.0


def test_letters_only_and_letter_digit_codes_are_not_trusted_alone() -> None:
    t = [hit("ENSG_T", "target")]
    symbols, approved = {"ENSG_T": {"CPAP", "MCI", "A14"}}, {"ENSG_T": "CPAP"}
    assert decide_symbol("CPAP", t, symbols, approved).method == "symbol_letters_approved"
    assert decide_symbol("MCI", t, symbols, approved).method == "symbol_letters_synonym"
    assert decide_symbol("A14", t, symbols, approved).entity_id is None
    for m in ("symbol_letters_approved", "symbol_letters_synonym"):
        assert Decision("x", m, "").confidence == 0.0  # provisional, never stored as is


def test_bispecifics_and_conjugates_are_not_split() -> None:
    assert split_combination("PD-L1/CTLA4 BsAb") == []
    assert split_combination("anti-HER2/CD3 bispecific antibody") == []
    assert split_combination("Gemcitabine/Nab-paclitaxel") == ["Gemcitabine", "Nab-paclitaxel"]


def test_uninvert_mesh() -> None:
    assert uninvert_mesh("Arthritis, Rheumatoid") == "Rheumatoid Arthritis"
    assert uninvert_mesh("Pancreatic Neoplasms") is None
    assert uninvert_mesh("Carcinoma, Non-Small-Cell Lung") == "Non-Small-Cell Lung Carcinoma"


def test_decision_confidence_for_unresolved_is_zero() -> None:
    assert Decision(None, None, "x").confidence == 0.0


def test_candidates_are_verified_against_entity_names() -> None:
    hits = [hit("CHEMBL_NIVO", "drug"), hit("CHEMBL_PEMBRO", "drug")]
    names = {"CHEMBL_NIVO": {"nivolumab", "opdivo"}, "CHEMBL_PEMBRO": {"pembrolizumab", "keytruda"}}
    assert [h["id"] for h in verify_hits("Keytruda", hits, names)] == ["CHEMBL_PEMBRO"]
    assert verify_hits("toripalimab", hits, names) == []


def test_salt_forms_collapse_to_parent() -> None:
    hits = [hit("CHEMBL_GEM_HCL", "drug"), hit("CHEMBL_GEM", "drug")]
    out = collapse_to_parent(hits, {"CHEMBL_GEM_HCL": "CHEMBL_GEM"})
    assert [h["id"] for h in out] == ["CHEMBL_GEM"]
