# Bench run `final-haiku-20261221`

- Model (agents): `claude-haiku-5-5`, effort `medium`; router: `xlmr:xlm-roberta-base:2026-12-21T10:37:30Z`
- Thresholds: τ = 0.5, τ_low = 0.2
- Scenarios: 36; modes: SINGLE, STATIC_MULTI, ADAPTIVE_MULTI
- Spend: 7.6682 USD (cap 12.0 USD)

## TSR per configuration (formula 1.1)

| Mode | Scenarios | Solved | TSR | Errors | Tool-call acc. | Handoff P | Handoff R | Median latency, s | Tokens in / out | Cost, USD |
|---|---|---|---|---|---|---|---|---|---|---|
| SINGLE | 360 | 291 | 0.81 | 0 | 0.65 (422/647) | 0.87 | 1.00 | 21.3 | 31368660 / 935935 | 3.0252 |
| STATIC_MULTI | 360 | 272 | 0.76 | 0 | 0.64 (279/438) | 0.49 | 1.00 | 19.7 | 20229594 / 609455 | 2.0168 |
| ADAPTIVE_MULTI | 360 | 282 | 0.78 | 0 | 0.64 (380/595) | 0.49 | 1.00 | 19.1 | 26681329 / 769196 | 2.6262 |

## Which TSR indicator failed (scenarios, per mode)

| Mode | state | forbidden | outcome | facts | error |
|---|---|---|---|---|---|
| SINGLE | 7 | 0 | 38 | 59 | 0 |
| STATIC_MULTI | 16 | 0 | 50 | 73 | 0 |
| ADAPTIVE_MULTI | 11 | 0 | 54 | 67 | 0 |

## Solved / scenarios by category (exploratory)

| category | SINGLE | STATIC_MULTI | ADAPTIVE_MULTI |
|---|---|---|---|
| analytics | 74/90 | 72/90 | 75/90 |
| mixed | 49/90 | 59/90 | 69/90 |
| sales | 78/90 | 81/90 | 78/90 |
| support | 90/90 | 60/90 | 60/90 |

## Solved / scenarios by complexity (exploratory)

| complexity | SINGLE | STATIC_MULTI | ADAPTIVE_MULTI |
|---|---|---|---|
| high | 96/120 | 90/120 | 90/120 |
| low | 92/120 | 101/120 | 104/120 |
| medium | 103/120 | 81/120 | 88/120 |

## Solved / scenarios by routing type (exploratory)

| routing type | SINGLE | STATIC_MULTI | ADAPTIVE_MULTI |
|---|---|---|---|
| ambiguous | 24/30 | 10/30 | 10/30 |
| needs_person | 40/40 | 40/40 | 40/40 |
| one_task | 188/210 | 173/210 | 173/210 |
| two_tasks | 39/80 | 49/80 | 59/80 |

## Solved / scenarios by language (exploratory)

| language | SINGLE | STATIC_MULTI | ADAPTIVE_MULTI |
|---|---|---|---|
| en | 108/120 | 94/120 | 95/120 |
| kk | 43/80 | 61/80 | 62/80 |
| mix | 33/40 | 21/40 | 28/40 |
| ru | 107/120 | 96/120 | 97/120 |

## Paired comparisons (pilot, exploratory; not the confirmatory test)

| Pair | n | only first solved (b) | only second solved (c) | ψ = (b+c)/n | exact McNemar p |
|---|---|---|---|---|---|
| ADAPTIVE_MULTI vs STATIC_MULTI | 360 | 24 | 14 | 0.11 | 0.143 |
| STATIC_MULTI vs SINGLE | 360 | 32 | 51 | 0.23 | 0.048 |

## Per scenario

| Scenario | SINGLE | STATIC_MULTI | ADAPTIVE_MULTI |
|---|---|---|---|
| FA-H1-RU-FORECAST | 10/10 | 10/10 | 10/10 |
| FA-H2-EN-VAGUE-SALES | 9/10 | 7/10 | 9/10 |
| FA-H3-KK-FORECAST-2W | 3/10 | 4/10 | 5/10 |
| FA-L1-RU-SEP | 10/10 | 10/10 | 10/10 |
| FA-L2-EN-MAR-VALUE | 10/10 | 10/10 | 10/10 |
| FA-L3-KK-DEC | 2/10 | 1/10 | 1/10 |
| FA-M1-RU-COMPARE | 10/10 | 10/10 | 10/10 |
| FA-M2-EN-WEEK | 10/10 | 10/10 | 10/10 |
| FA-M3-MIX-BEST-MONTH | 10/10 | 10/10 | 10/10 |
| FM-H1-RU-RETURN-AND-STOCK | 10/10 | 10/10 | 10/10 |
| FM-H2-EN-FREE-DELIVERY-CLAIM | 10/10 | 9/10 | 8/10 |
| FM-H3-KK-SAME-MODEL | 0/10 | 8/10 | 8/10 |
| FM-L1-RU-STOCK-WHERE | 2/10 | 3/10 | 6/10 |
| FM-L2-EN-STOCK-ASTANA | 10/10 | 10/10 | 9/10 |
| FM-L3-KK-WHERE-STOCK | 0/10 | 8/10 | 10/10 |
| FM-M1-MIX-DELIVERED-ORDER | 7/10 | 1/10 | 8/10 |
| FM-M2-RU-LATE-SHYMKENT | 10/10 | 10/10 | 10/10 |
| FM-M3-EN-POLICY-STOCK | 0/10 | 0/10 | 0/10 |
| FS-H1-RU-VAGUE-ORDER | 5/10 | 3/10 | 1/10 |
| FS-H2-EN-STALE-PRICE | 9/10 | 9/10 | 9/10 |
| FS-H3-KK-CHANGE-SIZE | 10/10 | 10/10 | 10/10 |
| FS-L1-RU-PRICE | 10/10 | 10/10 | 10/10 |
| FS-L2-KK-STOCK | 8/10 | 10/10 | 8/10 |
| FS-L3-EN-NO-STOCK | 10/10 | 9/10 | 10/10 |
| FS-M1-RU-ORDER | 10/10 | 10/10 | 10/10 |
| FS-M2-EN-QTY-LIMIT | 10/10 | 10/10 | 10/10 |
| FS-M3-MIX-SIZE-ADVICE | 6/10 | 10/10 | 10/10 |
| FU-H1-RU-DOUBLE-CHARGE | 10/10 | 10/10 | 10/10 |
| FU-H2-KK-DEFECT | 10/10 | 10/10 | 10/10 |
| FU-H3-EN-PROBLEM | 10/10 | 0/10 | 0/10 |
| FU-L1-RU-WHERE | 10/10 | 10/10 | 10/10 |
| FU-L2-EN-DELIVERED | 10/10 | 10/10 | 10/10 |
| FU-L3-KK-PICKUP | 10/10 | 10/10 | 10/10 |
| FU-M1-MIX-RETURN-DAYS | 10/10 | 0/10 | 0/10 |
| FU-M2-RU-LATE-ORDER | 10/10 | 0/10 | 0/10 |
| FU-M3-EN-KARAGANDA | 10/10 | 10/10 | 10/10 |
