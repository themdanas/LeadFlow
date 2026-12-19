# Qualification rubric

For a services team, a concrete problem matters more than enthusiasm. A good brief with money and a near deadline deserves attention even when the buyer has not stated a job title. The same rule applies to both channels.

| Signal | Points | Evidence that counts |
|---|---:|---|
| Need | 25 | A specific project or business problem |
| Budget | 20 | Funds available or approved, including a stated amount |
| Urgency | 20 | ASAP or within 30 days |
| Authority | 15 | An owner or decision-maker with approval power |
| Fit | 10 | Relevant digital work such as CRM integration, AI automation or web development |
| Intent | 10 | A proposal, quote, demo or consultation request |

[policy.py](../policy.py) adds each supported flag once. Missing evidence earns zero. Explicit disqualification such as a job application resets the total to zero.

| Tier | Decision | Default next step |
|---|---|---|
| Hot | At least 70 and need, fit and intent | Start a booking conversation |
| Warm | At least 35 after the Hot test fails | Schedule one follow-up |
| Cold | Below 35 | Park |

A request for a CRM quote earns 25 + 10 + 10 = 45. An approved budget raises that to 65. A two-week deadline raises it to 85. Authority remains unknown throughout. This protects recall when buyers omit their title. Requiring fit and intent protects a small sales team from bookings based on a large budget alone.

Safety takes priority. Sensitivity or confidence below 0.60 creates human review. Opt-out always blocks sending, including during review. Intent without both need and fit triggers up to two questions. After one round or 24 hours without a reply, use only known evidence and skip further clarification.

Confidence is a heuristic. Validated evidence starts at 0.90, or 0.75 after retry. An empty extraction gets 0.65, ambiguity or recognized manipulation gets 0.30, and extraction failure gets zero. A high score never overrides a safety flag. Validate both thresholds against adjudicated cases before deployment.
