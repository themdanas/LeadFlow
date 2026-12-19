# Engineering Decisions

## ADR-001 — Hybrid scoring architecture

Status: Deterministic scoring and routing implemented. Groq extraction implemented in ADR-003.

### Problem

LLM-generated classifications can be inconsistent and
susceptible to prompt injection.

### Decision

Use the LLM for structured information extraction and
deterministic Python code for weighted scoring.

### Alternatives considered

- Direct LLM classification
- Rule-based keyword matching
- Supervised classification model

### Advantages

- Reproducibility
- Explainability
- Easier testing
- Predictable business rules

### Trade-offs

- Requires manual scoring calibration
- Extraction errors still affect classification
- Complex customer intent may be oversimplified

### Verification

Compare classifications against labelled synthetic leads.
Measure Hot-lead recall and per-class precision.

### Phase 1 baseline

The provisional weights are need (25), budget (20), urgency (20), authority (15), fit (10) and intent (10). Hot requires at least 70 points plus need, fit and intent. Warm requires at least 35 points if the Hot criteria are unmet. Other leads are Cold. Disqualification sets the score to zero.

Routing checks sensitivity or uncertainty first, then opt-out and disqualification, before considering booking, clarification, follow-up or parking. Opt-out always suppresses outbound contact, including when a person must review the lead.

### Later implementation choices

The earlier design proposes Pydantic for evidence-backed extraction and Supabase PostgreSQL for transactional storage, with SQLite as a simpler option. Multi-turn orchestration is described in ADR-004. The proposed demo simulates channels, delivery and calendar slots and tracks slot selection and confirmation. Label simulated bookings clearly.

## ADR-002 — SQLite intake and identity resolution

SQLite keeps the local assessment reproducible without credentials or a database service. Each request opens its own connection. A single writer reserves the database with `BEGIN IMMEDIATE` before looking up events and identities. This prevents two concurrent retries from both creating leads. Writes serialize, which limits throughput. Consider PostgreSQL for multiple application hosts.

- Each source-prefixed event ID identifies one normalized payload. Equivalent retries return HTTP 200 without changing timestamps or adding work. Changed content under that ID returns 409.
- Identity keys include their kind. Email uses case folding. Sender IDs use exact trimmed strings. Phones use E.164. Website-only leads accept additional contacts on a match. No match creates a lead, including for each distinct anonymous event. Conflicting known keys return 409 without merging.
- The channels have no common field. After one identity exists, a trusted local caller can use `link_verified_email` to register the other before its first event. The helper assumes prior verification and refuses to combine existing leads. No public webhook can request this link.
- Website contact ownership is assumed for synthetic data. Shared, inaccurate or forged contacts could associate the wrong person. Verify ownership before real use. The local database stores normalized messages and contacts in plaintext. Use synthetic inputs only.
- Creation records a single transition into `new`. Later messages preserve state. Every accepted event queues one pending extraction action in the same transaction. A failed write rolls everything back. Operational storage failures return 503. The Phase 4 worker consumes these actions.

### Phone identity

Both the website schema and internal lead schema use the same Pydantic validator. The US is the default region for national numbers because the original synthetic fixtures use +1 202. Supply a leading + and country code for international input. For example, `(202) 555-0123` and `+1 202 555 0123` both become `+12025550123` before replay comparison, matching, event storage and response serialization.

We pin phonenumberslite for numbering plan validation. Stripping punctuation alone would leave national and international keys different. Metadata needs periodic updates and cannot establish ownership or reachability. Omitted and null phones remain absent. Invalid numbers, letters and extensions return 422 before writes, even when an email is present. Extensions would be lost in E.164.

Existing SQLite keys are not rewritten. A valid submission reusing an event ID whose stored payload fails validation returns 409 and preserves the original event. Use a fresh demo database if it contains older phone records. Review invalid values and collisions before migrating any historical keys, since multiple old keys could map to different leads for the same number.

### Trusted synthetic association

The local `python -m app.link_demo leadflow.sqlite3` command represents a trusted operator with a fixed, independently confirmed fixture (`demo-7`, `demo@example.test`). It simulates verification. It does not prove ownership. The database path is the only argument. Run it after the first channel event and before the other channel arrives. The helper checks both keys within the existing write transaction. Neither known fails, one known attaches the other, the same pair is safe to repeat, and two different leads raise `IntakeConflict`. Resolving that conflict requires separate review.

