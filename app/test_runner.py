"""Exécute les tests générés dans un dossier temporaire."""

import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TestRunResult:
    passed: int
    failed: int
    total: int
    raw_output: str
    success: bool  # Au moins un test, sans échec.
    execution_error: str | None = None


TestRunResult.__test__ = False


def run_pytest(source_code: str, test_code: str, module_name: str = "fonction") -> tuple[TestRunResult, Path]:
    """Écrit les fichiers temporaires, lance pytest et renvoie le résultat."""
    workdir = Path(tempfile.mkdtemp(prefix="rag_test_run_"))
    (workdir / f"{module_name}.py").write_text(source_code, encoding="utf-8")
    (workdir / "test_generated.py").write_text(test_code, encoding="utf-8")

    try:
        process = subprocess.run(
            [sys.executable, "-m", "pytest", "test_generated.py", "-v", "--tb=short"],
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired as exc:
        output = "\n".join(
            part.decode(errors="replace") if isinstance(part, bytes) else part or ""
            for part in (exc.stdout, exc.stderr)
        )
        return (
            TestRunResult(
                passed=0,
                failed=0,
                total=0,
                raw_output=f"pytest timed out after 30 seconds.\n{output}",
                success=False,
                execution_error="pytest timed out after 30 seconds",
            ),
            workdir,
        )
    output = process.stdout + process.stderr

    passed = len(re.findall(r"PASSED", output))
    failed = len(re.findall(r"FAILED", output))
    total = passed + failed

    return (
        TestRunResult(
            passed=passed,
            failed=failed,
            total=total,
            raw_output=output,
            success=(total > 0 and failed == 0),
        ),
        workdir,
    )
