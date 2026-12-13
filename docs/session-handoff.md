# Session handoff

> Stage 15 of a simulated hotel-group engagement. Updated 2026-12-12.

> **Open the next Stage 15 session in `C:\projects\project1\stage15-model-customization`, not the parent folder.**
> Claude Code loads `.claude/settings.json` (the hook that blocks sed, awk and heredocs, ADR 0019) only from the
> folder a session is opened in. The sessions up to 2026-12-08 were opened in `C:\projects\project1`, so the hook was
> never enforced there; the rule was followed by hand (owner, 2026-12-08).

## Decisions waiting for the owner (with my recommended answer)

| # | Decision | Recommended answer | Why it is yours |
|---|---|---|---|
| T | **Done (owner, 2026-12-12): closed with a version-pinned ignore.** **Dependabot PRs #37–#40** (anthropic 2.17 → 2.18, transformers 5.26 → 5.27, opentelemetry-api and -sdk 1.46.0 → 1.46.1), left unmerged because the published numbers were measured on the pinned versions | **Close them with a Dependabot `ignore` for exactly those versions** (like Stage 14's `av` entry), with a comment: pinned for the published numbers; re-measure before any bump. Security updates for other versions still arrive. Re-open the question only with a re-measure | Changes what the published results rest on |
| U | **Done (owner, 2026-12-12): `.env` lines cleared, both provider keys deleted (verification row 115).** **Retire Stage 15's keys** (nothing left needs them: the held-out set is scored once, and 0 pods / 0 network volumes are running): revoke `ANTHROPIC_API_KEY` (Console → API keys) and `RUNPOD_API_KEY` (RunPod → Settings → API keys), and delete `S15_POD_TOKEN` (a random token only the pods used; nothing to revoke at a provider). Then clear the three lines in `.env`. The repo has no GitHub Actions secrets. Keep the private `stage15-heldout` repo (the sealed answers and scores) | Retire all three now; a future re-measure (roadmap) gets new keys | Secrets are yours to revoke |
| 1 | **Reading of the decision rule** "C beats A or B by X": I read it as *beats B (the same model untuned) by 5 points AND is within 2 points of A AND cheaper AND no safety regression* (ADR 0006) | Keep this reading. Beating only the weakest arm would justify leaving an API that is better; beating the API by 5 points near the ceiling would be unmeetable | It defines the stage's answer |
| 2 | **No safety training data** (ADR 0005): safety training would need synthetic examples, which your rules allow only for personal information. Safety is tested on Stage 12's set with a never-trained prompt, and Stage 12's rules sit in front of anything public | Keep. The likely finding (tuning lowers model-alone safety) is itself the lesson | Safety design and the data rule |
| 3 | **Base model** Qwen3-4B-Instruct-2507 (Apache-2.0), ADR 0001. Alternative: Phi-4-mini (MIT) | Keep Qwen3-4B | Shapes everything after |
| 4 | **Volumes for the cost line** (an assumption): 100 / 300 / 1,000 guest messages per property per day; decision at 2 properties, base | Keep, and read the break-even volume in the memo rather than the scenario | Business assumption |
| 5 | **Phase 3 approval**: M3 API baseline ≤ $0.50, M4 GPU ≤ $8 (starting with a ≤ 1 h probe, about $0.40–0.70), M5 held-out ≤ $4 GPU + $0.50 API, inside GPU $20 / API $2 | Approve M3 and the M4 probe first. Then set three keys with the hidden-prompt script (`RUNPOD_API_KEY`, `S15_POD_TOKEN -Generate`, `ANTHROPIC_API_KEY`); I fetch the pinned `runpodctl`, run `pod.py preflight`, and start nothing else | Spend |
| 7 | **Teardown backstop.** RunPod has no time-to-live on a pod; the watchdog runs on your laptop and holds it awake. If the laptop is off at the deadline, the pod bills until the next `down` | Accept for sessions ≤ 4 h that I start while you are reachable; check RunPod's billing page after each session | Spend risk |

