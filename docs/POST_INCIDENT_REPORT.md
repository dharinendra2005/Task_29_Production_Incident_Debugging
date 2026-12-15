# Post-Incident Report — OrderFlow API Checkout HTTP 500 Incident

> **Environment Note:** This incident was reproduced in a local production-like environment (`OrderFlow API`, Flask + SQLite). All timestamps, `request_id` values, `incident_id` values, stack traces, and test outputs below come directly from actual local execution runs unless explicitly marked as *Simulated Production Context*.

---

## 1. Executive Summary

On `2026-12-15`, a promotional discount update in the **OrderFlow API** (`POST /api/orders`) introduced an unhandled `AttributeError` whenever a client submitted `"promo_code": null` in the JSON request body. While requests omitting `"promo_code"` or supplying a string promo code (`"SAVE10"`) succeeded with `HTTP 201 Created`, requests containing explicit JSON `null` crashed with `HTTP 500 Internal Server Error`.

Using structured application logs (`logs/incident.log`) and AI-assisted log triage, the root cause was traced to `app/routes.py` line 60 (`data.get("promo_code", "").strip().upper()`). A type-safe normalization helper (`_normalize_promo_code`) and full payload validator (`_validate_order_payload`) were implemented, verified against the live server (`logs/fixed_application.log`), and covered by a 30-test automated `pytest` suite (`30 passed`).

---

## 2. Incident Overview

| Field | Details |
|---|---|
| **Incident ID** | `inc-b9811598` (from reproduced `request_id=req-bb010b5c`) |
| **Service** | OrderFlow API (`POST /api/orders`) |
| **Incident Type** | Unhandled `AttributeError` causing HTTP 500 Internal Server Error |
| **Environment** | Local production-like environment (Python 3.14.3, Flask 3.1.3, SQLite) |
| **Status** | Resolved & Verified |

---

## 3. Incident Severity

- **Severity Level:** **High (SEV-2 / P2)**
- **Justification:** Core revenue-critical checkout endpoint (`POST /api/orders`) failed completely for any client serializing an empty optional promo field as `null`, blocking order placement without self-recovery. Service health (`GET /health`) and catalog reads (`GET /api/products`) remained operational.

---

## 4. Affected Components

- **Primary Component:** `create_order()` in [app/routes.py](../app/routes.py)
- **Supporting Components Observed:**
  - `app/main.py` — Global exception handler caught the unhandled exception and returned `HTTP 500` with `incident_id` and `request_id`.
  - `app/logger.py` — Emitted structured `CRITICAL` and `ERROR` logs with traceback.
- **Unaffected Components:** `GET /health`, `GET /api/products`, `GET /api/orders/<order_id>`.

---

## 5. Incident Timeline

*Actual local execution timestamps (UTC+05:30 local clock recorded in logs):*

| Timestamp | Source | Event |
|---|---|---|
| `2026-12-15T22:32:30` | Commit `fe43d50` | Promotional code feature introduced in `app/routes.py` containing `data.get("promo_code", "").strip().upper()`. |
| `2026-12-15T22:33:55` | `logs/incident.log` (`req-433ef7c0`) | Order without `promo_code` key succeeded (`HTTP 201`, `ORD-A55EE745`). |
| `2026-12-15T22:33:55` | `logs/incident.log` (`req-f813a866`) | Order with `promo_code="SAVE10"` succeeded (`HTTP 201`, `ORD-22360C41`). |
| `2026-12-15T22:33:55` | `logs/incident.log` (`req-d4082e8c`) | Order with invalid `promo_code="EXPIRED99"` properly returned `HTTP 400`. |
| `2026-12-15T22:33:55` | `logs/incident.log` (`req-bb010b5c`) | **Incident Triggered:** Order with `"promo_code": null` crashed with `CRITICAL` `AttributeError` (`incident_id=inc-b9811598`), returning `HTTP 500`. |
| `2026-12-15T22:34+` | Investigation (`c3562ab`, `2710583`) | AI-assisted log triage and RCA verified exact failing line and `dict.get()` behavior. |
| `2026-12-15T22:35:13` | `logs/fixed_application.log` (`req-ba5d7356`) | **Fix Verified:** Same `"promo_code": null` payload succeeded with `HTTP 201` (`ORD-6514E299`, total `$355.32`). |
| `2026-12-15T22:36+` | `pytest -v` | Full automated functional, error-handling, and regression suite passed (`30 passed`). |

*Simulated Production Context:* In a real e-commerce deployment, this typically occurs immediately after a frontend release begins sending `"promo_code": null` when the checkout coupon box is left blank, triggering automated `5xx` error-rate alerts within minutes.

