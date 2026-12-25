"""Dense retrieval with pgvector HNSW (cosine), sharing the same filters as lexical search.

Filtered ANN: plain HNSW returns the k nearest *before* filtering, so selective filters can
leave too few results. pgvector's iterative index scans (``hnsw.iterative_scan``) keep
scanning until enough rows pass the filters; ``relaxed_order`` allows slightly out-of-order
results, which we re-sort after aggregating chunks per trial.
"""

from dataclasses import dataclass

import numpy as np
from pgvector.sqlalchemy import Vector
from sqlalchemy import bindparam, cast, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.embeddings.encoder import Encoder, get_encoder, resolve_spec
from app.embeddings.pipeline import CHUNKING
from app.models import EmbeddingModel, Trial, TrialEmbedding
from app.search.filters import SearchFilters, filter_clauses

EF_SEARCH = 100
CHUNK_OVERFETCH = 3  # rows fetched per wanted trial (a trial has up to 4 chunks)


@dataclass
class SemanticHit:
    nct_id: str
    similarity: float
    chunk_kind: str


def resolve_model(session: Session, model: str | None) -> EmbeddingModel:
    spec = resolve_spec(model or get_settings().embedding_model)
    row = session.execute(
        select(EmbeddingModel).where(
            EmbeddingModel.name == spec.name,
            EmbeddingModel.revision == spec.revision,
            EmbeddingModel.chunking == CHUNKING,
        )
    ).scalar()
    if row is None:
        raise ApiError(
            503,
            "semantic_index_missing",
            f"no embeddings for {spec.name}; run `trialgraph embed --model {spec.name}`",
        )
    return row


def semantic_search(
    session: Session,
    query_text: str,
    filters: SearchFilters,
    limit: int = 200,
    *,
    model: str | None = None,
    encoder: Encoder | None = None,
    head_only: bool = False,
    query_vector: np.ndarray | None = None,
) -> list[SemanticHit]:
    m = resolve_model(session, model)
    if query_vector is None:
        enc = encoder or get_encoder(m.name, cache_dir=get_settings().model_cache_dir)
        query_vector = enc.encode_query(query_text)
    dim = int(m.dimension)
    session.execute(text(f"SET LOCAL hnsw.ef_search = {EF_SEARCH}"))
    session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))

    # Must match the partial index expression exactly: (embedding::vector(dim)) <=> q
    distance = cast(TrialEmbedding.embedding, Vector(dim)).cosine_distance(
        cast(bindparam("qvec"), Vector(dim))
    )
    conds = [TrialEmbedding.model_id == m.id, *filter_clauses(filters)]
    if head_only:
        conds.append(TrialEmbedding.chunk_index == 0)
    stmt = (
        select(TrialEmbedding.nct_id, TrialEmbedding.chunk_kind, distance.label("d"))
        .join(Trial, Trial.nct_id == TrialEmbedding.nct_id)
        .where(*conds)
        .order_by(distance)
        .limit(limit * (1 if head_only else CHUNK_OVERFETCH))
    )
    qvec = "[" + ",".join(f"{x:.7f}" for x in query_vector) + "]"
    rows = session.execute(stmt, {"qvec": qvec}).all()
    best: dict[str, SemanticHit] = {}
    for nct_id, kind, d in rows:
        sim = 1.0 - float(d)
        if nct_id not in best or sim > best[nct_id].similarity:
            best[nct_id] = SemanticHit(nct_id, sim, kind)
    hits = sorted(best.values(), key=lambda h: (-h.similarity, h.nct_id))
    return hits[:limit]
