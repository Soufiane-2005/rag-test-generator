"""Stocke et recherche les exemples de tests."""

import json
import logging
import os
import uuid
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Optional

import numpy as np

from app.embeddings import Embedder, cosine_similarity

logger = logging.getLogger(__name__)


@dataclass
class IndexedChunk:
    id: str
    function_name: str
    function_signature: str
    function_code: str
    test_code: str
    embedding: list  # stocké en liste pour être sérialisable en JSON
    test_type: str = "unit"
    metadata: dict = field(default_factory=dict)


class VectorStore(ABC):
    @abstractmethod
    def add(self, chunk: IndexedChunk) -> None: ...

    @abstractmethod
    def search(self, query_embedding: np.ndarray, top_k: int) -> list[tuple[IndexedChunk, float]]: ...

    @abstractmethod
    def __len__(self) -> int: ...


class InMemoryVectorStore(VectorStore):
    def __init__(self, persist_path: Optional[str] = None):
        self._chunks: list[IndexedChunk] = []
        self.persist_path = persist_path
        if persist_path and os.path.exists(persist_path):
            self._load()

    def add(self, chunk: IndexedChunk) -> None:
        self._chunks.append(chunk)
        if self.persist_path:
            try:
                self._save()
            except (OSError, TypeError, ValueError):
                self._chunks.pop()
                raise

    def search(self, query_embedding: np.ndarray, top_k: int = 2) -> list[tuple[IndexedChunk, float]]:
        if not self._chunks:
            return []

        scored = []
        incompatible_count = 0
        for chunk in self._chunks:
            embedding = np.asarray(chunk.embedding, dtype=np.float64)
            if embedding.shape != query_embedding.shape:
                incompatible_count += 1
                continue
            scored.append((chunk, cosine_similarity(query_embedding, embedding)))
        if incompatible_count:
            logger.warning(
                "Ignored %s indexed chunk(s) with embeddings incompatible with the active model",
                incompatible_count,
            )
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]

    def __len__(self) -> int:
        return len(self._chunks)

    def _save(self) -> None:
        path = os.fspath(self.persist_path)
        temporary_path = f"{path}.tmp"
        try:
            with open(temporary_path, "w", encoding="utf-8") as f:
                json.dump([asdict(c) for c in self._chunks], f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary_path, path)
        finally:
            if os.path.exists(temporary_path):
                os.remove(temporary_path)

    def _load(self) -> None:
        with open(self.persist_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self._chunks = [IndexedChunk(**item) for item in data]


def make_chunk(
    function_name: str,
    function_signature: str,
    function_code: str,
    test_code: str,
    embedder: Embedder,
    metadata: Optional[dict] = None,
    test_type: str = "unit",
) -> IndexedChunk:
    """Crée un exemple indexable."""
    text_to_embed = f"{function_signature}\n{function_code}"
    embedding = embedder.embed(text_to_embed)
    return IndexedChunk(
        id=str(uuid.uuid4()),
        function_name=function_name,
        function_signature=function_signature,
        function_code=function_code,
        test_code=test_code,
        embedding=embedding.tolist(),
        test_type=test_type,
        metadata=metadata or {},
    )
