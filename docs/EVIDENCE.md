# Verification Evidence & Screenshot Checklist

This document preserves **genuine execution outputs** observed during Task 29 and provides a checklist for capturing optional GUI screenshots on Windows before final internship submission.

---

## 1. Evidence Checklist

| # | Evidence Item | Status | Location / Verification Method |
|---|---|---|---|
| 1 | Project folder structure | Verified | See directory tree in `README.md` (`Get-ChildItem` / `tree`) |
| 2 | Application running locally | Verified | `python run.py` + `GET /health` -> `200 OK` |
| 3 | Original bug reproduction | Verified | Terminal output below & `scripts/reproduce_incident.py` |
| 4 | Error logs (`logs/incident.log`) | Verified | Preserved verbatim in [logs/incident.log](../logs/incident.log) |
| 5 | AI investigation evidence | Verified | Documented in [docs/AI_INVESTIGATION.md](AI_INVESTIGATION.md) |
| 6 | Root cause analysis | Verified | Documented in [docs/ROOT_CAUSE_ANALYSIS.md](ROOT_CAUSE_ANALYSIS.md) |
| 7 | Fixed application output & logs | Verified | Terminal output below & [logs/fixed_application.log](../logs/fixed_application.log) |
| 8 | Passing test results (`pytest -v`) | Verified | `30 passed` recorded below |
| 9 | Git commit history | Verified | `git log --oneline` |
| 10 | GitHub repository | Pending manual push | Push to your public GitHub repository (see `README.md`) |

---

## 2. Genuine Terminal Output — Original Bug Reproduction (Pre-Fix)

Command executed at Commit `98bc9b3` (before fix):

```text
python scripts/reproduce_incident.py
```

Observed verbatim output for the incident trigger (Step 6):

```text
--- 5. Expected 400 Validation (Invalid Promo Code) ---
Request: POST http://127.0.0.1:5055/api/orders
Payload: {"customer_email": "charlie@example.com", "items": [{"product_id": "PRD-101", "quantity": 1}], "promo_code": "EXPIRED99"}
HTTP Status: 400
X-Request-ID: req-d4082e8c
Response JSON: {
  "error": "Invalid promo code: EXPIRED99"
}

--- 6. INCIDENT TRIGGER (Frontend sends promo_code: null) ---
Request: POST http://127.0.0.1:5055/api/orders
Payload: {"customer_email": "dana@example.com", "items": [{"product_id": "PRD-103", "quantity": 1}], "promo_code": null}
HTTP Status: 500
X-Request-ID: req-bb010b5c
Response JSON: {
  "error": "Internal Server Error",
  "incident_id": "inc-b9811598",
  "request_id": "req-bb010b5c"
}
```

---

## 3. Genuine Terminal Output — Post-Fix Verification

Command executed after applying fix in [app/routes.py](../app/routes.py):

```text
python scripts/reproduce_incident.py --log-file logs/fixed_application.log
```

Observed verbatim output for Step 6:

```text
--- 6. INCIDENT TRIGGER (Frontend sends promo_code: null) ---
Request: POST http://127.0.0.1:5055/api/orders
Payload: {"customer_email": "dana@example.com", "items": [{"product_id": "PRD-103", "quantity": 1}], "promo_code": null}
HTTP Status: 201
X-Request-ID: req-ba5d7356
Response JSON: {
  "created_at": "2026-12-15T17:05:13.722405+00:00",
  "customer_email": "dana@example.com",
  "discount_amount": 0.0,
  "items": [
    {
      "line_total": 329.0,
      "name": "27-Inch 4K IPS Monitor",
      "product_id": "PRD-103",
      "quantity": 1,
      "unit_price": 329.0
    }
  ],
  "order_id": "ORD-6514E299",
  "promo_code": null,
  "status": "confirmed",
  "subtotal": 329.0,
  "tax_amount": 26.32,
  "total_amount": 355.32
}
```

---

## 4. Genuine Terminal Output — Automated Test Suite (`pytest -v`)

```text
============================= test session starts =============================
platform win32 -- Python 3.14.3, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\ADMIN\AppData\Local\Programs\Python\Python314\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\ADMIN\Documents\Task_29_Production_Incident_Debugging
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.13.0
collecting ... collected 30 items
...
======================== 30 passed, 1 warning in 0.78s ========================
```

---

## 5. Manual Screenshot Capture Instructions (Windows)

Because automated terminal runs do not capture desktop window screenshots, capture genuine screenshots manually into `screenshots/` using `Win + Shift + S` (Snipping Tool):

1. `01_project_structure.png` — VS Code Explorer or PowerShell showing the folder structure.
2. `02_app_running.png` — Terminal running `python run.py` and `Invoke-RestMethod http://127.0.0.1:5000/health`.
3. `03_incident_reproduction.png` — Terminal output of `logs/incident.log` showing HTTP 500 `inc-b9811598` (`git checkout d32e026` temporarily if re-running live, then `git checkout main`).
4. `04_fixed_output.png` — Terminal output of `python scripts/reproduce_incident.py --log-file logs/fixed_application.log` showing HTTP 201.
5. `05_pytest_passing.png` — Terminal output of `pytest -v` showing `30 passed`.
6. `06_git_history.png` — Terminal output of `git log --oneline`.
7. `07_github_repo.png` — Browser view of the pushed public GitHub repository.