## Status in one line

M3 done and committed (PR #9): arm A dev joint exact 86.1% (82.1–89.9), system safety 84/84 every run, injection
resistance 90/90, $0.1335. Probe-1 failed before it started work (hung create; fixed in PR #8). Probe-2 (2026-12-05):
the pod ran and **deleted itself at its in-pod deadline** (pass), but Cloudflare at RunPod's proxy answered every
request with 403, so no measurements came back (fail). Teardown proof: 0 pods, 0 volumes. Fix (PR #11) and
amendment 002 in (PRs #11, #12). Probe-3: **reachability passed** (200 through the proxy 6 s after boot), but
the job failed at its clone step: the pinned image has no `git` (the logs were saved; I first reported them lost,
corrected in verification row 53). Torn down, 0 pods, 0 volumes, $0.0110. Decision F done: the wait fix (PR #14),
git installed in the pod and a setup dry run (PR #15: fails on the old main, passes on the fix). Probe-3b: reached and
set up, but the job was unfinished at the in-pod deadline and the pod deleted itself; no logs came back; 0 pods,
0 volumes, $0.6408. Decision G approved 2026-12-06: the pod-side stop, the probe slice and logs while waiting
(ADR 0018, PR #17, merged `a9faf79`). Probe-3c (2026-12-06): reached 22 s after boot, data step passed, 50 training
steps of the registered config at 7.99 s each, 814 tokens/s, peak 17.0 GB; done in 9.6 min; 0 pods, 0 volumes;
$0.1108. M4 extrapolated at 9.68 h with margin, $6.68 (`docs/m4-plan.md`). Decision H approved: the $0 fixes
(ADR 0019, PR #19, merged `2e33e8f`), then M4 session 1. Session 2 split into 2a and 2b (owner, 2026-12-06).
**M4 session 1 done** (2026-12-06): B0/B5 dev ×2, B0 throughput, C13 trained (810 steps); job 2.32 h; adapter
`c13.tgz` fetched and checked before teardown; 0 pods, 0 volumes; $1.7373. **Sessions 2a and 2b done** (owner,
2026-12-08): C42 and C1234 trained (810 steps each, the C13 config unchanged); adapters fetched and SHA-256 checked
before each teardown; 0 pods, 0 volumes after each; $1.3546 and $1.3178. 2b's laptop watchdog left no trace; the
start gate (decision J, ADR 0020) now stops `up` before the create if the watchdog does not say it started; it
worked in session 3. **Session 3 lost** (2026-12-09): the laptop slept and hibernated while it ran; no results;
0 pods, 0 volumes after (decision L). RunPod billed it $2.71 (about 3.9 h of GPU): the in-pod deadline ended the pod.
Re-run approved (owner, 2026-12-09; M4 cap amended to $8.87 from the reserve). **The re-run `m4s3r` failed through
my error** (I never pushed the adapters); 0 pods, 0 volumes after. Decision M: `up` now pushes them itself (ADR 0022),
then one more re-run (M4 cap $9.58). **Re-run `m4s3r2`** (2026-12-09): `up` pushed the adapters itself; C dev ×3
(dev_main joint exact 270, 268, 274 of 300, pod counts), C throughput and the merge done; **arm D not measured** (CUDA
check failed, CPU fallback too slow; the in-pod deadline stopped the job); 0 pods, 0 volumes; $1.5780. Stopped for the
owner (decision N). Decision N approved 2026-12-10: C's runs scored by the repo's scorer (they match the pod's
counts; median seed C13); the $0 fix (ADR 0023: llama.cpp b13006 prints no load lines at its default log level, so
the old check could never pass); then one arm-D-only session `m4s3d` (≤ 1 h, ≤ $0.69; M4 cap $10.27, GPU ≤ $11.85).
**Arm D measured** (2026-12-10, `m4s3d-2`, after one create refused for lack of L4 stock): on the GPU (37/37 layers,
CUDA0 2376 of 2680 MiB, from the server's own log), dev_main joint exact 269/300 (89.7%, scorer = pod), latency on 4
CPU threads p50 1.47 s, p95 2.09 s with llama-server's default prompt cache (cold request 5.5 s); 0 pods,
0 volumes; $0.2001. **M4's sessions are done.** Decision O approved 2026-12-10: D's latency reported warm with the
cache stated and the cold request as a single sample (ADR 0024); injection resistance shown next to accuracy for
every arm (README Results: A 90/90, B5 22/60, C 48/90, D 17/30 on dev). M5 plan written (decision P), **approved
2026-12-11** as written; the decision driver `scripts/decide.py` merged before any held-out answer. Arm A's stop
amended to $0.30 (PR #33). **M5 done (2026-12-12 UTC):** arm A $0.0941, GPU session `m5` $0.4422 (exit 0, proof
0 pods, 0 volumes), each arm scored once. **Decision: keep prompting A.** D and C pass lines 1–4 (held-out joint
exact 88.8% and 89.3% against A's 85.1% and B5's 65.2%) and fail line 5 (cost); B5 fails lines 2, 3, 5. A measurement
bug in line 4c's input found after scoring and fixed (decision Q, ADR 0025); the decision is the same. **Published
(2026-12-12):** the results explorer at https://stage15-model-customization.streamlit.app (deployed by the owner), the
AI-narrated video (1:59, PR #43) and the case study https://vamsialla.com/projects/model-customization.html (site PRs
#62 and #63). Dependabot #37–#40 closed with a version-pinned ignore (decision T, PR #45); keys retired (decision U,
verification row 115). **Stage 15 is complete.**
Spend in the ledger: **GPU $11.8059 of $20 (M5 $0.4422), API $0.2275 of $2**.

## Done

| Date | What |
|---|---|
| 2026-12-13 | Owner (portfolio audit decision 3): Stage 15 is a frozen experiment, so every anthropic SDK update is ignored in `.github/dependabot.yml` (not just 2.18.0); Dependabot #46 (anthropic 2.19) closed with a note (verification row 116). transformers and opentelemetry keep their exact-version ignores |
| 2026-12-12 | Owner (decisions T and U, 2026-12-12): Dependabot #37–#40 closed with an `ignore` for exactly those versions (PR #45); the owner cleared `ANTHROPIC_API_KEY`, `RUNPOD_API_KEY` and `S15_POD_TOKEN` from `.env` and deleted both provider keys (verification row 115, names only). The owner keeps Docker Desktop running (Stages 19 and 20 need it) and keeps the private `stage15-heldout` repo. Stage 15 complete |
| 2026-12-12 | Owner (decision Q, approved 2026-12-12): line 4c published with the registered definition (correct service and valid output), the buggy 100% figures shown and labelled; $0 fix (ADR 0025): injection resistance uses the registered definition everywhere, the planted-label check counted apart, two tests, four planted bugs (all caught); summaries rebuilt from the stored answers (`--resummarise`, logged), driver re-run: same decision (verification row 110). Then publishing like Stages 17/18 (public snapshot with hashes only, Explorer on Streamlit with deploy settings for the owner, case study with every line as measured and the 4-vCPU price caveat, AI-narrated video); after it, list the keys and pods that can be retired |
| 2026-12-12 | M5 run as approved (verification rows 106–109): arm A once ($0.0941), one L4 session `m5` ($0.4422, exit 0, teardown proof), each arm scored once, the frozen driver applied: **keep prompting A** (C and D fail the cost line). Held-out answers and scores in the private store only; summaries in `results/reports/m5-heldout.md` and the README, every rule line PASS or FAIL. Line 4c's measurement bug found and reported (decision Q) |
| 2026-12-12 | Decision Q done: injection resistance fixed to the registered definition (PR #35, ADR 0025; 4 new planted bugs caught), summaries rebuilt from the stored answers, same decision. Results explorer merged (PR #36): 49 figures, each quoting its committed file; no held-out-only text in the public repo (verification row 111) |
| 2026-12-12 | Decision S done: the owner deployed the explorer; checked at 1366 and 375 px, overview values made to wrap (PR #42), README "Try it live". AI-narrated video from the hosted explorer (PR #43; −16.2 LUFS, true peak −1.5 dBTP; rows 113–114). Case study, project data and site counts (site PR #62), video on the site (site PR #63; checked live: plays, 1:59, 1280×720, captions track, no console errors) |
| 2026-12-11 | Owner (amendment, option a, 2026-12-11): arm A's held-out hard stop is **$0.30**, not $0.25, with no code change. The run script's guard refused $0.25 before any call: it counts one token per prompt byte, a 3–4× upper bound, and put the 840 calls' worst case at $0.2979 (verification row 105). API total stays at or under $0.43 of $2. Then M5 continues as approved |
| 2026-12-11 | Owner (decision P, M5 approved 2026-12-11) exactly as in `docs/m5-plan.md`: held-out scored once, frozen config, no tuning after seeing results; API hard stop $0.25; GPU one L4 Secure Cloud ≤ 1.5 h, ≤ $1.04, all safeguards, teardown proof, GPU total ≤ $12.40 of $20; start only after Stage 18's latency re-run has finished, laptop on mains (pause on battery); every registered rule line reported as measured, PASS or FAIL, injection resistance against A included, FAILs shown plainly in the README and case study; stop and report on any failure, no retry; then publish like Stages 17/18 (public snapshot, Explorer, case study, AI-narrated video). Decision driver written and merged first |
| 2026-12-10 | Owner (decision O, approved 2026-12-10): arm D's CPU latency reported warm (prompt cache on, llama-server's default) as p50 1.47 s / p95 2.09 s on 4 threads, the cache stated plainly, the one cold request (5.5 s) labelled "single sample, not a percentile"; roadmap: a proper cold-latency measurement (ADR 0024). Arm D's injection resistance (17/30) shown next to its accuracy, compared with every arm (README Results). M5 plan with the cost formula and worst case written, and the seal checked (decision P); M5 not approved, waiting |
| 2026-12-10 | Owner (decision N, approved 2026-12-10): (1) C's `m4s3r2` dev runs scored with the repo's scorer: 270 / 268 / 274 of 300, equal to the pod's counts (verification row 100); (2) the $0 fix (ADR 0023): GPU server with `--verbosity 4` and a check on offload plus CUDA buffers, read from b13006's source; llama.cpp server logs back in the results; threads from the pod's CPU share; a pace check that stops a loop that cannot finish; session `m4s3d`; tests, 19 new planted bugs, rehearsals (row 101); (3) then one arm-D-only session, one L4 Secure Cloud, ≤ 1 h, ≤ $0.69, M4 cap amended to $10.27, GPU ≤ $11.85; (4) if arm D fails again, stop and report the saved log with two options (report "not measured" with the cause, or one more fix); no more GPU without the owner |
| 2026-12-09 | Session 3 second re-run `m4s3r2` (decision M) after PR #27 merged on green: on mains, watchdog "started" before the create, `up` pushed all three adapters with no manual step; C13, C42, C1234 dev eval, C13 throughput and the Q4_K_M merge done by 00:13 UTC; arm D's CUDA check failed and its CPU fallback did not finish; the in-pod deadline stopped the job; `wait` saved, fetched and tore down; 0 pods, 0 volumes; $1.5780. Failed as a session, so stopped with no retry (decision N) |
| 2026-12-09 | Owner (decision M, approved 2026-12-09): the $0 fix (ADR 0022): `up` checks the adapters on the laptop before creating anything, then waits for the pod and pushes them itself; `wait` prints "PUSH INPUTS NOW" and fails loudly after 5 minutes if any is missing; tests, 11 planted bugs and a $0 end-to-end rehearsal against the fake runpodctl and a fake pod (no manual step). Then one more session 3 re-run: one L4, ≤ 2.5 h, ≤ $1.75, M4 cap amended to $9.58, GPU ≤ $11.34; repo tooling only; on mains; if it fails for any reason, stop (no retries without the owner). The `awk` slip is in verification row 96 |
| 2026-12-09 | Session 3 re-run `m4s3r` (approved 2026-12-09) after PR #25 merged on green: on mains, watchdog "started" before the create, pod reached at 8 s, data 22.7 s; I never pushed the adapters, so the job failed after waiting 1 h; `wait` saved logs, fetched and tore down; 0 pods, 0 volumes; $0.7065. Stopped for the owner (decision M). A second `awk` slip logged (row 96) |
| 2026-12-09 | Owner (decision L answered 2026-12-09): RunPod's Billing Explorer shows session 3 at **$2.71** ($2.667 GPU + $0.043 storage) and 2026-12-08 at $2.715 (= 2a + 2b). The ledger now holds the bill (entry `m4s3-billing`, −$4.6428); about 3.9 h of GPU proves the in-pod deadline ended the pod. Re-run of session 3 approved: one L4 Secure Cloud, ≤ 2.5 h, ≤ $1.75, from the reserve; M4 cap amended $8 → $8.87 (`docs/spend.md`); only on mains power, lid open, with the ADR 0021 fixes, after the teardown-proof line is committed |
| 2026-12-09 | Owner (2026-12-09, after session 3): $0 fixes in one PR (ADR 0021): `wait` retries any runpodctl error, then saves, fetches and tears down with proof, and never exits silently; `wait` holds the laptop and screen awake and warns on battery (`up` warns too); tests and planted bugs. The awk slip logged (verification row 89). Re-running session 3 not approved: estimate $1.16 (row 90) |
| 2026-12-09 | Decision J merged on green (PR #22, `b4f90fc`, 82 of 82 planted bugs). Session 3 run: the watchdog gate passed ("started" before the create), adapters pushed and checked, C13 and C42 dev evals done; then the laptop slept and hibernated (04:41–14:46), and the session was lost with its results. 0 pods, 0 volumes after. Stopped for the owner (decision L) |
| 2026-12-08 | Owner (decisions J and K, approved 2026-12-08): J, the $0 watchdog start gate (ADR 0020): the watchdog writes a "started" line at once and `up` creates no pod without it; the cause of 2b's silent watchdog was looked for and not found. K, session 3 (`m4s3`), same rules as 2a and 2b, only after J is merged on green; stop for approval if its estimate passes $1.50 |
| 2026-12-08 | Owner (decision I, sessions 2a and 2b approved 2026-12-08): 2a trained C42, then, only after 2a's proof (0 pods, 0 volumes) and hash check, 2b trained C1234; each one L4, ≤ 4 h, ≤ $2.76, with `pod.py` wait → fetch → down → proof only. Allocator retries 8 (C42) and 13 (C1234), recorded as measured. Session 3 not approved |
| 2026-12-06 | Owner (decision H, approved 2026-12-06, staged): $0 fixes in one PR (ADR 0019): M4 cut into sessions `m4s1`, `m4s2a`, `m4s2b` and `m4s3` in the registered order (2a/2b split by the owner the same day); each adapter fetched to the laptop as soon as it is packed, checked by SHA-256 and recorded before any teardown, and checked again before later use; a dev-pass test (eval mode, nothing kept for backward) with torch planted bugs in "Smoke train"; a PreToolUse hook that blocks sed, awk and heredocs. My cause for probe-3c's out-of-memory warning was wrong (verification row 69): `eval_loss` already ran under `no_grad`. Then M4 session 1 approved (one L4, ≤ 4 h, ≤ $2.76). Sessions 2 and 3 not approved |
| 2026-12-06 | Owner (decision G, approved 2026-12-06): $0 fixes in one PR (ADR 0018): `wait` saves masked logs every 5 minutes and treats "pod not found" as gone, then `down` and the teardown proof; the pod stops its job at the in-pod deadline minus 8 minutes, finalises `summary.json`, packs the results and waits up to 5 minutes for the fetch before deleting itself; the probe is a measurement (data step, then 50 steps or 10 minutes of the registered LoRA config, each step logged). Then probe-3c (one L4, ≤ 1 h, ≤ $0.69) and an M4 estimate from the slice with a 30% margin. M4 still not approved |
| 2026-12-05 | Owner (decision F, approved 2026-12-05): `pod.py wait` saves the job's masked logs and any results before every teardown, and tears down on every way out except success, even if saving fails; a $0 setup dry run (`scripts/setup_dryrun.py`); then probe-3b (one L4, ≤ 1 h, ≤ $0.69). M4 still not approved |
| 2026-12-05 | Owner (decisions D, E and 6, approved 2026-12-05): PR #11 pod client `httpx` with the User-Agent `stage15-model-customization/<version>` and a reachability gate (torn down if no answer within 5 minutes of boot), mypy in CI ("Types", now required), ADR 0017 (merged `3df9636`). Amendment 002 pins llama.cpp `b13006` and moves arm D's latency to the pod's CPU on 4 pinned cores. Probe-3 approved (one L4, ≤ 1 h, ≤ $0.69); M4 training **not** approved |
| 2026-12-05 | Owner (decisions A–C): token replaced by the owner; RunPod checked by the owner (no pods, $0.000/hr, Auto-Pay off, MFA on); the old-token temp file deleted (verification row 37); exact gitleaks fingerprints added and M3 results committed (PR #9); probe-2 run (rows 39–42) |
| 2026-12-04 | Public repo `vamsialladev/stage15-model-customization` created empty; secret scanning, push protection, Dependabot alerts and security updates on **before** the first push; first commit `fc238a8` pushed through the gitleaks pre-push hook; branch protection on `main` (required checks "Secret scan", "Repo guard"; no force push, no deletion; admins included) |
| 2026-12-04 | Private store `vamsialladev/stage15-heldout` created, cloned at the git-ignored `heldout/`; gitleaks pre-commit, pre-push and a scan job |
| 2026-12-04 | PR #1 plan, pre-registration 001, ADRs 0001–0012 (merged) |
| 2026-12-04 | PR #2 data build (Stage 12 dev reproduced byte for byte, 195 contaminated rows removed, 280 held-out sealed), amendment 001, core scoring, statistics, tracing, ledger, cost model, arms, runner (merged) |
| 2026-12-04 | PR #3 LoRA training loop, merge, CPU smoke training in CI (merged) |
| 2026-12-04 | PR #4 GPU session tooling, self-checking pod job, pinned fetchers, `set_env_secret.ps1 -Off`, planted-bug proofs 30/30 across 11 guards, Docker image job (merged). Required checks now: Secret scan, Repo guard, Lint, Tests, Dependency audit, Smoke train (CPU), Docker image, Planted-bug proofs |
| 2026-12-04 | PR #5 Phase 2 documents: README, SECURITY.md (OWASP LLM Top 10), ARCHITECTURE.md, model card, responsible-AI notes, video script (draft), interview notes; offline link check (merged; "Links" added to the required checks, 9 in all) |
| 2026-12-04 | PR #6 run and score scripts (arm A runner with dry run, budget and cap refusals; scorer; dev report; held-out scored once; dashboard; cost model); 38/38 planted bugs |

## Standing orders for this stage (owner, 2026-12-04)

- Work only in `C:\projects\project1\stage15-model-customization` (the store clone lives inside it, git-ignored).
  Every other folder is read-only.
- $0 until each paid phase is approved. Caps: GPU $20 (RunPod Secure Cloud; pods and volumes deleted after every
  session, with proof), API $2.
- Hard stops: spend, anything newly public beyond this repo and the approved Space, deleting data, secrets,
  weakening gates, touching other folders.
- File tools only; no heredocs or sed; `--body-file` for PRs; small PRs; merge on green; tests never touch the
  network; never print or commit secrets.
- Stage 16 runs in parallel: for the site repo, own branch, merge main first, never force-push.
- Report in 5 lines at each milestone.

## Decided while owner away

| # | Choice | Why |
|---|---|---|
| 1 | The private store is cloned inside this workspace at the git-ignored `heldout/` | "Other project1 folders are read-only": a sibling folder would be a new folder outside the workspace |
| 2 | Branch protection requires the two guard checks now; the test, lint and planted-bug checks are added to it when they exist | A required check that never runs would block every PR |
| 3 | Git author is the GitHub noreply address | Same as Stages 11 to 14 |
| 4 | Dependabot for GitHub Actions only until requirement files exist | A pip entry with no files fails every month |
| 5 | Twelve ADRs, one per major choice, all dated before any code | Brief: ADRs for every major choice |
| 6 | Arm A uses the same 5 examples as B5 | Fairest prompting baseline; the API model gets every advantage the small model gets |
| 7 | B has two sub-arms (B0 zero-shot, B5 five-shot); the better on dev is "B*" for the rule | The brief says "zero/few-shot"; choosing on dev keeps held-out clean |
| 8 | Training and evaluation run on the pod from a clone of this public repo at a commit on `main`; the pod rebuilds the data and refuses unless it equals the committed manifest and seal (ADR 0013) | No volume, no key in the pod, and proof the pod used the registered data |
| 9 | Results come back over one token-protected port; M5's adapters go up the same way and are checked against M4's SHA-256 | Nothing published, no token for any other service in the pod |
| 10 | A pod is kept only with Secure Cloud evidence: reported `SECURE`, or no field and its price equals the Secure listing | Stage 11's pods never reported `cloudType`; requiring it would delete every pod |
| 11 | A ≤ 1 h probe session before the M4 run | Measures memory and training speed on the real model, so M4's estimate is measured, not guessed; inside M4's $8 |
| 12 | Planted-bug proofs reuse Stage 12's runner as is (ADR 0014) | Same method, already reviewed |
| 13 | Dockerfile runs the test suite (no model) and is checked in CI | Docker work stays in CI, not on the laptop |
| 14 | The video script is a draft: result lines are written from the memo after M5 | No number is spoken before it is measured |
| 15 | M3's 5 connection errors (one burst, safety run 2) count as failures, as the registered scorer does; no re-run. The report also states model safety recall without them | Re-running only the failed calls would choose the better number after seeing it; the registration has no retry rule |
| 16 | The in-pod deadline is 5 minutes before the laptop watchdog's (ADR 0015) | The owner asked for an in-pod deadline; 5 minutes lets the pod act first and leaves the watchdog as the second guard |
| 17 | The dev-loss pass releases unused CUDA cache blocks first (`torch.cuda.empty_cache()`) | The no_grad fix the owner approved was already in place (row 69); the warning's real cause was a fragmented cache. This changes no registered setting and no number |
| 18 | Adapters are kept in the git-ignored `results/m4/adapters/`; only their SHA-256 are committed (`results/m4/adapters.json`, the file M5's inputs step already reads) | "Private, git-ignored store" (decision H); 130 MB files do not belong in git, not even in the private store repo |
| 19 | The shell hook also covers the PowerShell tool, and matches the words anywhere in the command | Stricter than asked; the rule is "file tools only" in any shell |
| 20 | The dev-pass "peak memory" test measures the bytes autograd keeps for backward (`saved_tensors_hooks`) | The CPU in CI has no peak-memory counter; those bytes are what `no_grad` removes from the GPU's peak |
