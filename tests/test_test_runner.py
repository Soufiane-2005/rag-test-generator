import subprocess

from app.test_runner import run_pytest


def test_pytest_timeout_is_reported_without_inventing_test_counts(tmp_path, monkeypatch):
    monkeypatch.setattr("app.test_runner.tempfile.mkdtemp", lambda prefix: str(tmp_path))

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(
            cmd=args[0],
            timeout=30,
            output=b"partial stdout",
            stderr=b"partial stderr",
        )

    monkeypatch.setattr("app.test_runner.subprocess.run", timeout)
    result, workdir = run_pytest("def f(): pass\n", "def test_f(): pass\n")

    assert workdir == tmp_path
    assert result.success is False
    assert result.total == 0
    assert result.passed == result.failed == 0
    assert result.execution_error == "pytest timed out after 30 seconds"
    assert "partial stdout" in result.raw_output
