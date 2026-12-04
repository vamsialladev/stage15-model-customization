# Contributing

This repository is one stage of a portfolio. Contributions are welcome as issues; changes go through pull requests.

## Workflow

- Branch from `main`, open a small pull request, and merge only when every required check passes: Secret scan,
  Repo guard, Lint, Tests, Dependency audit, Smoke train (CPU), Docker image, Planted-bug proofs.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`,
  `test:`, `ci:`, `chore:`).
- Set the git hooks once: `git config core.hooksPath hooks` (gitleaks before every commit and push; held-out paths
  refused).

## Rules that keep the results honest

- The registration (`docs/preregistration.md`) and its amendments are pinned in `prereg/pins.sha256`. Never edit
  them: add a new amendment file and pin it.
- Held-out cases never enter this repository. Only their SHA-256 is committed.
- Tests never touch the network (`tests/conftest.py`).
- A new guard needs a planted bug in `tests/mutations.toml` that a test catches.

## How to extend

| To add | Do this |
|---|---|
| An arm | A class with `name`, `model`, `provider`, `worst_case_usd`, `complete`, `cost` (see `src/s15/arms/`); run it through `s15.runner.run_set` so it is traced, capped and scored the same way |
| A metric | A pure function in `src/s15/scoring.py` with unit tests; pool it in `src/s15/report.py`; a registered metric needs an amendment |
| A case set | A builder in `src/s15/data/build.py`, its file in `s15.cases`, dedup against every other set |
