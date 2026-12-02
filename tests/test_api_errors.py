import httpx
import pytest
from fastapi import HTTPException

from app import main


@pytest.mark.asyncio
async def test_llm_rate_limit_is_returned_as_http_429(monkeypatch):
    request = httpx.Request("POST", "https://example.test/generate")
    response = httpx.Response(429, request=request)
    error = httpx.HTTPStatusError("rate limited", request=request, response=response)

    async def fail_pipeline(**kwargs):
        raise error

    monkeypatch.setattr(main, "run_pipeline", fail_pipeline)

    with pytest.raises(HTTPException) as exc_info:
        await main._run_and_respond("def f(): pass", "f", 1, False)

    assert exc_info.value.status_code == 429
    assert "quotas" in exc_info.value.detail


@pytest.mark.asyncio
async def test_other_llm_http_errors_are_returned_as_bad_gateway(monkeypatch):
    request = httpx.Request("POST", "https://example.test/generate")
    response = httpx.Response(500, request=request)
    error = httpx.HTTPStatusError("upstream error", request=request, response=response)

    async def fail_pipeline(**kwargs):
        raise error

    monkeypatch.setattr(main, "run_pipeline", fail_pipeline)

    with pytest.raises(HTTPException) as exc_info:
        await main._run_and_respond("def f(): pass", "f", 1, False)

    assert exc_info.value.status_code == 502
    assert "HTTP 500" in exc_info.value.detail


@pytest.mark.asyncio
async def test_llm_timeout_is_returned_as_http_504(monkeypatch):
    async def fail_pipeline(**kwargs):
        raise httpx.ReadTimeout("upstream timed out")

    monkeypatch.setattr(main, "run_pipeline", fail_pipeline)

    with pytest.raises(HTTPException) as exc_info:
        await main._run_and_respond("def f(): pass", "f", 1, False)

    assert exc_info.value.status_code == 504
    assert "délai imparti" in exc_info.value.detail
