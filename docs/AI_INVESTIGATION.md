# AI-Assisted Incident Investigation

## 1. Investigation Context

During incident reproduction of the **OrderFlow API**, `POST /api/orders` began returning **HTTP 500 Internal Server Error** for certain checkout payloads while continuing to return **HTTP 201 Created** for other order requests. Rather than guessing at the cause, the on-call engineer supplied the structured application logs (`logs/incident.log`) and relevant source context to an AI engineering assistant to accelerate triage, form testable hypotheses, and verify the exact failure mechanism against the codebase.

---

## 2. Investigation Prompt Supplied to AI

```text
You are a Senior SRE and Python/Flask Production Support Engineer.
Our OrderFlow API is intermittently returning HTTP 500 Internal Server Error on POST /api/orders.
Normal orders and orders with promo_code="SAVE10" succeed with HTTP 201, and invalid promo codes return HTTP 400.
Analyze the attached excerpt from logs/incident.log and app/routes.py:
1. Identify the exact failing request and trace its execution flow.
2. List plausible causes and explain how to verify each against the code.
3. Distinguish symptoms from the underlying root cause.
4. Recommend a safe fix that validates bad input instead of suppressing errors.
```

---

## 3. Application Logs Supplied for Analysis

The following verbatim excerpt was extracted from [logs/incident.log](../logs/incident.log) (lines 8–33):

```text
2026-12-15T22:33:55 | INFO     | request_id=req-433ef7c0 | orderflow | Incoming request: method=POST path=/api/orders
2026-12-15T22:33:55 | DEBUG    | request_id=req-433ef7c0 | orderflow.routes | Processing order payload: customer_email=alice@example.com item_count=1 has_promo_key=False promo_type=NoneType
2026-12-15T22:33:55 | INFO     | request_id=req-433ef7c0 | orderflow.routes | Order confirmed: order_id=ORD-A55EE745 subtotal=79.99 discount=0.00 tax=6.40 total=86.39 promo_code=NONE
2026-12-15T22:33:55 | INFO     | request_id=req-433ef7c0 | orderflow | Request completed: method=POST path=/api/orders status=201 duration_ms=6.16
2026-12-15T22:33:55 | INFO     | request_id=req-f813a866 | orderflow | Incoming request: method=POST path=/api/orders
2026-12-15T22:33:55 | DEBUG    | request_id=req-f813a866 | orderflow.routes | Processing order payload: customer_email=bob@example.com item_count=1 has_promo_key=True promo_type=str
2026-12-15T22:33:55 | INFO     | request_id=req-f813a866 | orderflow.routes | Order confirmed: order_id=ORD-22360C41 subtotal=79.00 discount=7.90 tax=5.69 total=76.79 promo_code=SAVE10
2026-12-15T22:33:55 | INFO     | request_id=req-f813a866 | orderflow | Request completed: method=POST path=/api/orders status=201 duration_ms=5.57
2026-12-15T22:33:55 | INFO     | request_id=req-d4082e8c | orderflow | Incoming request: method=POST path=/api/orders
2026-12-15T22:33:55 | DEBUG    | request_id=req-d4082e8c | orderflow.routes | Processing order payload: customer_email=charlie@example.com item_count=1 has_promo_key=True promo_type=str
2026-12-15T22:33:55 | WARNING  | request_id=req-d4082e8c | orderflow.routes | Rejected order due to invalid promo_code=EXPIRED99
2026-12-15T22:33:55 | WARNING  | request_id=req-d4082e8c | orderflow | Request completed: method=POST path=/api/orders status=400 duration_ms=0.47
2026-12-15T22:33:55 | INFO     | request_id=req-bb010b5c | orderflow | Incoming request: method=POST path=/api/orders
2026-12-15T22:33:55 | DEBUG    | request_id=req-bb010b5c | orderflow.routes | Processing order payload: customer_email=dana@example.com item_count=1 has_promo_key=True promo_type=NoneType
2026-12-15T22:33:55 | CRITICAL | request_id=req-bb010b5c | orderflow | Unhandled server exception: incident_id=inc-b9811598 method=POST path=/api/orders error_type=AttributeError error='NoneType' object has no attribute 'strip'
Traceback (most recent call last):
  File "C:\Users\ADMIN\AppData\Local\Programs\Python\Python314\Lib\site-packages\flask\app.py", line 917, in full_dispatch_request
    rv = self.dispatch_request()
  File "C:\Users\ADMIN\AppData\Local\Programs\Python\Python314\Lib\site-packages\flask\app.py", line 902, in dispatch_request
    return self.ensure_sync(self.view_functions[rule.endpoint])(**view_args)  # type: ignore[no-any-return]
           ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^
  File "C:\Users\ADMIN\Documents\Task_29_Production_Incident_Debugging\app\routes.py", line 60, in create_order
    promo_code = data.get("promo_code", "").strip().upper()
                 ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'NoneType' object has no attribute 'strip'
2026-12-15T22:33:55 | ERROR    | request_id=req-bb010b5c | orderflow | Request completed: method=POST path=/api/orders status=500 duration_ms=3.26
```

