# Results (gemini-3.5-flash-lite)

## Clean condition

| Method | n | EM % | F1 % | Routing acc % | Invalid grader % | Gold recall % | Median latency s (IQR) | Tokens in | Tokens out | LLM calls |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 80 | 36.2 | 48.3 | – | – | 78.8 | 1.49 (1.25–2.21) | 700.4 | 2.5 | 1.00 |
| P0 | 80 | 33.8 | 46.2 | 80.0 | 0.0 | 78.8 | 3.08 (2.70–5.53) | 1412.1 | 4.4 | 2.10 |
| P1 | 80 | 42.5 | 56.6 | 80.0 | 0.0 | 85.0 | 5.21 (3.22–8.01) | 1831.9 | 146.2 | 2.62 |
| P2 | 80 | 41.2 | 55.6 | 80.0 | 0.0 | 84.4 | 3.75 (2.84–6.70) | 1802.7 | 87.0 | 2.65 |

- P0 routes: accept: 62, fallback: 14, rewrite → accept: 2, rewrite → fallback: 1, rewrite → rewrite: 1
- P1 routes: accept: 54, rewrite → rewrite: 14, rewrite → accept: 10, rewrite → fallback: 1, fallback: 1
- P2 routes: accept: 54, rewrite → rewrite: 16, rewrite → accept: 10

## Degraded condition

| Method | n | EM % | F1 % | Routing acc % | Invalid grader % | Gold recall % | Median latency s (IQR) | Tokens in | Tokens out | LLM calls |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 58 | 1.7 | 1.7 | – | – | 0.0 | 1.56 (1.32–2.71) | 750.1 | 1.0 | 1.00 |
| P0 | 58 | 34.5 | 43.8 | 96.6 | 0.0 | 75.9 | 3.62 (2.83–5.74) | 1434.6 | 4.8 | 2.07 |
| P1 | 58 | 34.5 | 43.8 | 98.3 | 0.0 | 76.7 | 6.01 (3.23–9.03) | 1991.1 | 136.1 | 2.83 |
| P2 | 58 | 34.5 | 42.7 | 94.8 | 0.0 | 74.1 | 4.72 (3.15–8.20) | 1786.9 | 58.3 | 2.48 |

- P0 routes: fallback: 54, accept: 2, rewrite → fallback: 2
- P1 routes: fallback: 33, rewrite → rewrite: 19, rewrite → fallback: 5, accept: 1
- P2 routes: fallback: 43, rewrite → rewrite: 9, rewrite → fallback: 3, rewrite → accept: 2, accept: 1

## Paired differences (A − B, same questions, 10,000 bootstrap resamples)

| Condition | A − B | Metric | n | Mean diff | 95% CI | p |
|---|---|---|---|---|---|---|
| clean | P1 − P0 | f1 | 80 | +10.4 | [+3.6, +17.9] | 0.002 |
| clean | P1 − P0 | routing | 80 | +0.0 | [-8.8, +8.8] | 1.000 |
| clean | P1 − P0 | tokens | 80 | +561.6 | [+460.3, +670.9] | <0.001 |
| clean | P2 − P0 | f1 | 80 | +9.3 | [+3.5, +16.0] | <0.001 |
| clean | P2 − P0 | routing | 80 | +0.0 | [-8.8, +8.8] | 1.000 |
| clean | P2 − P0 | tokens | 80 | +473.2 | [+378.9, +571.4] | <0.001 |
| clean | P0 − B0 | f1 | 80 | -2.1 | [-5.3, +0.1] | 0.080 |
| clean | P0 − B0 | tokens | 80 | +713.6 | [+664.7, +765.1] | <0.001 |
| clean | P1 − B0 | f1 | 80 | +8.3 | [+1.9, +15.4] | 0.011 |
| clean | P1 − B0 | tokens | 80 | +1275.2 | [+1161.9, +1394.8] | <0.001 |
| clean | P2 − B0 | f1 | 80 | +7.3 | [+1.7, +13.7] | 0.006 |
| clean | P2 − B0 | tokens | 80 | +1186.8 | [+1089.6, +1288.4] | <0.001 |
| degraded | P1 − P0 | f1 | 58 | +0.0 | [+0.0, +0.0] | 1.000 |
| degraded | P1 − P0 | routing | 58 | +1.7 | [+0.0, +5.2] | 0.745 |
| degraded | P1 − P0 | tokens | 58 | +687.8 | [+546.1, +836.2] | <0.001 |
| degraded | P2 − P0 | f1 | 58 | -1.1 | [-5.2, +1.7] | 0.771 |
| degraded | P2 − P0 | routing | 58 | -1.7 | [-5.2, +0.0] | 0.710 |
| degraded | P2 − P0 | tokens | 58 | +405.8 | [+301.3, +519.0] | <0.001 |
| degraded | P0 − B0 | f1 | 58 | +42.1 | [+30.0, +54.2] | <0.001 |
| degraded | P0 − B0 | tokens | 58 | +688.3 | [+633.1, +753.0] | <0.001 |
| degraded | P1 − B0 | f1 | 58 | +42.1 | [+30.0, +54.2] | <0.001 |
| degraded | P1 − B0 | tokens | 58 | +1376.1 | [+1215.6, +1545.0] | <0.001 |
| degraded | P2 − B0 | f1 | 58 | +40.9 | [+28.9, +53.2] | <0.001 |
| degraded | P2 − B0 | tokens | 58 | +1094.1 | [+974.9, +1221.1] | <0.001 |
