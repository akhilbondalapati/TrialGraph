"""Pydantic models validating the subset of the ClinicalTrials.gov v2 study payload we use.

Unknown fields are ignored (the API adds fields over time); fields we rely on are typed, so a
schema change surfaces as a validation error for that record instead of silently bad data.
Docs: https://clinicaltrials.gov/data-api/api
"""

from pydantic import BaseModel, ConfigDict, Field


class _M(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class DateStruct(_M):
    date: str
    type: str | None = None


class Identification(_M):
    nct_id: str = Field(alias="nctId", pattern=r"^NCT\d{8}$")
    brief_title: str = Field(alias="briefTitle", min_length=1)
    official_title: str | None = Field(None, alias="officialTitle")
    acronym: str | None = None


class Status(_M):
    overall_status: str = Field(alias="overallStatus")
    why_stopped: str | None = Field(None, alias="whyStopped")
    start: DateStruct | None = Field(None, alias="startDateStruct")
    primary_completion: DateStruct | None = Field(None, alias="primaryCompletionDateStruct")
    completion: DateStruct | None = Field(None, alias="completionDateStruct")
    first_posted: DateStruct | None = Field(None, alias="studyFirstPostDateStruct")
    last_update_posted: DateStruct | None = Field(None, alias="lastUpdatePostDateStruct")


class Sponsor(_M):
    name: str
    org_class: str | None = Field(None, alias="class")


class Sponsors(_M):
    lead_sponsor: Sponsor | None = Field(None, alias="leadSponsor")
    collaborators: list[Sponsor] = []


class Description(_M):
    brief_summary: str | None = Field(None, alias="briefSummary")
    detailed_description: str | None = Field(None, alias="detailedDescription")


class Conditions(_M):
    conditions: list[str] = []
    keywords: list[str] = []


class Masking(_M):
    masking: str | None = None


class DesignInfo(_M):
    allocation: str | None = None
    intervention_model: str | None = Field(None, alias="interventionModel")
    primary_purpose: str | None = Field(None, alias="primaryPurpose")
    masking_info: Masking | None = Field(None, alias="maskingInfo")


class Enrollment(_M):
    count: int | None = None
    type: str | None = None


class Design(_M):
    study_type: str | None = Field(None, alias="studyType")
    phases: list[str] = []
    design_info: DesignInfo | None = Field(None, alias="designInfo")
    enrollment: Enrollment | None = Field(None, alias="enrollmentInfo")


class Intervention(_M):
    type: str = "OTHER"
    name: str
    description: str | None = None
    arm_group_labels: list[str] = Field([], alias="armGroupLabels")
    other_names: list[str] = Field([], alias="otherNames")


class ArmsInterventions(_M):
    interventions: list[Intervention] = []


class Outcome(_M):
    measure: str
    description: str | None = None
    time_frame: str | None = Field(None, alias="timeFrame")


class Outcomes(_M):
    primary: list[Outcome] = Field([], alias="primaryOutcomes")
    secondary: list[Outcome] = Field([], alias="secondaryOutcomes")
    other: list[Outcome] = Field([], alias="otherOutcomes")


class Eligibility(_M):
    criteria: str | None = Field(None, alias="eligibilityCriteria")
    healthy_volunteers: bool | None = Field(None, alias="healthyVolunteers")
    sex: str | None = None
    minimum_age: str | None = Field(None, alias="minimumAge")
    maximum_age: str | None = Field(None, alias="maximumAge")
    std_ages: list[str] = Field([], alias="stdAges")


class GeoPoint(_M):
    lat: float
    lon: float


class Location(_M):
    facility: str | None = None
    status: str | None = None
    city: str | None = None
    state: str | None = None
    zip: str | None = None
    country: str | None = None
    geo_point: GeoPoint | None = Field(None, alias="geoPoint")


class ContactsLocations(_M):
    locations: list[Location] = []


class Reference(_M):
    pmid: str | None = None
    type: str | None = None
    citation: str | None = None


class References(_M):
    references: list[Reference] = []


class ProtocolSection(_M):
    identification: Identification = Field(alias="identificationModule")
    status: Status = Field(alias="statusModule")
    sponsors: Sponsors | None = Field(None, alias="sponsorCollaboratorsModule")
    description: Description | None = Field(None, alias="descriptionModule")
    conditions: Conditions | None = Field(None, alias="conditionsModule")
    design: Design | None = Field(None, alias="designModule")
    arms_interventions: ArmsInterventions | None = Field(None, alias="armsInterventionsModule")
    outcomes: Outcomes | None = Field(None, alias="outcomesModule")
    eligibility: Eligibility | None = Field(None, alias="eligibilityModule")
    contacts_locations: ContactsLocations | None = Field(None, alias="contactsLocationsModule")
    references: References | None = Field(None, alias="referencesModule")


class Mesh(_M):
    id: str
    term: str


class BrowseModule(_M):
    meshes: list[Mesh] = []
    ancestors: list[Mesh] = []


class DerivedSection(_M):
    condition_browse: BrowseModule | None = Field(None, alias="conditionBrowseModule")
    intervention_browse: BrowseModule | None = Field(None, alias="interventionBrowseModule")


class Study(_M):
    protocol: ProtocolSection = Field(alias="protocolSection")
    derived: DerivedSection | None = Field(None, alias="derivedSection")
    has_results: bool = Field(False, alias="hasResults")
