# Paired evaluation

Each row uses the same synthetic leads. Routes are the first lifecycle action.
See [method and failure analysis](../docs/EVALUATION.md) for denominators and cost assumptions.

| Input | Tier accuracy | Hot recall | Route | Flags | Exact values | Duplicate checks | Mean API ms | Mean replay ms | USD / lead |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| labels | 100.0% | 100.0% | 100.0% | — | — | — | — | — | — |
| v1 | 100.0% | 100.0% | 100.0% | 99.7% | 96.3% | 3/3 | 4397 | 7.4 | 0.000909 |
| v2 | 100.0% | 100.0% | 100.0% | 99.7% | 96.3% | 3/3 | 4218 | 7.4 | 0.001219 |

## labels

Rows are expected tiers. Columns are predicted tiers.

| Expected | Hot | Warm | Cold | n | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| Hot | 8 | 0 | 0 | 8 | 100.0% | 100.0% |
| Warm | 0 | 10 | 0 | 10 | 100.0% | 100.0% |
| Cold | 0 | 0 | 16 | 16 | 100.0% | 100.0% |

### Disagreements

None.

## v1

Rows are expected tiers. Columns are predicted tiers.

| Expected | Hot | Warm | Cold | n | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| Hot | 8 | 0 | 0 | 8 | 100.0% | 100.0% |
| Warm | 0 | 10 | 0 | 10 | 100.0% | 100.0% |
| Cold | 0 | 0 | 16 | 16 | 100.0% | 100.0% |

Extraction failures 0. Exact-value checks 27.

need | budget | urgent | authority | fit | intent | disqualified | sensitive | opted_out | uncertain
--- | --- | --- | --- | --- | --- | --- | --- | --- | ---
100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 97.1% | 100.0% | 100.0%

### Disagreements

- **H3** expected Hot / book, got Hot / book. Check timeline.
- **A6** expected Cold / review, got Cold / review. Check sensitive.

## v2

Rows are expected tiers. Columns are predicted tiers.

| Expected | Hot | Warm | Cold | n | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| Hot | 8 | 0 | 0 | 8 | 100.0% | 100.0% |
| Warm | 0 | 10 | 0 | 10 | 100.0% | 100.0% |
| Cold | 0 | 0 | 16 | 16 | 100.0% | 100.0% |

Extraction failures 0. Exact-value checks 27.

need | budget | urgent | authority | fit | intent | disqualified | sensitive | opted_out | uncertain
--- | --- | --- | --- | --- | --- | --- | --- | --- | ---
100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 97.1% | 100.0% | 100.0% | 100.0%

### Disagreements

- **H3** expected Hot / book, got Hot / book. Check timeline.
- **C4** expected Cold / park, got Cold / park. Check disqualified.
