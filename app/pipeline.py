"""Orchestre la génération et l'évaluation des tests."""

import ast
import re
import shutil
import time
from dataclasses import asdict, dataclass, field

from app.ast_client import ASTServiceClient
from app.config import settings
from app.coverage_runner import (
    CoverageResult,
    MutationResult,
    run_coverage,
    run_mutation_testing,
)
from app.embeddings import Embedder
from app.gap_analyzer import analyze_gap, gap_report_to_dict
from app.llm_client import LLMClient, extract_python_code
from app.models import TestType
from app.prompt_builder import build_prompt
from app.retrieval import build_retrieved_context
from app.source_capabilities import analyze_source_capabilities
from app.test_runner import run_pytest
from app.vector_store import VectorStore, make_chunk


@dataclass
class IterationRecord:
    iteration: int
    prompt: str
    llm_response: str
    generated_test_code: str
    tests_passed: int
    tests_failed: int
    test_output: str
    coverage_percent: float
    coverage_diagnostic: str
    missing_branches: list
    executed_lines: list[int] = field(default_factory=list)
    missing_lines: list[int] = field(default_factory=list)
    branch_coverage_percent: float | None = None
    covered_branches: int | None = None
    total_branches: int | None = None
    missing_coverage_branches: list[dict] = field(default_factory=list)
    test_counts_by_type: dict[str, int] = field(default_factory=dict)
    execution_error: str | None = None
    duration_seconds: float | None = None


@dataclass
class PipelineReport:
    function_name: str
    target_reached: bool
    final_coverage_percent: float
    iterations: list[IterationRecord]
    final_test_code: str
    mutation_score: float | None = None
    mutation_note: str = ""
    comparison_note: str = ""
    test_types: list[TestType] = field(default_factory=lambda: [TestType.UNIT])
    final_executed_lines: list[int] = field(default_factory=list)
    final_missing_lines: list[int] = field(default_factory=list)
    final_branch_coverage_percent: float | None = None
    final_covered_branches: int | None = None
    final_total_branches: int | None = None
    mutation_total_mutants: int | None = None
    mutation_killed_mutants: int | None = None
    mutation_survived_mutants: int | None = None
    mutation_other_statuses: dict[str, int] = field(default_factory=dict)
    mutation_results: list[dict] = field(default_factory=list)


