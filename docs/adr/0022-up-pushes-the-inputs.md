# ADR 0022: `up` pushes a session's inputs itself; `wait` is loud when any is missing

- **Status:** Accepted (2026-12-09, owner decision M, after the session 3 re-run failed)
- **Context:** session 3 (`m4s3`) and M5 start with an inputs step: the job waits up to 1 hour for the three trained
  adapters, uploaded by `pod.py push`, then checks each against its recorded SHA-256. Pushing was a manual step
  between `up` and `wait`. In the re-run `m4s3r` (verification rows 94–95) I watched for a line `wait` never prints,
  never pushed, and the pod waited its hour and failed: $0.7065 and no results. The tooling refused and tore down as
  designed; the gap was the manual step.
- **Decision (owner, 2026-12-09):**
  - **`up` checks before it creates anything.** For a task with an inputs step, every adapter recorded in
    `results/m4/adapters.json` must be in `results/m4/adapters/` and match its SHA-256; otherwise `up` refuses and
    nothing is created ($0).
  - **`up` pushes after the create.** It waits until the pod answers `GET /status` (polling every 10 s, at most
    `BOOT_WITHIN_S + REACH_AFTER_BOOT_S` = 20 min after the create), then pushes each adapter (checked again just
    before sending), each tried 3 times, 30 s apart. Each push is written to the session record (`inputs_pushed`:
    SHA-256, bytes, time). If the pod never answers or a push keeps failing, `up` saves the logs, fetches what it can,
    tears down with proof and exits 16 ("INPUTS NOT PUSHED").
  - **`wait` watches the inputs step.** While the job's live `summary.json` shows the inputs step and the session
    record (read from disk, so a hand `push` in another window counts) lacks any recorded adapter, `wait` prints
    "PUSH INPUTS NOW" with the command, at every poll. After 5 minutes it prints "INPUTS MISSING", saves, fetches,
    tears down with proof and exits 15, instead of letting the pod bill its hour.
  - **A $0 rehearsal** of the whole flow (`up` → inputs → `wait` → `fetch` → `down` → `proof`) runs in the test suite
    against the fake `runpodctl` (a real subprocess) and an in-process fake pod that runs the real job's input check
    (`steps.check_inputs`) on the bytes it received. It passes only if no `push` is run by hand.
- **Tradeoff:**
  - `up` now takes as long as the pod's boot (seconds to minutes) for these tasks.
  - "Missing" is what the laptop's record says, not a listing of the pod's inbox (the pod serves none). A push that
    answered 201 but did not land would still be caught by the pod's own check, which fails the job.
  - No change to the pod side: the job, its 1-hour wait and its SHA-256 check are as before, so the training and
    eval configuration stay the registered ones.
- **Tests:** `test_up_refuses_before_any_create_if_an_input_is_missing_or_changed`,
  `test_up_waits_for_the_pod_then_pushes_every_input`, `test_up_tears_down_when_a_push_keeps_failing`,
  `test_up_tears_down_when_the_pod_never_answers`, `test_wait_says_push_inputs_now_and_fails_loudly_after_five_minutes`,
  `test_a_push_by_hand_while_waiting_counts`, `test_rehearsal_session_three_end_to_end_with_no_manual_step`.
  11 planted bugs in `tests/mutations.toml` (guards "Inputs pushed by up" and "Missing inputs loud in wait").
