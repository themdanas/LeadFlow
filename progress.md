# Project Progress

## Phase 1 — Baseline verified

The earlier progress entry listed a scoring engine, fixtures and three passing test suites. This checkout contained only a tracked README and local planning files. The requirements and decision files under `docs/` were empty, and the requirements filename was misspelled.

Restored [policy.py](policy.py), [test_policy.py](test_policy.py) and [cases.json](cases.json) from the earlier local LeadFlow workspace. The [requirements](docs/REQUIREMENTS.md) summarize the candidate brief. The [decision record](docs/DECISIONS.md) distinguishes implemented policy from proposed integrations.

## Verification

Run `.ldenv/bin/python -m unittest -v` from the repository root. All three test methods in one unittest class passed with Python 3.12.13.

- Ten synthetic cases check the tier and route given hand-labelled facts.
- The invariant test checks all 1,024 Boolean fact combinations for outbound suppression, review routing, booking prerequisites and timeout behaviour.
- The input validation test rejects a string supplied as a Boolean fact.

The policy returns a decision without sending a message or booking a meeting. These tests exercise local Python code. Message understanding, confidence calibration, storage, delivery and end-to-end accuracy remain unverified.

## Phase 2 — Data schemas and ingestion verified

Start the local API with `.ldenv/bin/python -m uvicorn app.main:app`. The two simulated webhook contracts are available at `/docs`.

| POST endpoint | Required JSON strings | Optional contact strings |
| --- | --- | --- |
| `/webhooks/instagram` | `message_id`, `text` | `sender_id` |
| `/webhooks/website` | `submission_id`, `message` | `email`, `phone` |

FastAPI validates each request with its Pydantic v2 source schema. IDs must be nonempty and whitespace-free. Message and contact strings are trimmed and must contain text when supplied. Omitted or null contacts remain null. Contact strings are unverified. Unknown fields and invalid values return HTTP 422.

A pure normalizer maps a valid payload into a `LeadInput` response (HTTP 200). Event IDs use the source and the exact upstream ID, for example `instagram:42`. This assumes each source assigns a unique ID per event and reuses it for retries. Replays currently return the same response for the same payload.

Ran `.ldenv/bin/python -m pytest -q test_policy.py tests/test_ingestion.py`. All 3 Phase 1 tests and 22 Phase 2 tests passed, including all 10 Phase 1 fixture subtests. Phase 2 tests exercised the pure normalizers and in-process HTTP routes with synthetic payloads. Starlette emitted one deprecation warning for its HTTPX test client backend.

With `.ldenv` active, run `pytest tests/test_ingestion.py -v` from the repository root. [pytest.ini](pytest.ini) adds the root to Python’s import path during testing so the pytest launcher can find `app`. Verified 22 ingestion tests and 25 tests overall with `pytest -q`. The HTTPX warning remains.

Phase 3 (persistence, identity matching and replay handling) is pending. See the [implementation plan](plan.md).
