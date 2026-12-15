"""Reproduce the production-like checkout incident against a live OrderFlow server.

Usage:
    # Mode 1: Start an isolated server automatically, run requests, and capture logs
    python scripts/reproduce_incident.py

    # Mode 2: Run against an already running `python run.py` server
    python scripts/reproduce_incident.py --url http://127.0.0.1:5000
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import requests

BASE_DIR = Path(__file__).resolve().parent.parent


def wait_for_health(base_url: str, timeout_s: float = 10.0) -> None:
    """Poll /health until the HTTP server is ready."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            resp = requests.get(f"{base_url}/health", timeout=1.0)
            if resp.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Server at {base_url} did not become ready within {timeout_s}s")


def send_and_print(label: str, method: str, url: str, payload: dict | None = None) -> int:
    """Execute an HTTP request and print structured evidence output."""
    print(f"\n--- {label} ---")
    if payload is not None:
        print(f"Request: {method} {url}")
        print(f"Payload: {json.dumps(payload)}")
        resp = requests.request(method, url, json=payload, timeout=5.0)
    else:
        print(f"Request: {method} {url}")
        resp = requests.request(method, url, timeout=5.0)

    print(f"HTTP Status: {resp.status_code}")
    print(f"X-Request-ID: {resp.headers.get('X-Request-ID', 'N/A')}")
    try:
        print(f"Response JSON: {json.dumps(resp.json(), indent=2)}")
    except ValueError:
        print(f"Response Text: {resp.text}")
    return resp.status_code


def run_scenario(base_url: str) -> None:
    """Execute normal requests followed by the incident-triggering payload."""
    send_and_print("1. Health Check", "GET", f"{base_url}/health")
    send_and_print("2. List Catalog Products", "GET", f"{base_url}/api/products")
    send_and_print(
        "3. Normal Order (promo_code omitted)",
        "POST",
        f"{base_url}/api/orders",
        {
            "customer_email": "alice@example.com",
            "items": [{"product_id": "PRD-101", "quantity": 1}],
        },
    )
    send_and_print(
        "4. Normal Order with Valid Promo Code (SAVE10)",
        "POST",
        f"{base_url}/api/orders",
        {
            "customer_email": "bob@example.com",
            "items": [{"product_id": "PRD-102", "quantity": 2}],
            "promo_code": "SAVE10",
        },
    )
    send_and_print(
        "5. Expected 400 Validation (Invalid Promo Code)",
        "POST",
        f"{base_url}/api/orders",
        {
            "customer_email": "charlie@example.com",
            "items": [{"product_id": "PRD-101", "quantity": 1}],
            "promo_code": "EXPIRED99",
        },
    )
    send_and_print(
        "6. INCIDENT TRIGGER (Frontend sends promo_code: null)",
        "POST",
        f"{base_url}/api/orders",
        {
            "customer_email": "dana@example.com",
            "items": [{"product_id": "PRD-103", "quantity": 1}],
            "promo_code": None,
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Reproduce OrderFlow checkout incident")
    parser.add_argument("--url", help="Target an already-running server URL")
    parser.add_argument(
        "--log-file",
        default=str(BASE_DIR / "logs" / "incident.log"),
        help="Log file path when running in standalone mode",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=5055,
        help="Port used in standalone mode (default: 5055)",
    )
    args = parser.parse_args()

    if args.url:
        wait_for_health(args.url)
        run_scenario(args.url.rstrip("/"))
        return 0

    log_path = Path(args.log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if log_path.exists():
        log_path.unlink()

    db_path = BASE_DIR / "data" / "repro_incident.db"
    if db_path.exists():
        db_path.unlink()

    env = os.environ.copy()
    env["APP_PORT"] = str(args.port)
    env["APP_HOST"] = "127.0.0.1"
    env["LOG_FILE"] = str(log_path)
    env["LOG_LEVEL"] = "DEBUG"
    env["DATABASE_PATH"] = str(db_path)

    server_proc = subprocess.Popen(
        [sys.executable, str(BASE_DIR / "run.py")],
        cwd=str(BASE_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        base_url = f"http://127.0.0.1:{args.port}"
        wait_for_health(base_url)
        run_scenario(base_url)
    finally:
        server_proc.terminate()
        try:
            server_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_proc.kill()
        if db_path.exists():
            db_path.unlink()

    print(f"\nCaptured application logs at: {log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
