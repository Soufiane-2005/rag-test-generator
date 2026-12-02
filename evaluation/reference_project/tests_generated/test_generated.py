from fastapi.testclient import TestClient
from app import app, create_order, CreateOrderRequest, Order

client = TestClient(app)

# - Ligne 80, type 'try' (chemin normal / sans exception) -> test_api_create_order_success
# - Ligne 80, type 'try' (chemin d'exception / except ValueError) -> test_api_create_order_invalid_customer_type


def test_api_create_order_success():
    payload = {"customer_type": "vip", "subtotal": 100.0}
    response = client.post("/orders", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["customer_type"] == "vip"
    assert data["subtotal"] == 100.0
    assert data["total"] == 80.0
    assert "order_id" in data


def test_api_create_order_invalid_customer_type():
    payload = {"customer_type": "unknown", "subtotal": 100.0}
    response = client.post("/orders", json=payload)
    assert response.status_code == 400
    assert response.json()["detail"] == "unsupported customer type"


def test_unit_create_order_success():
    request = CreateOrderRequest(customer_type="regular", subtotal=50.0)
    order = create_order(request)
    assert isinstance(order, Order)
    assert order.customer_type == "regular"
    assert order.subtotal == 50.0
    assert order.total == 50.0


def test_edge_case_create_order_subtotal_negative():
    # Pydantic validation catches negative subtotal before reaching create_order's try-except block
    payload = {"customer_type": "member", "subtotal": -10.0}
    response = client.post("/orders", json=payload)
    assert response.status_code == 422