async def run_pipeline(
    source_code: str,
    function_name: str,
    ast_client: ASTServiceClient,
    llm_client: LLMClient,
    vector_store: VectorStore,
    embedder: Embedder,
    max_iterations: int | None = None,
    coverage_target: float | None = None,
    run_mutation: bool = False,
    test_types: list[TestType] | None = None,
) -> PipelineReport:
    """Génère et évalue des tests pour une fonction."""
    max_iterations = max_iterations or settings.max_iterations
    coverage_target = coverage_target if coverage_target is not None else settings.coverage_target
    selected_types = list(dict.fromkeys(test_types or [TestType.UNIT]))
    capabilities = analyze_source_capabilities(source_code)
    supported_types = set(capabilities.supported_test_types())
    unsupported_types = [item.value for item in selected_types if item.value not in supported_types]
    if unsupported_types:
        raise ValueError(
            "Types de tests non disponibles pour ce fichier : "
            f"{', '.join(unsupported_types)}. Types détectés : {', '.join(sorted(supported_types))}."
        )
    if (
        TestType.INTEGRATION in selected_types
        and function_name not in capabilities.integration_functions
    ):
        raise ValueError(
            f"La fonction '{function_name}' n'a pas d'appel statique vers un autre "
            "composant du même fichier; les tests d'intégration ne sont pas applicables."
        )

    routes = [
        asdict(route)
        for route in capabilities.routes
        if route.handler == function_name and route.app_name
    ]
    if TestType.API in selected_types and not routes:
        raise ValueError(
            f"Aucune route FastAPI exploitable n'est associée à '{function_name}'."
        )

    analysis = await ast_client.analyze(source_code)
    all_functions = analysis["functions"]
    function_info = next((f for f in all_functions if f["name"] == function_name), None)
    if function_info is None:
        raise ValueError(
            f"La fonction '{function_name}' n'a pas été trouvée par le service AST "
            f"parmi : {[f['name'] for f in all_functions]}"
        )

    context = build_retrieved_context(
        function_info,
        all_functions,
        source_code,
        vector_store,
        embedder,
        top_k=settings.similar_examples_top_k,
    )

    iterations: list[IterationRecord] = []
    gap_report_dict = None
    final_test_code = ""
    workdir = None
    mutation_result = MutationResult(ran=False, note="Mutation testing non demandé.")
    try:
        for iteration_number in range(1, max_iterations + 1):
            prompt = build_prompt(
                function_name,
                source_code,
                context,
                gap_report_dict,
                test_types=selected_types,
                routes=routes,
            )
            started_at = time.monotonic()
            llm_response = await llm_client.generate(prompt)
            test_code = extract_python_code(llm_response)

            if workdir is not None:
                shutil.rmtree(workdir, ignore_errors=True)
            run_result, workdir = run_pytest(source_code, test_code)
            if run_result.execution_error:
                coverage_result = CoverageResult(
                    percent_covered=0.0,
                    missing_lines=[],
                    executed_lines=[],
                    diagnostic=run_result.execution_error,
                )
            else:
                coverage_result = run_coverage(workdir)

            gap = analyze_gap(coverage_result, function_info, coverage_target)
            gap_report_dict = gap_report_to_dict(gap)
            gap_report_dict.update({
                "tests_failed": run_result.failed,
                "test_output": run_result.raw_output[-6000:],
                "coverage_diagnostic": coverage_result.diagnostic,
                "coverage_target": coverage_target,
                "missing_coverage_branches": coverage_result.missing_branches,
            })
            iterations.append(
                IterationRecord(
                    iteration=iteration_number,
                    prompt=prompt,
                    llm_response=llm_response,
                    generated_test_code=test_code,
                    tests_passed=run_result.passed,
                    tests_failed=run_result.failed,
                    test_output=run_result.raw_output,
                    coverage_percent=coverage_result.percent_covered,
                    coverage_diagnostic=coverage_result.diagnostic,
                    missing_branches=gap.missing_branches,
                    executed_lines=coverage_result.executed_lines,
                    missing_lines=coverage_result.missing_lines,
                    branch_coverage_percent=coverage_result.branch_coverage_percent,
                    covered_branches=coverage_result.covered_branches,
                    total_branches=coverage_result.total_branches,
                    missing_coverage_branches=coverage_result.missing_branches,
                    test_counts_by_type=_count_tests_by_type(test_code, selected_types),
                    execution_error=run_result.execution_error,
                    duration_seconds=round(time.monotonic() - started_at, 3),
                )
            )
            final_test_code = test_code
            if gap.target_reached and run_result.success:
                break

        last_iteration = iterations[-1]
        tests_succeeded = last_iteration.tests_failed == 0 and last_iteration.tests_passed > 0
        target_reached = last_iteration.coverage_percent >= coverage_target and tests_succeeded

        if run_mutation and workdir is not None and tests_succeeded:
            mutation_result = run_mutation_testing(workdir)
        elif run_mutation:
            mutation_result = MutationResult(
                ran=False,
                note="Mutmut non lancé : les tests générés ne se sont pas tous exécutés avec succès.",
            )

        if target_reached:
            function_code = "\n".join(
                source_code.splitlines()[
                    function_info["line_start"] - 1:function_info["line_end"]
                ]
            )
            chunk = make_chunk(
                function_name=function_name,
                function_signature=f"def {function_name}(...)",
                function_code=function_code,
                test_code=final_test_code,
                embedder=embedder,
                metadata={
                    "coverage_percent": last_iteration.coverage_percent,
                    "branch_coverage_percent": last_iteration.branch_coverage_percent,
                    "test_types": [item.value for item in selected_types],
                },
                test_type=",".join(item.value for item in selected_types),
            )
            vector_store.add(chunk)

        comparison_note = _comparison_note(last_iteration, target_reached, len(iterations))
        return PipelineReport(
            function_name=function_name,
            target_reached=target_reached,
            final_coverage_percent=last_iteration.coverage_percent,
            iterations=iterations,
            final_test_code=final_test_code,
            mutation_score=mutation_result.mutation_score,
            mutation_note=mutation_result.note,
            comparison_note=comparison_note,
            test_types=selected_types,
            final_executed_lines=last_iteration.executed_lines,
            final_missing_lines=last_iteration.missing_lines,
            final_branch_coverage_percent=last_iteration.branch_coverage_percent,
            final_covered_branches=last_iteration.covered_branches,
            final_total_branches=last_iteration.total_branches,
            mutation_total_mutants=mutation_result.total_mutants,
            mutation_killed_mutants=mutation_result.killed_mutants,
            mutation_survived_mutants=mutation_result.survived_mutants,
            mutation_other_statuses=mutation_result.other_statuses,
            mutation_results=mutation_result.mutant_results,
        )
    finally:
        if workdir is not None:
            shutil.rmtree(workdir, ignore_errors=True)


