# LinkedIn Post Draft — Internship Task 29

Completing **Task 29** of my software engineering internship gave me hands-on practice walking through the full lifecycle of a production-like backend incident—from reproducing an HTTP 500 failure to shipping a verified fix and writing a formal post-incident review.

### What I Built & Investigated
I built **OrderFlow API**, a Python/Flask and SQLite order processing service with structured request logging (`request_id` and `incident_id` correlation), and recreated a realistic checkout incident:
- Orders omitting `promo_code` or passing `"SAVE10"` succeeded with `HTTP 201`.
- Orders sending `"promo_code": null` (common when frontend forms serialize empty inputs as JSON `null`) crashed with `HTTP 500` and an unhandled `AttributeError: 'NoneType' object has no attribute 'strip'`.

### How I Debugged It
1. **Structured Log Analysis:** Traced the exact failing `request_id` in `logs/incident.log`, comparing payload field-type telemetry (`has_promo_key=True`, `promo_type=NoneType`) and the stack trace.
2. **AI-Assisted Investigation:** Used AI to analyze the log excerpt and evaluate hypotheses, then verified the exact finding directly in the code—Python's `dict.get("promo_code", "")` only falls back to `""` when the key is missing, not when its value is `None`.
3. **5 Whys & Root Cause Analysis:** Separated symptoms from root cause and identified the missing input type validation and negative test coverage.
4. **Fix & Validation:** Added type-safe promo normalization and full request payload validation returning clean `400 Bad Request` errors for invalid types, verified live behavior, and wrote a 30-test `pytest` suite (functional, error-handling, and regression tests — all passing).
5. **Documentation:** Authored a structured Post-Incident Report, RCA, AI investigation log, and repository documentation.

### Key Takeaway
Happy-path tests aren't enough—explicit `null` values and unexpected JSON types are where real bugs hide. Pairing structured logging with disciplined verification turns debugging from guesswork into an engineering process.

#SoftwareEngineering #Python #Flask #Debugging #SRE #IncidentResponse #RootCauseAnalysis #Pytest #BackendDevelopment #InternshipLearning
