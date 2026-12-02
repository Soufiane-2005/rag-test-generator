from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from app import main
from app.embeddings import GeminiEmbedder
from app.llm_client import GeminiLLM


def test_gemini_embedder_uses_document_and_query_tasks():
    response = MagicMock()
    response.json.return_value = {"embedding": {"values": [0.1] * 3072}}
    embedder = GeminiEmbedder("test-key", "https://example.test/v1beta")

    with patch("httpx.post", return_value=response) as post:
        document_vector = embedder.embed("a validated test")
        query_vector = embedder.embed_query("a similar function")

    assert document_vector.shape == (3072,)
    assert query_vector.shape == (3072,)
    assert np.array_equal(document_vector, query_vector)
    assert post.call_count == 2
    assert post.call_args_list[0].kwargs["headers"] == {"x-goog-api-key": "test-key"}
    assert post.call_args_list[0].kwargs["json"]["taskType"] == "RETRIEVAL_DOCUMENT"
    assert post.call_args_list[1].kwargs["json"]["taskType"] == "RETRIEVAL_QUERY"


def test_gemini_embedder_requires_an_api_key():
    embedder = GeminiEmbedder("", "https://example.test/v1beta")
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        embedder.embed("text")


@pytest.mark.asyncio
async def test_gemini_llm_calls_generate_content_and_returns_text():
    response = MagicMock()
    response.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": "```python\nassert True\n```"}]}}]
    }
    client = AsyncMock()
    client.post.return_value = response
    async_client = MagicMock()
    async_client.__aenter__ = AsyncMock(return_value=client)
    async_client.__aexit__ = AsyncMock(return_value=None)
    llm = GeminiLLM("test-key", "https://example.test/v1beta", "models/gemini-test")

    with patch("httpx.AsyncClient", return_value=async_client):
        result = await llm.generate("write a test")

    assert result == "```python\nassert True\n```"
    client.post.assert_awaited_once_with(
        "https://example.test/v1beta/models/gemini-test:generateContent",
        headers={"x-goog-api-key": "test-key"},
        json={
            "contents": [{"role": "user", "parts": [{"text": "write a test"}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 4096},
        },
    )


@pytest.mark.asyncio
async def test_gemini_llm_requires_an_api_key():
    llm = GeminiLLM("", "https://example.test/v1beta", "gemini-test")
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        await llm.generate("prompt")


def test_openai_provider_is_not_supported(monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, llm_provider="openai"))

    with pytest.raises(ValueError, match="non pris en charge"):
        main._build_llm_client()
    with pytest.raises(ValueError, match="non pris en charge"):
        main._build_embedder()
