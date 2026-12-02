from app.retrieval import BranchCase, RetrievedContext
from app.prompt_builder import build_prompt
from app.vector_store import IndexedChunk


def make_context(gwt=None, definitions=None, examples=None) -> RetrievedContext:
    return RetrievedContext(
        gwt_breakdown=gwt or [],
        definitions=definitions or {},
        similar_examples=examples or [],
    )


def test_prompt_includes_source_code_and_function_name():
    source = "def foo(x):\n    return x"
    context = make_context()
    prompt = build_prompt("foo", source, context)
    assert source in prompt
    assert "foo" in prompt


def test_prompt_includes_branch_cases():
    branch = BranchCase(branch_type="if", condition="x > 0", line=2, suggested_test="Tester vrai et faux")
    context = make_context(gwt=[branch])
    prompt = build_prompt("foo", "def foo(x): pass", context)
    assert "ligne 2" in prompt.lower() or "Ligne 2" in prompt
    assert "x > 0" in prompt


def test_prompt_includes_definitions_when_present():
    context = make_context(definitions={"helper": "def helper():\n    return 1"})
    prompt = build_prompt("foo", "def foo(): return helper()", context)
    assert "def helper" in prompt


def test_prompt_omits_definitions_section_when_absent():
    context = make_context(definitions={})
    prompt = build_prompt("foo", "def foo(): pass", context)
    assert "Définition de" not in prompt


def test_prompt_includes_similar_examples_when_present():
    chunk = IndexedChunk(
        id="1", function_name="bar", function_signature="def bar():",
        function_code="def bar(): pass", test_code="def test_bar(): assert True",
        embedding=[0.0],
    )
    context = make_context(examples=[chunk])
    prompt = build_prompt("foo", "def foo(): pass", context)
    assert "test_bar" in prompt


def test_prompt_includes_gap_feedback_on_retry():
    context = make_context()
    gap_report = {
        "coverage_percent": 60.0,
        "missing_branches": [{"type": "if", "condition": "x > 0", "line": 2}],
    }
    prompt = build_prompt("foo", "def foo(x): pass", context, gap_report=gap_report)
    assert "60.0" in prompt
    assert "ligne 2" in prompt.lower()


def test_prompt_asks_for_final_self_check():
    context = make_context()
    prompt = build_prompt("foo", "def foo(): pass", context)
    assert "vérifie" in prompt.lower()
    assert "ne redéfinis jamais" in prompt.lower()
    assert "from fonction import" in prompt


def test_prompt_explains_zero_coverage_when_target_module_was_not_measured():
    context = make_context()
    gap_report = {
        "coverage_percent": 0.0,
        "coverage_target": 90.0,
        "missing_branches": [],
        "coverage_diagnostic": (
            "Le module cible fonction.py n'a pas été exécuté par les tests."
        ),
    }

    prompt = build_prompt("calculate_total_price", "def calculate_total_price(): pass", context, gap_report)

    assert "fonction.py n'a pas été exécuté" in prompt
    assert "ne redéfinit jamais cette fonction" in prompt
