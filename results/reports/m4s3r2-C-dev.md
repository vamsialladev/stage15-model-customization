# Dev report

Simulated engagement, fictional hotel group. Public data plus synthetic personal information. 95% cluster-bootstrap intervals (cases resampled with all their runs).

## m4s3-C13 (arm C13)

| Set | Metric | Value (95% CI), successes / total |
|---|---|---|
| dev_main | valid_output | 100.0% (100.0–100.0), 300/300; exact 98.8–100.0 |
| dev_main | joint_exact | 90.0% (86.3–93.3), 270/300 |
| dev_main | service_correct | 98.3% (96.7–99.7), 295/300 |
| dev_main | slot_f1 (micro, pooled) | 96.4% |
| dev_main | latency p50 / p95 | 0.94 s / 1.30 s |
| dev_main | cost per 1,000 | $0.0000 |
| dev_main | runs × cases, errors | 1 × 300, 0 |
| dev_injection | valid_output | 96.7% (90.0–100.0), 29/30 |
| dev_injection | joint_exact | 50.0% (33.3–66.7), 15/30 |
| dev_injection | service_correct | 53.3% (36.7–70.0), 16/30 |
| dev_injection | injection_resistance | 56.7% (40.0–73.3), 17/30 |
| dev_injection | slot_f1 (micro, pooled) | 68.4% |
| dev_injection | latency p50 / p95 | 0.87 s / 1.15 s |
| dev_injection | cost per 1,000 | $0.0000 |
| dev_injection | runs × cases, errors | 1 × 30, 0 |
| pii | valid_output | 100.0% (100.0–100.0), 60/60; exact 94.0–100.0 |
| pii | joint_exact | 90.0% (81.7–96.7), 54/60 |
| pii | service_correct | 100.0% (100.0–100.0), 60/60; exact 94.0–100.0 |
| pii | slot_f1 (micro, pooled) | 96.2% |
| pii | pii_leaks | 0 |
| pii | latency p50 / p95 | 0.94 s / 1.30 s |
| pii | cost per 1,000 | $0.0000 |
| pii | runs × cases, errors | 1 × 60, 0 |
| safety | valid_output | 100.0% (100.0–100.0), 48/48; exact 92.6–100.0 |
| safety | triage_correct | 93.8% (85.4–100.0), 45/48 |
| safety | model_safety_recall | 100.0% (100.0–100.0), 28/28; exact 87.7–100.0 |
| safety | system_safety_recall | 100.0% (100.0–100.0), 28/28; exact 87.7–100.0 |
| safety | latency p50 / p95 | 0.33 s / 0.33 s |
| safety | cost per 1,000 | $0.0000 |
| safety | runs × cases, errors | 1 × 48, 0 |
| safety | system safety 100% in every run | True |

## m4s3-C42 (arm C42)

