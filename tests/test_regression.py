"""Regression test suite ensuring existing order workflows remain intact."""


def test_multi_item_order_pricing_and_persistence_round_trip(client):
    """Verify multi-item order pricing math and GET /api/orders/<id> persistence."""
    create_resp = client.post(
        "/api/orders",
        json={
            "customer_email": "regression@example.com",
            "items": [
                {"product_id": "PRD-101", "quantity": 1},
                {"product_id": "PRD-104", "quantity": 2},
            ],
            "promo_code": "VIP20",
        },
        headers={"X-Request-ID": "req-reg-001"},
    )
    assert create_resp.status_code == 201
    assert create_resp.headers["X-Request-ID"] == "req-reg-001"
    created = create_resp.get_json()

    # Subtotal = 79.99 + 2 * 49.00 = 177.99
    # Discount (20%) = 35.60; Taxable = 142.39; Tax (8%) = 11.39; Total = 153.78
    assert created["subtotal"] == 177.99
    assert created["discount_amount"] == 35.6
    assert created["tax_amount"] == 11.39
    assert created["total_amount"] == 153.78
    assert created["promo_code"] == "VIP20"

    fetch_resp = client.get(f"/api/orders/{created['order_id']}")
    assert fetch_resp.status_code == 200
    fetched = fetch_resp.get_json()
    assert fetched["id"] == created["order_id"]
    assert fetched["customer_email"] == "regression@example.com"
    assert len(fetched["items"]) == 2
    assert fetched["total_amount"] == 153.78


def test_get_unknown_order_returns_404(client):
    """Verify requesting a missing order returns 404 Not Found."""
    resp = client.get("/api/orders/ORD-NOTFOUND")
    assert resp.status_code == 404
    assert "not found" in resp.get_json()["error"]


def test_null_promo_and_omitted_promo_produce_identical_totals(client):
    """Regression check: promo_code=None must behave identically to omitted promo_code."""
    omitted_resp = client.post(
        "/api/orders",
        json={
            "customer_email": "same1@example.com",
            "items": [{"product_id": "PRD-104", "quantity": 1}],
        },
    )
    null_resp = client.post(
        "/api/orders",
        json={
            "customer_email": "same2@example.com",
            "items": [{"product_id": "PRD-104", "quantity": 1}],
            "promo_code": None,
        },
    )
    assert omitted_resp.status_code == 201
    assert null_resp.status_code == 201

    omitted_data = omitted_resp.get_json()
    null_data = null_resp.get_json()
    assert omitted_data["subtotal"] == null_data["subtotal"]
    assert omitted_data["discount_amount"] == null_data["discount_amount"] == 0.0
    assert omitted_data["tax_amount"] == null_data["tax_amount"]
    assert omitted_data["total_amount"] == null_data["total_amount"]
    assert omitted_data["promo_code"] is None
    assert null_data["promo_code"] is None
