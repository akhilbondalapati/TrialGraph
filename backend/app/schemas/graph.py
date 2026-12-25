from typing import Any

from pydantic import BaseModel, Field

from app.schemas.trial import ctgov_url

OT = "https://platform.opentargets.org"


def node_source_url(key: str) -> str | None:
    node_type, ident = key.split(":", 1)
    if node_type == "trial":
        return ctgov_url(ident)
    if node_type == "publication":
        return f"https://pubmed.ncbi.nlm.nih.gov/{ident}/"
    if ident.startswith("MESH:"):
        return f"https://meshb.nlm.nih.gov/record/ui?ui={ident[5:]}"
    if node_type in ("disease", "drug", "target"):
        return f"{OT}/{node_type}/{ident}"
    return None


class GraphNodeOut(BaseModel):
    key: str = Field(description="type-prefixed id, e.g. drug:CHEMBL3137343")
    type: str
    label: str
    degree: int = Field(description="number of direct (source-asserted) edges")
    degree_all: int = Field(description="edges including inferred ones")
    source_url: str | None
    attributes: dict[str, Any]

    @classmethod
    def from_row(cls, r: dict[str, Any]) -> "GraphNodeOut":
        return cls(
            key=r["key"],
            type=r["node_type"],
            label=r["label"],
            degree=r["degree"],
            degree_all=r["degree_all"],
            source_url=node_source_url(r["key"]),
            attributes=r["attributes"] or {},
        )


class EdgeProvenance(BaseModel):
    source: str = Field(description="ctgov | pubmed | opentargets | trialgraph (derived)")
    source_release: str | None
    method: str | None = Field(description="resolution method or derivation rule")
    details: dict[str, Any] = Field(description="source field, source value, ingestion run")


class GraphEdgeOut(BaseModel):
    id: int
    source: str = Field(description="node key; edges are stored in their natural direction")
    target: str
    predicate: str
    inferred: bool = Field(description="true only for edges derived by TrialGraph")
    confidence: float = Field(description="certainty that the link is the right entity")
    weight: float | None = Field(
        description="association score (associated_with) or trial count (investigated_for)"
    )
    provenance: EdgeProvenance
    evidence: list[Any]
    attributes: dict[str, Any]

    @classmethod
    def from_row(cls, r: dict[str, Any]) -> "GraphEdgeOut":
        return cls(
            id=r["id"],
            source=r["src"],
            target=r["dst"],
            predicate=r["predicate"],
            inferred=r["inferred"],
            confidence=round(r["confidence"], 4),
            weight=None if r["weight"] is None else round(r["weight"], 4),
            provenance=EdgeProvenance(
                source=r["source_key"],
                source_release=r["source_release"],
                method=r["method"],
                details=r["provenance"] or {},
            ),
            evidence=r["evidence"] or [],
            attributes=r["attributes"] or {},
        )


class NeighbourGroup(BaseModel):
    predicate: str
    node_type: str
    inferred: bool
    count: int


class Neighbour(BaseModel):
    node: GraphNodeOut
    edge: GraphEdgeOut


class NeighboursResponse(BaseModel):
    node: GraphNodeOut
    total: int
    offset: int
    limit: int
    groups: list[NeighbourGroup] = Field(description="counts of all matching edges")
    neighbours: list[Neighbour]


class SubgraphLimits(BaseModel):
    depth: int
    max_nodes: int
    per_node: int
    max_edges: int
    truncated_nodes: bool = Field(description="the node budget was reached")
    truncated_edges: bool = Field(description="the edge budget was reached")
    capped: dict[str, int] = Field(
        description="nodes whose matching edges exceeded per_node, with their full count"
    )


class SubgraphResponse(BaseModel):
    seed: str
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    depth_of: dict[str, int]
    limits: SubgraphLimits


class GraphPath(BaseModel):
    nodes: list[str]
    edges: list[int]
    all_direct: bool = Field(description="every edge is asserted by a source record")
    strength: float = Field(
        description="product of edge confidences and Open Targets association scores"
    )


class PathResponse(BaseModel):
    source: str
    target: str
    found: bool
    reason: str = Field(
        description="found | no_path_within_max_depth | disconnected | budget_exhausted"
    )
    length: int | None
    max_depth: int
    total_shortest_paths: int = Field(description="all shortest paths, not only those returned")
    candidates_ranked: int
    exhaustive: bool = Field(
        description="false if the exploration budget stopped the search early; then a "
        "missing path is not evidence that none exists"
    )
    explored_edges: int
    paths: list[GraphPath]
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]


class GraphStats(BaseModel):
    build_id: int | None
    built_at: str | None
    nodes: dict[str, int]
    edges: dict[str, int]
    inferred_edges: int
    isolated_nodes: dict[str, int]
