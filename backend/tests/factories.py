"""Minimal, valid ClinicalTrials.gov-shaped payloads for deterministic search tests."""

from typing import Any


def study(
    nct: str,
    title: str,
    *,
    conditions: list[str] | None = None,
    interventions: list[tuple[str, str]] | None = None,  # (type, name)
    phases: list[str] | None = None,
    status: str = "RECRUITING",
    summary: str = "",
    countries: list[tuple[str, str | None]] | None = None,  # (country, state)
    start: str = "2022-01-01",
    sponsor: str = "Test Sponsor",
    condition_mesh: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct, "briefTitle": title},
            "statusModule": {
                "overallStatus": status,
                "startDateStruct": {"date": start, "type": "ACTUAL"},
                "lastUpdatePostDateStruct": {"date": "2026-01-01", "type": "ACTUAL"},
            },
            "sponsorCollaboratorsModule": {"leadSponsor": {"name": sponsor, "class": "INDUSTRY"}},
            "descriptionModule": {"briefSummary": summary or title},
            "conditionsModule": {"conditions": conditions or []},
            "designModule": {
                "studyType": "INTERVENTIONAL",
                "phases": phases or ["PHASE2"],
                "enrollmentInfo": {"count": 100, "type": "ESTIMATED"},
            },
            "armsInterventionsModule": {
                "interventions": [{"type": t, "name": n} for t, n in (interventions or [])]
            },
            "contactsLocationsModule": {
                "locations": [
                    {"facility": "Site", "city": "City", "state": st, "country": c}
                    for c, st in (countries or [])
                ]
            },
        },
        "derivedSection": {
            "conditionBrowseModule": {
                "meshes": [{"id": i, "term": t} for i, t in (condition_mesh or [])]
            }
        },
        "hasResults": False,
    }


CORPUS = [
    study(
        "NCT00000001",
        "Sotorasib in KRAS G12C Mutant Pancreatic Cancer",
        conditions=["Pancreatic Cancer"],
        interventions=[("DRUG", "Sotorasib")],
        phases=["PHASE2"],
        countries=[("United States", "California")],
        condition_mesh=[("D010190", "Pancreatic Neoplasms")],
    ),
    study(
        "NCT00000002",
        "Gemcitabine Chemotherapy for Pancreatic Cancer",
        conditions=["Pancreatic Cancer"],
        interventions=[("DRUG", "Gemcitabine")],
        phases=["PHASE3"],
        status="COMPLETED",
        countries=[("Germany", None)],
        condition_mesh=[("D010190", "Pancreatic Neoplasms")],
    ),
    study(
        "NCT00000003",
        "Pembrolizumab in Non-Small Cell Lung Cancer",
        conditions=["Non-small Cell Lung Cancer"],
        interventions=[("BIOLOGICAL", "Pembrolizumab")],
        phases=["PHASE2"],
        countries=[("United States", "Texas")],
    ),
    study(
        "NCT00000004",
        "Breast Cancer Screening Program",
        conditions=["Breast Cancer"],
        interventions=[("BEHAVIORAL", "Screening")],
        phases=["NA"],
        status="COMPLETED",
        countries=[("United Kingdom", None)],
    ),
    study(
        "NCT00000005",
        "Donanemab in Early Alzheimer Disease",
        conditions=["Alzheimer Disease"],
        interventions=[("DRUG", "Donanemab")],
        phases=["PHASE3"],
        countries=[("United States", "California")],
        start="2019-06",
    ),
    study(
        "NCT00000006",
        "Cancer Survivorship Cancer Cancer Study",
        conditions=["Cancer"],
        interventions=[("OTHER", "Survey")],
        phases=["NA"],
        summary="cancer cancer cancer cancer",
    ),
]