---

## 6. Detection Method

- Detected via structured HTTP `500` responses (`{"error": "Internal Server Error", "incident_id": "inc-b9811598", "request_id": "req-bb010b5c"}`) and `CRITICAL` log entries in [logs/incident.log](../logs/incident.log) during reproduction via `scripts/reproduce_incident.py`.

---

## 7. Technical Investigation

1. Isolated the failing request ID (`req-bb010b5c`) from `logs/incident.log`.
2. Compared `DEBUG` metadata across healthy and failing requests:
   - Healthy (`req-433ef7c0`): `has_promo_key=False promo_type=NoneType` -> `HTTP 201`
   - Failing (`req-bb010b5c`): `has_promo_key=True promo_type=NoneType` -> `HTTP 500`
3. Examined the stack trace pointing to `app/routes.py` line 60 (`promo_code = data.get("promo_code", "").strip().upper()`).
4. Ruled out database outages and invalid-promo lookup errors using adjacent successful requests and `400` validation logs in the same second.
5. Full AI investigation transcript and hypothesis matrix are documented in [AI_INVESTIGATION.md](AI_INVESTIGATION.md).

---

## 8. Log Analysis

Key correlated lines from [logs/incident.log](../logs/incident.log):

```text
2026-12-15T22:33:55 | INFO     | request_id=req-bb010b5c | orderflow | Incoming request: method=POST path=/api/orders
2026-12-15T22:33:55 | DEBUG    | request_id=req-bb010b5c | orderflow.routes | Processing order payload: customer_email=dana@example.com item_count=1 has_promo_key=True promo_type=NoneType
2026-12-15T22:33:55 | CRITICAL | request_id=req-bb010b5c | orderflow | Unhandled server exception: incident_id=inc-b9811598 method=POST path=/api/orders error_type=AttributeError error='NoneType' object has no attribute 'strip'
...
  File "...\app\routes.py", line 60, in create_order
    promo_code = data.get("promo_code", "").strip().upper()
                 ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'NoneType' object has no attribute 'strip'
2026-12-15T22:33:55 | ERROR    | request_id=req-bb010b5c | orderflow | Request completed: method=POST path=/api/orders status=500 duration_ms=3.26
```

**Observation:** Structured request correlation (`request_id`) and `DEBUG` field-type telemetry pinpointed the exact distinction (`has_promo_key=True` with `NoneType`) in seconds.

---

## 9. Root Cause Analysis

- **Root Cause:** `create_order()` relied on `data.get("promo_code", "")` to return a `str`. Because Python's `dict.get(key, default)` returns the stored value (`None`) whenever `key` is present in the dictionary (even when its value is JSON `null`), calling `.strip()` on `None` raised `AttributeError`.
- **Secondary Gap:** No type or schema validation existed for `promo_code`, `customer_email`, `items`, `quantity`, or stock availability.
- See [ROOT_CAUSE_ANALYSIS.md](ROOT_CAUSE_ANALYSIS.md) for the full analysis.

---

## 10. 5 Whys Analysis

1. **Why did `POST /api/orders` fail with HTTP 500?**  
   `create_order()` raised an unhandled `AttributeError: 'NoneType' object has no attribute 'strip'`.
2. **Why was `.strip()` called on `None`?**  
   `data.get("promo_code", "")` returned `None` for payloads containing `"promo_code": null`.
3. **Why didn't the default `""` prevent `None`?**  
   `dict.get(key, default)` only uses `default` when `key` is missing, not when `key` maps to `None`.
4. **Why wasn't `None` or non-string input rejected or normalized safely?**  
   The endpoint lacked explicit type checking and `None`-safe normalization helpers.
5. **Why wasn't this caught before release?**  
   Happy-path smoke checks only tested omitted `promo_code` and string `promo_code`, with no automated edge-case or regression suite for `null` JSON fields.

---

## 11. User and Business Impact

- **User Impact (Simulated Production Context):** Customers checking out with an empty promo box serialized as `"promo_code": null` saw generic server failure errors and could not place orders.
- **Business Impact (Simulated Production Context):** Lost checkout conversions, elevated `5xx` error rates, and increased customer support tickets until patched.
- **Actual Observed Local Impact:** `POST /api/orders` failed deterministically (`HTTP 500`) for `"promo_code": null` while succeeding (`HTTP 201`) when `"promo_code"` was omitted.

---

## 12. Immediate Resolution

