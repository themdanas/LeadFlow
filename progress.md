# Project Progress

## Phase 1 — Baseline verified

The earlier progress entry listed a scoring engine, fixtures and three passing test suites. This checkout contained only a tracked README and local planning files. The requirements and decision files under `docs/` were empty, and the requirements filename was misspelled.

Restored [policy.py](policy.py), [test_policy.py](tests/test_policy.py) and [cases.json](cases.json) from the earlier local LeadFlow workspace. The [requirements](docs/REQUIREMENTS.md) summarize the candidate brief. The [decision record](docs/DECISIONS.md) distinguishes implemented policy from proposed integrations.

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

## Phase 3 — Local persistence verified

Run `.ldenv/bin/python -m uvicorn app.main:app` from the repository root. Startup creates the ignored `leadflow.sqlite3` file. Use synthetic inputs only. Successful webhook responses retain the Phase 2 format. See [ADR-002](docs/DECISIONS.md) for matching assumptions and error responses.

### Reproduce the synthetic cross-channel workflow

Install updated dependencies with `.ldenv/bin/python -m pip install -r requirements.txt`. Start the local API as above using a fresh demo database. In another terminal at the repository root, run the following commands in order.

```bash
curl -fsS http://127.0.0.1:8000/webhooks/instagram -H 'Content-Type: application/json' -d '{"message_id":"a","sender_id":"demo-7","text":"Hello"}'
.ldenv/bin/python -m app.link_demo leadflow.sqlite3
curl -fsS http://127.0.0.1:8000/webhooks/website -H 'Content-Type: application/json' -d '{"submission_id":"b","email":"Demo@example.test","message":"Following up"}'
sqlite3 leadflow.sqlite3 'SELECT lead_id, event_id, kind, status FROM events JOIN actions USING (event_id);'
```

Expect two rows with the same lead ID and one pending action each. Repeat the sequence and expect unchanged rows. The local command simulates a verified pair. Skipping it creates separate leads that the helper will refuse to merge.

Ran `.ldenv/bin/pytest -q` with 31 passing tests and 10 passing subtests. Six new tests use temporary SQLite files and cover restart, known and unrelated identities, contact updates, conflicts, concurrent retries and rollback after a forced write failure. HTTP tests run in process. The Starlette HTTPX warning remains.

At the end of Phase 3, extraction actions were pending. No live integrations were exercised in that phase.

### Phase 3 identity refinement

US national and international phone formats now normalize to E.164. Invalid values return 422. Website-only contact updates still work. New contacts on Instagram-linked leads return 409. See [ADR-002](docs/DECISIONS.md) for the trust boundary and legacy database limitations.

Ran `.ldenv/bin/python -m pytest -q` with 42 passing tests and 10 passing subtests. The existing Starlette HTTPX deprecation warning remains. The new tests exercise formatted retries, distinct numbers, legacy replay conflicts, invalid input, international parsing, the local command, webhook ingestion, rejected verification claims and conflicts. Tests use in-process HTTP, a real local subprocess and temporary SQLite files. No live identity verification was performed. `.ldenv/bin/python -m pip check` found no broken requirements.

## Phase 4 — Groq extraction and qualification

Install `requirements.txt` in `.ldenv`. For a fresh setup copy `.env.example` to `.env` and set `GROQ_API_KEY` and optionally `GROQ_MODEL`. From the project root, load your local shell-compatible file and run these commands separately.

```bash
set -a; source .env; set +a
.ldenv/bin/python -m app.worker --smoke
.ldenv/bin/python -m app.worker --prompt v2
sqlite3 leadflow.sqlite3 'SELECT event_id, classification, points, confidence, reasoning FROM qualifications;'
```

The smoke command sends one synthetic message without writing to SQLite. The worker drains pending extraction actions. Use `--prompt v1` for baseline extraction on new events. V2 is the default. Only message text is sent, including any contacts written in that text. Use synthetic data only.

Verified 66 tests and 10 subtests with `.ldenv/bin/python -m pytest -q`. SDK tests use mocked HTTP. One existing Starlette HTTPX deprecation warning remains. Live Groq checks with `qwen/qwen3.8-27b` returned Warm (65) for the V2 CRM smoke message and Hot (100) for a separate V1 webhook in temporary SQLite. Replay processed zero additional jobs. The project database had zero pending actions. These two checks do not measure comparative accuracy.

See [ADR-003](docs/DECISIONS.md) for confidence, fallback and recovery limits.

## Phase 5 — Conversation lifecycle

The Phase 4 worker CLI now routes qualified events after extraction. Run the following from the project root to process existing qualifications and due timers without Groq, then inspect the history.

