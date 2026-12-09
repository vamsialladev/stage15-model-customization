# ADR 0021: `wait` retries any runpodctl error, tears down if it lasts, and holds the laptop awake

- **Status:** Accepted (2026-12-09, owner, after session 3 was lost)
- **Context:** session 3 (verification rows 86–88) ran while the laptop was on battery. At 04:41 UTC Windows put it
  into Modern Standby; at 05:30 it hibernated; it resumed at 14:46. Two gaps showed:
  - `wait` called `runpodctl pod get` as the network dropped. After the resume the call timed out, and `wait`
    re-raised the error and left. It saved nothing, fetched nothing and tore nothing down, because it handled only
    "pod not found".
  - Only the watchdog asked Windows to stay awake (`ES_SYSTEM_REQUIRED`), and that did not stop Modern Standby.
    `wait` asked for nothing, and nothing warned that the laptop was on battery.
- **Decision (owner, 2026-12-09):**
  - **Any runpodctl error is tried again.** `pod get` in `wait`, and the teardown, run through `_ctl_retry`: any
    error except "pod not found" (a timeout, the network, a crash, `OSError` included) is reported with its try
    number, masked, and tried again 30 s later, 3 tries in all. "Not found" still means the pod is gone (ADR 0018).
  - **If it lasts, `wait` saves, fetches and tears down:** logs, any adapters, the results archive, then `down` with
    proof, exit 14. It never reads an error as "gone".
  - **A teardown that keeps failing is never silent.** `down` is tried 3 times. Then `wait` refuses with "TEARDOWN
    NOT PROVEN", names the in-pod deadline and the watchdog that still guard the pod, and says what to run.
  - **`wait` holds the laptop and its screen awake** (`ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED`) for as long as it
    runs, and releases the request on every way out.
  - **`wait` and `up` warn at start if the laptop is on battery** (`GetSystemPowerStatus`).
- **Tradeoff:**
  - A runpodctl outage now costs up to 1 minute of retries before the teardown starts.
  - The teardown on a lasting error is a choice made without knowing the pod's state. Before, the pod was left to
    the watchdog and the in-pod deadline. The owner chose saving and tearing down.
  - The screen stays on while `wait` runs.
  - **No request from a program stops a closed lid, the power button, or a hibernate when the battery runs out.**
    The battery warning and the owner keeping the laptop on mains power cover those. The in-pod deadline stays the
    guard that needs nothing from the laptop.
- **Tests:** `test_a_runpodctl_error_that_lasts_is_tried_again_then_saved_fetched_and_torn_down` (replaces the test
  that kept the old behaviour), `test_a_runpodctl_error_that_passes_is_retried_and_wait_goes_on`,
  `test_a_teardown_that_keeps_failing_is_never_silent`, `test_wait_holds_the_laptop_and_screen_awake_and_warns_on_battery`,
  `test_up_warns_on_battery`. 6 new planted bugs and 3 updated in `tests/mutations.toml`.
