"""API route definitions and input validation helpers for OrderFlow API."""

from datetime import datetime, timezone
import json
import logging
import sqlite3
import uuid
from flask import Blueprint, current_app, jsonify, request
from app.db import get_connection

api_bp = Blueprint("api", __name__)
logger = logging.getLogger("orderflow.routes")

TAX_RATE = 0.08
PROMO_DISCOUNTS = {
    "SAVE10": 0.10,
    "VIP20": 0.20,
}


def _normalize_promo_code(raw_promo: object) -> tuple[str | None, str | None]:
    """Validate and normalize an optional promo_code value.

    Returns (normalized_code, error_message).
    """
    if raw_promo is None:
        return None, None
    if not isinstance(raw_promo, str):
        return None, "promo_code must be a string or null"

    normalized = raw_promo.strip().upper()
    if not normalized:
        return None, None
    if normalized not in PROMO_DISCOUNTS:
        return None, f"Invalid promo code: {normalized}"
    return normalized, None


def _validate_order_payload(data: object) -> tuple[dict | None, str | None]:
    """Validate order creation JSON payload and return normalized fields."""
    if not isinstance(data, dict):
        return None, "Request body must be a valid JSON object"

    raw_email = data.get("customer_email")
    if not isinstance(raw_email, str) or "@" not in raw_email.strip():
        return None, "A valid customer_email is required"
    customer_email = raw_email.strip()

    items = data.get("items")
    if not isinstance(items, list) or len(items) == 0:
        return None, "items must be a non-empty list"

    normalized_items = []
    for item in items:
        if not isinstance(item, dict):
            return None, "Each item must be a JSON object"
        product_id = item.get("product_id")
        if not isinstance(product_id, str) or not product_id.strip():
            return None, "Each item must include a valid product_id"

        quantity = item.get("quantity", 1)
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            return None, "Item quantity must be a positive integer"

        normalized_items.append(
            {"product_id": product_id.strip(), "quantity": quantity}
        )

    promo_code, promo_err = _normalize_promo_code(data.get("promo_code"))
    if promo_err:
        return None, promo_err

    return {
        "customer_email": customer_email,
        "items": normalized_items,
        "promo_code": promo_code,
    }, None


@api_bp.get("/health")
def health_check():
    """Return service health and SQLite database connectivity status."""
    db_path = current_app.config["DATABASE_PATH"]
    try:
        with get_connection(db_path) as conn:
            conn.execute("SELECT 1").fetchone()
    except sqlite3.Error as exc:
        logger.critical("Health check database failure: error=%s", exc, exc_info=True)
        return (
            jsonify(
                {
                    "status": "unhealthy",
                    "service": current_app.config["APP_NAME"],
                    "environment": current_app.config["APP_ENV"],
                    "database": "disconnected",
                }
            ),
            503,
        )

    return jsonify(
        {
            "status": "healthy",
            "service": current_app.config["APP_NAME"],
            "environment": current_app.config["APP_ENV"],
            "database": "connected",
        }
    )


@api_bp.get("/api/products")
def list_products():
    """Return all available catalog products."""
    db_path = current_app.config["DATABASE_PATH"]
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, name, unit_price, stock FROM products ORDER BY id"
        ).fetchall()
    return jsonify({"products": [dict(row) for row in rows]})


@api_bp.post("/api/orders")
def create_order():
    """Validate payload, calculate pricing, persist order, and return invoice."""
    raw_data = request.get_json(silent=True)
    if raw_data is None:
        logger.warning("Order validation failed: missing or invalid JSON body")
        return jsonify({"error": "Request body must be valid JSON"}), 400

    if isinstance(raw_data, dict):
        logger.debug(
            "Processing order payload: customer_email=%s item_count=%s has_promo_key=%s promo_type=%s",
            raw_data.get("customer_email"),
            len(raw_data.get("items")) if isinstance(raw_data.get("items"), list) else type(raw_data.get("items")).__name__,
            "promo_code" in raw_data,
            type(raw_data.get("promo_code")).__name__,
        )

    validated, validation_err = _validate_order_payload(raw_data)
    if validation_err or validated is None:
        logger.warning("Order validation failed: reason=%s", validation_err)
        return jsonify({"error": validation_err}), 400

    customer_email = validated["customer_email"]
    items = validated["items"]
    promo_code = validated["promo_code"]
    discount_rate = PROMO_DISCOUNTS[promo_code] if promo_code else 0.0

    db_path = current_app.config["DATABASE_PATH"]
    line_items = []
    subtotal = 0.0

    with get_connection(db_path) as conn:
        for item in items:
            product = conn.execute(
                "SELECT id, name, unit_price, stock FROM products WHERE id = ?",
                (item["product_id"],),
            ).fetchone()
            if product is None:
                logger.warning("Order rejected: unknown product_id=%s", item["product_id"])
                return (
                    jsonify({"error": f"Unknown product: {item['product_id']}"}),
                    404,
                )
            quantity = item["quantity"]
            if quantity > product["stock"]:
                logger.warning(
                    "Order rejected: insufficient stock product_id=%s requested=%s available=%s",
                    product["id"],
                    quantity,
                    product["stock"],
                )
                return (
                    jsonify(
                        {
                            "error": f"Insufficient stock for {product['id']}: requested {quantity}, available {product['stock']}"
                        }
                    ),
                    400,
                )

            line_total = round(product["unit_price"] * quantity, 2)
            subtotal = round(subtotal + line_total, 2)
            line_items.append(
                {
                    "product_id": product["id"],
                    "name": product["name"],
                    "quantity": quantity,
                    "unit_price": product["unit_price"],
                    "line_total": line_total,
                }
            )

        discount_amount = round(subtotal * discount_rate, 2)
        taxable_amount = round(subtotal - discount_amount, 2)
        tax_amount = round(taxable_amount * TAX_RATE, 2)
        total_amount = round(taxable_amount + tax_amount, 2)
        order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
        created_at = datetime.now(timezone.utc).isoformat()

        conn.execute(
            """
            INSERT INTO orders (
                id, customer_email, items_json, subtotal,
                discount_amount, tax_amount, total_amount,
                promo_code, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                customer_email,
                json.dumps(line_items),
                subtotal,
                discount_amount,
                tax_amount,
                total_amount,
                promo_code,
                "confirmed",
                created_at,
            ),
        )
        conn.commit()
        logger.info(
            "Order confirmed: order_id=%s subtotal=%.2f discount=%.2f tax=%.2f total=%.2f promo_code=%s",
            order_id,
            subtotal,
            discount_amount,
            tax_amount,
            total_amount,
            promo_code or "NONE",
        )

    return (
        jsonify(
            {
                "order_id": order_id,
                "customer_email": customer_email,
                "items": line_items,
                "subtotal": subtotal,
                "discount_amount": discount_amount,
                "tax_amount": tax_amount,
                "total_amount": total_amount,
                "promo_code": promo_code,
                "status": "confirmed",
                "created_at": created_at,
            }
        ),
        201,
    )


@api_bp.get("/api/orders/<order_id>")
def get_order(order_id: str):
    """Fetch a persisted order by its order ID."""
    db_path = current_app.config["DATABASE_PATH"]
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
    if row is None:
        return jsonify({"error": f"Order {order_id} not found"}), 404

    order = dict(row)
    order["items"] = json.loads(order.pop("items_json"))
    return jsonify(order)
