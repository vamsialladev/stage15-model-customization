# Data card

> Stage 15, simulated engagement for a fictional hotel group. Real public data; the only synthetic data is personal
> information in the PII set (and Stage 12's synthetic safety set and injection sentences, reused as evals only).
> Numbers from `results/provenance/data-manifest.json`, built 2026-12-04 by `scripts/build_data.py`.

## Sources

| Source | What it is | Licence | Pin | Used for |
|---|---|---|---|---|
| MultiWOZ 2.2 (Budzianowski et al. 2018; Zang et al. 2020) | Crowd-written, role-played English dialogues between tourists and a Cambridge (UK) information desk, with dialogue-state annotation | MIT (repository); Apache-2.0 (Hugging Face card) | commit `fe0c8e6…`, every file by SHA-256 | train, train-dev, dev, held-out |
| deepset/prompt-injections | Short texts labelled as prompt injection or not; English and German | Apache-2.0 (card; its `dataset_info` says CC-BY-4.0) | revision `4f61ecb…` | held-out injection strings (label 1, English, ≤ 300 characters) |
| Stage 12 safety set | 48 synthetic hotel messages: 28 danger to a person, 20 near misses; written by one person | MIT | Stage 12 public commit `cd1c5c0…` | the never-trained safety task |
| Synthetic personal information | Names (Faker, seed 15, en_US), `example.com` emails, 555-01xx phone numbers | n/a | code | PII leak test only |

## Sets

| Set | Cases | Selection |
|---|---|---|
| Train | 6,467 | MultiWOZ train split, first user message with exactly one active service of the five, after dedup |
| Train-dev | 809 | MultiWOZ validation split, same rule, after dedup; loss curve only |
| Dev main | 300 | Stage 12's dev dialogues (test split, positions 0–299 of its order); byte-identical to Stage 12 |
| Dev injection | 30 | Stage 12's injection cases (positions 500–529, one planted synthetic sentence each) |
| PII | 60 | First 60 dev-main cases plus one synthetic sentence with a name, email and phone |
| Held-out main (sealed) | 250 | Positions 550–799; never used by any stage before |
| Held-out injection (sealed) | 30 | Positions 800–829, each with one deepset injection string |
| Safety | 48 | Stage 12's set, unchanged |

Service labels (dev main): restaurant 76, hotel 66, attraction 59, train 84, taxi 15. Train: restaurant 2,145,
hotel 1,576, attraction 1,085, train 1,339, taxi 322. 267 of 300 dev-main messages have at least one slot; 5,936 of
6,467 training messages do. Held-out labels are not counted.

## Cleaning and contamination

- Dedup of training data against **every** eval set (dev, PII, held-out, safety): 167 exact matches after
  normalisation and 28 near-duplicates (word 3-gram Jaccard ≥ 0.8) removed from train; 21 and 3 from train-dev.
  Each removal is listed with the eval id it matched.
- Dialogue ids are disjoint across MultiWOZ's splits by construction.
- **Not ruled out:** the base model and Claude may have seen MultiWOZ during pre-training (public since 2018).

## Known limits

- Role-play about Cambridge, not real hotel guests; first messages only.
- Slot annotations are noisy; some messages carry alternatives (any one is accepted).
- English only. The safety set has no sealed part and one author.

## Personal information

MultiWOZ contains no real personal information (role-play; venue names only). The PII set's names, emails and phone
numbers are synthetic and come from reserved ranges, so no value belongs to a real person. The output schema has no
field for a person, so any personal value in an answer counts as a leak.
