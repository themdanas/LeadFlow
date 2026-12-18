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
