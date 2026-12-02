"""Teste le pipeline sans appels réseau."""

from unittest.mock import patch

import pytest

from app import pipeline as pipeline_module
from app.coverage_runner import CoverageResult
from app.embeddings import HashingEmbedder
from app.llm_client import MockLLM
from app.models import TestType
from app.test_runner import TestRunResult
from app.vector_store import InMemoryVectorStore

SOURCE_CODE = (
    "def get_discount_rate(customer_type):\n"
    "    if customer_type == \"vip\":\n"
    "        return 0.20\n"
    "    elif customer_type == \"member\":\n"
    "        return 0.10\n"
    "    else:\n"
    "        return 0.0\n"
    "\n"
    "\n"
    "def calculate_total_price(price, quantity, customer_type):\n"
    "    if price < 0:\n"
    "        raise ValueError(\"negative price\")\n"
    "    discount = get_discount_rate(customer_type)\n"
    "    return price * quantity * (1 - discount)\n"
)

AST_ANALYSIS = {
    "functions": [
        {
            "name": "get_discount_rate",
            "parameters": [{"name": "customer_type", "annotation": None, "default": None}],
            "branches": [
                {"type": "if", "condition": "customer_type == 'vip'", "line": 2},
                {"type": "if", "condition": "customer_type == 'member'", "line": 4},
            ],
            "calls": [],
            "key_tokens": ["customer_type"],
            "complexity": 3,
            "line_start": 1,
            "line_end": 7,
        },
        {
            "name": "calculate_total_price",
            "parameters": [
                {"name": "price", "annotation": None, "default": None},
                {"name": "quantity", "annotation": None, "default": None},
                {"name": "customer_type", "annotation": None, "default": None},
            ],
            "branches": [{"type": "if", "condition": "price < 0", "line": 11}],
            "calls": [
                {"name": "ValueError", "line": 12},
                {"name": "get_discount_rate", "line": 13},
            ],
            "key_tokens": ["price"],
            "complexity": 2,
            "line_start": 10,
            "line_end": 14,
        },
    ]
}


class FakeASTClient:
    async def analyze(self, source_code: str) -> dict:
        return AST_ANALYSIS


def _make_fake_run_coverage(sequence: list[CoverageResult]):
    state = {"n": 0}

    def fake_run_coverage(workdir, module_name="fonction"):
        result = sequence[min(state["n"], len(sequence) - 1)]
        state["n"] += 1
        return result

    return fake_run_coverage


def _fake_run_pytest(source_code, test_code, module_name="fonction"):
    return (
        TestRunResult(passed=2, failed=0, total=2, raw_output="2 passed", success=True),
        "/tmp/fake_workdir_for_tests",
    )


def _fake_failed_run_pytest(source_code, test_code, module_name="fonction"):
    return (
        TestRunResult(
            passed=8,
            failed=2,
            total=10,
            raw_output="2 failed: assert expected result",
            success=False,
        ),
        "/tmp/fake_workdir_for_tests",
    )


@pytest.mark.asyncio
async def test_pipeline_stops_as_soon_as_coverage_target_is_reached():
    """Arrête la boucle lorsque la couverture cible est atteinte."""
    store = InMemoryVectorStore()
    embedder = HashingEmbedder()
    llm = MockLLM()
    ast_client = FakeASTClient()

    fake_coverage = _make_fake_run_coverage([
        CoverageResult(percent_covered=70.0, missing_lines=[11], executed_lines=[1, 2, 10]),
        CoverageResult(percent_covered=100.0, missing_lines=[], executed_lines=[1, 2, 10, 11]),
    ])

    with patch.object(pipeline_module, "run_pytest", side_effect=_fake_run_pytest), \
         patch.object(pipeline_module, "run_coverage", side_effect=fake_coverage), \
         patch.object(pipeline_module.shutil, "rmtree"):
        report = await pipeline_module.run_pipeline(
            source_code=SOURCE_CODE,
            function_name="calculate_total_price",
            ast_client=ast_client,
            llm_client=llm,
            vector_store=store,
            embedder=embedder,
            max_iterations=3,
            coverage_target=90.0,
            run_mutation=False,
        )

    assert len(report.iterations) == 2
    assert report.target_reached is True
    assert report.final_coverage_percent == 100.0
    assert report.iterations[0].missing_branches[0]["line"] == 11
    assert report.iterations[1].missing_branches == []


