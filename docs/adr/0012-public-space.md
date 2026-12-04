# ADR 0012: A public Hugging Face Space for the real model, guardrails in front (Phase 4, proposed)

- **Status:** Proposed; built only after the held-out result and the owner's word
- **Decision:** a free CPU Space runs arm D's GGUF with llama.cpp. Before the model: Stage 12's input safety rules; a
  match returns the crisis text (labelled "not clinically reviewed") and never calls the model. Rate limit per visitor
  (per session and per IP hash, in memory), input length cap, no keys, no logging of message text, a clear note:
  "a small fine-tuned model; it may be wrong; synthetic portfolio project". The owner creates the account and the
  Space; I write the exact steps and the files.
- **Trade-off:** a free Space sleeps and is slow on 2 vCPU; the note says so. The model shown is the one measured,
  whatever the decision, so visitors see the real quality.
