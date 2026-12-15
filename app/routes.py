"""API route definitions for OrderFlow API."""

from datetime import datetime, timezone
import json
import logging
import uuid
from flask import Blueprint, current_app, g, jsonify, request
from app.db import get_connection

api_bp = Blueprint("api", __name__)
logger = logging.getLogger("orderflow.routes")

TAX_RATE = 0.08
PROMO_DISCOUNTS = {
    "SAVE10": 0.10,
    "VIP20": 0.20,
}


@api_bp.get("/health")
def health_check():
    """Return service health and SQLite database connectivity status."""
    db_path = current_app.config["DATABASE_PATH"]
    with get_connection(db_path) as conn:
        conn.execute("SELECT 1").fetchone()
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
    """Create a customer order and return the calculated invoice."""
    data = request.get_json(silent=True) or {}
    customer_email = data.get("customer_email", "")
    items = data.get("items", [])
    logger.debug(
        "Processing order payload: customer_email=%s item_count=%s has_promo_key=%s promo_type=%s",
        customer_email,
        len(items) if isinstance(items, list) else type(items).__name__,
        "promo_code" in data,
        type(data.get("promo_code")).__name__,
    )
    promo_code = data.get("promo_code", "").strip().upper()

    if not customer_email or not items:
        logger.warning("Order validation failed: missing customer_email or items")
        return jsonify({"error": "customer_email and items are required"}), 400

    discount_rate = 0.0
    if promo_code:
        if promo_code not in PROMO_DISCOUNTS:
            logger.warning("Rejected order due to invalid promo_code=%s", promo_code)
            return jsonify({"error": f"Invalid promo code: {promo_code}"}), 400
        discount_rate = PROMO_DISCOUNTS[promo_code]

    db_path = current_app.config["DATABASE_PATH"]
    line_items = []
    subtotal = 0.0

    with get_connection(db_path) as conn:
        for item in items:
            product = conn.execute(
                "SELECT id, name, unit_price, stock FROM products WHERE id = ?",
                (item.get("product_id"),),
            ).fetchone()
            if product is None:
                logger.warning("Order rejected: unknown product_id=%s", item.get("product_id"))
                return (
                    jsonify({"error": f"Unknown product: {item.get('product_id')}"}),
                    404,
                )
            quantity = int(item.get("quantity", 1))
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
                promo_code or None,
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
                "promo_code": promo_code or None,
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
