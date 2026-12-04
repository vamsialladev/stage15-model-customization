# Verification log

Every check, run and number, with how it was produced. Newest last. Simulated engagement, fictional hotel group.

| # | Date (UTC) | What | How | Result |
|---|---|---|---|---|
| 1 | 2026-12-04 | Earlier stages reviewed (read-only) | Stage 12 plan, handoff, registration 004, guardrails; Stage 11 RunPod setup, decisions D-013 to D-024, cost model, spend; Stage 10 private store pattern; Stage 14 hooks | Task, sets, prompts and lessons reused as cited in `docs/plan.md` |
| 2 | 2026-12-04 | Model and dataset pins | Hugging Face API JSON for 5 models and 3 datasets, read through the web-fetch agent; values copied, none inferred | Qwen3-4B-Instruct-2507 `cdbee75f…`, Apache-2.0, 4,022,468,096 params, not gated; deepset/prompt-injections `4f61ecb0…` (train 546, test 116); MultiWOZ HF card Apache-2.0 |
| 3 | 2026-12-04 | Public repo created with protections first | `gh repo create --public`; `PATCH security_and_analysis` (secret scanning, push protection) and Dependabot endpoints **before** `git push` | Secret scanning enabled, push protection enabled, Dependabot security updates enabled |
| 4 | 2026-12-04 | First commit's secret scan | gitleaks v8.30.1 pre-commit (staged) and pre-push (history) hooks, pinned image | "no leaks found"; pre-push: 1 commit scanned, no leaks |
| 5 | 2026-12-04 | Branch protection on `main` | `PUT /branches/main/protection` | Required checks Secret scan, Repo guard; force push off; deletion off; admins included |
| 6 | 2026-12-04 | Private store pushed | gitleaks pre-commit hook, pre-push hook, `gh repo view` | "no leaks found"; visibility PRIVATE |
