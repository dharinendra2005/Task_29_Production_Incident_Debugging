"""Tests verifying incident reproduction mechanism and preserved incident evidence."""

from pathlib import Path
from app.routes import _normalize_promo_code

BASE_DIR = Path(__file__).resolve().parent.parent


def test_python_dict_get_returns_none_when_key_present_with_none():
    """Demonstrate the exact language behavior behind the original bug."""
    payload = {"promo_code": None}
    assert payload.get("promo_code", "") is None


def test_incident_payload_no_longer_crashes_with_500(client):
    """Re-send the exact payload that triggered inc-b9811598 and verify 201 Created."""
    incident_payload = {
        "customer_email": "dana@example.com",
        "items": [{"product_id": "PRD-103", "quantity": 1}],
        "promo_code": None,
    }
    resp = client.post("/api/orders", json=incident_payload)
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["promo_code"] is None
    assert body["discount_amount"] == 0.0
    assert body["subtotal"] == 329.0
    assert body["tax_amount"] == 26.32
    assert body["total_amount"] == 355.32
    assert body["status"] == "confirmed"


def test_normalize_promo_code_handles_none_safely():
    """Unit check that _normalize_promo_code treats None as no promo without raising."""
    code, err = _normalize_promo_code(None)
    assert code is None
    assert err is None


def test_preserved_incident_log_contains_original_failure_evidence():
    """Verify logs/incident.log preserves the genuine pre-fix failure record."""
    incident_log = BASE_DIR / "logs" / "incident.log"
    assert incident_log.exists()
    content = incident_log.read_text(encoding="utf-8")
    assert "CRITICAL" in content
    assert "AttributeError: 'NoneType' object has no attribute 'strip'" in content
    assert "status=500" in content