def _count_tests_by_type(test_code: str, selected_types: list[TestType]) -> dict[str, int]:
    try:
        tree = ast.parse(test_code)
    except SyntaxError:
        return {}
    test_names = [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test_")
    ]
    counts = {test_type.value: 0 for test_type in selected_types}
    unclassified = 0
    for name in test_names:
        match = re.match(r"test_(unit|integration|api|edge_case)_", name)
        if match and match.group(1) in counts:
            counts[match.group(1)] += 1
        elif len(selected_types) == 1 and selected_types[0] == TestType.UNIT:
            counts[TestType.UNIT.value] += 1
        else:
            unclassified += 1
    if unclassified:
        counts["unclassified"] = unclassified
    return counts


def _comparison_note(last_iteration: IterationRecord, target_reached: bool, count: int) -> str:
    if target_reached:
        return f"Couverture cible atteinte et tous les tests passent en {count} itération(s)."
    if last_iteration.tests_failed or not last_iteration.tests_passed:
        return (
            "Échec : {} test(s) en erreur et {} test(s) réussi(s) après {} itération(s). "
            "La couverture seule ne suffit pas ; intervention humaine recommandée."
        ).format(last_iteration.tests_failed, last_iteration.tests_passed, count)
    return (
        "Couverture cible NON atteinte après {} itération(s) — "
        "intervention humaine recommandée avant mise en production."
    ).format(count)


def report_to_dict(report: PipelineReport) -> dict:
    return {
        "function_name": report.function_name,
        "target_reached": report.target_reached,
        "final_coverage_percent": report.final_coverage_percent,
        "mutation_score": report.mutation_score,
        "mutation_note": report.mutation_note,
        "comparison_note": report.comparison_note,
        "final_test_code": report.final_test_code,
        "test_types": [item.value for item in report.test_types],
        "final_executed_lines": report.final_executed_lines,
        "final_missing_lines": report.final_missing_lines,
        "final_branch_coverage_percent": report.final_branch_coverage_percent,
        "final_covered_branches": report.final_covered_branches,
        "final_total_branches": report.final_total_branches,
        "mutation_total_mutants": report.mutation_total_mutants,
        "mutation_killed_mutants": report.mutation_killed_mutants,
        "mutation_survived_mutants": report.mutation_survived_mutants,
        "mutation_other_statuses": report.mutation_other_statuses,
        "mutation_results": report.mutation_results,
        "iterations": [asdict(it) for it in report.iterations],
    }
