"""LoRA training for arm C (preregistration §4). Needs requirements-train.txt (torch, transformers, peft).

Pure parts (config loading, example building, the schedule) live in `config.py` and `examples.py` and are tested
without torch. The torch parts are exercised by CI's smoke-train job with a tiny in-memory model.
"""
