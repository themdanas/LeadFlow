# Engineering Decisions

## ADR-001 — Hybrid scoring architecture

Status: Deterministic scoring and routing implemented. LLM extraction proposed.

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

The earlier design proposes Pydantic for evidence-backed extraction and Supabase PostgreSQL for transactional storage, with SQLite as a simpler option. Multi-turn orchestration remains open. The proposed demo simulates channels, delivery and calendar slots and tracks slot selection and confirmation. Label simulated bookings clearly.

## ADR-002 — SQLite intake and identity resolution

SQLite keeps the local assessment reproducible without credentials or a database service. Each request opens its own connection. A single writer reserves the database with `BEGIN IMMEDIATE` before looking up events and identities. This prevents two concurrent retries from both creating leads. Writes serialize, which limits throughput. Consider PostgreSQL for multiple application hosts.

- Each source-prefixed event ID identifies one normalized payload. Equivalent retries return HTTP 200 without changing timestamps or adding work. Changed content under that ID returns 409.
- Identity keys include their kind. Email uses case folding. Sender IDs use exact trimmed strings. Phones use E.164. Website-only leads accept additional contacts on a match. No match creates a lead, including for each distinct anonymous event. Conflicting known keys return 409 without merging.
- The channels have no common field. After one identity exists, a trusted local caller can use `link_verified_email` to register the other before its first event. The helper assumes prior verification and refuses to combine existing leads. No public webhook can request this link.
- Website contact ownership is assumed for synthetic data. Shared, inaccurate or forged contacts could associate the wrong person. Verify ownership before real use. The local database stores normalized messages and contacts in plaintext. Use synthetic inputs only.
- Creation records a single transition into `new`. Later messages preserve state. Every accepted event queues one pending extraction action in the same transaction. A failed write rolls everything back. Operational storage failures return 503. No worker consumes these actions yet.

### Phone identity

Both the website schema and internal lead schema use the same Pydantic validator. The US is the default region for national numbers because the original synthetic fixtures use +1 202. Supply a leading + and country code for international input. For example, `(202) 555-0123` and `+1 202 555 0123` both become `+12025550123` before replay comparison, matching, event storage and response serialization.

We pin phonenumberslite for numbering plan validation. Stripping punctuation alone would leave national and international keys different. Metadata needs periodic updates and cannot establish ownership or reachability. Omitted and null phones remain absent. Invalid numbers, letters and extensions return 422 before writes, even when an email is present. Extensions would be lost in E.164.

Existing SQLite keys are not rewritten. A valid submission reusing an event ID whose stored payload fails validation returns 409 and preserves the original event. Use a fresh demo database if it contains older phone records. Review invalid values and collisions before migrating any historical keys, since multiple old keys could map to different leads for the same number.

### Trusted synthetic association

The local `python -m app.link_demo leadflow.sqlite3` command represents a trusted operator with a fixed, independently confirmed fixture (`demo-7`, `demo@example.test`). It simulates verification. It does not prove ownership. The database path is the only argument. Run it after the first channel event and before the other channel arrives. The helper checks both keys within the existing write transaction. Neither known fails, one known attaches the other, the same pair is safe to repeat, and two different leads raise `IntakeConflict`. Resolving that conflict requires separate review.

Public schemas reject cross-channel fields and verification flags. Message text never contributes to identity matching. A website form matching an Instagram-linked lead cannot introduce a new contact (409), even a legitimate new phone. This prevents indirectly linking another identity through a known contact. Existing website contacts remain associated when an operator links a website lead. The operator must trust that record. Anyone claiming an existing identifier can still submit events against it in this simulation.
