"""Transform a validated ClinicalTrials.gov study into rows for the normalized schema.

Pure functions: no I/O, fully unit-testable against fixture payloads.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.core.text import clean_text, normalize_name
from app.ingestion.ctgov.schema import DateStruct, Study

# Contact details are not needed for search and are personal data: never stored.
PII_KEYS = frozenset({"email", "phone", "phoneExt", "centralContacts", "contacts"})
# Fields that change without the study changing (the API's daily data-version stamp).
VOLATILE_PATHS = (("derivedSection", "miscInfoModule", "versionHolder"),)

_DATE_RE = re.compile(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?$")


def strip_pii(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: strip_pii(v) for k, v in obj.items() if k not in PII_KEYS}
    if isinstance(obj, list):
        return [strip_pii(v) for v in obj]
    return obj


def content_hash(payload: dict[str, Any]) -> str:
    """Stable hash of the study content, ignoring volatile fields."""
    data = json.loads(json.dumps(payload))  # deep copy
    for path in VOLATILE_PATHS:
        node = data
        for key in path[:-1]:
            node = node.get(key, {}) if isinstance(node, dict) else {}
        if isinstance(node, dict):
            node.pop(path[-1], None)
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def parse_partial_date(value: str | None) -> date | None:
    """'2020' -> 2020-01-01, '2020-05' -> 2020-05-01, '2020-05-14' -> 2020-05-14."""
    if not value:
        return None
    m = _DATE_RE.match(value.strip())
    if not m:
        return None
    year, month, day = int(m.group(1)), int(m.group(2) or 1), int(m.group(3) or 1)
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _date(ds: DateStruct | None) -> date | None:
    return parse_partial_date(ds.date) if ds else None


def _raw_date(ds: DateStruct | None) -> dict[str, str | None] | None:
    return {"date": ds.date, "type": ds.type} if ds else None


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for v in values:
        v = v.strip()
        k = normalize_name(v)
        if v and k not in seen:
            seen.add(k)
            out.append(v)
    return out


@dataclass
class NormalizedTrial:
    trial: dict[str, Any]
    sponsors: list[dict[str, Any]] = field(default_factory=list)  # name, name_norm, class, role
    conditions: list[dict[str, Any]] = field(default_factory=list)
    interventions: list[dict[str, Any]] = field(default_factory=list)
    mesh_terms: list[dict[str, Any]] = field(default_factory=list)
    locations: list[dict[str, Any]] = field(default_factory=list)
    outcomes: list[dict[str, Any]] = field(default_factory=list)
    references: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def nct_id(self) -> str:
        return str(self.trial["nct_id"])


def normalize_study(study: Study, *, content_hash_value: str) -> NormalizedTrial:
    p = study.protocol
    ident, status = p.identification, p.status
    nct = ident.nct_id
    design = p.design
    info = design.design_info if design else None
    elig = p.eligibility
    warnings: list[str] = []

    # --- conditions (deduplicated on normalized name, original order kept)
    cond_names = _dedupe(p.conditions.conditions if p.conditions else [])
    conditions = [
        {"nct_id": nct, "position": i, "name": n, "name_norm": normalize_name(n)}
        for i, n in enumerate(cond_names)
    ]

    # --- interventions (dedupe on type + normalized name; merge other names)
    interventions: dict[tuple[str, str], dict[str, Any]] = {}
    for iv in p.arms_interventions.interventions if p.arms_interventions else []:
        name = iv.name.strip()
        if not name:
            warnings.append("intervention_without_name")
            continue
        key = (iv.type, normalize_name(name))
        row = interventions.get(key)
        if row is None:
            interventions[key] = {
                "nct_id": nct,
                "intervention_type": iv.type,
                "name": name,
                "name_norm": key[1],
                "description": clean_text(iv.description),
                "other_names": _dedupe(iv.other_names),
                "arm_group_labels": _dedupe(iv.arm_group_labels),
            }
        else:
            warnings.append("duplicate_intervention_merged")
            row["other_names"] = _dedupe(row["other_names"] + iv.other_names)
            row["arm_group_labels"] = _dedupe(row["arm_group_labels"] + iv.arm_group_labels)

    # --- MeSH (direct terms and ancestors), primary key (mesh_id, kind)
    mesh: dict[tuple[str, str], dict[str, Any]] = {}
    derived = study.derived
    for kind, module in (
        ("condition", derived.condition_browse if derived else None),
        ("intervention", derived.intervention_browse if derived else None),
    ):
        if not module:
            continue
        for m in module.meshes:
            mesh[(m.id, kind)] = {
                "nct_id": nct,
                "mesh_id": m.id,
                "kind": kind,
                "term": m.term,
                "is_ancestor": False,
            }
        for m in module.ancestors:
            mesh.setdefault(
                (m.id, kind),
                {"nct_id": nct, "mesh_id": m.id, "kind": kind, "term": m.term, "is_ancestor": True},
            )

    # --- sponsors
    sponsors: list[dict[str, Any]] = []
    seen_orgs: set[str] = set()
    if p.sponsors:
        entries = [("lead", p.sponsors.lead_sponsor)] if p.sponsors.lead_sponsor else []
        entries += [("collaborator", c) for c in p.sponsors.collaborators]
        for role, sp in entries:
            norm = normalize_name(sp.name)
            if not norm or norm in seen_orgs:
                continue
            seen_orgs.add(norm)
            sponsors.append(
                {
                    "name": sp.name.strip(),
                    "name_norm": norm,
                    "org_class": sp.org_class,
                    "role": role,
                }
            )

    # --- locations (dedupe exact repeats)
    locations: list[dict[str, Any]] = []
    seen_locs: set[tuple[Any, ...]] = set()
    for loc in p.contacts_locations.locations if p.contacts_locations else []:
        loc_key = (loc.facility, loc.city, loc.state, loc.country)
        if loc_key in seen_locs:
            continue
        seen_locs.add(loc_key)
        locations.append(
            {
                "nct_id": nct,
                "facility": loc.facility,
                "status": loc.status,
                "city": loc.city,
                "state": loc.state,
                "zip": loc.zip,
                "country": loc.country,
                "lat": loc.geo_point.lat if loc.geo_point else None,
                "lon": loc.geo_point.lon if loc.geo_point else None,
            }
        )

    # --- outcomes
    outcomes: list[dict[str, Any]] = []
    if p.outcomes:
        for kind, items in (
            ("primary", p.outcomes.primary),
            ("secondary", p.outcomes.secondary),
            ("other", p.outcomes.other),
        ):
            outcomes.extend(
                {
                    "nct_id": nct,
                    "outcome_type": kind,
                    "measure": o.measure.strip(),
                    "description": clean_text(o.description),
                    "time_frame": clean_text(o.time_frame),
                }
                for o in items
                if o.measure.strip()
            )

    # --- references with a valid PMID
    references: dict[int, dict[str, Any]] = {}
    for ref in p.references.references if p.references else []:
        if ref.pmid and ref.pmid.strip().isdigit():
            pmid = int(ref.pmid)
            references.setdefault(
                pmid,
                {"nct_id": nct, "pmid": pmid, "reference_type": ref.type, "citation": ref.citation},
            )
        elif ref.pmid:
            warnings.append("invalid_pmid")

    iv_names = _dedupe(
        [iv["name"] for iv in interventions.values()]
        + [n for iv in interventions.values() for n in iv["other_names"]]
    )
    direct_mesh = _dedupe([m["term"] for m in mesh.values() if not m["is_ancestor"]])
    countries = sorted({loc["country"] for loc in locations if loc["country"]})

    if not cond_names:
        warnings.append("no_conditions")

    trial = {
        "nct_id": nct,
        "brief_title": ident.brief_title.strip(),
        "official_title": clean_text(ident.official_title),
        "acronym": clean_text(ident.acronym),
        "brief_summary": clean_text(p.description.brief_summary) if p.description else None,
        "detailed_description": (
            clean_text(p.description.detailed_description) if p.description else None
        ),
        "overall_status": status.overall_status,
        "why_stopped": clean_text(status.why_stopped),
        "study_type": design.study_type if design else None,
        "phases": list(dict.fromkeys(design.phases)) if design else [],
        "allocation": info.allocation if info else None,
        "intervention_model": info.intervention_model if info else None,
        "primary_purpose": info.primary_purpose if info else None,
        "masking": info.masking_info.masking if info and info.masking_info else None,
        "enrollment_count": design.enrollment.count if design and design.enrollment else None,
        "enrollment_type": design.enrollment.type if design and design.enrollment else None,
        "start_date": _date(status.start),
        "primary_completion_date": _date(status.primary_completion),
        "completion_date": _date(status.completion),
        "first_posted_date": _date(status.first_posted),
        "last_update_posted_date": _date(status.last_update_posted),
        "dates_raw": {
            k: v
            for k, v in {
                "start": _raw_date(status.start),
                "primary_completion": _raw_date(status.primary_completion),
                "completion": _raw_date(status.completion),
                "first_posted": _raw_date(status.first_posted),
                "last_update_posted": _raw_date(status.last_update_posted),
            }.items()
            if v
        },
        "has_results": study.has_results,
        "eligibility_criteria": clean_text(elig.criteria) if elig else None,
        "sex": elig.sex if elig else None,
        "minimum_age": elig.minimum_age if elig else None,
        "maximum_age": elig.maximum_age if elig else None,
        "healthy_volunteers": elig.healthy_volunteers if elig else None,
        "std_ages": elig.std_ages if elig else [],
        "keywords": _dedupe(p.conditions.keywords if p.conditions else []),
        "condition_names": cond_names,
        "intervention_names": iv_names,
        "mesh_terms": direct_mesh,
        "countries": countries,
        "content_hash": content_hash_value,
    }
    return NormalizedTrial(
        trial=trial,
        sponsors=sponsors,
        conditions=conditions,
        interventions=list(interventions.values()),
        mesh_terms=list(mesh.values()),
        locations=locations,
        outcomes=outcomes,
        references=list(references.values()),
        warnings=warnings,
    )
