"""Configuration du service chargée depuis l'environnement."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _get_bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _get_int(name: str, default: int) -> int:
    val = os.getenv(name)
    return int(val) if val else default


def _get_float(name: str, default: float) -> float:
    val = os.getenv(name)
    return float(val) if val else default


@dataclass(frozen=True)
class Settings:
    # Service AST.
    ast_service_url: str = os.getenv("AST_SERVICE_URL", "http://ast-service:8000")

    # Fournisseur de génération.
    llm_provider: str = os.getenv("LLM_PROVIDER", "mock")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_model: str = os.getenv("LLM_MODEL", "gemini-2.5-flash")
    gemini_base_url: str = os.getenv(
        "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
    )
    gemini_embedding_model: str = os.getenv(
        "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"
    )

    # Boucle de feedback.
    max_iterations: int = _get_int("MAX_ITERATIONS", 3)
    coverage_target: float = _get_float("COVERAGE_TARGET", 90.0)  # en pourcentage

    # Tests de mutation.
    run_mutation_by_default: bool = _get_bool("RUN_MUTATION_BY_DEFAULT", False)
    mutation_timeout_seconds: int = _get_int("MUTATION_TIMEOUT_SECONDS", 60)

    # Recherche d'exemples.
    similar_examples_top_k: int = _get_int("SIMILAR_EXAMPLES_TOP_K", 2)
    vector_store_path: str = os.getenv("VECTOR_STORE_PATH", "vector_store.json")


settings = Settings()
