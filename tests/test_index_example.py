import pytest
from fastapi import HTTPException

from app import main
from app.embeddings import HashingEmbedder
from app.models import IndexExampleRequest
from app.vector_store import InMemoryVectorStore


def _payload(test_code: str) -> IndexExampleRequest:
    return IndexExampleRequest(
        function_name="add",
        function_signature="def add(a, b):",
        function_code="def add(a, b):\n    return a + b\n",
        test_code=test_code,
        test_type="unit",
        metadata={"source": "test"},
    )


@pytest.mark.asyncio
async def test_index_example_runs_tests_before_persisting(monkeypatch):
    store = InMemoryVectorStore()
    monkeypatch.setattr(main, "vector_store", store)
    monkeypatch.setattr(main, "embedder", HashingEmbedder())

    response = await main.index_example(
        _payload("from fonction import add\n\ndef test_add():\n    assert add(2, 3) == 5\n")
    )

    assert response["status"] == "indexed"
    assert response["total_indexed"] == 1
    assert len(store) == 1
    assert store._chunks[0].test_type == "unit"
    assert store._chunks[0].metadata == {"source": "test"}


@pytest.mark.asyncio
async def test_index_example_rejects_failing_tests_without_indexing(monkeypatch):
    store = InMemoryVectorStore()
    monkeypatch.setattr(main, "vector_store", store)
    monkeypatch.setattr(main, "embedder", HashingEmbedder())

    with pytest.raises(HTTPException) as exc_info:
        await main.index_example(
            _payload("from fonction import add\n\ndef test_add():\n    assert add(2, 3) == 6\n")
        )

    assert exc_info.value.status_code == 422
    assert "tous réussir" in exc_info.value.detail["message"]
    assert len(store) == 0


@pytest.mark.asyncio
async def test_index_example_rejects_invalid_python_before_execution(monkeypatch):
    monkeypatch.setattr(main, "vector_store", InMemoryVectorStore())

    with pytest.raises(HTTPException) as exc_info:
        await main.index_example(_payload("def test_broken(:\n    pass\n"))

    assert exc_info.value.status_code == 422


@pytest.mark.asyncio
async def test_index_example_requires_function_name_in_source():
    payload = _payload("from fonction import add\n\ndef test_add():\n    assert add(2, 3) == 5\n")
    payload.function_name = "subtract"

    with pytest.raises(HTTPException) as exc_info:
        await main.index_example(payload)

    assert exc_info.value.status_code == 422
    assert "absente" in exc_info.value.detail
