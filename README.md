# Stage 15: Model Customization — when is fine-tuning worth it?

> Stage 15 of a **simulated client engagement** for a fictional hotel group (Beach Resort, Mountain Lodge).
> Real public datasets; synthetic data only for personal information, labelled wherever it appears.

**Status: planning.** The plan and the pre-registration are written and reviewed before any training code
exists. Nothing has been trained or measured yet, and no number in this repository is a result until a run
produces it. See [docs/plan.md](docs/plan.md) once it is merged.

The question: for a small, structured task (guest-request triage plus field extraction), does a LoRA
fine-tuned small open model beat prompting an API model, or the same small model without tuning, by enough to
pay for itself, with no safety regression? The answer will be reported either way.

## Licence

MIT, © 2026 Vamsi Alla. Dataset and model licences are recorded in the data and model cards.
