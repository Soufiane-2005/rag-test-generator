"""API de génération et d'évaluation de tests."""

import ast
import shutil
import httpx

from fastapi import Body, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.ast_client import ASTServiceClient, ASTServiceError
from app.config import settings
from app.embeddings import Embedder, GeminiEmbedder, HashingEmbedder
from app.llm_client import GeminiLLM, LLMClient, MockLLM
from app.models import GenerateTestsResponse, IndexExampleRequest, TestType
from app.pipeline import run_pipeline
from app.source_capabilities import analyze_source_capabilities, capabilities_to_dict
from app.test_runner import run_pytest
from app.vector_store import InMemoryVectorStore, VectorStore, make_chunk

app = FastAPI(
    title="RAG Test Generator API",
    description=(
        "Génère et évalue automatiquement des tests pytest à partir de code Python, "
        "en s'appuyant sur l'AST du code, un retrieval structuré (GWT + définitions), "
        "et une boucle de feedback sur la couverture."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Clients partagés par l'application.
ast_client = ASTServiceClient()
vector_store: VectorStore = InMemoryVectorStore(persist_path=settings.vector_store_path)


def _build_embedder() -> Embedder:
    if settings.llm_provider == "gemini":
        return GeminiEmbedder(
            api_key=settings.llm_api_key,
            base_url=settings.gemini_base_url,
            model=settings.gemini_embedding_model,
        )
    if settings.llm_provider == "mock":
        return HashingEmbedder()
    raise ValueError(f"LLM_PROVIDER non pris en charge : {settings.llm_provider}")


def _build_llm_client() -> LLMClient:
    if settings.llm_provider == "gemini":
        return GeminiLLM(
            api_key=settings.llm_api_key,
            base_url=settings.gemini_base_url,
            model=settings.llm_model,
        )
    if settings.llm_provider == "mock":
        return MockLLM()
    raise ValueError(f"LLM_PROVIDER non pris en charge : {settings.llm_provider}")


embedder = _build_embedder()
llm_client = _build_llm_client()


@app.get("/health", tags=["monitoring"])
async def health():
    """Vérifie l'état de l'API et du service AST."""
    ast_ok = await ast_client.health()
    return {
        "status": "ok",
        "ast_service_reachable": ast_ok,
        "llm_provider": settings.llm_provider,
        "indexed_examples": len(vector_store),
    }


async def _run_and_respond(
    source_code: str,
    function_name: str,
    max_iterations: int,
    run_mutation: bool,
    test_types: list[TestType] | None = None,
):
    try:
        report = await run_pipeline(
            source_code=source_code,
            function_name=function_name,
            ast_client=ast_client,
            llm_client=llm_client,
            vector_store=vector_store,
            embedder=embedder,
            max_iterations=max_iterations,
            run_mutation=run_mutation,
            test_types=test_types,
        )
    except ASTServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail=(
                    "Le fournisseur LLM a limité la requête (HTTP 429). "
                    "Vérifie les quotas et limites de débit du modèle, puis réessaie."
                ),
            ) from exc
        raise HTTPException(
            status_code=502,
            detail=f"Le fournisseur LLM a renvoyé HTTP {exc.response.status_code}.",
        ) from exc
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail=(
                "Le fournisseur LLM n'a pas répondu dans le délai imparti. "
                "Réessaie plus tard ou vérifie la disponibilité du modèle."
            ),
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except SyntaxError as exc:
        raise HTTPException(status_code=400, detail=f"Code Python invalide : {exc.msg} (ligne {exc.lineno})")

    return report


@app.post("/generate-tests/text", response_model=GenerateTestsResponse, tags=["pipeline"])
async def generate_tests_from_text(
    function_name: str = Query(..., description="Nom de la fonction à tester dans le code fourni."),
    max_iterations: int = Query(settings.max_iterations, ge=1, le=10),
    run_mutation: bool = Query(settings.run_mutation_by_default),
    test_types: list[TestType] = Query(default=[TestType.UNIT]),
    code: str = Body(..., media_type="text/plain", description="Code Python normal, avec de vrais retours à la ligne."),
):
    """Génère et évalue des tests à partir du code fourni."""
    report = await _run_and_respond(code, function_name, max_iterations, run_mutation, test_types)
    return report


@app.post("/generate-tests/file", response_model=GenerateTestsResponse, tags=["pipeline"])
async def generate_tests_from_file(
    function_name: str = Query(..., description="Nom de la fonction à tester dans le fichier fourni."),
    max_iterations: int = Query(settings.max_iterations, ge=1, le=10),
    run_mutation: bool = Query(settings.run_mutation_by_default),
    test_types: list[TestType] = Query(default=[TestType.UNIT]),
    file: UploadFile = File(..., description="Un fichier .py"),
):
    """Génère et évalue des tests à partir d'un fichier Python."""
    try:
        content = (await file.read()).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="Le fichier doit être encodé en UTF-8.") from exc
    report = await _run_and_respond(content, function_name, max_iterations, run_mutation, test_types)
    return report


@app.post("/analyze/capabilities", tags=["analysis"])
async def analyze_capabilities(
    code: str = Body(..., media_type="text/plain", description="Code Python à inspecter statiquement."),
):
    """Inspecte le code sans l'exécuter."""
    try:
        return capabilities_to_dict(analyze_source_capabilities(code))
    except SyntaxError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Code Python invalide : {exc.msg} (ligne {exc.lineno}).",
        ) from exc


@app.post("/index/example", tags=["indexation"])
async def index_example(payload: IndexExampleRequest):
    """Ajoute un exemple validé au magasin."""
    try:
        function_tree = ast.parse(payload.function_code)
        ast.parse(payload.test_code)
    except SyntaxError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Code d'exemple invalide : {exc.msg} (ligne {exc.lineno}).",
        ) from exc
    if not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == payload.function_name
        for node in ast.walk(function_tree)
    ):
        raise HTTPException(
            status_code=422,
            detail=f"La fonction '{payload.function_name}' est absente du code d'exemple.",
        )

    run_result, workdir = run_pytest(payload.function_code, payload.test_code)
    try:
        if not run_result.success:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "L'exemple n'a pas été indexé : ses tests doivent tous réussir.",
                    "tests_passed": run_result.passed,
                    "tests_failed": run_result.failed,
                    "execution_error": run_result.execution_error,
                    "test_output": run_result.raw_output[-3000:],
                },
            )
        chunk = make_chunk(
            function_name=payload.function_name,
            function_signature=payload.function_signature,
            function_code=payload.function_code,
            test_code=payload.test_code,
            embedder=embedder,
            metadata=payload.metadata,
            test_type=payload.test_type.value,
        )
        vector_store.add(chunk)
        return {"status": "indexed", "chunk_id": chunk.id, "total_indexed": len(vector_store)}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
