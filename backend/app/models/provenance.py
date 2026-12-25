"""Data sources and ingestion runs: where every row came from and when."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(40), unique=True)  # e.g. "ctgov", "pubmed"
    name: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(500))
    license: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), index=True)
    mode: Mapped[str] = mapped_column(String(30))  # dev | full | incremental | enrich
    status: Mapped[str] = mapped_column(String(20), index=True)  # running|succeeded|failed
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Query parameters that define the run, so it can be resumed or reproduced exactly.
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Resumable progress: e.g. {"query_index": 2, "page_token": "...", "pages": 14}
    checkpoint: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Incremental-sync high-water mark, e.g. the max LastUpdatePostDate seen.
    watermark: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str | None] = mapped_column(Text)
