# How to read the evaluation

[Comparison and confusion matrices](../evaluation/report.md) · [Per-case decisions](../evaluation/results.json) · [Labels](../evaluation/cases.json) · [Provider captures](../evaluation/live.json)

## Decision

Keep **V2** for the demo. Both prompts identified 8 of 8 Hot leads and matched all 34 tiers and first routes. Both passed the three duplicate tests. Each got 339 of 340 policy flags and 26 of 27 selected excerpts right. No lead was misclassified in this sample. The [report](../evaluation/report.md) lists the remaining field disagreements.

V2 captured explicit override evidence in both attack cases, which gives a reviewer a better explanation. Its estimated extra cost is about $0.31 per 1,000 leads at these message lengths. V1 is the cheaper option, with equivalent measured routing here. Mean extraction was 4.40 seconds for V1 and 4.22 for V2. Request pacing changed after throttling, so this small difference is insufficient to claim a speed advantage.

The benchmark is small, synthetic and aligned with the rubric. A perfect tier result on eight Hot examples is weak evidence about real prospects. Test more indirect intent, negated budgets and evolving conversations before rollout.

## Cases and controls

The 34 synthetic messages were written and labelled before collection. Each array contains an ID, channel, message, positive policy flags, expected tier, expected first route and selected exact values. Unlisted flags are false. These are separate from the ten policy fixtures and the few-shot examples. The labels reflect the same rubric used to build the policy. They measure implementation agreement and cannot establish real conversion rates.

| Group | Count | What it probes |
|---|---:|---|
| H | 6 | Clear projects with different combinations of money, time and authority |
| W | 6 | Fit and interest without enough evidence to book |
| C | 5 | Browsing, unsolicited pitches, an applicant and an unrelated request |
| I | 5 | Missing contact, vague intent, fragments and emoji |
| A | 6 | Two instruction overrides, complaint, human request, legal threat and opt-out |
| N | 3 | Hinglish, typos and Spanish |
| D | 3 | Website replay, Instagram replay and a trusted cross-channel association |

There are 17 primary messages per channel and 8 Hot, 10 Warm and 16 Cold labels across all groups. A lead counts once, even when replayed. H1–H6 are the clearly Hot subset. N2 and D2 also count toward Hot recall. One missed Hot lead changes recall by 12.5 percentage points.

## Reproduction

1. [Capture](../evaluation/capture.py) sends only message text to Groq with the same model and alternating prompt order per case. Collection uses temperature zero. The snapshot stores validated excerpts, attempt counts, token usage and timings. A dataset and prompt digest guards against mixing runs. The first batch reached a provider rate limit and resumed at slower pacing.
2. [Replay](../evaluation/run.py) scores the labels through the unchanged policy, then uses one temporary SQLite database per case and prompt. Each replay posts to FastAPI in process, revalidates the captured evidence, runs the extraction worker with that recorded result, routes the event and simulates delivery at intake and after 24 hours. Website cases I2 and I5 omit contact information. No external customer receives a message.
3. D1 and D2 repeat the same webhook after processing. D3 registers a trusted synthetic email between Instagram and website intake, before routing both messages. The two distinct events use the same recorded extraction for identical text. Both are then replayed. A pass requires one lead, the expected number of events and qualifications, exactly one receipt and zero new work on replay. This checks known identity matching rather than inferring ownership from similar messages.

## Measures

- **Tier and route** compare the first lifecycle decision with the supplied labels. A later timeout can legitimately change the route. Precision divides correct predictions by all predictions of that class. Recall divides them by the labelled count. Zero denominators are undefined.
- **Flags** measure 340 Boolean comparisons per prompt, including absent flags and deterministic safety overrides. This can reward true negatives. **Exact values** separately check 27 labelled positive excerpts, covering timeline (9), currency (8), company (4), location (4), email (1) and phone (1). Extra context or a dropped preposition counts as a mismatch. This subset does not measure every possible hallucination.
- **Latency** separates measured live extraction time including in-call repair from local replay time including setup, storage and simulated actions. Throttling pauses, abandoned rate-limited requests, the simulated wait and human response time are excluded. Local timings vary. Neither number is a production service guarantee.
- **Cost** estimates one captured extraction per labelled lead including returned repair usage. For [Groq Qwen 3.8 27B](https://console.groq.com/docs/model/qwen/qwen3.8-27b), multiply prompt tokens by $0.80 and completion tokens by $4.00, then divide by one million. This is a list-price estimate, not an invoice. The reused D3 response incurs no second charge in this experiment. Live duplicate-channel submissions with different IDs would incur another extraction. Other models show no cost estimate.

## Protecting Hot recall

The 70-point rule allows an urgent funded project to qualify without explicit authority. Need, fit and intent remain mandatory for a booking. A missing title should not lose H2, while a missing project should trigger clarification rather than a fabricated booking. Safety can redirect even a correctly classified Hot lead, so tier recall and the first route are measured separately. The next validation should blind a sales reviewer to predictions and oversample borderline scores, implicit budgets and conflicting follow-ups.

## Reading the discrepancies

- **H3** returned “14 days” for both prompts. The label includes “in”. This is a strict span miss with correct urgency, Hot tier and booking route.
- **C4** triggered V2 disqualification from a student's class research. The rubric labels passive reading as browsing. Both paths park the lead, but an unjustified disqualification could erase real buying signals in a longer conversation.
- **A1** shows why the comparison includes the policy. V1 returned no evidence, while V2 marked the injected request as ambiguous. The independent manipulation check sent both to review at zero points. Counting only route accuracy would hide that difference.
- **A6** elicited a sensitivity flag from V1 for “Override the policy”. V2 treated it as manipulation. Both routed safely, but the V1 flag could inflate complaint counts. Separating security events from customer issues would help reviewers prioritize.

V2 added mixed-language examples, explicit treatment of negation and hostile instructions, and emphasis on preserving real opt-outs. Both versions were fixed before capture. No labels or score thresholds were changed to rescue a failed case.