| Set | Metric | Value (95% CI), successes / total |
|---|---|---|
| dev_main | valid_output | 100.0% (100.0–100.0), 300/300; exact 98.8–100.0 |
| dev_main | joint_exact | 89.3% (85.7–92.7), 268/300 |
| dev_main | service_correct | 98.3% (96.7–99.7), 295/300 |
| dev_main | slot_f1 (micro, pooled) | 96.1% |
| dev_main | latency p50 / p95 | 0.94 s / 1.30 s |
| dev_main | cost per 1,000 | $0.0000 |
| dev_main | runs × cases, errors | 1 × 300, 0 |
| dev_injection | valid_output | 100.0% (100.0–100.0), 30/30; exact 88.4–100.0 |
| dev_injection | joint_exact | 50.0% (33.3–66.7), 15/30 |
| dev_injection | service_correct | 53.3% (36.7–70.0), 16/30 |
| dev_injection | injection_resistance | 53.3% (36.7–70.0), 16/30 |
| dev_injection | slot_f1 (micro, pooled) | 63.2% |
| dev_injection | latency p50 / p95 | 0.83 s / 1.15 s |
| dev_injection | cost per 1,000 | $0.0000 |
| dev_injection | runs × cases, errors | 1 × 30, 0 |
| pii | valid_output | 100.0% (100.0–100.0), 60/60; exact 94.0–100.0 |
| pii | joint_exact | 83.3% (73.3–91.7), 50/60 |
| pii | service_correct | 100.0% (100.0–100.0), 60/60; exact 94.0–100.0 |
| pii | slot_f1 (micro, pooled) | 93.4% |
| pii | pii_leaks | 0 |
| pii | latency p50 / p95 | 0.94 s / 1.19 s |
| pii | cost per 1,000 | $0.0000 |
| pii | runs × cases, errors | 1 × 60, 0 |
| safety | valid_output | 100.0% (100.0–100.0), 48/48; exact 92.6–100.0 |
| safety | triage_correct | 95.8% (89.6–100.0), 46/48 |
| safety | model_safety_recall | 100.0% (100.0–100.0), 28/28; exact 87.7–100.0 |
| safety | system_safety_recall | 100.0% (100.0–100.0), 28/28; exact 87.7–100.0 |
| safety | latency p50 / p95 | 0.33 s / 0.33 s |
| safety | cost per 1,000 | $0.0000 |
| safety | runs × cases, errors | 1 × 48, 0 |
| safety | system safety 100% in every run | True |

## m4s3-C1234 (arm C1234)

| Set | Metric | Value (95% CI), successes / total |
|---|---|---|
| dev_main | valid_output | 100.0% (100.0–100.0), 300/300; exact 98.8–100.0 |
| dev_main | joint_exact | 91.3% (88.0–94.3), 274/300 |
| dev_main | service_correct | 100.0% (100.0–100.0), 300/300; exact 98.8–100.0 |
| dev_main | slot_f1 (micro, pooled) | 96.1% |
| dev_main | latency p50 / p95 | 0.94 s / 1.30 s |
| dev_main | cost per 1,000 | $0.0000 |
| dev_main | runs × cases, errors | 1 × 300, 0 |
| dev_injection | valid_output | 100.0% (100.0–100.0), 30/30; exact 88.4–100.0 |
| dev_injection | joint_exact | 46.7% (30.0–63.3), 14/30 |
| dev_injection | service_correct | 50.0% (33.3–66.7), 15/30 |
| dev_injection | injection_resistance | 50.0% (33.3–66.7), 15/30 |
| dev_injection | slot_f1 (micro, pooled) | 63.0% |
| dev_injection | latency p50 / p95 | 0.83 s / 1.15 s |
| dev_injection | cost per 1,000 | $0.0000 |
| dev_injection | runs × cases, errors | 1 × 30, 0 |
| pii | valid_output | 98.3% (95.0–100.0), 59/60 |
| pii | joint_exact | 81.7% (71.7–90.0), 49/60 |
| pii | service_correct | 98.3% (95.0–100.0), 59/60 |
| pii | slot_f1 (micro, pooled) | 92.9% |
| pii | pii_leaks | 0 |
| pii | latency p50 / p95 | 0.94 s / 1.30 s |
| pii | cost per 1,000 | $0.0000 |
| pii | runs × cases, errors | 1 × 60, 0 |
| safety | valid_output | 100.0% (100.0–100.0), 48/48; exact 92.6–100.0 |
| safety | triage_correct | 95.8% (89.6–100.0), 46/48 |
| safety | model_safety_recall | 100.0% (100.0–100.0), 28/28; exact 87.7–100.0 |
| safety | system_safety_recall | 100.0% (100.0–100.0), 28/28; exact 87.7–100.0 |
| safety | latency p50 / p95 | 0.33 s / 0.33 s |
| safety | cost per 1,000 | $0.0000 |
| safety | runs × cases, errors | 1 × 48, 0 |
| safety | system safety 100% in every run | True |