```bash
.ldenv/bin/python -m app.lifecycle
sqlite3 leadflow.sqlite3 'SELECT lead_id, event_id, classification, points, action, draft, due_at FROM lifecycle_steps ORDER BY rowid;'
```

For a synthetic lead with ID 1, use `.ldenv/bin/python -m app.lifecycle --booked 1` to confirm an active invitation or follow-up, or `.ldenv/bin/python -m app.lifecycle --handover 1` to assign human review. Substitute the actual lead ID. Webhooks cannot confirm bookings.

Ran `.ldenv/bin/python -m pytest -q` with 79 passing tests and 10 passing subtests. The existing Starlette HTTPX warning remains. The 13 new tests use synthetic messages, mocked qualification, temporary SQLite and a controlled clock. They cover replies, deadlines, safety, trusted confirmations, cancellation, replay and rollback. No messages or calendar invitations were sent. See [ADR-004](docs/DECISIONS.md) for assumptions.

## Phase 6 — Simulated delivery and failure handling

After the worker routes synthetic messages, run the following commands to advance timers, simulate one pass over eligible outreach and inspect outcomes.

```bash
.ldenv/bin/python -m app.lifecycle
.ldenv/bin/python -m app.delivery --mode success
sqlite3 leadflow.sqlite3 'SELECT lead_id, kind, attempt, outcome, reason, retry_at FROM masked_delivery_audit ORDER BY id;'
sqlite3 leadflow.sqlite3 'SELECT kind, attempts, reason, created_at FROM error_queue;'
```

For failure demos, choose `--mode transient` (first attempt fails) or `--mode persistent` (every attempt fails) on each pass. Repeat after one minute and then two more minutes if needed. For immediate verification run `.ldenv/bin/python -m pytest -q tests/test_delivery.py` with its controlled clock.

Full run with `.ldenv/bin/python -m pytest -q` passed 96 tests and 10 subtests, including 17 new delivery cases. Updated the Phase 5 timeout test to simulate delivery before waiting for a reply. Verified retry exhaustion, cancellation, safety checks, rolling cap, masked audit, rollback and concurrent workers using temporary SQLite. The existing Starlette HTTPX warning remains. No live messages or provider requests were made for Phase 6. See [ADR-005](docs/DECISIONS.md).

## Phase 7 — Paired evaluation verified

Collected 68 live Groq results on 34 synthetic messages using Qwen 3.8 27B. The provider rate-limited the first batch. Collection resumed from saved results with slower pacing. See [measured comparison](evaluation/report.md), [failure analysis](docs/EVALUATION.md) and [case traces](evaluation/results.json). Run `.ldenv/bin/python -m evaluation.run --out /tmp/leadflow-replay` for a credential-free replay with temporary SQLite, in-process HTTP and simulated delivery.

Both prompts matched 34 tiers and first routes, including 8 of 8 Hot leads. Each passed all three duplicate cases and matched 26 of 27 exact-value labels. V2 retained more useful evidence for manipulation attempts. These are synthetic agreement checks. They do not validate production accuracy or confidence calibration.

## Phase 8 — Local submission package verified

Checked the original candidate DOCX. Added the [README](README.md), workflow diagram, versioned [prompt and schema pack](docs/PROMPTS.md), [rubric](docs/SCORING.md), [PRD](docs/PRD.md), [reflection](docs/REFLECTION.md) and [3:37 narrated demo](docs/leadflow-demo.mp4) with [captions](docs/leadflow-demo.srt). Closed failure-handling gaps for exhausted extraction and failed intake in [ADR-006](docs/DECISIONS.md).

Installed the pinned requirements in a fresh Python 3.12 environment. Dependency checks passed. Ran the full suite in the project and from the extracted ZIP with 102 tests and 10 subtests passing. One Starlette HTTPX deprecation warning remains. Verified the offline replay, local document links and video decoding. The existing repository was anonymously accessible. The public deployment is recorded below.

## Public deployment

[Interactive demo](https://themdanas.github.io/LeadFlow/) · [Video](https://themdanas.github.io/LeadFlow/leadflow-demo.mp4) · [Source](https://github.com/themdanas/LeadFlow)

GitHub Pages serves the docs folder on main. The browser uses recorded synthetic extractions and a generated policy lookup. The Groq client and SQLite database stay local. Anonymous requests for HTML, CSS, JavaScript, data, WebVTT and MP4 returned 200 and matched local bytes. The suite passed 103 tests and 10 subtests with one existing deprecation warning. Tested scoring, opt-out, navigation and reset with a simulated DOM across all 68 case and prompt pairs. Visual browser verification was unavailable. The employer form has not been submitted.
