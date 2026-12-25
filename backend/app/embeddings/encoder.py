"""Text encoders. All models run locally via sentence-transformers; no paid API.

Model specs pin a Hugging Face commit so embeddings are reproducible, and record the query /
document prefixes some retrieval models expect (BGE uses an instruction prefix for queries).
"""

import hashlib
import logging
import re
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from typing import Protocol

import numpy as np

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelSpec:
    name: str
    revision: str
    dimension: int
    max_seq_length: int
    query_prefix: str = ""
    document_prefix: str = ""
    license: str = ""


MODELS: dict[str, ModelSpec] = {
    "minilm": ModelSpec(
        "sentence-transformers/all-MiniLM-L6-v2",
        "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        384,
        256,
        license="Apache-2.0",
    ),
    "bge-small": ModelSpec(
        "BAAI/bge-small-en-v1.5",
        "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        384,
        512,
        query_prefix="Represent this sentence for searching relevant passages: ",
        license="MIT",
    ),
    "pubmedbert": ModelSpec(
        "NeuML/pubmedbert-base-embeddings",
        "b79526d6ef3645e0df4530322e266f24c829f5ef",
        768,
        512,
        license="Apache-2.0",
    ),
}


def resolve_spec(key_or_name: str) -> ModelSpec:
    if key_or_name in MODELS:
        return MODELS[key_or_name]
    for spec in MODELS.values():
        if spec.name == key_or_name:
            return spec
    raise KeyError(f"unknown embedding model {key_or_name!r}; known: {sorted(MODELS)}")


class Encoder(Protocol):
    spec: ModelSpec

    def encode_documents(self, texts: list[str], batch_size: int = 64) -> np.ndarray: ...

    def encode_query(self, text: str) -> np.ndarray: ...


class SentenceTransformerEncoder:
    def __init__(
        self,
        spec: ModelSpec,
        device: str | None = None,
        cache_dir: str | None = None,
        query_cache_size: int = 2048,
    ):
        from sentence_transformers import SentenceTransformer  # heavy import, keep lazy

        self.spec = spec
        self.model = SentenceTransformer(
            spec.name,
            revision=spec.revision,
            device=device,
            cache_folder=cache_dir,
            trust_remote_code=False,
        )
        self.model.max_seq_length = spec.max_seq_length
        self._cache: OrderedDict[str, np.ndarray] = OrderedDict()
        self._cache_size = query_cache_size
        self._lock = Lock()
        self.cache_hits = 0
        self.cache_misses = 0

    def encode_documents(self, texts: list[str], batch_size: int = 64) -> np.ndarray:
        prefixed = [self.spec.document_prefix + t for t in texts]
        return np.asarray(
            self.model.encode(
                prefixed,
                batch_size=batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            ),
            dtype=np.float32,
        )

    def encode_query(self, text: str) -> np.ndarray:
        """Query embeddings are cached (LRU): repeated and paginated queries skip inference."""
        key = text.strip().lower()
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self.cache_hits += 1
                return self._cache[key]
        vec = np.asarray(
            self.model.encode(
                [self.spec.query_prefix + text],
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )[0],
            dtype=np.float32,
        )
        with self._lock:
            self.cache_misses += 1
            self._cache[key] = vec
            if len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)
        return vec


_TOKEN = re.compile(r"[a-z0-9]+")


class HashingEncoder:
    """Deterministic bag-of-words hashing encoder for tests (no model download, no torch).

    Shares vocabulary-level similarity with real text so ranking tests are meaningful.
    """

    def __init__(self, dimension: int = 64):
        self.spec = ModelSpec("test/hashing", "v1", dimension, 512)

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.spec.dimension, dtype=np.float32)
        for tok in _TOKEN.findall(text.lower()):
            h = int.from_bytes(hashlib.blake2b(tok.encode(), digest_size=4).digest(), "big")
            v[h % self.spec.dimension] += 1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def encode_documents(self, texts: list[str], batch_size: int = 64) -> np.ndarray:
        return (
            np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.spec.dimension))
        )

    def encode_query(self, text: str) -> np.ndarray:
        return self._vec(text)


_ENCODERS: dict[str, Encoder] = {}
_ENC_LOCK = Lock()


def get_encoder(
    key_or_name: str, device: str | None = None, cache_dir: str | None = None
) -> Encoder:
    """Process-wide encoder singleton per model (loading a model takes seconds)."""
    spec = resolve_spec(key_or_name)
    with _ENC_LOCK:
        if spec.name not in _ENCODERS:
            log.info("loading_embedding_model", extra={"fields": {"model": spec.name}})
            _ENCODERS[spec.name] = SentenceTransformerEncoder(
                spec, device=device, cache_dir=cache_dir
            )
        return _ENCODERS[spec.name]


def register_encoder(name: str, encoder: Encoder) -> None:
    """Test hook: install an encoder under a model name."""
    _ENCODERS[name] = encoder
