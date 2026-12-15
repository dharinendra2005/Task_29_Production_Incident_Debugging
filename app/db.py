"""SQLite database initialization and seed helpers for OrderFlow API."""

import sqlite3
from pathlib import Path

SEED_PRODUCTS = [
    ("PRD-101", "Wireless Mechanical Keyboard", 79.99, 25),
    ("PRD-102", "Ergonomic USB-C Mouse", 39.50, 40),
    ("PRD-103", "27-Inch 4K IPS Monitor", 329.00, 12),
    ("PRD-104", "USB-C Multiport Hub", 49.00, 30),
]


def get_connection(db_path: str) -> sqlite3.Connection:
    """Open a SQLite connection with row dictionary access enabled."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str) -> None:
    """Create database tables and seed initial catalog records if empty."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                unit_price REAL NOT NULL,
                stock INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                customer_email TEXT NOT NULL,
                items_json TEXT NOT NULL,
                subtotal REAL NOT NULL,
                discount_amount REAL NOT NULL DEFAULT 0.0,
                tax_amount REAL NOT NULL,
                total_amount REAL NOT NULL,
                promo_code TEXT,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        existing = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if existing == 0:
            conn.executemany(
                "INSERT INTO products (id, name, unit_price, stock) VALUES (?, ?, ?, ?)",
                SEED_PRODUCTS,
            )
        conn.commit()
