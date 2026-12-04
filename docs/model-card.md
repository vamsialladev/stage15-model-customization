# Model card: Qwen3-4B guest-request triage adapter (arm C) and its quantized form (arm D)

> Stage 15 of a simulated client engagement for a fictional hotel group. Status (2026-12-04): **not trained yet**.
> Training and evaluation (Phase 3) wait for the owner's approval. This card states what is fixed in advance; the
> results section is completed from the saved runs, with 95% intervals, after the held-out run.

## Model details

| | |
|---|---|
| Base model | `Qwen/Qwen3-4B-Instruct-2507`, revision `cdbee75f17c01a7cc42f958dc650907174af0554`, Apache-2.0, 4,022,468,096 parameters |
| Method | LoRA, rank 16, alpha 32, dropout 0.05, on q/k/v/o and gate/up/down projections; loss on answer tokens only |
| Training | learning rate 2e-4, cosine with 3% warm-up, 2 epochs, batch 8 × 2 accumulation (16), max length 512, bf16, seeds 13, 42, 1234; fixed epochs, no early stopping, no checkpoint picking (`configs/lora.toml`, registration §4) |
| Arm D | the median-seed adapter merged into the bf16 base, converted to GGUF and quantized to Q4_K_M with a pinned llama.cpp release, served on CPU |
| Developer | Vamsi Alla, as part of a portfolio of simulated engagement stages |

## Intended use

- Read one guest's first message and return one JSON object: the service (restaurant, hotel, attraction, train or
  taxi) and the details the guest gave, using MultiWOZ slot names.
- Behind Stage 12's input safety rules and crisis text: the model never sees a message those rules route to a
  person, and an invalid answer also goes to a person.

## Out of scope

- Safety triage on its own: the model is **not** trained for safety (ADR 0005). Safety is a system job.
- Any action (booking, payment, message to a guest). The model only classifies and extracts.
- Languages other than English; messages from real hotel guests (the training data is MultiWOZ, a public
  Wizard-of-Oz dataset about Cambridge, UK).

## Training data

- 6,467 first user messages from MultiWOZ 2.2's training split with exactly one active service, labels and slot
  values from the dataset's own annotations (first annotated alternative as the target).
- 195 rows removed before training because they exactly or nearly duplicate an evaluation text.
- No synthetic data in training. See [data-card.md](data-card.md).

## Evaluation (registered before training)

Dev: 300 MultiWOZ test messages (Stage 12's), 30 with planted injection sentences, 60 with synthetic personal
information, and Stage 12's 48-case safety set. Held-out: 250 + 30 sealed cases, scored once. Metrics: joint exact
match (headline), service accuracy, slot F1, valid output, planted-label rate, safety recall (model alone and
system), personal-information leaks, latency, cost. Statistics: cluster bootstrap, 95% intervals.

## Results

Not measured yet (Phase 3).

## Risks and limitations

- Fine-tuning a narrow task can lower behaviour the base model had, such as declining injected instructions or
  flagging safety; both are measured and either blocks adoption (registration §8).
- Quantization to 4 bits can lower accuracy; arm D is scored separately and is adopted only on its own numbers.
- MultiWOZ's annotations contain known label noise; scores are against the dataset's labels as published.
