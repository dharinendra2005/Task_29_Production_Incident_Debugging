# Root Cause Analysis (RCA)

## 1. Incident Summary

- **Incident ID:** `inc-b9811598` (reproduced sample `request_id=req-bb010b5c`)
- **Service:** OrderFlow API (`POST /api/orders`)
- **Severity:** High (P2 – Customer checkout failure for requests with explicit `null` promo field)
- **Observed Timestamp:** `2026-12-15T22:33:55` (local reproduction environment)
- **Affected Component:** `create_order()` in [app/routes.py](../app/routes.py)

---

## 2. What Happened?

After introducing promotional code support (`SAVE10`, `VIP20`) in `POST /api/orders`, requests that included `"promo_code": null` in the JSON body crashed with an unhandled `AttributeError` and returned **HTTP 500 Internal Server Error**, preventing customers from completing checkout. Requests that omitted the `"promo_code"` key completely or supplied a valid string promo code continued to succeed with **HTTP 201 Created**.

---

## 3. When Did It Happen?

- **Code Introduction:** Commit `fe43d50` ("Introduce production-like incident") added `promo_code = data.get("promo_code", "").strip().upper()` to `app/routes.py`.
- **Reproduced Execution Window:** `2026-12-15T22:33:55` during automated reproduction (`scripts/reproduce_incident.py`), recorded in `logs/incident.log` lines 20–33 (`request_id=req-bb010b5c`, `incident_id=inc-b9811598`).

---

## 4. Which Component Was Affected?

- **Primary Component:** `app/routes.py` → `create_order()` (`POST /api/orders` handler, line 60).
- **Downstream Impact:** Orders submitted with `"promo_code": null` never reached SQLite persistence, leaving affected customers unable to place orders.
- **Unaffected Components:** `GET /health`, `GET /api/products`, `GET /api/orders/<order_id>`, and `POST /api/orders` requests omitting `promo_code` or providing a string promo code remained operational.

---

## 5. Symptoms vs. Root Cause

| Category | Description |
|---|---|
| **Symptoms** | - Clients receive `HTTP 500 Internal Server Error` with `{"error": "Internal Server Error", "incident_id": "inc-b9811598"}`.<br>- Checkout appears broken intermittently depending on client serialization.<br>- `CRITICAL` log entry with `AttributeError: 'NoneType' object has no attribute 'strip'`. |
| **Root Technical Cause** | `create_order()` assumed `data.get("promo_code", "")` always returns a `str`. In Python, `dict.get(key, default)` returns `None` when the key is present with value `None` (JSON `null`). Calling `.strip()` on `None` raises an unhandled `AttributeError`. |

---

## 6. Contributing Factors

1. **Misuse of `dict.get(key, default)` for Optional JSON Fields:** No `None`-coalescing or type validation before string method invocation.
2. **Lack of Request Schema / Type Validation:** The endpoint did not validate field types (`promo_code` as `str | None`, `customer_email` as non-empty `str`, `items` as non-empty `list`, `quantity` as positive `int`).
3. **Frontend/Client Serialization Mismatch:** Modern web forms commonly send `"promo_code": null` when an optional field is left blank, whereas early backend smoke tests omitted the key entirely.

---

## 7. User Impact

- Customers checking out from clients that serialize empty optional fields as JSON `null` experienced immediate checkout failures (`HTTP 500`).
- Orders could not be created or persisted for affected requests, leading to failed purchases and customer frustration.
- Operations/support saw `CRITICAL` alerts and unhandled exception stack traces in server logs.

---

## 8. Why Existing Checks Did Not Detect It Earlier

1. **Happy-Path Bias in Smoke Tests:** Initial manual checks tested only two payload shapes:
   - Omitting `promo_code` (`{"customer_email": ..., "items": [...]}`)
   - Providing a string (`{"promo_code": "SAVE10"}`)
2. **Missing Negative & Boundary Test Cases:** No automated tests existed for JSON `null` values (`"promo_code": null`), whitespace-only strings, non-string types (`123`), or invalid `quantity` values (`0`, `-1`).
3. **Health Check Scope:** `GET /health` only verified application liveliness and SQLite `SELECT 1`, not checkout edge-case behavior.

---

## 9. 5 Whys Analysis

1. **Why did `POST /api/orders` return HTTP 500 Internal Server Error?**  
   Because `create_order()` raised an unhandled `AttributeError: 'NoneType' object has no attribute 'strip'` at `app/routes.py:60`.
2. **Why did `.strip()` receive `None` instead of a string?**  
   Because `data.get("promo_code", "")` returned `None` when the JSON payload contained `"promo_code": null`.
3. **Why did `data.get("promo_code", "")` return `None` when a default of `""` was specified?**  
   Because Python's `dict.get(key, default)` only returns `default` if the key is *absent* from the dictionary; when the key exists with value `None`, `get()` returns `None`.
4. **Why was a `None` or non-string value allowed to reach `.strip()`?**  
   Because `create_order()` lacked input type validation and `None`-safe normalization for optional and required request fields.
5. **Why did this defect reach the main branch without being caught?**  
   Because there were no automated edge-case or regression tests exercising JSON `null` (`None`) payloads and invalid field types prior to integration.
