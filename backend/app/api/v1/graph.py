from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.graph.traverse import (
    EdgeFilter,
    neighbours,
    path_strength,
    shortest_paths,
    subgraph,
)
from app.models.graph import NODE_TYPES, PREDICATES
from app.schemas.graph import (
    GraphEdgeOut,
    GraphNodeOut,
    GraphPath,
    GraphStats,
    Neighbour,
    NeighbourGroup,
    NeighboursResponse,
    PathResponse,
    SubgraphLimits,
    SubgraphResponse,
)

router = APIRouter(prefix="/graph", tags=["graph"])

NodeKey = Annotated[str, Query(min_length=3, max_length=64, description="e.g. drug:CHEMBL3137343")]


def edge_filter(
    include_inferred: Annotated[
        bool, Query(description="include edges derived by TrialGraph (investigated_for)")
    ] = False,
    predicate: Annotated[list[str] | None, Query(description=", ".join(PREDICATES))] = None,
    node_type: Annotated[
        list[str] | None, Query(description="restrict reached nodes to: " + ", ".join(NODE_TYPES))
    ] = None,
    min_confidence: Annotated[float, Query(ge=0, le=1)] = 0.0,
) -> EdgeFilter:
    for p in predicate or []:
        if p not in PREDICATES:
            raise ApiError(422, "validation_error", f"unknown predicate '{p}'")
    for t in node_type or []:
        if t not in NODE_TYPES:
            raise ApiError(422, "validation_error", f"unknown node type '{t}'")
    return EdgeFilter(
        include_inferred=include_inferred,
        predicates=tuple(sorted(set(predicate))) if predicate else None,
        node_types=tuple(sorted(set(node_type))) if node_type else None,
        min_confidence=min_confidence,
    )


@router.get("/neighbors", response_model=NeighboursResponse)
def get_neighbours(
    node: NodeKey,
    f: EdgeFilter = Depends(edge_filter),
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    db: Session = Depends(get_db),
) -> NeighboursResponse:
    """One hop around a node, best edges first, with counts of every matching edge type."""
    n = neighbours(db, node, f, limit=limit, offset=offset)
    return NeighboursResponse(
        node=GraphNodeOut.from_row(n.node),
        total=n.total,
        offset=offset,
        limit=limit,
        groups=[NeighbourGroup(**g) for g in n.groups],
        neighbours=[
            Neighbour(
                node=GraphNodeOut.from_row(n.nodes[h.other]),
                edge=GraphEdgeOut.from_row(n.edges[h.edge_id]),
            )
            for h in n.hops
        ],
    )


@router.get("/subgraph", response_model=SubgraphResponse)
def get_subgraph(
    node: NodeKey,
    f: EdgeFilter = Depends(edge_filter),
    depth: Annotated[int, Query(ge=1, le=3)] = 2,
    max_nodes: Annotated[int, Query(ge=2, le=1000)] = 150,
    per_node: Annotated[int, Query(ge=1, le=200, description="fan-out limit per node")] = 25,
    max_edges: Annotated[int, Query(ge=1, le=5000)] = 1000,
    db: Session = Depends(get_db),
) -> SubgraphResponse:
    """Bounded neighbourhood for graph exploration (nodes + edges, Cytoscape-ready)."""
    g = subgraph(
        db, node, f, depth=depth, max_nodes=max_nodes, per_node=per_node, max_edges=max_edges
    )
    return SubgraphResponse(
        seed=g.seed,
        nodes=[GraphNodeOut.from_row(g.nodes[k]) for k in g.depth_of if k in g.nodes],
        edges=[GraphEdgeOut.from_row(e) for e in g.edges.values()],
        depth_of=g.depth_of,
        limits=SubgraphLimits(
            depth=depth,
            max_nodes=max_nodes,
            per_node=per_node,
            max_edges=max_edges,
            truncated_nodes=g.truncated_nodes,
            truncated_edges=g.truncated_edges,
            capped=g.capped,
        ),
    )


@router.get("/path", response_model=PathResponse)
def get_path(
    source: NodeKey,
    target: NodeKey,
    f: EdgeFilter = Depends(edge_filter),
    max_depth: Annotated[int, Query(ge=1, le=6)] = 4,
    limit: Annotated[int, Query(ge=1, le=50)] = 5,
    max_explored: Annotated[int, Query(ge=100, le=200_000)] = 50_000,
    db: Session = Depends(get_db),
) -> PathResponse:
    """Shortest paths between two nodes (bidirectional BFS), direct-only paths first."""
    p = shortest_paths(
        db, source, target, f, max_depth=max_depth, limit=limit, max_explored=max_explored
    )
    return PathResponse(
        source=p.source,
        target=p.target,
        found=p.length is not None,
        reason=p.reason,
        length=p.length,
        max_depth=max_depth,
        total_shortest_paths=p.total_paths,
        candidates_ranked=p.candidates_ranked,
        exhaustive=p.exhaustive,
        explored_edges=p.explored_edges,
        paths=[
            GraphPath(
                nodes=ns,
                edges=es,
                all_direct=not any(p.edges[e]["inferred"] for e in es),
                strength=round(path_strength([p.edges[e] for e in es]), 6),
            )
            for ns, es in p.paths
        ],
        nodes=[GraphNodeOut.from_row(n) for n in p.nodes.values()],
        edges=[GraphEdgeOut.from_row(e) for e in p.edges.values()],
    )


@router.get("/stats", response_model=GraphStats)
def get_stats(db: Session = Depends(get_db)) -> GraphStats:
    """Counts from the latest successful graph build, so staleness is visible."""
    row = db.execute(
        text(
            "SELECT id, finished_at, stats FROM graph_builds WHERE status = 'succeeded' "
            "ORDER BY id DESC LIMIT 1"
        )
    ).first()
    if row is None:
        return GraphStats(
            build_id=None, built_at=None, nodes={}, edges={}, inferred_edges=0, isolated_nodes={}
        )
    st = row.stats or {}
    return GraphStats(
        build_id=row.id,
        built_at=row.finished_at.isoformat() if row.finished_at else None,
        nodes=st.get("nodes", {}),
        edges=st.get("edges", {}),
        inferred_edges=st.get("inferred_edges", 0),
        isolated_nodes=st.get("isolated_nodes", {}),
    )
