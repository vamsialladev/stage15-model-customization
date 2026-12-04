# Convenience targets (macOS / Linux). On Windows use the commands in the README with .venv\Scripts\python.exe.
PY ?= .venv/bin/python

.PHONY: install lint test proofs data docker

install:
	$(PY) -m pip install -r requirements-dev.txt -r requirements-live.txt

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

test:
	$(PY) -m pytest --cov

proofs:
	$(PY) scripts/mutation_proof.py

data:
	$(PY) scripts/fetch_raw.py
	$(PY) scripts/build_data.py --store /tmp/s15-store

docker:
	docker build -t stage15 .
	docker run --rm stage15
