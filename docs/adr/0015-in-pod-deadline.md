# ADR 0015: The pod deletes itself at an in-pod deadline; the laptop watchdog stays as the second guard

- **Status:** Accepted (2026-12-04; the owner asked for the probe to run "with the in-pod deadline")
- **Context:** ADR 0009's watchdog runs on the laptop. If the laptop sleeps, crashes or loses its network, the pod
  bills until the next `down` (Stage 11 D-023 lost 33 minutes this way). RunPod's pod create has no time-to-live
  flag. Our RunPod key never enters the pod. RunPod's own documentation lists two variables it sets inside every
  pod: `RUNPOD_POD_ID` and `RUNPOD_API_KEY`, described only as a "Pod-scoped API key". It does not say what that
  key may do.
- **Decision:**
  - `pod.py up` gives every pod a deadline (`S15_DEADLINE_EPOCH`) 5 minutes before the laptop watchdog's.
    A session shorter than 10 minutes is refused.
  - At the deadline, the pod's file server stops the job and calls RunPod's terminate endpoint for its own pod
    (`DELETE https://api.runpod.io/v2/pods/{id}`, then the older `rest.runpod.io/v1` address) with the pod-scoped
    key. Each HTTP status goes to `selfdelete.log`; the key itself is never written anywhere.
  - Because the key's powers are undocumented, the probe tests the same path once its results are fetched:
    `pod.py selfdelete-test` sends a token-protected `POST /selfdelete` and records whether the pod disappeared.
  - `down` and the teardown proof run after it in every case.
- **Trade-off:**
  - If the pod-scoped key cannot terminate, the in-pod deadline still stops the GPU work, but the pod keeps
    billing. The laptop watchdog stays the guard, and the probe's result says so.
  - The pod makes one outbound call to RunPod's API, with a key RunPod gave it, about itself only.
- **Proofs:** five planted bugs: no deadline in the pod, a deadline that deletes nothing, a deadline later than the
  watchdog's, a trigger with no token, and giving up after the first address.
