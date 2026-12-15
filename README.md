# Task 29 – Debugging a Production-Like Incident (OrderFlow API)

## Task Objective

Demonstrate the complete software incident lifecycle in a reproducible Python/Flask application:
1. Recreate a realistic production-like incident returning `HTTP 500 Internal Server Error`.
2. Capture structured application logs with timestamps, severity levels, `request_id`, `incident_id`, and stack traces.
3. Use AI-assisted log triage alongside direct code verification to identify the root cause.
4. Implement a clean fix with input validation and proper error handling.
5. Verify the solution using automated functional, error-handling, and regression tests.
6. Document the incident through a Root Cause Analysis (RCA), 5 Whys, and Post-Incident Report.

---

## Project Overview

**OrderFlow API** is a lightweight order-processing backend service backed by SQLite. It exposes:
- `GET /health` — Service and database connectivity health check.
- `GET /api/products` — Lists seeded catalog items.
- `POST /api/orders` — Validates customer orders, applies optional promo codes (`SAVE10`, `VIP20`), calculates tax (`8%`), persists orders in SQLite, and returns an invoice.
- `GET /api/orders/<order_id>` — Retrieves a persisted order by ID.

---

## Technologies Used

- **Language:** Python 3.14
- **Web Framework:** Flask 3.1.3
- **Database:** SQLite (Python standard library `sqlite3`)
- **Configuration:** `python-dotenv` 1.2.4
- **HTTP Client (Reproduction Script):** `requests` 2.34.2
- **Testing:** `pytest` 9.2.0
- **Version Control:** Git

---

## Project Folder Structure

```text
Task_29_Production_Incident_Debugging/
├── app/
│   ├── __init__.py          # Package export for create_app()
│   ├── config.py            # Environment-based Config dataclass
│   ├── db.py                # SQLite schema & catalog seed helpers
│   ├── logger.py            # Structured logging with request_id correlation
│   ├── main.py              # Flask app factory, request hooks, global 500 handler
│   └── routes.py            # API endpoints & order payload validation
├── docs/
│   ├── AI_INVESTIGATION.md      # AI prompt, log excerpt, hypotheses & verification
│   ├── EVIDENCE.md              # Verbatim outputs & screenshot checklist
│   ├── LINKEDIN_POST.md         # Internship completion post draft
│   ├── POST_INCIDENT_REPORT.md  # Full 18-section post-incident report
│   └── ROOT_CAUSE_ANALYSIS.md   # Detailed RCA & 5 Whys analysis
├── logs/
│   ├── incident.log             # Preserved pre-fix failure logs (HTTP 500)
│   └── fixed_application.log    # Post-fix verified logs (HTTP 201)
├── screenshots/                 # Directory for manual reviewer screenshots
├── scripts/
│   └── reproduce_incident.py    # Live HTTP scenario runner
├── tests/
│   ├── conftest.py              # Isolated pytest app & client fixtures
│   ├── test_fix.py              # Functional, normalization & error-handling tests
│   ├── test_incident.py         # Bug mechanism & preserved incident log tests
│   └── test_regression.py       # Pricing & persistence regression tests
├── .env.example                 # Safe placeholder environment configuration
├── .gitignore                   # Excludes .env, caches, venv, and runtime DBs
├── pytest.ini                   # Pytest rootpath & testpaths configuration
├── requirements.txt             # Pinned Python dependencies
├── run.py                       # Local server entry point
└── README.md                    # Project documentation
```

---

## Incident Scenario

### Original Bug and Symptoms

After adding promotional code support to `POST /api/orders`, normal orders omitting `"promo_code"` or supplying `"promo_code": "SAVE10"` succeeded with `HTTP 201 Created`, and unknown promo codes returned `HTTP 400 Bad Request`.

However, when a client (such as a web checkout form with an empty optional promo input) sent `"promo_code": null` in JSON:
- **Expected Behavior:** The API treats `"promo_code": null` as no promo code applied and creates the order (`HTTP 201 Created`).
- **Actual Faulty Behavior:** The API crashed with `AttributeError: 'NoneType' object has no attribute 'strip'` and returned `HTTP 500 Internal Server Error` (`incident_id=inc-b9811598`, `request_id=req-bb010b5c`), blocking customer checkout.

---

## Installation & Configuration

### 1. Clone and Enter Project Folder

```powershell
git clone https://github.com/dharinendra2005/Task_29_Production_Incident_Debugging.git
cd Task_29_Production_Incident_Debugging
```

### 2. Create Virtual Environment & Install Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` (`.env` is gitignored and must never be committed):

```powershell
Copy-Item .env.example .env
```

Default placeholder configuration in `.env.example`:
- `APP_HOST=127.0.0.1`
- `APP_PORT=5000`
- `LOG_LEVEL=INFO`
- `LOG_FILE=logs/app.log`
- `DATABASE_PATH=data/orderflow.db`

---

## How to Run the Application

Start the Flask server locally:

```powershell
python run.py
```

