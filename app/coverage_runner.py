"""Mesure la couverture et les mutations des tests générés."""

import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from app.config import settings


@dataclass
class CoverageResult:
    percent_covered: float
    missing_lines: list[int]
    executed_lines: list[int]
    raw_report: dict = field(default_factory=dict)
    diagnostic: str = ""
    branch_coverage_percent: float | None = None
    covered_branches: int | None = None
    total_branches: int | None = None
    missing_branches: list[dict] = field(default_factory=list)


@dataclass
class MutationResult:
    ran: bool
    mutation_score: float | None = None  # Score de mutation.
    total_mutants: int | None = None
    killed_mutants: int | None = None
    survived_mutants: int | None = None
    other_statuses: dict[str, int] = field(default_factory=dict)
    mutant_results: list[dict] = field(default_factory=list)
    note: str = ""


def run_coverage(workdir: Path, module_name: str = "fonction") -> CoverageResult:
    """Lance les tests avec coverage et lit le rapport JSON."""
    run_result = subprocess.run(
        [sys.executable, "-m", "coverage", "run", "--branch", "-m", "pytest", "test_generated.py"],
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=30,
    )
    report_result = subprocess.run(
        [sys.executable, "-m", "coverage", "json", "-o", "coverage.json"],
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if report_result.returncode != 0:
        raise RuntimeError(
            "Impossible de produire le rapport coverage.json.\n"
            f"pytest sous coverage :\n{run_result.stdout}\n{run_result.stderr}\n"
            f"{report_result.stdout}\n{report_result.stderr}"
        )

    report_path = workdir / "coverage.json"
    if not report_path.exists():
        raise RuntimeError(
            "coverage.py n'a pas produit coverage.json.\n"
            f"pytest sous coverage :\n{run_result.stdout}\n{run_result.stderr}\n"
            f"{report_result.stdout}\n{report_result.stderr}"
        )

    with open(report_path, encoding="utf-8") as f:
        report = json.load(f)

    file_key = f"{module_name}.py"
    file_report = report.get("files", {}).get(file_key)
    if file_report is None:
        files = ", ".join(sorted(report.get("files", {}).keys())) or "aucun fichier"
        return CoverageResult(
            percent_covered=0.0,
            missing_lines=[],
            executed_lines=[],
            raw_report=report,
            diagnostic=(
                f"Le module cible {file_key} n'a pas été exécuté par les tests "
                f"(fichiers mesurés : {files}). Les tests doivent importer la fonction "
                "depuis le module cible au lieu de redéfinir une copie."
            ),
        )

    return CoverageResult(
        percent_covered=_line_coverage_percent(file_report["summary"]),
        missing_lines=file_report["missing_lines"],
        executed_lines=file_report["executed_lines"],
        raw_report=report,
        branch_coverage_percent=_branch_coverage_percent(file_report["summary"]),
        covered_branches=file_report["summary"].get("covered_branches"),
        total_branches=file_report["summary"].get("num_branches"),
        missing_branches=[
            {"from_line": arc[0], "to_line": arc[1]}
            for arc in file_report.get("missing_branches", [])
            if isinstance(arc, list) and len(arc) == 2
        ],
    )


def _line_coverage_percent(summary: dict) -> float:
    statements = summary.get("num_statements", 0)
    covered = summary.get("covered_lines", 0)
    if not statements:
        return 100.0
    return round(100 * covered / statements, 1)


def _branch_coverage_percent(summary: dict) -> float | None:
    total = summary.get("num_branches", 0)
    if not total:
        return None
    return round(100 * summary.get("covered_branches", 0) / total, 1)


def _parse_mutant_results(output: str) -> list[dict]:
    """Extrait les statuts des mutants."""
    statuses = (
        "check was interrupted by user",
        "caught by type check",
        "not checked",
        "no tests",
        "killed",
        "survived",
        "timeout",
        "suspicious",
        "skipped",
        "segfault",
    )
    status_pattern = "|".join(re.escape(status) for status in statuses)
    parsed = []
    for line in output.splitlines():
        match = re.match(r"^\s*(.+?)\s*:\s*(" + status_pattern + r")\s*$", line, re.I)
        if match:
            parsed.append({"mutant": match.group(1).strip(), "status": match.group(2).lower()})
    return parsed


def run_mutation_testing(workdir: Path, module_name: str = "fonction") -> MutationResult:
    """Lance mutmut sur le module cible."""
    config_path = workdir / "pyproject.toml"
    config_path.write_text(
        "[tool.mutmut]\n"
        f"source_paths = [\"{module_name}.py\"]\n"
        'pytest_add_cli_args_test_selection = ["test_generated.py"]\n',
        encoding="utf-8",
    )

    try:
        run_result = subprocess.run(
            [sys.executable, "-m", "mutmut", "run"],
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=settings.mutation_timeout_seconds,
        )
        if run_result.returncode != 0:
            return MutationResult(
                ran=False,
                note=(
                    f"mutmut run a échoué (code {run_result.returncode}). "
                    f"{run_result.stderr.strip() or run_result.stdout.strip()}"
                ),
            )

        result = subprocess.run(
            [sys.executable, "-m", "mutmut", "results", "--all", "true"],
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0:
            return MutationResult(
                ran=False,
                note=(
                    f"mutmut results a échoué (code {result.returncode}). "
                    f"{result.stderr.strip() or result.stdout.strip()}"
                ),
            )

        output = result.stdout

        mutant_results = _parse_mutant_results(output)
        counts: dict[str, int] = {}
        for mutant in mutant_results:
            status = mutant["status"]
            counts[status] = counts.get(status, 0) + 1
        killed = counts.get("killed", 0)
        survived = counts.get("survived", 0)
        total = sum(counts.values())
        scoreable_total = killed + survived

        if scoreable_total == 0:
            return MutationResult(
                ran=True,
                total_mutants=total,
                killed_mutants=killed,
                survived_mutants=survived,
                other_statuses=counts,
                mutant_results=mutant_results,
                note="mutmut n'a retourné aucun statut de mutant exploitable.",
            )

        return MutationResult(
            ran=True,
            mutation_score=round(100 * killed / scoreable_total, 1),
            total_mutants=total,
            killed_mutants=killed,
            survived_mutants=survived,
            other_statuses={key: value for key, value in counts.items() if key not in {"killed", "survived"}},
            mutant_results=mutant_results,
        )
    except subprocess.TimeoutExpired:
        return MutationResult(ran=False, note=f"Timeout dépassé ({settings.mutation_timeout_seconds}s).")
    except FileNotFoundError:
        return MutationResult(ran=False, note="mutmut n'est pas installé dans cet environnement.")
