import json
import shutil
import subprocess
from unittest.mock import patch

import pytest

from app.coverage_runner import (
    _parse_mutant_results,
    run_coverage,
    run_mutation_testing,
)
from app.test_runner import run_pytest


def test_coverage_reports_when_target_module_was_not_executed(tmp_path):
    (tmp_path / "coverage.json").write_text(
        json.dumps({
            "files": {
                "test_generated.py": {
                    "summary": {
                        "percent_covered": 100,
                        "num_statements": 1,
                        "covered_lines": 1,
                    }
                }
            }
        }),
        encoding="utf-8",
    )
    success = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

    with patch("app.coverage_runner.subprocess.run", return_value=success):
        result = run_coverage(tmp_path)

    assert result.percent_covered == 0.0
    assert "fonction.py n'a pas été exécuté" in result.diagnostic
    assert "test_generated.py" in result.diagnostic


def test_coverage_separates_line_and_branch_percentages(tmp_path):
    (tmp_path / "coverage.json").write_text(
        json.dumps({
            "files": {
                "fonction.py": {
                    "summary": {
                        "percent_covered": 62.5,
                        "num_statements": 4,
                        "covered_lines": 2,
                        "num_branches": 2,
                        "covered_branches": 1,
                    },
                    "missing_lines": [4, 5],
                    "executed_lines": [1, 2],
                    "missing_branches": [[2, 4]],
                }
            }
        }),
        encoding="utf-8",
    )
    pytest_failure = subprocess.CompletedProcess(
        args=[], returncode=1, stdout="1 failed", stderr=""
    )
    report_success = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

    with patch(
        "app.coverage_runner.subprocess.run",
        side_effect=[pytest_failure, report_success],
    ):
        result = run_coverage(tmp_path)

    assert result.percent_covered == 50.0
    assert result.branch_coverage_percent == 50.0
    assert result.covered_branches == 1
    assert result.total_branches == 2
    assert result.missing_lines == [4, 5]
    assert result.missing_branches == [{"from_line": 2, "to_line": 4}]


def test_real_coverage_run_reports_missing_branch_arc():
    source_code = (
        "def classify(value):\n"
        "    if value > 0:\n"
        "        return 'positive'\n"
        "    return 'not positive'\n"
    )
    test_code = (
        "from fonction import classify\n\n"
        "def test_positive_value():\n"
        "    assert classify(1) == 'positive'\n"
    )
    run_result, workdir = run_pytest(source_code, test_code)
    try:
        coverage = run_coverage(workdir)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    assert run_result.success is True
    assert coverage.percent_covered == 75.0
    assert coverage.branch_coverage_percent == 50.0
    assert coverage.missing_branches == [{"from_line": 2, "to_line": 4}]
    assert coverage.missing_lines == [4]


def test_coverage_raises_if_no_report_can_be_produced(tmp_path):
    failure = subprocess.CompletedProcess(
        args=[], returncode=1, stdout="", stderr="coverage command failed"
    )

    with patch("app.coverage_runner.subprocess.run", side_effect=[failure, failure]):
        with pytest.raises(RuntimeError, match="coverage command failed"):
            run_coverage(tmp_path)


def test_mutmut_parser_counts_only_terminal_mutant_statuses():
    output = (
        "fonction.py:4: killed\n"
        "fonction.py:7: survived\n"
        "fonction.py:9: no tests\n"
        "fonction.py:11: caught by type check\n"
        "fonction.py:13: not checked\n"
        "fonction.py:15: segfault\n"
        "Summary: 1 killed, 1 survived\n"
        "test_killed_mutant_name was collected\n"
    )
    assert _parse_mutant_results(output) == [
        {"mutant": "fonction.py:4", "status": "killed"},
        {"mutant": "fonction.py:7", "status": "survived"},
        {"mutant": "fonction.py:9", "status": "no tests"},
        {"mutant": "fonction.py:11", "status": "caught by type check"},
        {"mutant": "fonction.py:13", "status": "not checked"},
        {"mutant": "fonction.py:15", "status": "segfault"},
    ]


def test_mutmut_score_uses_only_killed_and_survived_mutants(tmp_path):
    from app import coverage_runner

    success = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
    results = subprocess.CompletedProcess(
        args=[],
        returncode=0,
        stdout=(
            "fonction.py:4: killed\n"
            "fonction.py:7: survived\n"
            "fonction.py:9: timeout\n"
        ),
        stderr="",
    )
    with patch("app.coverage_runner.subprocess.run", side_effect=[success, results]):
        mutation = run_mutation_testing(tmp_path)

    assert mutation.ran is True
    assert mutation.mutation_score == 50.0
    assert mutation.total_mutants == 3
    assert mutation.killed_mutants == 1
    assert mutation.survived_mutants == 1
    assert mutation.other_statuses == {"timeout": 1}
