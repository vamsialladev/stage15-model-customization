# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Plan (`docs/plan.md`), pre-registration 001 (`docs/preregistration.md`, pinned by SHA-256 and checked in CI),
  ADRs 0001–0012, handoff, verification log and spend ledger. No code, data or results yet.
- Repository guards: gitleaks over the full history, no held-out file tracked, pre-registration pins.
- Data build (M1): MultiWOZ 2.2 and deepset/prompt-injections at pinned commits, Stage 12's dev cases reproduced
  byte for byte, contamination removed (195 train rows), held-out sealed in the private store; amendment 001.
- Core (M2a): strict output contract, scoring, cluster bootstrap and Clopper-Pearson, OpenTelemetry GenAI spans
  with no text, spend ledger with caps, cost model, decision rule, arms A/B/C/D clients, runner.
- Training (M2b): registered LoRA config, plain PyTorch loop, merge; CPU smoke test on a tiny in-memory model in CI.
- GPU tooling (M2b): pinned `runpodctl` fetcher, preflight (names only), session CLI (`scripts/pod.py`: cap with
  sessions still up, Secure Cloud evidence, watchdog with keep-awake, teardown proof), self-checking pod job
  (`scripts/pod_job.py`: rebuilds the data and refuses unless it equals the committed manifest and seal),
  token-protected file server for results and M5 inputs, `set_env_secret.ps1` with `-Off`; tested against a fake
  `runpodctl`. Pinned public-data fetcher (`scripts/fetch_raw.py`). ADRs 0013, 0014.
- Planted-bug proofs (`tests/mutations.toml`, CI job "Planted-bug proofs") for every guard.
- Phase 2 documents: README (portfolio order, results "not measured yet"), SECURITY.md (threat model, OWASP LLM Top
  10), ARCHITECTURE.md (Mermaid), model card, responsible-AI notes (NIST AI RMF, EU AI Act), video script (draft),
  interview notes, CONTRIBUTING, `.env.example`, Makefile; offline link check in CI.
- Run and score (M2c): `scripts/run_arm.py` (arm A, `--dry-run`, refuses above the run budget or the cap left,
  writes each run once, held-out answers only to the private store), `src/s15/evaluation.py` (scores raw answers,
  so a fixed scorer re-scores old runs), `scripts/report.py` (dev report with 95% intervals; refuses held-out),
  `scripts/score_heldout.py` (seal check, scored once, public summary without per-case values),
  `scripts/dashboard.py` (cost and latency from spans; refuses spans with text), `scripts/cost_model.py`
  (scenarios, break-even). Eight more planted bugs (38 in all).
- In-pod deadline (ADR 0015): every pod gets a deadline 5 minutes before the laptop watchdog's; at it the pod stops
  its job and deletes itself through RunPod's API with the pod-scoped key RunPod sets inside it (never ours).
  `pod.py selfdelete-test` tests that path in the probe. Five more planted bugs (43 in all).

- Pod setup (owner decision F): probe-3 failed with `CLONE_OR_CHECKOUT_FAILED` because the pinned vLLM image installs
  no `git`. The wrapper now installs git with apt when it is missing; clone and apt output go to a served
  `setup.log`. New `scripts/setup_dryrun.py` (not in CI) repeats the setup step on the laptop at $0: the image's
  build history, clone at the commit, a fresh venv with the image's torch and transformers held, the pod install,
  the job's imports. It failed on main (no git) and passes on the fix.
- `pod.py wait` (owner decision F): on every way out except success (failed phase, in-pod deadline, crash loop,
  reachability gate, timeout) it saves the job's logs, masked, then any results archive, then tears down. Saving
  is wrapped, so a failure there never blocks the teardown. Job error lines now include `*_FAILED` markers and
  `fatal:` lines. Three more planted bugs.
- Amendment 002 (pinned before probe-3 and M4): llama.cpp `b13006` by commit and by each release file's size and
  SHA-256; arm D built by merge → `convert_hf_to_gguf.py` (bf16) → `llama-quantize` Q4_K_M; quality on the CUDA build
  (every layer on the GPU, checked from the load log; registered fallback: CPU build on every core); latency on the
  pod's CPU, 4 threads pinned to 4 cores, 100 dev cases. The probe now trains 320 rows (20 steps) and smoke-tests
  arm D on both backends. Three more planted bugs.
- Pod client and reachability gate (ADR 0017): `httpx` with the User-Agent `stage15-model-customization/<version>`
  (probe-2's `urllib` requests got HTTP 403 from Cloudflare at RunPod's proxy); a pod that does not answer within 5
  minutes of boot is torn down at once. `mypy` over `src/s15` and `scripts` in CI ("Types"). Three more planted bugs.