---

## 4. AI-Generated Observations

1. **Request Correlation (`request_id=req-bb010b5c`, `incident_id=inc-b9811598`)**:
   - Requests `req-433ef7c0`, `req-f813a866`, and `req-d4082e8c` all completed normally (`201`, `201`, and `400`).
   - Only `req-bb010b5c` crashed with `CRITICAL` and returned `status=500` in `3.26 ms`.
2. **Payload Contrast in DEBUG Logs**:
   - Working order without promo (`req-433ef7c0`): `has_promo_key=False promo_type=NoneType`.
   - Working order with promo (`req-f813a866`): `has_promo_key=True promo_type=str`.
   - Failing order (`req-bb010b5c`): `has_promo_key=True promo_type=NoneType`.
3. **Exact Crash Point**:
   - The traceback points directly to `app/routes.py`, line 60 inside `create_order`:
     `promo_code = data.get("promo_code", "").strip().upper()`
   - Exception: `AttributeError: 'NoneType' object has no attribute 'strip'`.
4. **Python `dict.get()` Semantics**:
   - `data.get("promo_code", "")` returns the fallback `""` **only** when `"promo_code"` is absent from `data`.
   - When a client explicitly sends JSON `"promo_code": null`, the key `"promo_code"` exists in `data` with value `None`. Therefore `data.get("promo_code", "")` returns `None`, and calling `.strip()` on `None` raises `AttributeError`.

---

## 5. Possible Causes Evaluated

| Hypothesis | Likelihood | Verification Against Code & Logs | Outcome |
|---|---|---|---|
| **H1:** Database connection or SQLite lock failure during order insert | Low | Health check (`req-6d2387be`) and prior inserts (`req-433ef7c0`, `req-f813a866`) succeeded immediately before `req-bb010b5c`; crash occurs at line 60 before opening SQLite connection. | **Ruled out** |
| **H2:** Unknown/expired promo code causes lookup KeyError | Low | `req-d4082e8c` sent `EXPIRED99` and was cleanly rejected with `400 Bad Request` via `if promo_code not in PROMO_DISCOUNTS`. | **Ruled out** |
| **H3:** Explicit JSON `null` (`None`) for optional `promo_code` defeats `dict.get(key, "")` default | **Confirmed** | Log line 21 confirms `has_promo_key=True promo_type=NoneType`; traceback line 30 confirms `data.get("promo_code", "").strip()` failed with `AttributeError`. | **Confirmed root cause** |
| **H4:** Broader missing type/schema validation on other fields (`promo_code: 123`, invalid `items` types, non-positive `quantity`) | Secondary risk | Inspecting `app/routes.py` lines 51–89 shows no `isinstance` checks for `promo_code`, `customer_email`, `items`, or `quantity <= 0`. | **Confirmed contributing gap** |

---

## 6. Verification Steps Performed Against Code

1. Inspected `app/routes.py` line 60 and confirmed `promo_code = data.get("promo_code", "").strip().upper()` has no `None` check or type check before `.strip()`.
2. Compared `req-433ef7c0` (`has_promo_key=False`) vs `req-bb010b5c` (`has_promo_key=True, promo_type=NoneType`) in `logs/incident.log`.
3. Re-executed `python scripts/reproduce_incident.py` and verified deterministic reproduction of HTTP `500` with `incident_id` and `AttributeError` whenever `"promo_code": null` is submitted.
4. Verified that non-string types such as `"promo_code": 123` would similarly crash with `AttributeError: 'int' object has no attribute 'strip'`, confirming a broader input-validation gap on the endpoint.

---

## 7. Initial Assumptions vs. Confirmed Findings

| Aspect | Initial Assumption | Confirmed Finding |
|---|---|---|
| **Failure Location** | Suspected database insert or promo discount lookup logic | Crash happens during early request payload normalization (`app/routes.py:60`) before any discount calculation or DB query runs |
| **`dict.get("promo_code", "")` Behavior** | Assumed the `""` default guarantees a string whenever `promo_code` is empty/null | `dict.get(key, default)` only returns `default` when `key` is missing; JSON `null` sets the key to `None`, bypassing the default |
| **Scope of Input Validation** | Assumed `if not customer_email or not items:` was enough | Missing explicit type checking (`str` vs `None`/numeric) and missing `quantity`/`items` schema checks allow unhandled exceptions (`500`) instead of `400 Bad Request` |