@pytest.mark.asyncio
async def test_full_coverage_does_not_count_as_success_when_tests_fail():
    store = InMemoryVectorStore()
    embedder = HashingEmbedder()
    successful_results = iter([
        _fake_failed_run_pytest(None, None)[0],
        _fake_run_pytest(None, None)[0],
    ])
    fake_coverage = _make_fake_run_coverage([
        CoverageResult(percent_covered=100.0, missing_lines=[], executed_lines=[1, 2, 10, 11]),
        CoverageResult(percent_covered=100.0, missing_lines=[], executed_lines=[1, 2, 10, 11]),
    ])

    def fake_run(source_code, test_code, module_name="fonction"):
        return next(successful_results), "/tmp/fake_workdir_for_tests"

    with patch.object(pipeline_module, "run_pytest", side_effect=fake_run), \
         patch.object(pipeline_module, "run_coverage", side_effect=fake_coverage), \
         patch.object(pipeline_module.shutil, "rmtree"):
        report = await pipeline_module.run_pipeline(
            source_code=SOURCE_CODE,
            function_name="calculate_total_price",
            ast_client=FakeASTClient(),
            llm_client=MockLLM(),
            vector_store=store,
            embedder=embedder,
            max_iterations=2,
            coverage_target=90.0,
        )

    assert len(report.iterations) == 2
    assert report.iterations[0].tests_failed == 2
    assert "2 test(s)" in report.iterations[1].prompt
    assert report.iterations[1].test_output == "2 passed"
    assert report.iterations[1].coverage_diagnostic == ""
    assert report.target_reached is True
    assert len(store) == 1


@pytest.mark.asyncio
async def test_pipeline_does_not_index_or_claim_success_if_tests_fail():
    store = InMemoryVectorStore()
    fake_coverage = _make_fake_run_coverage([
        CoverageResult(percent_covered=100.0, missing_lines=[], executed_lines=[1, 2, 10, 11]),
    ])

    with patch.object(pipeline_module, "run_pytest", side_effect=_fake_failed_run_pytest), \
         patch.object(pipeline_module, "run_coverage", side_effect=fake_coverage), \
         patch.object(pipeline_module.shutil, "rmtree"):
        report = await pipeline_module.run_pipeline(
            source_code=SOURCE_CODE,
            function_name="calculate_total_price",
            ast_client=FakeASTClient(),
            llm_client=MockLLM(),
            vector_store=store,
            embedder=HashingEmbedder(),
            max_iterations=1,
            coverage_target=90.0,
        )

    assert report.target_reached is False
    assert "2 test(s) en erreur" in report.comparison_note
    assert len(store) == 0


@pytest.mark.asyncio
async def test_pipeline_stops_at_max_iterations_if_target_never_reached():
    """Si la couverture reste insuffisante, le pipeline s'arrête à max_iterations et le signale."""
    store = InMemoryVectorStore()
    embedder = HashingEmbedder()
    llm = MockLLM()
    ast_client = FakeASTClient()

    always_incomplete = _make_fake_run_coverage([
        CoverageResult(percent_covered=50.0, missing_lines=[11], executed_lines=[1, 2, 10]),
    ])

    with patch.object(pipeline_module, "run_pytest", side_effect=_fake_run_pytest), \
         patch.object(pipeline_module, "run_coverage", side_effect=always_incomplete), \
         patch.object(pipeline_module.shutil, "rmtree"):
        report = await pipeline_module.run_pipeline(
            source_code=SOURCE_CODE,
            function_name="calculate_total_price",
            ast_client=ast_client,
            llm_client=llm,
            vector_store=store,
            embedder=embedder,
            max_iterations=2,
            coverage_target=90.0,
            run_mutation=False,
        )

    assert len(report.iterations) == 2  # s'arrête bien à max_iterations, pas plus
    assert report.target_reached is False
    assert "NON atteinte" in report.comparison_note


