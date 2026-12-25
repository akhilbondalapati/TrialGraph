"""Open Targets Platform GraphQL client (targeted enrichment, not bulk download).

Used only for entities that appear in ingested trials, in batches, as the Open Targets
documentation recommends for the GraphQL API. Full-scale builds should switch to the
release Parquet files (docs/DATA_SOURCES.md).
"""

from collections.abc import Iterator, Sequence
from typing import Any

from app.core.config import Settings, get_settings
from app.ingestion.http import RetryingClient, SourceHTTPError

MAP_BATCH = 100  # terms per mapIds call
ENTITY_BATCH = 50  # ids per diseases/drugs/targets call
ASSOC_BATCH = 2000  # disease ids per associatedDiseases call (3000 verified to work, 2026-12-25)

_DISEASE_FIELDS = (
    "id name description dbXRefs synonyms { relation terms } therapeuticAreas { id name }"
)
_DRUG_FIELDS = (
    "id name description drugType maximumClinicalStage "
    "synonyms { label source } tradeNames { label source } crossReferences { source ids } "
    "parentMolecule { id } "
    "mechanismsOfAction { rows { mechanismOfAction actionType targetName "
    "targets { id approvedSymbol } references { source ids urls } } }"
)
_TARGET_FIELDS = (
    "id approvedSymbol approvedName biotype "
    "symbolSynonyms { label source } nameSynonyms { label source } dbXrefs { id source }"
)


def chunks(items: Sequence[Any], n: int) -> Iterator[list[Any]]:
    for i in range(0, len(items), n):
        yield list(items[i : i + n])


class OpenTargetsClient:
    def __init__(self, http: RetryingClient, url: str):
        self.http = http
        self.url = url

    def query(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        body = self.http.post_json(self.url, {"query": query, "variables": variables or {}})
        if body.get("errors"):
            msg = "; ".join(e.get("message", "?") for e in body["errors"])[:500]
            raise SourceHTTPError(f"Open Targets GraphQL error: {msg}")
        data: dict[str, Any] = body["data"]
        return data

    def release(self) -> str:
        v = self.query("{ meta { dataVersion { year month iteration } } }")["meta"]["dataVersion"]
        return f"{v['year']}.{v['month']}" + (f".{v['iteration']}" if v.get("iteration") else "")

    def map_ids(self, terms: list[str], entity_names: list[str]) -> dict[str, list[dict[str, Any]]]:
        """term -> exact hits [{id, name, entity, score}] (empty list when nothing matches)."""
        out: dict[str, list[dict[str, Any]]] = {}
        q = (
            "query($t: [String!]!, $e: [String!]) { mapIds(queryTerms: $t, entityNames: $e) "
            "{ mappings { term hits { id name entity score } } } }"
        )
        for batch in chunks(terms, MAP_BATCH):
            res = self.query(q, {"t": batch, "e": entity_names})["mapIds"]["mappings"]
            got = {m["term"]: m["hits"] or [] for m in res}
            for t in batch:
                out[t] = got.get(t, [])
        return out

    def _entities(self, field: str, arg: str, fields: str, ids: list[str]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for batch in chunks(ids, ENTITY_BATCH):
            q = f"query($ids: [String!]!) {{ {field}({arg}: $ids) {{ {fields} }} }}"
            out.extend(self.query(q, {"ids": batch})[field] or [])
        return out

    def diseases(self, ids: list[str]) -> list[dict[str, Any]]:
        return self._entities("diseases", "efoIds", _DISEASE_FIELDS, ids)

    def drugs(self, ids: list[str]) -> list[dict[str, Any]]:
        return self._entities("drugs", "chemblIds", _DRUG_FIELDS, ids)

    def targets(self, ids: list[str]) -> list[dict[str, Any]]:
        return self._entities("targets", "ensemblIds", _TARGET_FIELDS, ids)

    def associations(self, target_id: str, disease_ids: list[str]) -> list[dict[str, Any]]:
        """Direct target-disease association scores restricted to the given diseases."""
        q = (
            "query($id: String!, $bs: [String!], $size: Int!) { target(ensemblId: $id) { "
            "associatedDiseases(Bs: $bs, enableIndirect: false, page: {index: 0, size: $size}) "
            "{ rows { disease { id } score datasourceScores { id score } } } } }"
        )
        rows: list[dict[str, Any]] = []
        for batch in chunks(disease_ids, ASSOC_BATCH):
            t = self.query(q, {"id": target_id, "bs": batch, "size": len(batch)})["target"]
            if t:
                rows.extend(t["associatedDiseases"]["rows"])
        return rows


def make_opentargets_client(settings: Settings | None = None) -> OpenTargetsClient:
    s = settings or get_settings()
    http = RetryingClient(
        requests_per_second=s.opentargets_requests_per_second,
        max_retries=s.http_max_retries,
        timeout_s=s.http_timeout_s,
    )
    return OpenTargetsClient(http, s.opentargets_graphql_url)
