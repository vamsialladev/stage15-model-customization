# The Stage 15 pipeline's checks in a container: the full test suite with the network blocked, no key, $0.
# Model runs happen on the GPU pod (scripts/pod.py) and are not part of this image.
# Build:  docker build -t stage15 .
# Run:    docker run --rm stage15
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt requirements-dev.txt requirements-live.txt ./
RUN pip install -r requirements-dev.txt -r requirements-live.txt

COPY pyproject.toml ./
COPY src ./src
COPY scripts ./scripts
COPY tests ./tests
COPY configs ./configs
COPY prereg ./prereg
COPY data/safety ./data/safety
COPY results/provenance ./results/provenance
COPY docs/preregistration.md ./docs/preregistration.md
# the shell-rule hook and its settings, so tests/test_shell_guard.py runs here too (ADR 0019)
COPY .claude/hooks ./.claude/hooks
COPY .claude/settings.json ./.claude/settings.json

RUN useradd --create-home --uid 10001 runner && chown -R runner /app
USER runner

CMD ["python", "-m", "pytest", "-p", "no:cacheprovider"]
