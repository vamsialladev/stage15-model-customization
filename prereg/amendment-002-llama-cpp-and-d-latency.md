# Amendment 002: llama.cpp pins, how arm D is built, and where arm D's latency is measured

> Registered 2026-12-05, **before probe-3 and before any M4 training** (owner decision of 2026-12-05, item 5).
> Registration 001 (`docs/preregistration.md`) and amendment 001 are not edited; this file adds the llama.cpp pins
> they said would come "in an amendment before M4", and changes one line: where arm D's latency is measured.
> Pinned in `prereg/pins.sha256`. The values below are the ones in `src/s15/pod/steps.py`; a test fails if they
> differ.

## 1. Image (confirmed, unchanged)

`vllm/vllm-openai@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1` (tag v0.34.0), pods
created with `--min-cuda-version 13.0`. The image's own torch, transformers, tokenizers, safetensors and vLLM are held
fixed when `requirements-pod.txt` is installed.

## 2. llama.cpp pins

| What | Pin |
|---|---|
| Release | `b13006` at <https://github.com/ggml-org/llama.cpp> |
| Source commit | `0379ee269bce6accf30c7f09a2eb81d1ecf21ddf` (fetched by commit, `git rev-parse HEAD` must equal it) |
| CPU build | `llama-b13006-bin-ubuntu-x64.tar.gz`, 23,788,317 bytes, SHA-256 `f7e7c9f669995948247a9031e495bc512159739440597e2ade05d54ec90893d7` |
| CUDA build | `llama-b13006-bin-ubuntu-cuda-13.5-x64.tar.gz`, 233,712,766 bytes, SHA-256 `20c989dc54d679e94149d0dcb8527176be42d73c90533fdef3692bbc34df0181` |
| CUDA runtime for it | `cudart-llama-b13006-bin-ubuntu-cuda-13.5-x64.tar.gz`, 444,079,702 bytes, SHA-256 `610cd23efa929549a8f005cd884f0701bfda871f6fe07131e194d09ee1044745` |

Each file is downloaded from the release, and refused (and deleted) unless its size and SHA-256 equal the pin.
`b13006` was the newest numbered release with Ubuntu builds when pinned; the release the repository marks "latest"
(`v1.1.1`) carries no builds, only a `nightly-tag.txt`, so it was not used.

## 3. How arm D's model is built

1. The median seed's adapter (registration §3) is merged into the base in bf16 (`merge_and_unload`), and the base's
   tokenizer, with its chat template, is saved beside it.
2. `convert_hf_to_gguf.py` from the pinned source commit, with the `gguf-py` next to it at the same commit (nothing
   installed), converts the merged model to GGUF with `--outtype bf16`.
3. `llama-quantize` from the CPU build makes **Q4_K_M** on every CPU the pod allows.
4. The record keeps the Q4_K_M file's size and SHA-256, the bf16 file's size, and each step's time. The weights stay
   on the pod.

## 4. Arm D quality runs

- `llama-server` from the **CUDA build**, every layer on the GPU (`-ngl 99`), context 4,096, `--jinja` (the GGUF's
  own chat template), `--seed 0`; each request sets temperature 0, as for B and C.
- The server's load log must say every layer went to the GPU. A CUDA build that cannot reach the GPU can run on the
  CPU without failing, so that counts as a failure.
- **Fallback, registered now:** if the CUDA build fails to start or does not put every layer on the GPU, the same
  runs use the CPU build on every core. Which backend ran is recorded and reported. Quality is not expected to
  depend on the backend, but small numeric differences are possible, so the backend is part of the result.

## 5. Arm D latency (changes registration 001 §6, "Latency", for arm D only)

- **Was:** "D on a GitHub Actions `ubuntu-24.04` runner (4 vCPU), llama.cpp, 4 threads."
- **Now:** D on the **GPU pod's CPU**, CPU build, 4 threads pinned to 4 cores (`taskset`, `-t 4`, `-ngl 0`), in
  M4, on the first 100 dev main cases, one request at a time, with the same request shape as B and C's throughput
  step (at most 128 new tokens). It is reported as "pod CPU, 4 cores", never as a runner number.
- **Why:** a runner would need the 2.5 GB weights moved off the pod, which means publishing or transferring a model
  file that has no approval to leave the pod. The pod already has the file.
- **Trade-off:** the pod's CPU is a server CPU, likely faster per core than a runner's vCPU, so the number may flatter
  arm D. If the owner approves publishing the weights in Phase 4, the latency is measured again on an `ubuntu-24.04`
  runner and both numbers are reported.
- Arm D's cost per 1,000 is unchanged in method: the list price of 4 vCPU per hour (read on the run day) ÷ measured
  requests per hour on these 4 cores.
- M5 (held-out) runs D's quality only; latency is not measured again on held-out.

## 6. Probe-3

Probe-3 runs every piece above once, on the tiny probe adapter: downloads and pin checks, merge, convert, quantize,
5 requests on the CUDA build, and 5 timed requests on 4 pinned cores. It also trains the probe adapter on 320 rows
(20 optimizer steps) to time a step and read peak GPU memory for the M4 plan. **No probe number is a result.**

## 7. What does not change

Everything else in registration 001 and amendment 001: data, prompts, the seal, arms, seeds, metrics, gates,
statistics and the cost model.
