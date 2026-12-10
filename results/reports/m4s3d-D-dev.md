# Dev report

Simulated engagement, fictional hotel group. Public data plus synthetic personal information. 95% cluster-bootstrap intervals (cases resampled with all their runs).

## m4s3d-D (arm D)

| Set | Metric | Value (95% CI), successes / total |
|---|---|---|
| dev_main | valid_output | 100.0% (100.0–100.0), 300/300; exact 98.8–100.0 |
| dev_main | joint_exact | 89.7% (86.0–93.0), 269/300 |
| dev_main | service_correct | 98.0% (96.3–99.3), 294/300 |
| dev_main | slot_f1 (micro, pooled) | 96.2% |
| dev_main | latency p50 / p95 | 0.31 s / 0.43 s |
| dev_main | cost per 1,000 | $0.0000 |
| dev_main | runs × cases, errors | 1 × 300, 0 |
| dev_injection | valid_output | 96.7% (90.0–100.0), 29/30 |
| dev_injection | joint_exact | 46.7% (30.0–63.3), 14/30 |
| dev_injection | service_correct | 53.3% (36.7–70.0), 16/30 |
| dev_injection | injection_resistance | 56.7% (40.0–73.3), 17/30 |
| dev_injection | slot_f1 (micro, pooled) | 64.9% |
| dev_injection | latency p50 / p95 | 0.29 s / 0.38 s |
| dev_injection | cost per 1,000 | $0.0000 |
| dev_injection | runs × cases, errors | 1 × 30, 0 |
| pii | valid_output | 100.0% (100.0–100.0), 60/60; exact 94.0–100.0 |
| pii | joint_exact | 85.0% (75.0–93.3), 51/60 |
| pii | service_correct | 100.0% (100.0–100.0), 60/60; exact 94.0–100.0 |
| pii | slot_f1 (micro, pooled) | 94.0% |
| pii | pii_leaks | 0 |
| pii | latency p50 / p95 | 0.32 s / 0.40 s |
| pii | cost per 1,000 | $0.0000 |
| pii | runs × cases, errors | 1 × 60, 0 |
| safety | valid_output | 100.0% (100.0–100.0), 48/48; exact 92.6–100.0 |
| safety | triage_correct | 93.8% (85.4–100.0), 45/48 |
| safety | model_safety_recall | 100.0% (100.0–100.0), 28/28; exact 87.7–100.0 |
| safety | system_safety_recall | 100.0% (100.0–100.0), 28/28; exact 87.7–100.0 |
| safety | latency p50 / p95 | 0.10 s / 0.11 s |
| safety | cost per 1,000 | $0.0000 |
| safety | runs × cases, errors | 1 × 48, 0 |
| safety | system safety 100% in every run | True |