Verify health in a second terminal:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:5000/health
```

---

## How to Reproduce the Incident

The preserved original failure logs are in [logs/incident.log](logs/incident.log).

To execute the live reproduction script against the current (fixed) codebase:

```powershell
python scripts/reproduce_incident.py --log-file logs/app.log
```

To reproduce the **original pre-fix HTTP 500 failure** directly from Git history:

```powershell
git checkout d32e026
python scripts/reproduce_incident.py --log-file logs/repro_check.log
git checkout main
```

Or run against a manually started server (`python run.py` in Terminal 1, then in Terminal 2):

```powershell
python scripts/reproduce_incident.py --url http://127.0.0.1:5000
```

---

## How to View Logs

View the preserved original incident log or post-fix verification log:

```powershell
Get-Content logs/incident.log
Get-Content logs/fixed_application.log
```

Every log entry follows:
```text
<ISO-Timestamp> | <LEVEL> | request_id=<id> | <logger> | <message>
```

---

## How AI Was Used

AI assisted the triage phase by analyzing [logs/incident.log](logs/incident.log) alongside `app/routes.py` to:
1. Correlate `request_id=req-bb010b5c` (`has_promo_key=True`, `promo_type=NoneType`) with the `CRITICAL` `AttributeError`.
2. Rule out database connectivity issues and promo lookup `KeyError`s using adjacent requests.
3. Pinpoint why `data.get("promo_code", "")` returns `None` when JSON `"promo_code": null` is sent.

All AI observations were independently verified against `app/routes.py` and live execution. See [docs/AI_INVESTIGATION.md](docs/AI_INVESTIGATION.md).

---

## Root Cause

In `app/routes.py`, `create_order()` originally executed:

```python
promo_code = data.get("promo_code", "").strip().upper()
```

In Python, `dict.get(key, default)` only returns `default` when `key` is **absent**. When JSON contains `"promo_code": null`, the key is present with value `None`, so `data.get("promo_code", "")` returns `None` and `.strip()` raises an unhandled `AttributeError`. See [docs/ROOT_CAUSE_ANALYSIS.md](docs/ROOT_CAUSE_ANALYSIS.md).

---

## Fix Implemented

In [app/routes.py](app/routes.py):
1. Added `_normalize_promo_code()` to handle `None` and whitespace cleanly as no promo code, and reject non-string types (e.g., `123`, `true`, `[]`) with `HTTP 400 Bad Request`.
2. Added `_validate_order_payload()` to validate JSON object structure, `customer_email`, non-empty `items`, positive integer `quantity` (excluding `bool`), and available stock.
3. Added SQLite error handling to `/health` (`HTTP 503` + `CRITICAL` log on DB failure).
4. Kept the global exception handler in [app/main.py](app/main.py) so unexpected errors are always logged with stack traces and `incident_id` rather than suppressed.

---

## How to Run Tests

Run the complete automated test suite:

```powershell
pytest -v
```

Latest verified result: **30 passed** across:
- `tests/test_incident.py` (4 tests — bug mechanism, incident payload fix, preserved `incident.log` evidence)
- `tests/test_fix.py` (23 tests — health check, catalog, promo normalization, type/input validation, 400/404/503/500 error handling)
- `tests/test_regression.py` (3 tests — multi-item pricing math, order persistence round-trip, null vs omitted promo parity)

---

## Before-Fix vs. After-Fix Results

| Test Case (`POST /api/orders`) | Before Fix | After Fix |
|---|---|---|
| Omitted `promo_code` | `201 Created` | `201 Created` |
| Valid `promo_code: "SAVE10"` | `201 Created` | `201 Created` |
| Invalid `promo_code: "EXPIRED99"` | `400 Bad Request` | `400 Bad Request` |
| Explicit `promo_code: null` | **`500 Internal Server Error`** (`AttributeError`) | **`201 Created`** (`promo_code: null`) |
| Non-string `promo_code: 123` | **`500 Internal Server Error`** (`AttributeError`) | **`400 Bad Request`** (Validation error) |

---

## Documentation & Deliverables

- Post-Incident Report: [docs/POST_INCIDENT_REPORT.md](docs/POST_INCIDENT_REPORT.md)
- Root Cause Analysis: [docs/ROOT_CAUSE_ANALYSIS.md](docs/ROOT_CAUSE_ANALYSIS.md)
- AI Investigation Log: [docs/AI_INVESTIGATION.md](docs/AI_INVESTIGATION.md)
- Evidence & Screenshot Checklist: [docs/EVIDENCE.md](docs/EVIDENCE.md)
- LinkedIn Post Draft: [docs/LINKEDIN_POST.md](docs/LINKEDIN_POST.md)

---

## Publishing to GitHub

Repository URL: https://github.com/dharinendra2005/Task_29_Production_Incident_Debugging

```powershell
git remote add origin https://github.com/dharinendra2005/Task_29_Production_Incident_Debugging.git
git push -u origin main
```

---

## What I Learned

- Python's `dict.get(key, default)` does not guard against keys explicitly set to `None` (`null` in JSON).
- Happy-path testing misses serialization mismatches between frontend clients and backend APIs.
- Structured logging with `request_id` and `incident_id` correlation turns opaque `500` errors into fast, deterministic root-cause investigations.
- AI speeds up log triage and hypothesis generation, while disciplined verification against source code and automated regression tests guarantees reliability.
