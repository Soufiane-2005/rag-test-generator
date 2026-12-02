"""Single-module reference application for the test-generation prototype."""

from dataclasses import dataclass
from itertools import count

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


def calculate_discount(subtotal: float, customer_type: str) -> float:
    if subtotal < 0:
        raise ValueError("subtotal must be non-negative")
    if customer_type == "vip":
        return subtotal * 0.20
    if customer_type == "member":
        return subtotal * 0.10
    return 0.0


def calculate_order_total(subtotal: float, customer_type: str) -> float:
    discount = calculate_discount(subtotal, customer_type)
    return round(subtotal - discount, 2)


@dataclass
class Order:
    order_id: int
    customer_type: str
    subtotal: float
    total: float


class OrderRepository:
    def __init__(self) -> None:
        self._orders: dict[int, Order] = {}
        self._ids = count(1)

    def save(self, customer_type: str, subtotal: float, total: float) -> Order:
        order = Order(next(self._ids), customer_type, subtotal, total)
        self._orders[order.order_id] = order
        return order

    def get(self, order_id: int) -> Order | None:
        return self._orders.get(order_id)


class OrderService:
    def __init__(self, repository: OrderRepository) -> None:
        self.repository = repository

    def place_order(self, customer_type: str, subtotal: float) -> Order:
        if customer_type not in {"regular", "member", "vip"}:
            raise ValueError("unsupported customer type")
        total = calculate_order_total(subtotal, customer_type)
        return self.repository.save(customer_type, subtotal, total)

    def find_order(self, order_id: int) -> Order | None:
        return self.repository.get(order_id)


class CreateOrderRequest(BaseModel):
    customer_type: str
    subtotal: float = Field(ge=0)


class OrderResponse(BaseModel):
    order_id: int
    customer_type: str
    subtotal: float
    total: float


order_repository = OrderRepository()
order_service = OrderService(order_repository)
app = FastAPI(title="Reference Order API")


@app.post("/orders", response_model=OrderResponse, status_code=201)
def create_order(payload: CreateOrderRequest) -> Order:
    try:
        return order_service.place_order(payload.customer_type, payload.subtotal)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(order_id: int) -> Order:
    order = order_service.find_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    return order
