from app.coverage_runner import CoverageResult
from app.gap_analyzer import analyze_gap

FUNCTION_INFO = {
    "name": "calculate_total_price",
    "branches": [
        {"type": "if", "condition": "price < 0", "line": 11},
        {"type": "if", "condition": "total > 1000", "line": 20},
    ],
}


def test_target_reached_when_coverage_above_target():
    coverage = CoverageResult(percent_covered=95.0, missing_lines=[], executed_lines=[1, 2, 3])
    gap = analyze_gap(coverage, FUNCTION_INFO, coverage_target=90.0)
    assert gap.target_reached is True
    assert gap.missing_branches == []


def test_identifies_missing_branch_from_missing_lines():
    coverage = CoverageResult(percent_covered=70.0, missing_lines=[20], executed_lines=[1, 11])
    gap = analyze_gap(coverage, FUNCTION_INFO, coverage_target=90.0)
    assert gap.target_reached is False
    assert len(gap.missing_branches) == 1
    assert gap.missing_branches[0]["line"] == 20


def test_missing_line_without_matching_branch_is_reported_separately():
    coverage = CoverageResult(percent_covered=70.0, missing_lines=[999], executed_lines=[])
    gap = analyze_gap(coverage, FUNCTION_INFO, coverage_target=90.0)
    assert gap.missing_branches == []
    assert 999 in gap.missing_lines_without_branch


def test_missing_branch_arc_is_reported_even_when_condition_line_was_executed():
    coverage = CoverageResult(
        percent_covered=90.0,
        missing_lines=[],
        executed_lines=[11],
        missing_branches=[{"from_line": 11, "to_line": 12}],
    )

    gap = analyze_gap(coverage, FUNCTION_INFO, coverage_target=90.0)

    assert gap.missing_branches == [FUNCTION_INFO["branches"][0]]
