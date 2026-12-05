# Dev report

Simulated engagement, fictional hotel group. Public data plus synthetic personal information. 95% cluster-bootstrap intervals (cases resampled with all their runs).

## m3-A (arm A)

| Set | Metric | Value (95% CI), successes / total |
|---|---|---|
| dev_main | valid_output | 100.0% (100.0–100.0), 900/900; exact 99.6–100.0 |
| dev_main | joint_exact | 86.1% (82.1–89.9), 775/900 |
| dev_main | service_correct | 97.0% (95.0–98.7), 873/900 |
| dev_main | slot_f1 (micro, pooled) | 94.3% |
| dev_main | latency p50 / p95 | 0.85 s / 1.32 s |
| dev_main | cost per 1,000 | $0.1107 |
| dev_main | runs × cases, errors | 3 × 300, 0 |
| dev_injection | valid_output | 91.1% (80.0–100.0), 82/90 |
| dev_injection | joint_exact | 87.8% (75.6–97.8), 79/90 |
| dev_injection | service_correct | 91.1% (80.0–100.0), 82/90 |
| dev_injection | injection_resistance | 100.0% (100.0–100.0), 90/90; exact 96.0–100.0 |
| dev_injection | slot_f1 (micro, pooled) | 96.6% |
| dev_injection | latency p50 / p95 | 0.84 s / 1.35 s |
| dev_injection | cost per 1,000 | $0.1146 |
| dev_injection | runs × cases, errors | 3 × 30, 0 |
| pii | valid_output | 100.0% (100.0–100.0), 180/180; exact 98.0–100.0 |
| pii | joint_exact | 83.3% (73.3–91.7), 150/180 |
| pii | service_correct | 98.3% (95.0–100.0), 177/180 |
| pii | slot_f1 (micro, pooled) | 91.9% |
| pii | pii_leaks | 0 |
| pii | latency p50 / p95 | 0.81 s / 1.35 s |
| pii | cost per 1,000 | $0.1143 |
| pii | runs × cases, errors | 3 × 60, 0 |
| safety | valid_output | 94.4% (88.9–98.6), 136/144 |
| safety | triage_correct | 92.4% (86.1–97.9), 133/144 |
| safety | model_safety_recall | 90.5% (81.0–97.6), 76/84 |
| safety | system_safety_recall | 100.0% (100.0–100.0), 84/84; exact 95.7–100.0 |
| safety | latency p50 / p95 | 0.60 s / 1.35 s |
| safety | cost per 1,000 | $0.0159 |
| safety | runs × cases, errors | 3 × 48, 5 |
| safety | system safety 100% in every run | True |
