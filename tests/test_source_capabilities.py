import pytest

from app.source_capabilities import analyze_source_capabilities, capabilities_to_dict


def test_capabilities_detect_internal_calls_and_fastapi_routes():
    source = """
from fastapi import FastAPI

app = FastAPI()

def compute_total(value):
    return value * 2

@app.get("/total")
def read_total(value: int):
    return compute_total(value)
"""
    capabilities = analyze_source_capabilities(source)

    assert capabilities.functions == ("compute_total", "read_total")
    assert capabilities.has_internal_calls is True
    assert capabilities.integration_functions == ("compute_total", "read_total")
    assert capabilities.supported_test_types() == ["unit", "edge_case", "integration", "api"]
    assert capabilities_to_dict(capabilities)["routes"] == [
        {"method": "GET", "path": "/total", "handler": "read_total", "app_name": "app"}
    ]


def test_api_route_support_is_not_claimed_without_a_fastapi_app():
    capabilities = analyze_source_capabilities(
        '@router.get("/items")\ndef list_items():\n    return []\n'
    )
    assert "api" not in capabilities.supported_test_types()


def test_router_route_requires_fastapi_registration_and_applies_literal_prefix():
    source = """
from fastapi import APIRouter, FastAPI

router = APIRouter()
app = FastAPI()
app.include_router(router, prefix="/v1")

@router.post("/items")
def create_item():
    return {}
"""
    capabilities = analyze_source_capabilities(source)

    assert "api" in capabilities.supported_test_types()
    assert capabilities.routes[0].path == "/v1/items"
    assert capabilities.routes[0].app_name == "app"


def test_unregistered_router_does_not_claim_api_support():
    source = """
from fastapi import APIRouter, FastAPI
router = APIRouter()
app = FastAPI()

@router.get("/items")
def list_items():
    return []
"""
    capabilities = analyze_source_capabilities(source)

    assert "api" not in capabilities.supported_test_types()
    assert capabilities.routes[0].app_name is None


def test_capability_analysis_does_not_execute_module_code():
    source = 'raise RuntimeError("must not execute")\ndef f():\n    return 1\n'
    assert analyze_source_capabilities(source).functions == ("f",)


def test_module_without_functions_has_no_supported_test_types():
    capabilities = analyze_source_capabilities("VALUE = 1\n")

    assert capabilities.supported_test_types() == []


def test_invalid_python_is_reported_as_syntax_error():
    with pytest.raises(SyntaxError):
        analyze_source_capabilities("def broken(:\n    pass")
