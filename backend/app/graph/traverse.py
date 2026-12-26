"""Graph traversal over ``graph_edges`` (docs/adr/0006-knowledge-graph.md).

Every traversal is breadth-first, one batched SQL query per level, and treats edges as
undirected (the stored direction is kept in the response). Limits are explicit, and any
limit that was hit is reported, so a truncated answer is never presented as complete.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.graph import NODE_TYPES

NODE_KEY_RE = re.compile(r"^(trial|disease|drug|target|publication):(\S{1,56})$")


def parse_node_key(key: str) -> tuple[str, str]:
    """'drug:CHEMBL3137343' -> ('drug', 'CHEMBL3137343'); 'trial:nct01' is upper-cased."""
    m = NODE_KEY_RE.match(key.strip())
    if not m:
        raise ApiError(
            422,
            "invalid_node_key",
            f"'{key}' is not a node key; expected <type>:<id> with type one of "
            + ", ".join(NODE_TYPES),
        )
    node_type, ident = m.group(1), m.group(2)
    if node_type == "trial":
        ident = ident.upper()
    return node_type, ident


def normalize_node_key(key: str) -> str:
    t, i = parse_node_key(key)
    return f"{t}:{i}"


@dataclass(frozen=True)
class EdgeFilter:
    include_inferred: bool = False
    predicates: tuple[str, ...] | None = None
    # Allowed types for nodes reached by the traversal (endpoints of a path are exempt).
    node_types: tuple[str, ...] | None = None
    min_confidence: float = 0.0


@dataclass
class Hop:
    via: str  # the node being expanded
    edge_id: int
    other: str  # the node reached
    rank: int  # position among ``via``'s qualifying edges (1-based)
    total: int  # number of qualifying edges at ``via``


def _branch(direction: str, f: EdgeFilter, exempt: bool) -> str:
    near, far = ("src", "dst") if direction == "out" else ("dst", "src")
    conds = [f"ge.{near} = fr.n", "(CAST(:inc AS boolean) OR NOT ge.inferred)"]
    conds.append("ge.confidence >= :minc")
    if f.predicates:
        conds.append("ge.predicate = ANY(:preds)")
    if f.node_types:
        t = f"ge.{far}_type = ANY(:types)"
        conds.append(f"({t} OR ge.{far} = ANY(:exempt))" if exempt else t)
    return (
        f"SELECT fr.n AS via, ge.id, ge.{far} AS other, ge.predicate, ge.confidence, ge.weight "
        f"FROM fr JOIN graph_edges ge ON {' AND '.join(conds)}"
    )


def fetch_hops(
    session: Session,
    frontier: Sequence[str],
    f: EdgeFilter,
    *,
    per_node: int | None = None,
    max_rows: int | None = None,
    exempt: Sequence[str] = (),
) -> list[Hop]:
    """All qualifying edges at each frontier node, relationship types interleaved.

    Within a node, edges are ranked per predicate (confidence, then weight, then id), and
    the node's order takes the best edge of every predicate, then the second best of every
    predicate, and so on. ``per_node`` keeps the top N of that order (hub control), so a
    node whose strongest edges are all one kind (KRAS: hundreds of disease associations)
    still shows its other kinds (the drugs that target it, the trials that mention it).
    ``max_rows`` caps the total. Results are deterministic.
    """
    if not frontier:
        return []
    sql = (
        "WITH fr(n) AS (SELECT unnest(CAST(:frontier AS text[]))), "
        f"x AS ({_branch('out', f, bool(exempt))} UNION ALL {_branch('in', f, bool(exempt))}), "
        "p AS (SELECT x.*, row_number() OVER (PARTITION BY via, predicate "
        "ORDER BY confidence DESC, weight DESC NULLS LAST, id) AS prn FROM x), "
        "r AS (SELECT p.*, row_number() OVER (PARTITION BY via ORDER BY prn, confidence DESC, "
        "weight DESC NULLS LAST, id) AS rn, count(*) OVER (PARTITION BY via) AS total FROM p) "
        "SELECT via, id, other, rn, total FROM r"
    )
    params: dict[str, Any] = {
        "frontier": list(frontier),
        "inc": f.include_inferred,
        "minc": f.min_confidence,
        "preds": list(f.predicates or ()),
        "types": list(f.node_types or ()),
        "exempt": list(exempt),
    }
    if per_node is not None:
        sql += " WHERE rn <= :per_node"
        params["per_node"] = per_node
    sql += " ORDER BY rn, via"
    if max_rows is not None:
        sql += " LIMIT :max_rows"
        params["max_rows"] = max_rows
    return [Hop(*row) for row in session.execute(text(sql), params).all()]


def load_nodes(session: Session, keys: Sequence[str]) -> dict[str, dict[str, Any]]:
    rows = session.execute(
        text(
            "SELECT key, node_type, label, attributes, degree, degree_all "
            "FROM graph_nodes WHERE key = ANY(:k)"
        ),
        {"k": list(keys)},
    ).mappings()
    return {r["key"]: dict(r) for r in rows}


def load_edges(session: Session, ids: Sequence[int]) -> dict[int, dict[str, Any]]:
    rows = session.execute(
        text(
            "SELECT id, src, dst, predicate, inferred, confidence, weight, source_key, "
            "source_release, method, provenance, evidence, attributes "
            "FROM graph_edges WHERE id = ANY(:ids)"
        ),
        {"ids": list(ids)},
    ).mappings()
    return {r["id"]: dict(r) for r in rows}


def require_node(session: Session, key: str) -> dict[str, Any]:
    k = normalize_node_key(key)
    node = load_nodes(session, [k]).get(k)
    if node is None:
        raise ApiError(404, "not_found", f"graph node '{k}' was not found")
    return node


# --------------------------------------------------------------------------- neighbours


@dataclass
class Neighbourhood:
    node: dict[str, Any]
    hops: list[Hop]
    total: int
    groups: list[dict[str, Any]]
    nodes: dict[str, dict[str, Any]]
    edges: dict[int, dict[str, Any]]


def neighbours(
    session: Session, key: str, f: EdgeFilter, *, limit: int, offset: int
) -> Neighbourhood:
    node = require_node(session, key)
    k = node["key"]
    all_hops = fetch_hops(session, [k], f)
    page = all_hops[offset : offset + limit]
    groups: dict[tuple[str, str, bool], int] = {}
    edges = load_edges(session, [h.edge_id for h in all_hops]) if all_hops else {}
    for h in all_hops:
        e = edges[h.edge_id]
        other_type = h.other.split(":", 1)[0]
        g = (e["predicate"], other_type, e["inferred"])
        groups[g] = groups.get(g, 0) + 1
    page_edges = {h.edge_id: edges[h.edge_id] for h in page}
    return Neighbourhood(
        node=node,
        hops=page,
        total=len(all_hops),
        groups=[
            {"predicate": p, "node_type": t, "inferred": i, "count": n}
            for (p, t, i), n in sorted(groups.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        nodes=load_nodes(session, [h.other for h in page]),
        edges=page_edges,
    )


# --------------------------------------------------------------------------- subgraph


@dataclass
class Subgraph:
    seed: str
    nodes: dict[str, dict[str, Any]]
    edges: dict[int, dict[str, Any]]
    depth_of: dict[str, int]
    capped: dict[str, int] = field(default_factory=dict)  # node -> qualifying edges in total
    truncated_nodes: bool = False
    truncated_edges: bool = False


def subgraph(
    session: Session,
    key: str,
    f: EdgeFilter,
    *,
    depth: int,
    max_nodes: int,
    per_node: int,
    max_edges: int,
) -> Subgraph:
    """Bounded BFS from ``key``: visited set (no cycles), fan-out, node and edge budgets.

    Frontier edges are taken round-robin by rank, so when the node budget runs out every
    frontier node has had the same share. Afterwards, edges among the kept nodes that the
    BFS did not traverse (e.g. drug-target-disease triangles) are added up to ``max_edges``.
    """
    seed = require_node(session, key)["key"]
    depth_of = {seed: 0}
    edge_ids: list[int] = []
    seen_edges: set[int] = set()
    capped: dict[str, int] = {}
    truncated_nodes = False
    frontier = [seed]
    for level in range(1, depth + 1):
        hops = fetch_hops(session, frontier, f, per_node=per_node)
        nxt: list[str] = []
        for h in hops:
            if h.total > per_node:
                capped[h.via] = h.total
            if h.other in depth_of:
                if h.edge_id not in seen_edges:
                    seen_edges.add(h.edge_id)
                    edge_ids.append(h.edge_id)
            elif len(depth_of) < max_nodes:
                depth_of[h.other] = level
                nxt.append(h.other)
                seen_edges.add(h.edge_id)
                edge_ids.append(h.edge_id)
            else:
                truncated_nodes = True
        frontier = nxt
        if not frontier or truncated_nodes:
            break

    truncated_edges = len(edge_ids) > max_edges
    edge_ids = edge_ids[:max_edges]
    room = max_edges - len(edge_ids)
    if room > 0 and len(depth_of) > 1:
        extra = session.execute(
            text(
                "SELECT id FROM graph_edges ge WHERE ge.src = ANY(:k) AND ge.dst = ANY(:k) "
                "AND NOT (ge.id = ANY(:have)) AND (CAST(:inc AS boolean) OR NOT ge.inferred) "
                "AND ge.confidence >= :minc "
                + ("AND ge.predicate = ANY(:preds) " if f.predicates else "")
                + "ORDER BY ge.confidence DESC, ge.weight DESC NULLS LAST, ge.id LIMIT :lim"
            ),
            {
                "k": list(depth_of),
                "have": edge_ids,
                "inc": f.include_inferred,
                "minc": f.min_confidence,
                "preds": list(f.predicates or ()),
                "lim": room + 1,
            },
        ).scalars()
        more = list(extra)
        if len(more) > room:
            truncated_edges = True
            more = more[:room]
        edge_ids += more

    return Subgraph(
        seed=seed,
        nodes=load_nodes(session, list(depth_of)),
        edges=load_edges(session, edge_ids),
        depth_of=depth_of,
        capped=capped,
        truncated_nodes=truncated_nodes,
        truncated_edges=truncated_edges,
    )


# --------------------------------------------------------------------------- paths


@dataclass
class PathResult:
    source: str
    target: str
    length: int | None
    paths: list[tuple[list[str], list[int]]]  # (node keys, edge ids), best first
    total_paths: int  # number of shortest paths (all of them, not only those returned)
    exhaustive: bool  # False if a budget stopped the search before it could finish
    explored_edges: int
    nodes: dict[str, dict[str, Any]]
    edges: dict[int, dict[str, Any]]
    candidates_ranked: int = 0  # paths enumerated (best edges first) before ranking
    reason: str = "found"  # found | no_path_within_max_depth | disconnected | budget_exhausted


def path_strength(edges: Sequence[dict[str, Any]]) -> float:
    """Product of edge confidences, times the Open Targets score on association edges.

    Direct-only paths always rank before paths that use an inferred edge (see ``rank``).
    Trial counts on inferred edges are not scores and are not used here.
    """
    prod = 1.0
    for e in edges:
        prod *= e["confidence"]
        if e["predicate"] == "associated_with" and e["weight"] is not None:
            prod *= e["weight"]
    return prod


def _count_paths(parents: dict[str, list[tuple[str, int]]], node: str, memo: dict[str, int]) -> int:
    if node in memo:
        return memo[node]
    ps = parents.get(node) or []
    memo[node] = 1 if not ps else sum(_count_paths(parents, p, memo) for p, _ in ps)
    return memo[node]


def _walk(
    parents: dict[str, list[tuple[str, int]]], node: str, cap: int
) -> list[tuple[list[str], list[int]]]:
    """Paths from the BFS root to ``node`` (as root..node), at most ``cap``, best first."""
    ps = parents.get(node) or []
    if not ps:
        return [([node], [])]
    out: list[tuple[list[str], list[int]]] = []
    for p, eid in ps:
        for ns, es in _walk(parents, p, cap - len(out)):
            out.append(([*ns, node], [*es, eid]))
            if len(out) >= cap:
                return out
    return out


def shortest_paths(
    session: Session,
    source: str,
    target: str,
    f: EdgeFilter,
    *,
    max_depth: int,
    limit: int,
    max_explored: int,
) -> PathResult:
    """Bidirectional BFS for all shortest paths (up to ``limit`` returned, best first).

    Each step expands the smaller frontier by one level. The first level at which the two
    searches meet gives the shortest length; every meeting node at that level contributes
    paths. Paths are ranked direct-first, then by ``path_strength``.
    """
    a = require_node(session, source)["key"]
    b = require_node(session, target)["key"]
    if a == b:
        return PathResult(a, b, 0, [([a], [])], 1, True, 0, load_nodes(session, [a]), {})

    dist: list[dict[str, int]] = [{a: 0}, {b: 0}]
    parents: list[dict[str, list[tuple[str, int]]]] = [{a: []}, {b: []}]
    frontier: list[list[str]] = [[a], [b]]
    depth = [0, 0]
    explored = 0
    exhaustive = True
    meets: list[str] = []
    while frontier[0] and frontier[1] and depth[0] + depth[1] < max_depth:
        side = 0 if len(frontier[0]) <= len(frontier[1]) else 1
        budget = max_explored - explored
        hops = fetch_hops(session, frontier[side], f, max_rows=budget + 1, exempt=(a, b))
        if len(hops) > budget:
            exhaustive = False
            hops = hops[:budget]
        explored += len(hops)
        level = depth[side] + 1
        new: list[str] = []
        d, par = dist[side], parents[side]
        for h in hops:
            known = d.get(h.other)
            if known is None:
                d[h.other] = level
                par[h.other] = [(h.via, h.edge_id)]
                new.append(h.other)
            elif known == level:
                par[h.other].append((h.via, h.edge_id))
        depth[side] = level
        frontier[side] = new
        meets = [n for n in new if n in dist[1 - side]]
        if meets or not exhaustive:
            break

    if not meets:
        if not exhaustive:
            reason = "budget_exhausted"  # proves nothing about whether a path exists
        elif not (frontier[0] and frontier[1]):
            reason = "disconnected"  # no path of any length under these filters
        else:
            reason = "no_path_within_max_depth"
        return PathResult(
            a,
            b,
            None,
            [],
            0,
            exhaustive,
            explored,
            load_nodes(session, [a, b]),
            {},
            reason=reason,
        )

    length = dist[0][meets[0]] + dist[1][meets[0]]
    memo_a: dict[str, int] = {}
    memo_b: dict[str, int] = {}
    total = sum(
        _count_paths(parents[0], m, memo_a) * _count_paths(parents[1], m, memo_b) for m in meets
    )
    cap = max(limit * 20, 50)
    candidates: list[tuple[list[str], list[int]]] = []
    for m in meets:
        for na, ea in _walk(parents[0], m, cap):
            for nb, eb in _walk(parents[1], m, cap):
                # parents[1] walks b..m; reverse it to continue m..b
                candidates.append((na + nb[::-1][1:], ea + eb[::-1]))
                if len(candidates) >= cap:
                    break
            if len(candidates) >= cap:
                break
        if len(candidates) >= cap:
            break

    edges = load_edges(session, sorted({e for _, es in candidates for e in es}))

    def rank(p: tuple[list[str], list[int]]) -> tuple[int, float, list[str]]:
        inferred = sum(1 for e in p[1] if edges[e]["inferred"])
        return (inferred, -path_strength([edges[e] for e in p[1]]), p[0])

    best = sorted(candidates, key=rank)[:limit]
    keep_edges = {e for _, es in best for e in es}
    return PathResult(
        a,
        b,
        length,
        best,
        total,
        exhaustive,
        explored,
        load_nodes(session, sorted({n for ns, _ in best for n in ns})),
        {k: v for k, v in edges.items() if k in keep_edges},
        candidates_ranked=len(candidates),
    )
