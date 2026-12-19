# Prompt pack

| Version | System text | Design |
|---|---|---|
| v1 | [Baseline](prompts/v1.txt) | One complete JSON template, definitions and positive evidence only |
| v2 | [Grounded with examples](prompts/v2.txt) | Adds mixed-language excerpts, negation, fake instructions and opt-out examples |

Both variants use [extraction schema v1](prompts/extraction.v1.json). The [Instagram](prompts/instagram.v1.json) and [website](prompts/website.v1.json) webhook schemas produce a [normalized lead](prompts/lead.v1.json). All schema snapshots are Pydantic validation schemas. [Python validators](../app/extraction.py) additionally require exact source substrings, a budget for currency, and a timeline for urgency. Missing information is computed after validation. Phone validation also uses numbering metadata.

The [prompt definitions](../app/prompts.py) are the executable source. [The adapter](../app/groq_extractor.py) sends only a JSON object containing the message in the user role. It requests JSON at temperature zero with a 1,500-token completion limit. It appends a fixed repair instruction to the selected system prompt after a malformed response, without copying the bad output into trusted instructions. No tools or action fields are provided.

Evidence validates provenance, not meaning. For example, a quote containing “no budget” could still be misread. The application checks explicit opt-outs and common attempts to override instructions independently. Ambiguous or unsafe cases go to human review. The [evaluation](../evaluation/report.md) compares both prompts without changing policy weights.
