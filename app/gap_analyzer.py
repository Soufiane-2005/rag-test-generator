"""Repère les branches et les lignes qui restent à tester."""

from dataclasses import dataclass

from app.coverage_runner import CoverageResult


@dataclass
class GapReport:
    coverage_percent: float
    target_reached: bool
    missing_branches: list[dict]  # Branches non couvertes.
    missing_lines_without_branch: list[int]  # Autres lignes non couvertes.


def analyze_gap(
    coverage_result: CoverageResult,
    function_info: dict,
    coverage_target: float,
) -> GapReport:
    """Compare la couverture obtenue à la cible."""
    missing_lines_set = set(coverage_result.missing_lines)
    branches = function_info.get("branches", [])

    missing_branch_lines = {arc["from_line"] for arc in coverage_result.missing_branches}
    missing_branches = [
        b for b in branches
        if b["line"] in missing_lines_set or b["line"] in missing_branch_lines
    ]
    branch_lines = {b["line"] for b in branches}
    missing_lines_without_branch = sorted(missing_lines_set - branch_lines)

    return GapReport(
        coverage_percent=coverage_result.percent_covered,
        target_reached=coverage_result.percent_covered >= coverage_target,
        missing_branches=missing_branches,
        missing_lines_without_branch=missing_lines_without_branch,
    )


def gap_report_to_dict(gap: GapReport) -> dict:
    """Convertit le rapport pour le prompt suivant."""
    return {
        "coverage_percent": gap.coverage_percent,
        "missing_branches": gap.missing_branches,
        "missing_lines_without_branch": gap.missing_lines_without_branch,
    }
