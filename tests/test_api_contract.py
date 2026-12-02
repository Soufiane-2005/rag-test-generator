from fastapi.testclient import TestClient

from app.main import app


def test_capability_endpoint_returns_static_fastapi_routes():
    client = TestClient(app)
    source = (
        "from fastapi import FastAPI\n"
        "app = FastAPI()\n"
        '@app.get("/items")\n'
        "def list_items():\n"
        "    return []\n"
    )

    response = client.post(
        "/analyze/capabilities",
        content=source,
        headers={"content-type": "text/plain"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["supported_test_types"] == ["unit", "edge_case", "api"]
    assert data["routes"] == [
        {"method": "GET", "path": "/items", "handler": "list_items", "app_name": "app"}
    ]


def test_generation_openapi_contract_exposes_test_types_and_measurements():
    schema = app.openapi()
    operation = schema["paths"]["/generate-tests/text"]["post"]
    parameters = {parameter["name"] for parameter in operation["parameters"]}
    properties = schema["components"]["schemas"]["GenerateTestsResponse"]["properties"]

    assert "test_types" in parameters
    assert {
        "test_types",
        "final_executed_lines",
        "final_missing_lines",
        "final_branch_coverage_percent",
        "mutation_killed_mutants",
        "mutation_survived_mutants",
        "mutation_results",
    }.issubset(properties)
