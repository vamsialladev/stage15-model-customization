"""OpenTelemetry GenAI spans with no prompt or answer text (ADR 0011).

One module owns the attribute names, because the GenAI semantic conventions are still moving. Only names on the
allow-list can be set; content attributes are refused outright. Spans are written as JSON lines by
`JsonlExporter`, and `check_no_text` verifies after a run that no attribute value contains any case text.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import Span, Tracer

ALLOWED = frozenset(
    {
        "gen_ai.operation.name",
        "gen_ai.provider.name",
        "gen_ai.request.model",
        "gen_ai.request.max_tokens",
        "gen_ai.request.temperature",
        "gen_ai.response.model",
        "gen_ai.response.finish_reasons",
        "gen_ai.usage.input_tokens",
        "gen_ai.usage.output_tokens",
        "s15.arm",
        "s15.run_id",
        "s15.case_set",
        "s15.case_id",
        "s15.prompt_version",
        "s15.cost_usd",
        "s15.latency_s",
        "s15.valid_output",
        "s15.error_kind",
        "s15.train.step",
        "s15.train.loss",
        "s15.train.tokens_per_s",
        "s15.train.gpu_mem_gb",
    }
)
# Content-carrying attributes from the conventions. Never set, whatever the caller passes.
FORBIDDEN = frozenset(
    {
        "gen_ai.input.messages",
        "gen_ai.output.messages",
        "gen_ai.system_instructions",
        "gen_ai.prompt",
        "gen_ai.completion",
        "gen_ai.tool.call.arguments",
        "gen_ai.tool.call.result",
    }
)


class TraceContentError(ValueError):
    pass


def set_attributes(span: Span, attrs: dict[str, Any]) -> None:
    for key, value in attrs.items():
        if key in FORBIDDEN:
            raise TraceContentError(f"{key} carries message content and is never recorded")
        if key not in ALLOWED:
            raise TraceContentError(f"{key} is not on the attribute allow-list")
        if isinstance(value, str) and len(value) > 120:
            raise TraceContentError(f"{key}: long string values are refused (content guard)")
        span.set_attribute(key, value)


class JsonlExporter(SpanExporter):
    """Writes each finished span as one JSON line: name, start, end, status and attributes only."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        with self.path.open("a", encoding="utf-8") as fh:
            for s in spans:
                fh.write(
                    json.dumps(
                        {
                            "name": s.name,
                            "start_ns": s.start_time,
                            "end_ns": s.end_time,
                            "status": s.status.status_code.name,
                            "attributes": dict(s.attributes or {}),
                        },
                        sort_keys=True,
                    )
                    + "\n"
                )
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None


def tracer_to_file(path: Path) -> tuple[Tracer, TracerProvider]:
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(JsonlExporter(path)))
    return provider.get_tracer("s15"), provider


def read_spans(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def check_no_text(spans: Iterable[dict[str, Any]], texts: Iterable[str], min_len: int = 12) -> None:
    """Raise if any attribute value contains a case text (or a 12+ character piece of one, from its start)."""
    probes = [t.strip()[: min_len * 3] for t in texts if len(t.strip()) >= min_len]
    for span in spans:
        for key, value in span.get("attributes", {}).items():
            if key in FORBIDDEN:
                raise TraceContentError(f"span {span.get('name')} carries {key}")
            if isinstance(value, str):
                for p in probes:
                    if p[:min_len] in value:
                        raise TraceContentError(f"span {span.get('name')} attribute {key} contains case text")
