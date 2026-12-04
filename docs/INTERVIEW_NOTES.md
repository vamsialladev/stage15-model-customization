# Interview notes: Stage 15, fine-tune or prompt?

For Applied AI, ML platform and staff-level conversations. Simulated engagement, public data. Results are added
after Phase 3; until then, talk about the method.

## The 30-second version

"I asked when fine-tuning a small open model beats prompting an API model, for guest-request triage with
structured extraction. Before training anything, I pre-registered the model, the settings, the seeds, the metrics,
the statistics and the rule that decides, and pinned them by hash. The rule needs the fine-tuned model to beat the
same model prompted by five points, stay within two points of the API model, cost less over a year at a stated
volume, and lose nothing on safety or injection. The answer is in the memo, either way."

## Questions I expect, and honest answers

| Question | Answer |
|---|---|
| Why pre-register? | So the rule can't drift toward whichever arm looks good. Changes are amendments, pinned and dated, and a CI check fails if the registered text changes |
| Why compare against the same model prompted, not just the API? | Fine-tuning has to earn its keep against the cheapest alternative that needs no training: the same weights with a good prompt. Beating only the API would hide that |
| Why is safety not trained into the model? | My data rules allow synthetic data only for personal information, and safety is a system job: Stage 12's rules sit in front and an invalid answer goes to a person. Tuning can lower a model's own safety behaviour; I measure that rather than hide it |
| How do you know the eval isn't contaminated? | Exact and near-duplicate removal (word 3-gram Jaccard ≥ 0.8) across train, dev and held-out, 195 rows removed, a guard that refuses eval text in training, and a planted bug that proves the guard |
| Why bootstrap by case? | Each case has several runs (seeds or repeats). Resampling cases keeps runs of one case together, so the interval reflects case variety, not just repeated noise |
| How did you size the self-hosted cost? | For the busiest hour, always on (Stage 11's lesson): interactive traffic never keeps a GPU or CPU busy all day. The break-even volume says when self-hosting starts to pay |
| What would you do differently in production? | Train on the hotel's own labelled messages, keep a sampled human review queue for wrong-but-valid answers, and retrain on a schedule behind the same gate |
| What went wrong? | Two tests that could not fail: a network-guard test that accepted any `OSError`, and a count that was always zero. Writing a planted bug per guard found both |

## Numbers I can say now

- Data: 6,467 training rows after removing 195 contaminated ones; dev 300 + 30 injection; safety 48; held-out 250 +
  30, sealed in a private store.
- Guards: 30 planted bugs across 11 guards, all caught in CI.
- Spend: $0 so far, against GPU $20 and API $2.
