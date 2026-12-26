"""Chunking and incremental embedding generation.

Chunking scheme ``head+desc-v1``:
- chunk 0 ("head"): title, official title, conditions, interventions (+ other names),
  keywords and brief summary: the fields that say what a trial *is*;
- chunks 1..3 ("description"): the detailed description in ~180-word windows with 30-word
  overlap. Long descriptions are where models with 256-512 token limits lose information;
  retrieval aggregates chunk similarities per trial (max).

Incremental: each chunk's text is hashed together with the model revision; only chunks whose
hash changed (or new trials) are embedded; stale chunks are deleted. Deterministic: same
text + same pinned model revision -> same vectors (up to floating point on the device used).
"""

import hashlib
import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass

from sqlalchemy import delete, select, text, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.embeddings.encoder import Encoder, ModelSpec
from app.models import EmbeddingModel, Trial, TrialEmbedding

log = logging.getLogger(__name__)
CHUNKING = "head+desc-v1"
DESC_WINDOW_WORDS = 180
DESC_OVERLAP_WORDS = 30
MAX_DESC_CHUNKS = 3


@dataclass
class Chunk:
    nct_id: str
    index: int
    kind: str
    text: str


def head_text(t: Trial) -> str:
    parts = [t.brief_title]
    if t.official_title and t.official_title != t.brief_title:
        parts.append(t.official_title)
    if t.condition_names:
        parts.append("Conditions: " + "; ".join(t.condition_names))
    if t.intervention_names:
        parts.append("Interventions: " + "; ".join(t.intervention_names))
    if t.keywords:
        parts.append("Keywords: " + "; ".join(t.keywords))
    if t.brief_summary:
        parts.append(t.brief_summary)
    return "\n".join(parts)


def description_windows(desc: str | None) -> list[str]:
    if not desc:
        return []
    words = desc.split()
    step = DESC_WINDOW_WORDS - DESC_OVERLAP_WORDS
    out = []
    for start in range(0, len(words), step):
        out.append(" ".join(words[start : start + DESC_WINDOW_WORDS]))
        if len(out) == MAX_DESC_CHUNKS or start + DESC_WINDOW_WORDS >= len(words):
            break
    return out


def chunk_trial(t: Trial) -> list[Chunk]:
    chunks = [Chunk(t.nct_id, 0, "head", head_text(t))]
    chunks += [
        Chunk(t.nct_id, i + 1, "description", w)
        for i, w in enumerate(description_windows(t.detailed_description))
    ]
    return chunks


def text_hash(spec: ModelSpec, chunk_text: str) -> str:
    return hashlib.sha256(f"{spec.name}@{spec.revision}\n{chunk_text}".encode()).hexdigest()


def ensure_model(session: Session, spec: ModelSpec) -> int:
    stmt = (
        pg_insert(EmbeddingModel)
        .values(
            name=spec.name,
            revision=spec.revision,
            dimension=spec.dimension,
            max_seq_length=spec.max_seq_length,
            query_prefix=spec.query_prefix,
            document_prefix=spec.document_prefix,
            normalize=True,
            chunking=CHUNKING,
        )
        .on_conflict_do_nothing(index_elements=["name", "revision", "chunking"])
    )
    session.execute(stmt)
    return session.execute(
        select(EmbeddingModel.id).where(
            EmbeddingModel.name == spec.name,
            EmbeddingModel.revision == spec.revision,
            EmbeddingModel.chunking == CHUNKING,
        )
    ).scalar_one()


def index_name(model_id: int) -> str:
    return f"ix_trial_embeddings_hnsw_m{model_id}"


def ensure_hnsw_index(
    session: Session, model_id: int, dimension: int, *, m: int = 16, ef_construction: int = 64
) -> float:
    """Create the partial HNSW index for one model if missing; returns build seconds."""
    t0 = time.perf_counter()
    session.execute(
        text(
            f"CREATE INDEX IF NOT EXISTS {index_name(model_id)} ON trial_embeddings "
            f"USING hnsw ((embedding::vector({int(dimension)})) vector_cosine_ops) "
            f"WITH (m = {int(m)}, ef_construction = {int(ef_construction)}) "
            f"WHERE model_id = {int(model_id)}"
        )
    )
    return time.perf_counter() - t0


