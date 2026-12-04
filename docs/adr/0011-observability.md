# ADR 0011: OpenTelemetry GenAI traces with no prompt text, and a cost/latency dashboard per run

- **Status:** Accepted (2026-12-04)
- **Decision:** every model call is a span following the OpenTelemetry GenAI semantic conventions:
  `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.request.max_tokens`,
  `gen_ai.request.temperature`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`,
  `gen_ai.response.finish_reasons`, plus `s15.arm`, `s15.run_id`, `s15.case_set`, `s15.cost_usd` and
  `s15.valid_output`. Content attributes (`gen_ai.input.messages`, `gen_ai.output.messages`, system instructions) are
  **never set**; a test fails if any span carries one, or any attribute value contains case text. Training steps are
  spans too (loss, tokens per second, GPU memory). Spans go to a JSONL file exporter; `scripts/dashboard.py` turns a
  run's spans into a cost and latency report (Markdown with an HTML chart), committed with the run.
- **Why:** GenAI conventions are where vendors are converging; one module owns the names because they are still
  changing (Stage 12 ADR); prompt text on spans is how guest messages leak into observability tools.
- **Trade-off:** no hosted backend; the JSONL can be sent to any OTLP collector later.
