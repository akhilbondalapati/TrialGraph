from datetime import date

from pydantic import BaseModel, ConfigDict, computed_field


def ctgov_url(nct_id: str) -> str:
    return f"https://clinicaltrials.gov/study/{nct_id}"


class InterventionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    intervention_type: str
    name: str
    description: str | None = None
    other_names: list[str] = []


class TrialSummary(BaseModel):
    nct_id: str
    brief_title: str
    overall_status: str
    phases: list[str]
    study_type: str | None
    conditions: list[str]
    interventions: list[InterventionOut]
    lead_sponsor: str | None
    start_date: date | None
    completion_date: date | None
    enrollment_count: int | None
    countries: list[str]
    has_results: bool

    @computed_field  # type: ignore[prop-decorator]
    @property
    def source_url(self) -> str:
        return ctgov_url(self.nct_id)


class LocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    facility: str | None
    status: str | None
    city: str | None
    state: str | None
    country: str | None
    lat: float | None
    lon: float | None


class OutcomeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    outcome_type: str
    measure: str
    description: str | None
    time_frame: str | None


class SponsorOut(BaseModel):
    name: str
    org_class: str | None
    role: str


class MeshTermOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    mesh_id: str
    term: str
    kind: str
    is_ancestor: bool


class ReferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    pmid: int
    reference_type: str | None
    citation: str | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def url(self) -> str:
        return f"https://pubmed.ncbi.nlm.nih.gov/{self.pmid}/"


class TrialDetail(TrialSummary):
    official_title: str | None
    acronym: str | None
    brief_summary: str | None
    detailed_description: str | None
    why_stopped: str | None
    allocation: str | None
    intervention_model: str | None
    primary_purpose: str | None
    masking: str | None
    enrollment_type: str | None
    primary_completion_date: date | None
    first_posted_date: date | None
    last_update_posted_date: date | None
    dates_raw: dict
    eligibility_criteria: str | None
    sex: str | None
    minimum_age: str | None
    maximum_age: str | None
    healthy_volunteers: bool | None
    keywords: list[str]
    sponsors: list[SponsorOut]
    mesh_terms: list[MeshTermOut]
    locations: list[LocationOut]
    location_count: int
    outcomes: list[OutcomeOut]
    references: list[ReferenceOut]
