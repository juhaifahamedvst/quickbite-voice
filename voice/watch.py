"""One trace for each call, one bar for each step: ear, melody, code or model, mouth.

The spans go into a file next to the program. No sound and no words in here, only times.
"""

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from opentelemetry import context, trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult

from voice.settings import settings


class IntoAFile(SpanExporter):
    def __init__(self, program: str) -> None:
        self.file = Path(settings().traces) / f"{program}.jsonl"
        self.file.parent.mkdir(parents=True, exist_ok=True)

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        with self.file.open("a", encoding="utf-8") as out:
            for span in spans:
                print(json.dumps(self.line(span)), file=out)
        return SpanExportResult.SUCCESS

    def line(self, span: ReadableSpan) -> dict[str, Any]:
        start, end = span.start_time or 0, span.end_time or 0
        return {
            "trace": f"{span.context.trace_id:032x}" if span.context else "",
            "step": span.name,
            "start": start / 1e9,
            "seconds": round((end - start) / 1e9, 3),
            "about": dict(span.attributes or {}),
        }


def start(program: str) -> None:
    provider = TracerProvider(resource=Resource.create({"service.name": program}))
    provider.add_span_processor(SimpleSpanProcessor(IntoAFile(program)))
    trace.set_tracer_provider(provider)


class Trace:
    """All steps of one call belong together, also if they run in different threads."""

    def __init__(self, call: str) -> None:
        self.tracer = trace.get_tracer("quickbite-voice")
        self.root = self.tracer.start_span("call", attributes={"call": call})
        self.inside = trace.set_span_in_context(self.root, context.Context())

    @contextmanager
    def step(self, name: str, **about: str | int | float) -> Iterator[trace.Span]:
        with self.tracer.start_as_current_span(name, self.inside, attributes=about) as span:
            yield span

    def end(self) -> None:
        self.root.end()
