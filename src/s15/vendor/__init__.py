"""Files copied verbatim from Stage 12's public repo (MIT, same author), pinned by commit and SHA-256.

Source: https://github.com/vamsialladev/stage12-ai-platform-public at commit
cd1c5c0d2a5a2b8c0786f8e35d678a04bf845d2f.

- `stage12_safety_rules.py` = `src/aiplatform/safety_rules.py`
  (SHA-256 db24364d39edd0bb33b7a9132bfebe4312e443c04a0724372075f16ed58d5ae5)
- `stage12_guardrails.toml` = `config/guardrails.toml`
  (SHA-256 e8680a7a13a4fd1b495163cbb8d5d08d3e99ef9f3d539e9abdecff477c1f025f); its crisis text is labelled
  "not clinically reviewed".

`tests/test_vendor.py` fails if either file changes. Never edit them here: a change belongs in Stage 12 first.
"""
