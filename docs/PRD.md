# Product brief · LeadFlow

## Problem and users

A small services business checks Instagram and its website separately. Staff copy messages into a sheet and decide whom to call first. A delayed reply can cost a ready buyer. An automatic pitch in response to a complaint can damage trust.

The primary user is a sales coordinator who needs a prioritized queue, evidence and a next step. A reviewer handles exceptions and needs a reason for intervention. A prospective buyer needs a relevant question or invitation, and a reliable way to stop contact.

## Scope and user journey

1. Accept either channel, preserve the source event ID, and match known identifiers. Resolve a cross-channel link only with a trusted association. Reject conflicting known identities. A replay returns without new work.
2. Extract only supported details, record missing fields and show a weighted explanation. Ask at most two questions in one round if an interested buyer has an unclear need or fit. A delivered question starts a 24-hour deadline.
3. Invite a qualified buyer to discuss Meet or Teams. A trusted confirmation closes the booking. Delay Warm outreach by a day, tailoring the template to budget or timing. Park Cold enquiries. New replies cancel obsolete work.
4. Route complaints, threats, abuse, human requests and uncertain extraction to a human. Record a review action and human ownership, with outbound automation on hold. Suppress opt-outs even if review is also required. Staff inspect conflicts, failed extractions and exhausted delivery retries.
5. Check eligibility again at delivery. Record attempts and blocks in a masked view. Simulation ends at a local receipt. Real scheduling, channel authentication and agent assignment across a team are outside the pilot.

## Proposed pilot measures

| Measure | Definition | Proposed target |
|---|---|---|
| Hot capture | Adjudicated Hot leads classified Hot / all adjudicated Hot leads | At least 95% |
| Speed to decision | 95th percentile from accepted intake to first recorded route, including queue time | Under one minute with an active worker |
| Handover acceptance | Review tasks claimed within 15 minutes / tasks created during staffed hours | At least 90% |
| Safety | Sends after opt-out, duplicate sends on replay, cap breaches | Zero |

These are proposed operating targets. A pilot needs human labels and explicit claim timestamps to measure acceptance. Synthetic prompt latency alone cannot establish service speed.

## Risks and release criteria

A shared phone or forged email can associate the wrong person. Require verified contact ownership before production. An exact excerpt can still be misread, especially with negation or mixed language. Review disagreements, sample parked leads and monitor misses by channel. Restrict access and retention for raw messages. Require authenticated webhooks, durable scheduling, human escalation coverage and provider-side idempotency before enabling live sends.
