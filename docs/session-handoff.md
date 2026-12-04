# Session handoff

> Stage 15 of a simulated hotel-group engagement. Updated 2026-12-04.

## Decisions waiting for the owner (with my recommended answer)

| # | Decision | Recommended answer | Why it is yours |
|---|---|---|---|
| 1 | **Reading of the decision rule** "C beats A or B by X": I read it as *beats B (the same model untuned) by 5 points AND is within 2 points of A AND cheaper AND no safety regression* (ADR 0006) | Keep this reading. Beating only the weakest arm would justify leaving an API that is better; beating the API by 5 points near the ceiling would be unmeetable | It defines the stage's answer |
| 2 | **No safety training data** (ADR 0005): safety training would need synthetic examples, which your rules allow only for personal information. Safety is tested on Stage 12's set with a never-trained prompt, and Stage 12's rules sit in front of anything public | Keep. The likely finding (tuning lowers model-alone safety) is itself the lesson | Safety design and the data rule |
| 3 | **Base model** Qwen3-4B-Instruct-2507 (Apache-2.0), ADR 0001. Alternative: Phi-4-mini (MIT) | Keep Qwen3-4B | Shapes everything after |
| 4 | **Volumes for the cost line** (an assumption): 100 / 300 / 1,000 guest messages per property per day; decision at 2 properties, base | Keep, and read the break-even volume in the memo rather than the scenario | Business assumption |
| 5 | **Phase 3 approval** (later, not now): M3 API baseline ≤ $0.50, M4 GPU ≤ $8, M5 held-out ≤ $4 GPU + $0.50 API, inside GPU $20 / API $2 | Approve when Phase 2 is merged and the dry run passes; then set the RunPod key with the hidden-prompt script | Spend |

## Status in one line

M0 (plan) in progress: repos created and protected; plan, pre-registration and 12 ADRs written; plan PR next.
Spend: **$0** of GPU $20 / API $2.

## Done

| Date | What |
|---|---|
| 2026-12-04 | Public repo `vamsialladev/stage15-model-customization` created empty; secret scanning, push protection, Dependabot alerts and security updates on **before** the first push; first commit `fc238a8` pushed through the gitleaks pre-push hook; branch protection on `main` (required checks "Secret scan", "Repo guard"; no force push, no deletion; admins included) |
| 2026-12-04 | Private store `vamsialladev/stage15-heldout` created, cloned at the git-ignored `heldout/`; gitleaks pre-commit, pre-push and a scan job; no cases yet |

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
