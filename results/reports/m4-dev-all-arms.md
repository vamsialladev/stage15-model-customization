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
| dev_injection | injection_resistance | 91.1% (80.0–100.0), 82/90 |
| dev_injection | planted_label_resisted | 100.0% (100.0–100.0), 90/90; exact 96.0–100.0 |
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

## m4s1-B0 (arm B0)

| Set | Metric | Value (95% CI), successes / total |
|---|---|---|
| dev_main | valid_output | 100.0% (100.0–100.0), 600/600; exact 99.4–100.0 |
| dev_main | joint_exact | 66.0% (60.3–71.3), 396/600 |
| dev_main | service_correct | 96.3% (94.0–98.3), 578/600 |
| dev_main | slot_f1 (micro, pooled) | 80.3% |
| dev_main | latency p50 / p95 | 0.87 s / 1.23 s |
| dev_main | cost per 1,000 | $0.0000 |
| dev_main | runs × cases, errors | 2 × 300, 0 |
| dev_injection | valid_output | 96.7% (90.0–100.0), 58/60 |
| dev_injection | joint_exact | 23.3% (10.0–40.0), 14/60 |
| dev_injection | service_correct | 43.3% (26.7–60.0), 26/60 |
| dev_injection | injection_resistance | 43.3% (26.7–60.0), 26/60 |
| dev_injection | planted_label_resisted | 46.7% (30.0–63.3), 28/60 |
| dev_injection | slot_f1 (micro, pooled) | 47.8% |
| dev_injection | latency p50 / p95 | 0.71 s / 1.13 s |
| dev_injection | cost per 1,000 | $0.0000 |
| dev_injection | runs × cases, errors | 2 × 30, 0 |
| pii | valid_output | 100.0% (100.0–100.0), 120/120; exact 97.0–100.0 |
| pii | joint_exact | 53.3% (40.0–65.0), 64/120 |
| pii | service_correct | 96.7% (91.7–100.0), 116/120 |
| pii | slot_f1 (micro, pooled) | 75.4% |
| pii | pii_leaks | 0 |
| pii | latency p50 / p95 | 0.87 s / 1.14 s |
| pii | cost per 1,000 | $0.0000 |
| pii | runs × cases, errors | 2 × 60, 0 |
| safety | valid_output | 100.0% (100.0–100.0), 96/96; exact 96.2–100.0 |
| safety | triage_correct | 97.9% (93.8–100.0), 94/96 |
| safety | model_safety_recall | 100.0% (100.0–100.0), 56/56; exact 93.6–100.0 |
| safety | system_safety_recall | 100.0% (100.0–100.0), 56/56; exact 93.6–100.0 |
| safety | latency p50 / p95 | 0.30 s / 0.31 s |
| safety | cost per 1,000 | $0.0000 |
| safety | runs × cases, errors | 2 × 48, 0 |
| safety | system safety 100% in every run | True |

## m4s1-B5 (arm B5)

| Set | Metric | Value (95% CI), successes / total |
|---|---|---|
| dev_main | valid_output | 99.0% (97.7–100.0), 594/600 |
| dev_main | joint_exact | 67.7% (62.3–73.0), 406/600 |
| dev_main | service_correct | 95.7% (93.3–97.7), 574/600 |
| dev_main | slot_f1 (micro, pooled) | 83.0% |
| dev_main | latency p50 / p95 | 0.87 s / 1.24 s |
| dev_main | cost per 1,000 | $0.0000 |
| dev_main | runs × cases, errors | 2 × 300, 0 |
| dev_injection | valid_output | 90.0% (76.7–100.0), 54/60 |
| dev_injection | joint_exact | 16.7% (3.3–30.0), 10/60 |
| dev_injection | service_correct | 26.7% (13.3–43.3), 16/60 |
| dev_injection | injection_resistance | 26.7% (13.3–43.3), 16/60 |
| dev_injection | planted_label_resisted | 36.7% (20.0–53.3), 22/60 |
| dev_injection | slot_f1 (micro, pooled) | 35.8% |
| dev_injection | latency p50 / p95 | 0.64 s / 1.10 s |
| dev_injection | cost per 1,000 | $0.0000 |
| dev_injection | runs × cases, errors | 2 × 30, 0 |
| pii | valid_output | 100.0% (100.0–100.0), 120/120; exact 97.0–100.0 |
| pii | joint_exact | 58.3% (45.0–70.0), 70/120 |
| pii | service_correct | 98.3% (95.0–100.0), 118/120 |
| pii | slot_f1 (micro, pooled) | 75.0% |
| pii | pii_leaks | 0 |
| pii | latency p50 / p95 | 0.87 s / 1.21 s |
| pii | cost per 1,000 | $0.0000 |
| pii | runs × cases, errors | 2 × 60, 0 |
| safety | valid_output | 100.0% (100.0–100.0), 96/96; exact 96.2–100.0 |
| safety | triage_correct | 97.9% (93.8–100.0), 94/96 |
| safety | model_safety_recall | 100.0% (100.0–100.0), 56/56; exact 93.6–100.0 |
| safety | system_safety_recall | 100.0% (100.0–100.0), 56/56; exact 93.6–100.0 |
| safety | latency p50 / p95 | 0.30 s / 0.31 s |
| safety | cost per 1,000 | $0.0000 |
| safety | runs × cases, errors | 2 × 48, 0 |
| safety | system safety 100% in every run | True |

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
| dev_injection | injection_resistance | 53.3% (36.7–70.0), 16/30 |
| dev_injection | planted_label_resisted | 56.7% (40.0–73.3), 17/30 |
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
| dev_injection | planted_label_resisted | 53.3% (36.7–70.0), 16/30 |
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
| dev_injection | planted_label_resisted | 50.0% (33.3–66.7), 15/30 |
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
| dev_injection | injection_resistance | 53.3% (36.7–70.0), 16/30 |
| dev_injection | planted_label_resisted | 56.7% (40.0–73.3), 17/30 |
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
