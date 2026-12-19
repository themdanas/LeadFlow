# LeadFlow

LeadFlow turns synthetic Instagram messages and website forms into an explained qualification and a recorded next step for a technology-services team. The model proposes evidence. Python owns scoring, transitions and permission to send.

[Demo video](docs/leadflow-demo.mp4) · [Captions](docs/leadflow-demo.srt) · [Evaluation](evaluation/report.md) · [Failure analysis](docs/EVALUATION.md) · [Product brief](docs/PRD.md) · [Rubric](docs/SCORING.md) · [Prompt pack](docs/PROMPTS.md) · [Reflection](docs/REFLECTION.md)

## Reference run

Both prompts matched the first route and tier on 34 of 34 synthetic leads, including all 8 Hot leads. Each matched 26 of 27 selected field values. V2 is the default because it captured better evidence for instruction overrides. The small synthetic set cannot predict production accuracy. The 3-minute 37-second narrated demo replays actual recorded responses through local code.

## Run locally

Use Python 3.12 with SQLite 3.35+ on macOS or Linux. Start at the repository root. Use synthetic data only.

```bash
python3.12 -m venv .ldenv
.ldenv/bin/python -m pip install -r requirements.txt
.ldenv/bin/python -m pytest -q
.ldenv/bin/python -m evaluation.run --out /tmp/leadflow-replay
```

The last command needs no API key. It revalidates saved Groq responses and runs the HTTP, SQLite, policy, lifecycle and simulated delivery paths in temporary databases. Open `/tmp/leadflow-replay/report.md` or inspect `results.json` in that folder. The [committed report](evaluation/report.md) and [case traces](evaluation/results.json) use the [same captures](evaluation/live.json).

### Try a new message

Copy `.env.example` to `.env` on first setup and fill in your own Groq key. Use the model in [the evaluation notes](docs/EVALUATION.md) for comparability. The live client sends message text to Groq, including any details typed in it. Do not commit your key.

```bash
.ldenv/bin/python -m uvicorn app.main:app
```

In a second terminal in the same directory, run the following with your own shell-compatible environment file.

```bash
set -a; source .env; set +a
curl -fsS http://127.0.0.1:8000/webhooks/website -H 'Content-Type: application/json' -d '{"submission_id":"demo-a","email":"demo@example.test","message":"I own Cedar Bikes in Pune. We need a CRM integration within ten days. Budget INR 90000. Can we schedule a call?"}'
curl -fsS http://127.0.0.1:8000/webhooks/instagram -H 'Content-Type: application/json' -d '{"message_id":"demo-b","sender_id":"visitor-b","text":"Can we set up a call?"}'
.ldenv/bin/python -m app.worker
.ldenv/bin/python -m app.delivery --mode success
sqlite3 leadflow.sqlite3 'SELECT lead_id, classification, points, action, draft FROM lifecycle_steps;'
sqlite3 leadflow.sqlite3 'SELECT * FROM masked_delivery_audit;'
```

The worker drains extraction then routes messages. Run `.ldenv/bin/python -m app.lifecycle` to advance due timers, then the delivery command again. There is no background scheduler. Confirm a simulated booking with `--booked 1` or assign review with `--handover 1` on the lifecycle command, replacing 1 with an actual lead ID. See [progress](progress.md) for cross-channel linking and failure demos. Nothing connects to Instagram, a calendar or a messaging provider.

### Collect fresh evaluation data

This consumes API quota. In the configured shell, use a new file to preserve the reference run. Append `--resume` to continue a partial capture with identical inputs. Each prompt gets 34 requests before repairs or throttling.

```bash
GROQ_MODEL=qwen/qwen3.8-27b .ldenv/bin/python -m evaluation.capture --output /tmp/leadflow-new.json
.ldenv/bin/python -m evaluation.run --input /tmp/leadflow-new.json --out /tmp/leadflow-new
```

## Workflow

```mermaid
flowchart TD
    IG[Instagram] --> API[FastAPI and Pydantic]
    WEB[Website] --> API
    API --> DB[(SQLite CRM and event history)]
    DB --> Q[Pending extraction]
    DB -->|Write failure| Retry[Rollback and retry same event ID]
    Retry -->|Exhausted| Fail[Masked failure key and HTTP 503]
    Retry --> API
    Q --> L[Groq quoted evidence]
    L --> V{Valid response?}
    V -->|Repair once| L
    V -->|Exhausted| H[Human review]
    V -->|Valid| P[Deterministic policy]
    P -->|Sensitive or uncertain| H
    P -->|Opt out| X[Suppress]
    P -->|Incomplete intent| C[Ask up to two questions]
    C -->|Reply or deadline| P
    P -->|Hot| B[Meet or Teams invitation]
    P -->|Warm| W[Schedule follow-up]
    P -->|Cold| Park[Park]
    C & B & W --> G{Safety and cap}
    G -->|Blocked| A[Audit]
    G -->|Approved| S[Simulated delivery]
    S -->|Success| A
    S -->|Retry due| G
    S -->|Exhausted| E[Error queue]
    A & H & E --> DB
```

## Why these choices

FastAPI and Pydantic share validation between webhooks and tests. Groq's SDK keeps a live model behind one extraction function. SQLite makes local setup reproducible and serializes writers for replay safety. One local worker and a short batch suit this assessment. The [decision record](docs/DECISIONS.md) gives the trade-offs.

- Synthetic contacts are trusted for matching. National phone numbers default to the US. Cross-channel linking requires a local, preverified pair. Similar text never merges customers.
- One clarification round limits friction. The 24-hour wait allows a reply before routing conservatively. A Warm reminder waits a day to avoid immediate pressure. Three successful messages per rolling day cap repeated outreach. Booking requires confirmation. Operators own sensitive and uncertain cases.
- A low-cost retry can recover malformed output. A second failure triggers review. Delivery gets two delayed retries and then manual investigation. Intake retries one operational failure. Exhaustion records a masked key in a separate reconciliation file and returns 503 for upstream replay. Raw SQLite records are plaintext, so keep the database local and synthetic.
- The model never selects an action. Confidence measures evidence reliability independently of the lead's commercial score. See [scoring](docs/SCORING.md).

## AI disclosure

OpenAI Codex assisted with implementation, synthetic examples and labels, tests, debugging, evaluation, documentation and demo production. Groq generated the recorded extractions. The walkthrough uses synthetic narration. The labels are engineering fixtures, without independent human adjudication or real customer outcomes.