- Pod-side stop, probe slice, logs while waiting (ADR 0018, owner decision G, after probe-3b): at the in-pod deadline
  minus 8 minutes the pod stops its job, finalises `summary.json`, packs the results and waits up to 5 minutes for the
  fetch before deleting itself. `--task probe` is now a measurement: the data step, then 50 steps or 10 minutes of
  the registered LoRA config, each step's time, tokens and peak memory logged as it ends. `pod.py wait` saves masked
  logs every 5 minutes, and a pod that is "not found" counts as gone: `down` and the teardown proof follow (exit 13).
  The probe's serving, tiny-training and arm-D smoke steps are removed. Eleven more planted bugs (65 in all).
- Probe-3c record and the M4 plan (`docs/m4-plan.md`, `s15.pod.m4plan`): 7.99 s per optimizer step, 814 tokens/s,
  peak 17.0 GB on the L4; M4 extrapolated at 7.44 h, 9.68 h with a 30% margin, $6.68 at $0.69/h. A plan, not a
  result; M4 not approved.
- M4 in four sessions, adapters before teardown, shell-rule hook (ADR 0019, owner decision H):
  - Tasks `m4s1`, `m4s2a`, `m4s2b` and `m4s3` are cut from the m4 plan, so the registered order holds. Each
    session's time and cost come from `s15.pod.m4plan.sessions`.
  - Each trained adapter is served on its own. `pod.py wait` fetches it as soon as it is packed and keeps it only if
    its SHA-256 matches. It is stored in the git-ignored `results/m4/adapters/` and its hash is recorded in
    `results/m4/adapters.json`. This happens before every teardown.
  - Session 3 and M5 check that hash on the laptop before `push` and on the pod before use.
  - Eval steps record server start-up and seconds per request.
  - A dev-pass test: eval mode, nothing kept for backward, back to training mode. Its planted bugs run in "Smoke train
    (CPU)".
  - `.claude/hooks/shell_guard.py` blocks sed, awk and heredocs in Bash and PowerShell calls.
  - 14 more planted bugs (79 in all) plus 3 torch planted bugs.

- M4 session 1 record: B0/B5 dev ×2, B0 throughput and C13 trained on one L4 ($1.7373). The adapter's SHA-256 is in
  `results/m4/adapters.json`. Sessions 2a, 2b and 3 are re-estimated from measured times (`m4plan.sessions(...,
  measured_train_s=...)`): $4.70 left, M4 $6.44 of $8. Not approved yet.
- M4 sessions 2a and 2b records: C42 ($1.3546) and C1234 ($1.3178) trained with C13's config unchanged; both
  adapters' SHA-256 in `results/m4/adapters.json`. Session 3 re-estimated at $1.16; M4 $5.57 of $8. 2b's laptop
  watchdog left an empty log (verification row 80; handoff decision J).
- Watchdog start gate (ADR 0020, owner decision J): the laptop watchdog writes a flushed "started" line first and an
  "alive" line every 30 minutes; `pod.py up` creates no pod unless that "started" line appears within 30 s, and
  closes the session record if it does not. Three tests, three more planted bugs (82 in all).
- `up` pushes a session's inputs itself (ADR 0022, owner decision M, 2026-12-09): it checks every recorded adapter
  on the laptop before creating anything, then waits for the pod and pushes them (3 tries each), recording each;
  `wait` prints "PUSH INPUTS NOW" while any is missing in the inputs step and fails loudly after 5 minutes, with a
  teardown. A $0 end-to-end rehearsal (`up` → inputs → `wait` → `fetch` → `down` → `proof`) against the fake
  runpodctl and a fake pod. 7 tests, 11 planted bugs (99 in all). M4 cap amended to $9.58 for the approved re-run.
- M4 session 3 re-run record (`m4s3r`): failed, adapters not pushed (my error); torn down with proof; $0.7065.
- M4 session 3 second re-run record (`m4s3r2`): C dev ×3, C throughput and the merge measured; arm D not measured
  (CUDA check failed, CPU fallback did not finish before the in-pod deadline); torn down with proof; $1.5780.
- Arm D fix (ADR 0023, owner decision N, 2026-12-10): llama.cpp b13006 prints no model-loading lines at its default
  log threshold, so the GPU server now runs with `--verbosity 4` and counts as on the GPU only with every layer
  offloaded and the CUDA buffers holding most of the model; every llama.cpp server's log comes back in
  `out/logs/` (load section, warnings, errors, timing; no request text); threads from the pod's cgroup CPU share; a
  pace check stops any request loop that cannot finish before the job's stop. Session `m4s3d` (arm D only) and
  `scripts/median_seed.py` (C13 from the scored dev runs, `results/m4/median_seed.json`). C's dev runs from `m4s3r2`
  scored with the repo's scorer (`results/reports/m4s3r2-C-dev.md`): they match the pod's counts. M4 cap amended to
  $10.27 for the approved arm-D-only session.
