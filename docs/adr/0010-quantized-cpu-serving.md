# ADR 0010: Arm D is GGUF Q4_K_M on llama.cpp, measured on a 4-vCPU runner

- **Status:** Accepted (2026-12-04)
- **Decision:** merge the median-seed adapter into the bf16 base, convert to GGUF with llama.cpp's converter, quantize
  to Q4_K_M, serve with llama.cpp (pinned release tag and SHA-256, recorded in an amendment before M4). Quality is
  scored where the GGUF is built; latency and throughput are measured on a GitHub Actions `ubuntu-24.04` runner
  (4 vCPU, free, reproducible) with 4 threads, one request at a time and at 4 in flight.
- **Why:** Q4_K_M is the common default for CPU serving; the free Hugging Face Space (Phase 4) runs the same file; a
  public runner gives anyone the same hardware to repeat the number.
- **Trade-off:** a shared runner is noisy; the Space's own latency will differ (2 vCPU) and is shown live.
- **Amended (2026-12-05, `prereg/amendment-002-llama-cpp-and-d-latency.md`, owner decision):** llama.cpp `b13006` is
  pinned by commit and by each release file's size and SHA-256. Quality runs use the CUDA build on the GPU (fallback:
  the CPU build on every core). Latency is measured on the GPU pod's CPU with 4 threads pinned to 4 cores, one
  request at a time, and reported as such: the 2.5 GB file cannot reach a runner without leaving the pod, which has
  no approval. A runner re-measure follows only if the weights are published in Phase 4.