1. Preserved `logs/incident.log` for forensic analysis before modifying application code.
2. Verified whether omitting `promo_code` bypassed the crash (`req-433ef7c0`, `HTTP 201`), confirming the workaround/mitigation boundary while developing the code fix.

---

## 13. Permanent Fix

Implemented in [app/routes.py](../app/routes.py) (Commit `725ab65`):

1. Added `_normalize_promo_code(raw_promo)` to:
   - Return `(None, None)` cleanly when `raw_promo is None` or whitespace-only.
   - Return a clear `400 Bad Request` error when `raw_promo` is a non-string type (e.g., `123`, `true`, `[]`).
   - Strip, uppercase, and validate against `PROMO_DISCOUNTS`.
2. Added `_validate_order_payload(data)` to validate JSON object structure, `customer_email`, non-empty `items`, positive integer `quantity` (excluding `bool`), and sufficient product stock.
3. Improved `/health` database error handling to log `CRITICAL` and return `503 Service Unavailable` on `sqlite3.Error` instead of crashing.
4. Retained `app/main.py` global exception handler so genuine unexpected errors are never silently suppressed and always return a tracked `incident_id` + `request_id`.

---

## 14. Before-Fix vs After-Fix Comparison

| Aspect | Before Fix | After Fix |
|---|---|---|
| **Code (`app/routes.py`)** | `promo_code = data.get("promo_code", "").strip().upper()` | `_normalize_promo_code(data.get("promo_code"))` + `_validate_order_payload(raw_data)` |
| **Payload `"promo_code": null`** | `HTTP 500 Internal Server Error` (`AttributeError`) | `HTTP 201 Created` (`promo_code: null`, `discount_amount: 0.0`) |
| **Payload `"promo_code": 123`** | `HTTP 500 Internal Server Error` (`AttributeError`) | `HTTP 400 Bad Request` (`"promo_code must be a string or null"`) |
| **Payload `"promo_code": " save10 "`** | `HTTP 201 Created` (only if `str`) | `HTTP 201 Created` (`promo_code: "SAVE10"`, 10% discount applied) |
| **Logs** | `CRITICAL` traceback in `logs/incident.log` | Clean `INFO` confirmation in `logs/fixed_application.log` |

---

## 15. Testing and Validation Results

- **Live HTTP Verification (`scripts/reproduce_incident.py --log-file logs/fixed_application.log`):**
  - `GET /health` -> `200`
  - `GET /api/products` -> `200`
  - `POST /api/orders` (omitted promo) -> `201`
  - `POST /api/orders` (`"SAVE10"`) -> `201`
  - `POST /api/orders` (`"EXPIRED99"`) -> `400`
  - `POST /api/orders` (`"promo_code": null`) -> `201` (`ORD-6514E299`, total `355.32`)
- **Automated Test Suite (`pytest -v`):**
  - **30 passed, 0 failed** across `tests/test_incident.py`, `tests/test_fix.py`, and `tests/test_regression.py`.

---

## 16. Preventive Measures

1. **Centralized Input Validation (`_validate_order_payload`):** Reject malformed types (`int`, `bool`, `list`) with `400 Bad Request` before business logic runs.
2. **Automated Regression Tests (`tests/`):** Include explicit JSON `null`, whitespace, and type-mismatch test cases in CI before merging.
3. **Structured Request & Incident Logging (`app/logger.py`):** Maintain `request_id` and `incident_id` correlation on every log line and HTTP response header (`X-Request-ID`).
4. **Database Health Verification (`/health`):** Actively test `SELECT 1` and return `503` with `CRITICAL` logs on connectivity failure.
5. **Code Review Checklist Item:** Flag raw `dict.get(key, default).<method>()` chains on JSON payloads where `null` values are possible.

---

## 17. Lessons Learned

1. Never assume `dict.get(key, "")` guarantees a string when parsing JSON payloads—explicit `null` overrides defaults in Python.
2. Structured logs with `request_id` and field-type telemetry dramatically reduce mean time to resolution (MTTR).
3. AI-assisted log triage speeds up hypothesis generation, but every AI finding must be verified directly against source code and live execution.
4. Automated negative and boundary tests are essential; happy-path tests alone leave `null`/type edge cases exposed.

---

## 18. Conclusion

The OrderFlow API checkout incident (`inc-b9811598`) was fully reproduced, investigated using structured logs and AI-assisted analysis, traced to its root cause via 5 Whys, resolved cleanly with strict input validation, and verified with live HTTP execution and 30 passing automated tests. All preventive measures and forensic artifacts remain preserved in the repository for auditability.
