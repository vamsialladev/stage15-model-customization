# ADR 0002: Task and output schema

- **Status:** Accepted (2026-12-04)
- **Context:** The brief asks for "guest-request triage plus structured extraction (labels and fields), as in
  Stages 9/12". Stage 12's real-data task is "which service is this first message about" on MultiWOZ 2.2 (5 labels).
  Stage 9 used MultiWOZ 2.2's test split for real hotel dialogues. Labels and fields must be real annotations, not
  mine.
- **Decision:** one JSON line: `service` (Stage 12's 5 labels) plus `slots` (MultiWOZ 2.2's own slot names and the
  dialogue state at the first user turn). Primary metric: joint exact match. Strict contract as in Stage 12: the whole
  answer must parse; no code fences; no extra text.
- **Why:** real labels and real fields from the same annotation; reuses Stage 12's selection rule and its dev cases,
  so its stored rows compare; extraction is where a small tuned model is most often said to win (format and slot
  naming conventions), so it is a fair test for fine-tuning.
- **Trade-off:** MultiWOZ slot annotations are noisy and joint exact match is harsh; slot F1 is reported beside it.
  First messages only, so the task is easier than real multi-turn triage.
- **Result:** pending.
