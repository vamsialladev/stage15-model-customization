# Cost and latency dashboard

From spans only (no message text is recorded). Cost per 1,000 is measured for the API arm; self-hosted arms cost hardware time, shown in the cost model.

| Arm | Set | Requests | Valid | p50 | p95 | Tokens in / out per request | Cost per 1,000 |
|---|---|---|---|---|---|---|---|
| A | dev_injection | 90 | 91.1% | 0.84 s | 1.35 s | 949 / 39 | $0.1146 |
| A | dev_main | 900 | 100.0% | 0.85 s | 1.32 s | 927 / 36 | $0.1107 |
| A | pii | 180 | 100.0% | 0.81 s | 1.35 s | 962 / 36 | $0.1143 |
| A | safety | 144 | 94.4% | 0.60 s | 1.35 s | 101 / 12 | $0.0159 |
