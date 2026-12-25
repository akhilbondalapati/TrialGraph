"""Derived knowledge graph (M7, docs/adr/0006-knowledge-graph.md).

``graph_nodes`` and ``graph_edges`` are rebuilt from the source tables by
``trialgraph graph build`` in one transaction. They are a read model: the source tables
(trials, entities, links, relations, publications) remain the system of record.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

NODE_TYPES = ("trial", "disease", "drug", "target", "publication")
PREDICATES = (
    "studies",
    "tests",
    "mentions",
    "cites",
    "about",
    "targets",
    "associated_with",
    "investigated_for",
)
INFERRED_PREDICATES = ("investigated_for",)


class GraphBuild(Base):
    __tablename__ = "graph_builds"

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(20))  # running | succeeded | failed
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(Text)


class GraphNode(Base):
    __tablename__ = "graph_nodes"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)  # e.g. drug:CHEMBL3137343
    node_type: Mapped[str] = mapped_column(String(12))
    label: Mapped[str] = mapped_column(Text)
    # A few display fields (phase/status for trials, year/journal for publications,
    # type-specific attributes for entities); full records come from the source tables.
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    degree: Mapped[int] = mapped_column(Integer, default=0)  # direct edges only
    degree_all: Mapped[int] = mapped_column(Integer, default=0)  # including inferred
    build_id: Mapped[int] = mapped_column(ForeignKey("graph_builds.id"))

    __table_args__ = (Index("ix_graph_nodes_type", "node_type"),)


class GraphEdge(Base):
    __tablename__ = "graph_edges"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    src: Mapped[str] = mapped_column(ForeignKey("graph_nodes.key", ondelete="CASCADE"))
    src_type: Mapped[str] = mapped_column(String(12))
    predicate: Mapped[str] = mapped_column(String(30))
    dst: Mapped[str] = mapped_column(ForeignKey("graph_nodes.key", ondelete="CASCADE"))
    dst_type: Mapped[str] = mapped_column(String(12))
    inferred: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[float] = mapped_column(Float)
    weight: Mapped[float | None] = mapped_column(Float)
    source_key: Mapped[str] = mapped_column(String(20))  # ctgov | pubmed | opentargets | trialgraph
    source_release: Mapped[str | None] = mapped_column(String(20))
    method: Mapped[str | None] = mapped_column(String(40))
    # {"source_field": ..., "source_value": ..., "ingestion_run_id": ...}
    provenance: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    evidence: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    build_id: Mapped[int] = mapped_column(ForeignKey("graph_builds.id"))

    __table_args__ = (
        UniqueConstraint("src", "predicate", "dst"),
        Index("ix_graph_edges_src", "src", "inferred"),
        Index("ix_graph_edges_dst", "dst", "inferred"),
        Index("ix_graph_edges_predicate", "predicate"),
    )
