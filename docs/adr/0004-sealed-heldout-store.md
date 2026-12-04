# ADR 0004: Sealed held-out cases in a private store repo

- **Status:** Accepted (2026-12-04)
- **Context:** The public repo runs free Actions, so it must hold nothing sealed. Stage 10's pattern: a private store
  repo, hash-only in public, gitleaks in pre-commit, pre-push and a CI job (secret scanning is not available on the
  private repo).
- **Decision:** `vamsialladev/stage15-heldout` (private), cloned into this workspace's git-ignored `heldout/`
  folder. The data builder writes the held-out files there once. Their SHA-256 values go to `prereg/sealed.sha256`
  in an amendment before the first training session. The public repo's CI fails if any path under `sealed/` or
  `heldout/` is tracked. The scorer checks the hash, refuses a mismatch, records that it ran, and refuses a second
  scoring.
- **What the seal means:** the main cases come from a public dataset by a public rule, so they can be rebuilt. The
  seal means: not read, not used in training or prompts, not scored before the single held-out step, and the files
  scored are byte for byte the files hashed beforehand.
- **Trade-off:** a determined reader could rebuild the held-out cases; the protection is against my own peeking and
  tuning, which is the risk that matters for a pre-registered result.
