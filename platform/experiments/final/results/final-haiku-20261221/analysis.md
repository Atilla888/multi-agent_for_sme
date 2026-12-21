# Confirmatory analysis of `final-haiku-20261221`

Scenarios: 36; repeats per scenario and mode: [10]

| Mode | TSR | 95% CI (bootstrap) | FER | errors / units |
|---|---|---|---|---|
| SINGLE | 0.808 | [0.692, 0.911] | 0.007 | 7 / 1060 |
| STATIC_MULTI | 0.756 | [0.631, 0.872] | 0.018 | 19 / 1060 |
| ADAPTIVE_MULTI | 0.783 | [0.661, 0.892] | 0.012 | 13 / 1060 |

## TSR: paired comparison over scenarios (one-sided, H1: greater)

| Pair | Mean diff | 95% CI (bootstrap) | t | p | p (Holm) | Wilcoxon p | Result |
|---|---|---|---|---|---|---|---|
| ADAPTIVE_MULTI vs SINGLE | -0.025 | [-0.153, +0.097] | -0.39 | 0.6501 | 0.6501 | 0.5969 | not significant |
| ADAPTIVE_MULTI vs STATIC_MULTI | +0.028 | [-0.014, +0.081] | 1.14 | 0.1317 | 0.2633 | 0.1523 | not significant |
| STATIC_MULTI vs SINGLE | -0.053 | [-0.172, +0.061] | -0.85 | 0.7992 | exploratory | 0.8033 | exploratory |

## FER: paired comparison over scenarios (one-sided, H1: less)

| Pair | Mean diff | 95% CI (bootstrap) | t | p | p (Holm) | Wilcoxon p | Result |
|---|---|---|---|---|---|---|---|
| ADAPTIVE_MULTI vs SINGLE | +0.006 | [+0.000, +0.015] | 1.36 | 0.9083 | 0.9083 | 0.9101 | not significant |
| ADAPTIVE_MULTI vs STATIC_MULTI | -0.004 | [-0.016, +0.005] | -0.68 | 0.2506 | 0.5012 | 0.3932 | not significant |
| STATIC_MULTI vs SINGLE | +0.009 | [+0.002, +0.021] | 1.76 | 0.9565 | exploratory | 0.9789 | exploratory |

## TSR by category

| category | SINGLE | STATIC_MULTI | ADAPTIVE_MULTI |
|---|---|---|---|
| analytics | 0.82 | 0.80 | 0.83 |
| mixed | 0.54 | 0.66 | 0.77 |
| sales | 0.87 | 0.90 | 0.87 |
| support | 1.00 | 0.67 | 0.67 |

## TSR by complexity

| complexity | SINGLE | STATIC_MULTI | ADAPTIVE_MULTI |
|---|---|---|---|
| high | 0.80 | 0.75 | 0.75 |
| low | 0.77 | 0.84 | 0.87 |
| medium | 0.86 | 0.67 | 0.73 |
