# ADR 0020: No pod until the laptop watchdog says it started

- **Status:** Accepted (2026-12-08, owner decision J after session 2b)
- **Context:** `pod.py up` starts a detached laptop watchdog before the create (ADR 0009). The watchdog deletes the
  pod at the session deadline if nothing else has. Until now it wrote to its log only when it exited, and `up` never
  checked that it was running. After session 2b, its log was empty and no watchdog process was running at 21:54
  (verification row 80). Sessions 1 and 2a each logged "already down". The in-pod deadline was the only guard left
  for 2b. Nothing was billed extra: 2b ended by `down`, with proof.
- **What I checked about the cause ($0, local):** I started a harmless child with the exact flags `_start_watchdog`
  uses, from the same venv Python, with and without `-u` and a pipe, as 2b's `up` was run. Breaking away from the
  shell's job worked. Both children outlived the shell call that started them, and outlived stopping an unrelated
  background task. **The cause is not found.** The watchdog printed nothing until it exited, so its log cannot say
  when it died.
- **Decision:**
  - The watchdog's first act is a flushed line: `<time> <session> watchdog started (pid N; deadline D)`. Its other
    lines are flushed too, and it writes `<time> <session> watchdog alive` every 30 minutes, so a death can be dated
    to within 30 minutes.
  - `up` notes the log's size, starts the watchdog, then waits up to 30 s for a "started" line for this session
    written after that point. A line left by an earlier watchdog does not count. If none appears, `up` creates no
    pod. It closes the session record with a note (so a late watchdog exits at once and the session holds no part
    of the cap) and refuses. If the line appears, `up` prints it and goes on to the create.
- **Tradeoff:** `up` can take up to 30 s longer, and a slow laptop could refuse a session that would have run. A
  refusal costs nothing: no pod exists yet. The gate proves the watchdog started, not that it stays alive. A death
  later in a session is still possible; the "alive" lines show it after the fact, and the in-pod deadline still
  guards the spend.
- **Tests:** `test_up_creates_nothing_until_the_watchdog_says_started` (no line: refused after exactly 30 s, no
  create call, record closed, nothing held against the cap); `test_up_ignores_an_old_started_line_and_shows_the_new_one`;
  `test_the_real_watchdog_writes_started_first_then_alive` (the gate reads exactly the line `cmd_watchdog` writes).
  Three planted bugs in `tests/mutations.toml`.