Public schemas reject cross-channel fields and verification flags. Message text never contributes to identity matching. A website form matching an Instagram-linked lead cannot introduce a new contact (409), even a legitimate new phone. This prevents indirectly linking another identity through a known contact. Existing website contacts remain associated when an operator links a website lead. The operator must trust that record. Anyone claiming an existing identifier can still submit events against it in this simulation.

## ADR-003 — Evidence and qualification

Groq proposes exact excerpts or null, with a 12-second SDK timeout and automatic retries disabled. V1 uses a template. V2 adds multilingual examples and injection guidance. Pydantic checks keys, types and verbatim evidence. Missing information is derived from absent message evidence. Budget and currency retain original wording. Quotes can still be misinterpreted. Contact excerpts never update identity records.

Confidence estimates extraction reliability independently of points. Start at 0.90 for validated first-pass evidence or 0.75 after retry. All-null output gets 0.65. Ambiguity or a recognized injection pattern overrides these to 0.30. Failed extraction gets 0. Below 0.60 sets `Facts.uncertain`, so `policy.decide` recommends review and blocks outbound. These are uncalibrated heuristics. Explicit English opt-out patterns supplement model detection.

The worker allows one regeneration for invalid output or one retry for timeout or connection loss, two calls total. It claims each action before network I/O. One result per event and completion or failure commit together. Failed rows retain a review fallback and are excluded from automatic reruns. Review failed actions manually. A hard crash can leave a processing row requiring manual recovery after confirming the worker stopped. Qualification is per message. No outbound action executes.

## ADR-004 — Conversation routing

Keep each message qualification intact. Process turns in intake order per lead and combine positive Boolean facts during an active conversation. Reuse `policy.decide` on the combined facts. A parked lead starts fresh on a new enquiry. Corrections cannot reliably retract earlier evidence with this Boolean schema.

Ask one round of one or two questions for missing need or fit. After a reply or 24 hours, disable further clarification and score the available evidence. Hot opens a Meet or Teams conversation. Warm schedules a follow-up after 24 hours. Cold parks unless the policy requests clarification or safety intervention. The follow-up timer starts at routing. The clarification deadline starts on simulated delivery. Both advance on command.

Ingestion cancels stale outreach before extraction. Unprocessed replies block timers and booking confirmation. Booking and handover cancel scheduled and pending outreach. Booked, opted-out and human-owned leads cannot resume automated outreach. Sensitive or uncertain turns queue human review, including after opt-out. Local operator events are synthetic. Each event gets one lifecycle step, with state changes and actions committed together. No delivery or calendar integration runs here.

## ADR-005 — Simulated delivery

Only clarification, booking invitations and due follow-ups are eligible. Each attempt checks current lead state, newer events, policy, a matching approved template and contact presence. The demo caps successful sends at three per lead in a rolling 24 hours. Blocks are terminal for that action. Human review remains internal. A failed or blocked clarification never starts a reply timer.

One SQLite transaction commits simulated receipts, status, audit and any error queue entries. Transient failures retry after one minute, then two minutes. The third failure ends automatic processing and queues the action for manual review. Run the command again to process due retries. There is no background scheduler.

Attempt zero records a block or cancellation without a provider call. The masked view omits message text, contacts, excerpts and upstream IDs. The underlying intake database still contains synthetic plaintext. Contact presence does not establish deliverability. SQLite makes simulated receipts atomic. A real provider would require separate idempotency and reconciliation for uncertain sends.

## ADR-006 — Submission checks and reproducibility

Pair a captured provider run with an offline workflow replay. This preserves model evidence while allowing a reviewer to rerun the whole local path without credentials. The dataset and prompts share a digest. Token usage is measured at the adapter, including any completion rejected during validation.

The candidate brief requires failure handling beyond delivery. An exhausted extraction now creates an error queue entry alongside the review fallback. Webhook intake retries a SQLite operational failure once after 50 ms. A second failure returns 503 and records a hashed event key, attempt count and timestamp in a separate SQLite file ending in `.failures`. Operators compare the key to the SHA-256 of the source-prefixed ID and replay the original event from the source. The reconciliation file contains no payload and retains failure history after recovery. It is best effort if the disk itself is unavailable. This does not replace a durable upstream queue.
