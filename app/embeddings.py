"""Création et comparaison des embeddings pour la recherche."""

import hashlib
import math
import re
from abc import ABC, abstractmethod

import numpy as np


class Embedder(ABC):
    @abstractmethod
    def embed(self, text: str) -> np.ndarray:
        """Renvoie le vecteur (embedding) représentant le texte donné."""

    def embed_query(self, text: str) -> np.ndarray:
        """Embedding de recherche ; les modèles spécialisés peuvent le différencier."""
        return self.embed(text)

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Taille des vecteurs produits par cet embedder."""


_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class HashingEmbedder(Embedder):
    """Embedding hors ligne utilisé par le mode mock et les tests."""

    def __init__(self, dimension: int = 256):
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, text: str) -> np.ndarray:
        vector = np.zeros(self._dimension, dtype=np.float64)
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            return vector

        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
            index = int(digest, 16) % self._dimension
            vector[index] += 1.0

        norm = np.linalg.norm(vector)
        if norm > 0:
            vector = vector / norm
        return vector


class GeminiEmbedder(Embedder):
    """Embeddings Gemini avec tâches distinctes pour documents et requêtes."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str = "gemini-embedding-001",
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model.removeprefix("models/")
        self._dimension = 3072

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, text: str) -> np.ndarray:
        return self._embed(text, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed(text, "RETRIEVAL_QUERY")

    def _embed(self, text: str, task_type: str) -> np.ndarray:
        import httpx

        if not self.api_key:
            raise RuntimeError(
                "LLM_PROVIDER=gemini mais aucune LLM_API_KEY n'est configurée. "
                "Ajoute une clé Gemini dans le fichier .env."
            )

        response = httpx.post(
            f"{self.base_url}/models/{self.model}:embedContent",
            headers={"x-goog-api-key": self.api_key},
            json={
                "model": f"models/{self.model}",
                "content": {"parts": [{"text": text}]},
                "taskType": task_type,
            },
            timeout=30.0,
        )
        response.raise_for_status()
        values = response.json()["embedding"]["values"]
        return np.asarray(values, dtype=np.float64)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Similarité cosinus entre deux vecteurs : 1.0 = identiques, 0.0 = sans rapport."""
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))
