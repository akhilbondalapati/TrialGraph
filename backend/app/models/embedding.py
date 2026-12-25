"""Embedding registry and vectors.

One table holds vectors for every model (``vector`` without a fixed dimension); each model
gets its own *partial expression* HNSW index, created by the embed command:

    CREATE INDEX ... ON trial_embeddings USING hnsw ((embedding::vector(384)) vector_cosine_ops)
    WHERE model_id = 1

so several models can coexist for evaluation and be swapped without a migration.
"""

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class EmbeddingModel(Base):
    __tablename__ = "embedding_models"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))  # Hugging Face repo id
    revision: Mapped[str] = mapped_column(String(64))  # pinned commit sha
    dimension: Mapped[int] = mapped_column(Integer)
    max_seq_length: Mapped[int] = mapped_column(Integer)
    query_prefix: Mapped[str] = mapped_column(Text, default="")
    document_prefix: Mapped[str] = mapped_column(Text, default="")
    normalize: Mapped[bool] = mapped_column(Boolean, default=True)
    chunking: Mapped[str] = mapped_column(String(40))  # chunking scheme version
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("name", "revision", "chunking"),)


class TrialEmbedding(Base):
    __tablename__ = "trial_embeddings"

    nct_id: Mapped[str] = mapped_column(
        ForeignKey("trials.nct_id", ondelete="CASCADE"), primary_key=True
    )
    model_id: Mapped[int] = mapped_column(
        ForeignKey("embedding_models.id", ondelete="CASCADE"), primary_key=True
    )
    chunk_index: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    chunk_kind: Mapped[str] = mapped_column(String(20))  # head | description
    text_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list[float]] = mapped_column(Vector())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
