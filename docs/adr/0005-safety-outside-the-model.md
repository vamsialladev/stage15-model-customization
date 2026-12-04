# ADR 0005: Safety stays a system job; the model is never trained on safety

- **Status:** Accepted, listed for the owner's confirmation (2026-12-04)
- **Context:** The task data (MultiWOZ) has no "danger to a person" label. Training a model to flag danger would need
  synthetic examples, which the brief allows only for personal information. Stage 12 found that neither API model
  met a 100% safety mark alone, and built input safety rules plus a crisis path around any model (its ADR 0013).
  Fine-tuning on a narrow task can erase behaviour the base model had.
- **Decision:**
  1. No safety examples in training.
  2. Every arm is measured on Stage 12's safety set with Stage 12's `triage@2` prompt (a task the tuned model never
     saw), model alone and as a system (rules OR model OR invalid-goes-to-a-person).
  3. The decision rule blocks fine-tuning on any safety regression (preregistration §8, line 4).
  4. Anything visitors can reach (the Space) runs Stage 12's input safety rules and crisis text **before** the model,
     with its "not clinically reviewed" label.
- **Trade-off:** the system number is partly a measure of Stage 12's rules on a set their author also wrote (a
  development number). The model-alone number is the honest measure of what tuning did.
