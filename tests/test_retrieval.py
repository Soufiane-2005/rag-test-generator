from app.embeddings import HashingEmbedder
from app.retrieval import (
    build_gwt_breakdown,
    build_retrieved_context,
    resolve_definitions,
    retrieve_similar_examples,
)
from app.vector_store import InMemoryVectorStore, make_chunk

SOURCE_CODE = (
    "def get_discount_rate(customer_type):\n"
    "    if customer_type == \"vip\":\n"
    "        return 0.20\n"
    "    elif customer_type == \"member\":\n"
    "        return 0.10\n"
    "    else:\n"
    "        raise ValueError(\"unknown\")\n"
    "\n"
    "\n"
    "def calculate_total_price(price, quantity, customer_type):\n"
    "    if price < 0:\n"
    "        raise ValueError(\"negative price\")\n"
    "    discount = get_discount_rate(customer_type)\n"
    "    return price * quantity * (1 - discount)\n"
)

GET_DISCOUNT_RATE_INFO = {
    "name": "get_discount_rate",
    "branches": [
        {"type": "if", "condition": "customer_type == 'vip'", "line": 2},
        {"type": "if", "condition": "customer_type == 'member'", "line": 4},
    ],
    "calls": [{"name": "ValueError", "line": 7}],
    "line_start": 1,
    "line_end": 7,
}

CALCULATE_TOTAL_PRICE_INFO = {
    "name": "calculate_total_price",
    "branches": [
        {"type": "if", "condition": "price < 0", "line": 11},
    ],
    "calls": [
        {"name": "ValueError", "line": 12},
        {"name": "get_discount_rate", "line": 13},
    ],
    "line_start": 10,
    "line_end": 14,
}

ALL_FUNCTIONS = [GET_DISCOUNT_RATE_INFO, CALCULATE_TOTAL_PRICE_INFO]


def test_build_gwt_breakdown_produces_one_case_per_branch():
    cases = build_gwt_breakdown(CALCULATE_TOTAL_PRICE_INFO)
    assert len(cases) == 1
    assert cases[0].branch_type == "if"
    assert cases[0].line == 11
    assert "condition" in cases[0].suggested_test.lower() or "price < 0" in cases[0].suggested_test


def test_resolve_definitions_finds_called_function_in_same_file():
    definitions = resolve_definitions(CALCULATE_TOTAL_PRICE_INFO, ALL_FUNCTIONS, SOURCE_CODE)
    assert "get_discount_rate" in definitions
    assert "def get_discount_rate" in definitions["get_discount_rate"]
    # ValueError est externe au fichier.
    assert "ValueError" not in definitions


def test_resolve_definitions_ignores_recursive_self_call():
    self_calling_info = {**CALCULATE_TOTAL_PRICE_INFO, "calls": [{"name": "calculate_total_price", "line": 13}]}
    definitions = resolve_definitions(self_calling_info, ALL_FUNCTIONS, SOURCE_CODE)
    assert definitions == {}


def test_retrieve_similar_examples_empty_store_returns_empty_list():
    store = InMemoryVectorStore()
    embedder = HashingEmbedder()
    results = retrieve_similar_examples(CALCULATE_TOTAL_PRICE_INFO, store, embedder)
    assert results == []


def test_retrieve_similar_examples_finds_indexed_chunk():
    store = InMemoryVectorStore()
    embedder = HashingEmbedder()
    chunk = make_chunk(
        function_name="calculate_total_price",
        function_signature="def calculate_total_price(...)",
        function_code=SOURCE_CODE,
        test_code="def test_calculate_total_price(): ...",
        embedder=embedder,
    )
    store.add(chunk)

    results = retrieve_similar_examples(CALCULATE_TOTAL_PRICE_INFO, store, embedder, top_k=1, min_similarity=0.0)
    assert len(results) == 1
    assert results[0].function_name == "calculate_total_price"


def test_retrieval_query_uses_the_target_function_body():
    class RecordingEmbedder(HashingEmbedder):
        query_text = ""

        def embed_query(self, text):
            self.query_text = text
            return self.embed(text)

    embedder = RecordingEmbedder()
    store = InMemoryVectorStore()
    store.add(
        make_chunk(
            "example",
            "def example():",
            "def example(): pass",
            "def test_example(): pass",
            embedder,
        )
    )

    build_retrieved_context(
        CALCULATE_TOTAL_PRICE_INFO,
        ALL_FUNCTIONS,
        SOURCE_CODE,
        store,
        embedder,
        top_k=1,
    )

    assert "return price * quantity * (1 - discount)" in embedder.query_text
