# LeadFlow Implementation Plan

Use synthetic leads throughout. Phases 1 through 7 and the local Phase 8 package are verified in the [progress notes](progress.md). Public release and submission remain pending.

- [x] **1. Establish baseline scoring and routing.** Run labelled facts directly through the deterministic scoring, classification and routing rules. Retain fixtures with the expected class and route so later changes can be checked against the baseline.

- [x] **2. Normalize Instagram and website intake.** Define each source payload and expose a FastAPI endpoint for each. Map both to one Pydantic schema. Test equivalent submissions across sources, the expected handling of missing contact details, rejection of invalid input, and stable event IDs when the same submission is retried.

- [x] **3. Persist leads and their history.** Store leads, channel identities, lifecycle state, incoming events and transition history. Verify that a known cross-channel identity resolves to one lead, unrelated leads stay distinct, and replaying an event creates no duplicate transition or action.

- [x] **4. Extract facts and explain scores.** Label synthetic messages with expected facts and outcomes before tuning. Validate LLM output with Pydantic, retain supporting message excerpts and record extraction confidence. Test successful repair and the fallback when repair fails. Show how each accepted fact contributes to the deterministic score.

- [x] **5. Route conversations through the lifecycle.** Define transitions for replies, clarification timeouts, booking, follow-up, parking and human handover. Exercise each path with synthetic events and a controlled clock. Assert the resulting state and action, including cancellation of a pending follow-up after booking or handover.

- [x] **6. Verify delivery under failure.** Exercise safety checks and delivery limits before sending. Simulate transient and persistent delivery failures. Verify bounded retries, placement in the error queue after retries are exhausted, and an audit record for each attempted or blocked action.

- [x] **7. Run paired evaluations and analyse failures.** Score each held-out case twice using the same rules, first with labelled facts and then with facts extracted from its message. Compare both predictions with the expected class and route. Report Hot-lead recall, per-class precision and case counts. Inspect disagreements to distinguish extraction errors from scoring or routing errors.

- [x] **8. Verify and package the submission locally.** Check deliverables against the original assignment. Follow the documented setup from a clean environment, run the tests and record a demo using synthetic leads. Verify package links and distinguish simulated integrations from live checks.

- [ ] **External submission.** Publish the reviewed revision and video, check anonymous access to the published artifacts, and submit links via the employer form.
