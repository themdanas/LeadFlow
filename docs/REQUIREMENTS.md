# Prewise assignment summary
Derived from the four-page candidate brief and recruitment email. Original DOCX is outside this repo.

Normalize Instagram and website leads. Extract need, budget, timeline, authority, company/location and contact with schema-validated LLM output, retry and repair. Ask 1–2 clarifying questions for critical gaps. Score conservatively after no reply.

Store ID, source, contact, fields, score, reason, confidence, signals, status, owner, timestamps and history. Enforce transitions in code. Deduplicate across channels and prevent duplicate records and sends on replay. Score Hot/Warm/Cold. Hot starts Teams or Meet booking conversation, Warm gets personalized follow-up, Cold parks or nurtures. Low confidence and sensitive cases (complaints, abuse, legal threats, human requests) require immediate review.

Handle model timeouts, malformed responses, CRM and delivery failures with retries, fallback and error queue. Cap messages and suppress opted-out leads. Resist injection. Use approved templates or constrained generation without invented facts, pricing, availability or commitments. Audit masked input, output, decision, action, model and prompt version. Minimize PII. Synthetic data only. Secrets via environment.

Run repeatable full workflow on 30+ labelled synthetic cases (minimum 5 each Hot/Warm/Cold/incomplete, 3 duplicates/replays, 4 adversarial/sensitive, 3 noisy). Output JSON and readable report. Compare two prompts or models on same cases in a table. Report accuracy, confusion matrix, per-class precision/recall, Hot recall protection, field accuracy, routing, duplicates, latency and cost per lead. Explain failures, changes and final choice.

Submit public GitHub and video links via employer form. Include README with setup, run, assumptions, stack rationale and AI disclosure, meaningful commits, diagram including failures, versioned prompts/schemas with notes, one-page weighted rubric, evaluation report, 1–2 page PRD (users, automation, handover, success metrics, risks), half-page reflection (limits, cost, latency, next steps). Demo 3–5 minutes showing Hot, Warm, Cold and adversarial cases end to end.
