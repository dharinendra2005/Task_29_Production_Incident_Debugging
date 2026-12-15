"""Functional, fix validation, and error-handling tests for OrderFlow API."""

import pytest


def test_health_endpoint_returns_healthy(client):
    """Verify /health reports healthy status and database connectivity."""
    resp = client.get("/health")
    assert resp.status_code == 200
    assert "X-Request-ID" in resp.headers
    data = resp.get_json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"


def test_list_products_returns_seeded_catalog(client):
    """Verify /api/products returns all four seeded products."""
    resp = client.get("/api/products")
    assert resp.status_code == 200
    products = resp.get_json()["products"]
    assert len(products) == 4
    assert products[0]["id"] == "PRD-101"


def test_create_order_without_promo_code(client):
    """Verify normal order creation without promo_code succeeds with 201."""
    resp = client.post(
        "/api/orders",
        json={
            "customer_email": "alice@example.com",
            "items": [{"product_id": "PRD-101", "quantity": 1}],
        },
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["order_id"].startswith("ORD-")
    assert data["subtotal"] == 79.99
    assert data["discount_amount"] == 0.0
    assert data["tax_amount"] == 6.4
    assert data["total_amount"] == 86.39


@pytest.mark.parametrize(
    "raw_promo,expected_code,expected_discount",
    [
        ("SAVE10", "SAVE10", 7.9),
        (" save10 ", "SAVE10", 7.9),
        ("vip20", "VIP20", 15.8),
        ("   ", None, 0.0),
        (None, None, 0.0),
    ],
)
def test_create_order_promo_normalization_cases(
    client, raw_promo, expected_code, expected_discount
):
    """Verify null, whitespace, and mixed-case promo_code values are handled cleanly."""
    resp = client.post(
        "/api/orders",
        json={
            "customer_email": "bob@example.com",
            "items": [{"product_id": "PRD-102", "quantity": 2}],
            "promo_code": raw_promo,
        },
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["promo_code"] == expected_code
    assert data["discount_amount"] == expected_discount


@pytest.mark.parametrize("bad_promo", [123, ["SAVE10"], {"code": "SAVE10"}, True])
def test_create_order_rejects_non_string_promo_code_with_400(client, bad_promo):
    """Verify non-string promo_code types return 400 Bad Request instead of 500."""
    resp = client.post(
        "/api/orders",
        json={
            "customer_email": "bob@example.com",
            "items": [{"product_id": "PRD-101", "quantity": 1}],
            "promo_code": bad_promo,
        },
    )
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "promo_code must be a string or null"


def test_create_order_rejects_invalid_promo_code(client):
    """Verify unknown promo codes return 400 Bad Request."""
    resp = client.post(
        "/api/orders",
        json={
            "customer_email": "charlie@example.com",
            "items": [{"product_id": "PRD-101", "quantity": 1}],
            "promo_code": "EXPIRED99",
        },
    )
    assert resp.status_code == 400
    assert "Invalid promo code: EXPIRED99" in resp.get_json()["error"]


@pytest.mark.parametrize(
    "payload,expected_fragment",
    [
        ({}, "customer_email"),
        ({"customer_email": "invalid-email", "items": [{"product_id": "PRD-101", "quantity": 1}]}, "customer_email"),
        ({"customer_email": "a@b.com", "items": []}, "non-empty list"),
        ({"customer_email": "a@b.com", "items": [{"product_id": "PRD-101", "quantity": 0}]}, "positive integer"),
        ({"customer_email": "a@b.com", "items": [{"product_id": "PRD-101", "quantity": True}]}, "positive integer"),
        ({"customer_email": "a@b.com", "items": [{"product_id": "PRD-103", "quantity": 999}]}, "Insufficient stock"),
    ],
)
def test_create_order_validation_errors(client, payload, expected_fragment):
    """Verify invalid order payloads return descriptive 400 validation errors."""
    resp = client.post("/api/orders", json=payload)
    assert resp.status_code == 400
    assert expected_fragment in resp.get_json()["error"]


def test_create_order_rejects_unknown_product_with_404(client):
    """Verify unknown product_id returns 404 Not Found."""
    resp = client.post(
        "/api/orders",
        json={
            "customer_email": "alice@example.com",
            "items": [{"product_id": "PRD-999", "quantity": 1}],
        },
    )
    assert resp.status_code == 404
    assert "Unknown product: PRD-999" in resp.get_json()["error"]


def test_create_order_rejects_invalid_json_body(client):
    """Verify non-JSON request body returns 400 Bad Request."""
    resp = client.post("/api/orders", data="not-json", content_type="application/json")
    assert resp.status_code == 400
    assert "valid JSON" in resp.get_json()["error"]


def test_health_check_returns_503_on_database_error(app, client, monkeypatch):
    """Verify /health returns 503 when SQLite connection fails."""
    import sqlite3

    def broken_conn(_path):
        raise sqlite3.OperationalError("simulated db outage")

    monkeypatch.setattr("app.routes.get_connection", broken_conn)
    resp = client.get("/health")
    assert resp.status_code == 503
    assert resp.get_json()["status"] == "unhealthy"
    assert resp.get_json()["database"] == "disconnected"


def test_unhandled_exception_returns_structured_500_with_incident_id(app, client, monkeypatch):
    """Verify unexpected internal exceptions are logged with incident_id and never silently swallowed."""
    app.config["TESTING"] = False

    def boom(_path):
        raise RuntimeError("simulated unexpected failure")

    monkeypatch.setattr("app.routes.get_connection", boom)
    resp = client.get("/api/products")
    assert resp.status_code == 500
    body = resp.get_json()
    assert body["error"] == "Internal Server Error"
    assert body["incident_id"].startswith("inc-")
    assert body["request_id"].startswith("req-")