def drop_hnsw_index(session: Session, model_id: int) -> bool:
    """Drop one model's HNSW index before a bulk load; returns whether it existed.

    Inserting rows one by one into an existing HNSW graph is much slower than building the
    graph once over all rows, so bulk loads drop the index and ``ensure_hnsw_index`` rebuilds it.
    Searches for that model fall back to an exact scan until the rebuild finishes.
    """
    existed = session.execute(
        text("SELECT to_regclass(:n) IS NOT NULL"), {"n": index_name(model_id)}
    ).scalar_one()
    session.execute(text(f"DROP INDEX IF EXISTS {index_name(model_id)}"))
    return bool(existed)


def _batches(items: list[Chunk], size: int) -> Iterator[list[Chunk]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


@dataclass
class EmbedStats:
    model_id: int
    trials: int = 0
    chunks_total: int = 0
    chunks_embedded: int = 0
    chunks_deleted: int = 0
    seconds_encoding: float = 0.0
    seconds_total: float = 0.0

    @property
    def chunks_per_second(self) -> float:
        return (
            round(self.chunks_embedded / self.seconds_encoding, 1) if self.seconds_encoding else 0.0
        )


def embed_trials(
    session: Session,
    encoder: Encoder,
    *,
    batch_size: int = 64,
    trial_batch: int = 1000,
    commit: bool = True,
) -> EmbedStats:
    t_start = time.perf_counter()
    spec = encoder.spec
    model_id = ensure_model(session, spec)
    stats = EmbedStats(model_id=model_id)
    last = ""
    while True:
        trials = (
            session.execute(
                select(Trial).where(Trial.nct_id > last).order_by(Trial.nct_id).limit(trial_batch)
            )
            .scalars()
            .all()
        )
        if not trials:
            break
        last = trials[-1].nct_id
        stats.trials += len(trials)
        chunks = [c for t in trials for c in chunk_trial(t)]
        stats.chunks_total += len(chunks)
        ids = [t.nct_id for t in trials]
        existing = {
            (n, i): h
            for n, i, h in session.execute(
                select(
                    TrialEmbedding.nct_id, TrialEmbedding.chunk_index, TrialEmbedding.text_hash
                ).where(TrialEmbedding.model_id == model_id, TrialEmbedding.nct_id.in_(ids))
            )
        }
        wanted = {(c.nct_id, c.index): text_hash(spec, c.text) for c in chunks}
        stale = [k for k in existing if k not in wanted]
        if stale:
            session.execute(
                delete(TrialEmbedding).where(
                    TrialEmbedding.model_id == model_id,
                    tuple_(TrialEmbedding.nct_id, TrialEmbedding.chunk_index).in_(stale),
                )
            )
            stats.chunks_deleted += len(stale)
        todo = [
            c for c in chunks if existing.get((c.nct_id, c.index)) != wanted[(c.nct_id, c.index)]
        ]
        for batch in _batches(todo, 512):
            t0 = time.perf_counter()
            vecs = encoder.encode_documents([c.text for c in batch], batch_size=batch_size)
            stats.seconds_encoding += time.perf_counter() - t0
            rows = [
                {
                    "nct_id": c.nct_id,
                    "model_id": model_id,
                    "chunk_index": c.index,
                    "chunk_kind": c.kind,
                    "text_hash": wanted[(c.nct_id, c.index)],
                    "embedding": v.tolist(),
                }
                for c, v in zip(batch, vecs, strict=True)
            ]
            ins = pg_insert(TrialEmbedding)
            session.execute(
                ins.on_conflict_do_update(
                    index_elements=["nct_id", "model_id", "chunk_index"],
                    set_={
                        "embedding": ins.excluded.embedding,
                        "text_hash": ins.excluded.text_hash,
                        "chunk_kind": ins.excluded.chunk_kind,
                        "created_at": text("now()"),
                    },
                ),
                rows,
            )
            stats.chunks_embedded += len(batch)
        if commit:
            session.commit()
        log.info(
            "embedded_batch",
            extra={
                "fields": {
                    "model": spec.name,
                    "through": last,
                    "embedded": stats.chunks_embedded,
                    "total_chunks": stats.chunks_total,
                }
            },
        )
    stats.seconds_total = time.perf_counter() - t_start
    return stats
