import pytest
from fastapi.testclient import TestClient

import app as reference_app
from app import (
    OrderRepository,
    OrderService,
    calculate_discount,
    calculate_order_total,
)


@pytest.fixture
def client():
    repository = OrderRepository()
    reference_app.order_repository = repository
    reference_app.order_service = OrderService(repository)
    return TestClient(reference_app.app)


def test_discount_rules_for_customer_types():
    assert calculate_discount(100, "vip") == 20
    assert calculate_discount(100, "member") == 10
    assert calculate_discount(100, "regular") == 0


def test_negative_discount_input_is_rejected():
    with pytest.raises(ValueError, match="non-negative"):
        calculate_discount(-1, "vip")


def test_order_total_uses_discount_calculation():
    assert calculate_order_total(100, "vip") == 80


def test_order_service_persists_order_and_returns_total():
    repository = OrderRepository()
    service = OrderService(repository)

    order = service.place_order("member", 100)

    assert order.total == 90
    assert service.find_order(order.order_id) == order


def test_create_order_api_returns_created_order(client):
    response = client.post(
        "/orders",
        json={"customer_type": "vip", "subtotal": 100},
    )

    assert response.status_code == 201
    assert response.json()["total"] == 80


def test_create_order_api_rejects_unknown_customer_type(client):
    response = client.post(
        "/orders",
        json={"customer_type": "guest", "subtotal": 100},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "unsupported customer type"


def test_get_order_api_returns_not_found_for_unknown_id(client):
    response = client.get("/orders/999")

    assert response.status_code == 404


def test_create_order_api_validates_negative_subtotal(client):
    response = client.post(
        "/orders",
        json={"customer_type": "regular", "subtotal": -1},
    )

    assert response.status_code == 422
