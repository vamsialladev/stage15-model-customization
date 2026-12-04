# ADR 0009: GPU sessions on RunPod Secure Cloud with Stage 11's tooling and lessons

- **Status:** Accepted (2026-12-04)
- **Decision:** one 24 GB GPU per session (L4 first), Secure Cloud only, no network volume, container disk only.
  `runpodctl` pinned (v3.1.1, the version Stage 11 checked by SHA-256). The session script refuses to start unless
  the preflight is ready, spend so far plus price × maximum hours fits the cap, and no other Stage 15 pod exists. A
  detached watchdog deletes the pod at its deadline. The session holds the laptop awake. `down` deletes by id and
  name and saves `pod list --all` and `network-volume list` as proof. The pod diagnoses itself: it writes host facts
  and the trainer's or server's log to files the harness fetches, so a crash shows its cause (Stage 11 D-017).
- **Stage 11 lessons applied:** ask for the CUDA version the image needs (D-016); stop early on a crash loop (D-016);
  read the log from inside the pod (D-017); check memory headroom before choosing context length (D-018); the
  watchdog and keep-awake for the whole chain, not just the harness (D-023); size serving for the busiest hour in the
  cost model (D-024).
- **Where the work runs:** training and B/C evals run **on the pod** (a job script, results copied back), not
  through the public proxy, so latency for B/C has no internet hop. The RunPod key never reaches the pod.
- **Trade-off:** the watchdog is still a process on the laptop; RunPod pods have no time-to-live flag (Stage 11).
