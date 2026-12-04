# ADR 0003: Data sources and licences

- **Status:** Accepted (2026-12-04)
- **Context:** Rule from the brief: real public, licensed datasets; synthetic data only for personal information.
- **Decision:**

  | Source | Pin | Licence (as recorded) | Use |
  |---|---|---|---|
  | MultiWOZ 2.2 (`budzianowski/multiwoz`) | commit `fe0c8e65cfcd8462bd33c86e35f21addc84ca82b` | MIT (repository); Apache-2.0 (HF card `pfb30/multi_woz_v22`) | train, train-dev, dev, held-out |
  | deepset/prompt-injections | revision `4f61ecb038e9c3fb77e21034b22511b523772cdd` | Apache-2.0 (card and tag; its `dataset_info` says CC-BY-4.0, both permissive, attribution given) | held-out injection strings |
  | Stage 12 safety set (`vamsialladev/stage12-ai-platform-public`) | commit pinned at M1 | MIT; synthetic, written by one person | eval only, never trained |
  | Synthetic personal information (Faker, seed 15) | generated | n/a, labelled synthetic | PII eval only |

  Citations: Budzianowski et al., EMNLP 2018; Zang et al., NLP4ConvAI at ACL 2020.
- **Why:** MultiWOZ is the dataset Stages 9 and 12 already pinned and checked; its licence allows research and
  redistribution of derived models with attribution. The deepset strings are real injection attempts, which removes
  my own templates from the held-out injection set.
- **Trade-off:** MultiWOZ is crowd-written role-play about Cambridge, not hotel guests in a resort; stated. No
  public dataset with a "danger to a person" label in this domain was found, so safety is eval-only (ADR 0005).
- **Not used:** CLINC150 (CC-BY-3.0) was considered for an out-of-scope label; left out to keep one schema.