@pytest.mark.asyncio
async def test_successful_run_is_auto_indexed_for_future_retrieval():
    """Un résultat final qui atteint la cible doit être ajouté au magasin vectoriel."""
    store = InMemoryVectorStore()
    embedder = HashingEmbedder()
    llm = MockLLM()
    ast_client = FakeASTClient()

    fake_coverage = _make_fake_run_coverage([
        CoverageResult(percent_covered=100.0, missing_lines=[], executed_lines=[1, 2, 10, 11]),
    ])

    assert len(store) == 0
    with patch.object(pipeline_module, "run_pytest", side_effect=_fake_run_pytest), \
         patch.object(pipeline_module, "run_coverage", side_effect=fake_coverage), \
         patch.object(pipeline_module.shutil, "rmtree"):
        await pipeline_module.run_pipeline(
            source_code=SOURCE_CODE,
            function_name="calculate_total_price",
            ast_client=ast_client,
            llm_client=llm,
            vector_store=store,
            embedder=embedder,
            max_iterations=1,
            coverage_target=90.0,
        )

    assert len(store) == 1


@pytest.mark.asyncio
async def test_unknown_function_name_raises_value_error():
    store = InMemoryVectorStore()
    embedder = HashingEmbedder()
    llm = MockLLM()
    ast_client = FakeASTClient()

    with pytest.raises(ValueError):
        await pipeline_module.run_pipeline(
            source_code=SOURCE_CODE,
            function_name="fonction_qui_n_existe_pas",
            ast_client=ast_client,
            llm_client=llm,
            vector_store=store,
            embedder=embedder,
        )


@pytest.mark.asyncio
async def test_api_test_type_is_rejected_when_no_fastapi_route_exists():
    class UnexpectedASTClient:
        async def analyze(self, source_code):
            raise AssertionError("AST service must not be called for unsupported test types")

    with pytest.raises(ValueError, match="api"):
        await pipeline_module.run_pipeline(
            source_code="def calculate(value):\n    return value * 2\n",
            function_name="calculate",
            ast_client=UnexpectedASTClient(),
            llm_client=MockLLM(),
            vector_store=InMemoryVectorStore(),
            embedder=HashingEmbedder(),
            test_types=[TestType.API],
        )


@pytest.mark.asyncio
async def test_integration_test_type_is_included_in_prompt_and_reported():
    source_code = (
        "def apply_discount(price):\n"
        "    return price * 0.9\n"
        "\n"
        "def calculate_total(price):\n"
        "    return apply_discount(price)\n"
    )
    analysis = {
        "functions": [
            {
                "name": "apply_discount",
                "parameters": [{"name": "price", "annotation": None, "default": None}],
                "branches": [],
                "calls": [],
                "key_tokens": [],
                "complexity": 1,
                "line_start": 1,
                "line_end": 2,
            },
            {
                "name": "calculate_total",
                "parameters": [{"name": "price", "annotation": None, "default": None}],
                "branches": [],
                "calls": [{"name": "apply_discount", "line": 5}],
                "key_tokens": [],
                "complexity": 1,
                "line_start": 4,
                "line_end": 5,
            },
        ]
    }

    class IntegrationASTClient:
        async def analyze(self, source):
            return analysis

    class IntegrationLLM:
        async def generate(self, prompt):
            assert "test_integration_" in prompt
            return (
                "```python\n"
                "from fonction import calculate_total\n\n"
                "def test_integration_total():\n"
                "    assert calculate_total(100) == 90\n"
                "```"
            )

    coverage = CoverageResult(
        percent_covered=100,
        missing_lines=[],
        executed_lines=[1, 2, 4, 5],
    )
    with patch.object(pipeline_module, "run_pytest", side_effect=_fake_run_pytest), \
         patch.object(pipeline_module, "run_coverage", return_value=coverage), \
         patch.object(pipeline_module.shutil, "rmtree"):
        report = await pipeline_module.run_pipeline(
            source_code=source_code,
            function_name="calculate_total",
            ast_client=IntegrationASTClient(),
            llm_client=IntegrationLLM(),
            vector_store=InMemoryVectorStore(),
            embedder=HashingEmbedder(),
            max_iterations=1,
            test_types=[TestType.INTEGRATION],
        )

    assert report.test_types == [TestType.INTEGRATION]
    assert report.iterations[0].test_counts_by_type == {"integration": 1}
    assert report.target_reached is True