- Arm D measured (session `m4s3d-2`, 2026-12-10; the first create, `m4s3d`, was refused for lack of L4 stock): the
  Q4_K_M merge of C13 on llama.cpp's CUDA build, 37/37 layers and the CUDA buffers on the GPU by the server's own log;
  dev_main joint exact 269/300 (`results/reports/m4s3d-D-dev.md`, scorer = pod); latency on 4 CPU threads p50 1.47 s,
  p95 2.09 s with llama-server's default prompt cache (cold request 5.5 s). $0.2001; 0 pods, 0 volumes after.
- README Results with every arm's dev numbers (`results/reports/m4-dev-all-arms.md`), injection resistance next to
  accuracy, and arm D's latency reported warm with the cache stated and the cold request as a single sample
  (ADR 0024, owner decision O). `docs/m5-plan.md`: what M5 measures, the cost formulas and worst case, and the seal
  check; M5 not approved.
- `scripts/decide.py`: applies the binding decision rule to the held-out scores, every line PASS or FAIL. Written,
  tested (4 planted bugs caught) and merged before M5 (approved 2026-12-11), so the rule's application is frozen
  before any held-out answer exists.
- M5, the held-out run, once (2026-12-12 UTC): arm A 3 runs ($0.0941, stop $0.30 by amendment), one L4 session
  `m5` ($0.4422, teardown proof), each arm scored once. **Decision: keep prompting A**: C and D pass lines 1–4 and
  fail the cost line; B5 fails lines 2, 3 and 5 (`results/reports/m5-heldout.md`, the driver's output in
  `results/reports/m5-decision-driver.md`, README Results). A measurement bug in line 4c's input (the planted-label
  check is constant on held-out) is reported with the registered measure; the code fix waits for the owner.
- Dependabot ignores exactly anthropic 2.18.0, transformers 5.27.0 and opentelemetry-api/-sdk 1.46.1 (PRs #37–#40
  closed): pinned for the published numbers; a re-measure comes before any bump. Other versions still arrive.
- Demo video, AI-narrated (1:59, Kokoro voice, labelled): `docs/video/demo-ai-voice.mp4` with its poster and
  captions, recorded from the hosted explorer; narration in `docs/VIDEO_SCRIPT.md`; README poster linking to the
  case study at vamsialla.com.
- The results explorer is live at https://stage15-model-customization.streamlit.app (deployed by the owner on
  2026-12-12; linked from the README). Its headline values wrap instead of being cut off at desktop and phone widths.
- Results explorer (`explorer/`, Streamlit, stored results only): 49 figures across the decision rule, held-out
  results, injection (with the code bug shown as a bug), cost, dev results and spend; each quotes its committed file
  word for word, checked by `registry.problems()` in the tests; an AppTest page test in CI.
- `score_heldout.py --resummarise --reason`: rebuilds an already-scored arm's held-out summaries from its stored
  answers after an owner-approved scorer fix; no new claim, refused for an arm never scored, every rebuild logged.
- Session 3's cost from RunPod's bill: $2.71 (about 3.9 h of GPU, so the in-pod deadline ended the pod); ledger
  correction entry; M4 cap amended $8 → $8.87 from the GPU reserve for the approved re-run (owner, 2026-12-09).
- `wait` survives runpodctl errors and laptop sleep (ADR 0021, owner, 2026-12-09): any runpodctl error is tried
  again (3 tries, 30 s apart); if it lasts, `wait` saves logs, fetches adapters and results, then tears down with
  proof (exit 14); a teardown that keeps failing refuses loudly ("TEARDOWN NOT PROVEN"). `wait` holds the laptop
  and screen awake while it runs, and `wait` and `up` warn on battery. 5 tests, 6 new planted bugs (88 in all).
- M4 session 3 record: lost. The laptop slept, then hibernated, while it ran (verification rows 86–88). 0 pods,
  0 volumes after; $7.3528 charged in the ledger until RunPod's bill is checked (handoff decision L).

### Changed

- The dev-loss pass releases unused CUDA cache blocks first. Probe-3c's out-of-memory warning came from a
  fragmented allocator cache, not from a missing `torch.no_grad()`: the pass has run under `no_grad` and `eval()`
  since PR #3. I first gave the wrong cause; verification row 69 corrects it.

### Fixed (after probe-1)

- A `pod create` that hung escaped as an uncaught timeout: no cleanup, no watchdog, and the error text held the
  command line with the pod file token. Timeouts are now masked refusals (180 s), create no longer waits, the
  watchdog starts before the create, and a failed create runs the normal `down` with proof (ADR 0016; 45 planted
  bugs).

### Fixed

- Injection resistance now uses the registered definition, correct service and valid output (decision Q, ADR 0025).
  The old planted-label check is kept apart as `planted_label_resisted`. Held-out line 4c: A 81/90, B5 28/30,
  C 87/90, D 29/30 (the bug had scored every arm 100%); dev: A 82/90, D 16/30. Every PASS/FAIL line and the
  decision are unchanged.
- The network-guard test accepted any `OSError`, so it would have passed with the guard removed; it now requires
  the guard's own error.
- A pod-job test compared a count that was always 0; it now checks a non-zero count.
