# ADR 0001: Base model for arms B, C and D

- **Status:** Accepted (decided while owner away, 2026-12-04; listed in the handoff for confirmation)
- **Context:** The brief asks for a small open model (about 1.5–4B parameters) that fits LoRA training on one 24 GB
  GPU, and later runs quantized on a free CPU Space. Candidates read from the Hugging Face API on 2026-12-04:

  | Model | Params | Licence | Gated | Notes |
  |---|---|---|---|---|
  | Qwen/Qwen3-4B-Instruct-2507 | 4.02B | Apache-2.0 | no | Instruct, no thinking mode |
  | Qwen/Qwen3-1.7B | 2.03B | Apache-2.0 | no | Hybrid thinking; smaller |
  | microsoft/Phi-4-mini-instruct | 3.84B | MIT | no | |
  | HuggingFaceTB/SmolLM3-3B | 3.08B | Apache-2.0 | no | Fully open training data |

- **Decision:** `Qwen/Qwen3-4B-Instruct-2507` at `cdbee75f17c01a7cc42f958dc650907174af0554`.
- **Why:** strongest likely zero-shot baseline in the size range (a strong B makes "fine-tuning helped" harder to
  claim, which is the honest direction); no thinking tokens; Apache-2.0 lets the fine-tuned adapter and GGUF be
  published; Stage 11 already ran a Qwen3 model on RunPod with vLLM, so the serving path is known. bf16 weights are
  about 8 GB, leaving room for LoRA activations at 512 tokens on 24 GB.
- **Trade-off:** 4B quantized to Q4_K_M is about 2.5 GB and may be slow on a 2-vCPU free Space. Qwen3-1.7B would be
  faster and is the fallback, but only through a new registration, never a silent swap. Phi-4-mini (MIT) is the
  alternative if the owner prefers a non-Qwen family.
- **Result:** pending (M4).
