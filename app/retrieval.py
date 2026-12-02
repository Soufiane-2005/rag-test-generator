"""Récupère le contexte utile à la génération des tests."""

from dataclasses import dataclass

from app.embeddings import Embedder
from app.vector_store import IndexedChunk, VectorStore


@dataclass
class BranchCase:
    branch_type: str
    condition: str | None
    line: int
    suggested_test: str


@dataclass
class RetrievedContext:
    gwt_breakdown: list[BranchCase]
    definitions: dict  # nom_de_fonction -> code source de cette fonction
    similar_examples: list[IndexedChunk]


def _describe_test_for_branch(branch: dict) -> str:
    """Traduit une branche AST en description de cas de test, en français simple."""
    branch_type = branch["type"]
    condition = branch.get("condition")

    if branch_type == "if":
        return f"Tester le cas où la condition '{condition}' est vraie, ET le cas où elle est fausse."
    if branch_type == "for":
        return f"Tester avec une liste non vide pour '{condition}', ET avec une liste vide (cas limite)."
    if branch_type == "while":
        return f"Tester le cas où la boucle s'exécute au moins une fois, ET le cas où elle ne s'exécute jamais."
    if branch_type == "try":
        return "Tester le chemin normal (sans exception), ET le ou les chemins d'exception (except)."
    return f"Tester cette branche ({branch_type})."


def build_gwt_breakdown(function_info: dict) -> list[BranchCase]:
    """Crée un cas de test pour chaque branche détectée."""
    cases = []
    for branch in function_info.get("branches", []):
        cases.append(
            BranchCase(
                branch_type=branch["type"],
                condition=branch.get("condition"),
                line=branch["line"],
                suggested_test=_describe_test_for_branch(branch),
            )
        )
    return cases


def resolve_definitions(function_info: dict, all_functions: list[dict], source_code: str) -> dict:
    """Récupère le code des fonctions appelées dans le même fichier."""
    source_lines = source_code.splitlines()
    functions_by_name = {f["name"]: f for f in all_functions}

    definitions = {}
    called_names = {call["name"] for call in function_info.get("calls", [])}

    for name in called_names:
        target = functions_by_name.get(name)
        if target is None or target["name"] == function_info["name"]:
            continue  # Ignore les appels externes et récursifs.
        start, end = target["line_start"], target["line_end"]
        code = "\n".join(source_lines[start - 1:end])
        definitions[name] = code

    return definitions


def retrieve_similar_examples(
    function_info: dict,
    store: VectorStore,
    embedder: Embedder,
    top_k: int = 2,
    min_similarity: float = 0.15,
    function_code: str = "",
) -> list[IndexedChunk]:
    """Cherche les exemples proches de la fonction cible."""
    if len(store) == 0:
        return []

    query_text = (
        f"{function_info['name']}\n{function_code}\n"
        + "\n".join(b.get("condition") or "" for b in function_info.get("branches", []))
    )
    query_embedding = embedder.embed_query(query_text)
    results = store.search(query_embedding, top_k=top_k)
    return [chunk for chunk, score in results if score >= min_similarity]


def build_retrieved_context(
    function_info: dict,
    all_functions: list[dict],
    source_code: str,
    store: VectorStore,
    embedder: Embedder,
    top_k: int,
) -> RetrievedContext:
    """Combine les sources de contexte."""
    source_lines = source_code.splitlines()
    function_code = "\n".join(
        source_lines[function_info["line_start"] - 1:function_info["line_end"]]
    )
    return RetrievedContext(
        gwt_breakdown=build_gwt_breakdown(function_info),
        definitions=resolve_definitions(function_info, all_functions, source_code),
        similar_examples=retrieve_similar_examples(
            function_info, store, embedder, top_k, function_code=function_code
        ),
    )
