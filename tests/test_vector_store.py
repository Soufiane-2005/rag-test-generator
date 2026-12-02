import numpy as np
import pytest

from app.embeddings import HashingEmbedder
from app.vector_store import InMemoryVectorStore, make_chunk


def test_search_returns_empty_on_empty_store():
    store = InMemoryVectorStore()
    embedder = HashingEmbedder()
    result = store.search(embedder.embed("anything"), top_k=3)
    assert result == []


def test_add_and_search_finds_the_closest_chunk():
    store = InMemoryVectorStore()
    embedder = HashingEmbedder()

    chunk_a = make_chunk(
        function_name="calculate_total_price",
        function_signature="def calculate_total_price(price, quantity, customer_type):",
        function_code="def calculate_total_price(price, quantity, customer_type): ...",
        test_code="def test_calculate_total_price(): ...",
        embedder=embedder,
    )
    chunk_b = make_chunk(
        function_name="send_email",
        function_signature="def send_email(to, subject, body):",
        function_code="def send_email(to, subject, body): ...",
        test_code="def test_send_email(): ...",
        embedder=embedder,
    )
    store.add(chunk_a)
    store.add(chunk_b)

    query = embedder.embed("def calculate_total_price(price, quantity, customer_type): ...")
    results = store.search(query, top_k=1)

    assert len(results) == 1
    best_chunk, score = results[0]
    assert best_chunk.function_name == "calculate_total_price"
    assert score > 0.9  # quasi identique au texte indexé


def test_len_reflects_number_of_chunks():
    store = InMemoryVectorStore()
    embedder = HashingEmbedder()
    assert len(store) == 0
    store.add(make_chunk("f", "def f():", "def f(): pass", "def test_f(): pass", embedder))
    assert len(store) == 1


def test_search_skips_embeddings_from_a_different_model_dimension():
    store = InMemoryVectorStore()
    store.add(
        make_chunk(
            "old_example",
            "def old_example():",
            "def old_example(): pass",
            "def test_old_example(): pass",
            HashingEmbedder(dimension=16),
        )
    )

    assert store.search(np.zeros(32), top_k=2) == []


def test_json_persistence_round_trip_keeps_test_type_and_metadata(tmp_path):
    path = tmp_path / "vector_store.json"
    store = InMemoryVectorStore(persist_path=str(path))
    chunk = make_chunk(
        function_name="add",
        function_signature="def add(a, b):",
        function_code="def add(a, b): return a + b",
        test_code="def test_add(): pass",
        embedder=HashingEmbedder(),
        metadata={"branch_coverage": 100},
        test_type="unit,edge_case",
    )
    store.add(chunk)

    loaded = InMemoryVectorStore(persist_path=str(path))

    assert len(loaded) == 1
    assert loaded._chunks[0].test_type == "unit,edge_case"
    assert loaded._chunks[0].metadata == {"branch_coverage": 100}
    assert not (tmp_path / "vector_store.json.tmp").exists()


def test_failed_persistence_rolls_back_in_memory_chunk(monkeypatch, tmp_path):
    store = InMemoryVectorStore(persist_path=str(tmp_path / "vector_store.json"))
    chunk = make_chunk("add", "def add():", "def add(): pass", "def test_add(): pass", HashingEmbedder())

    def fail_save():
        raise OSError("disk unavailable")

    monkeypatch.setattr(store, "_save", fail_save)
    with pytest.raises(OSError, match="disk unavailable"):
        store.add(chunk)

    assert len(store) == 0
