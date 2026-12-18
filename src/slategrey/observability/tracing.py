"""One-trace-per-run observability with MLflow Tracing + local JSON fallback.

Captures structured spans for:
- `a2a.send_message` / `a2a.get_task`
- `mcp.tool_call`
- `model.propose` (including live vs offline_deterministic mode)
- `forensic.injection_quarantine`
- `hitl.pause` / `hitl.resume` / `hitl.stale_approval`
- `verifier.repair` / `verifier.circuit_breaker_failed`

If Databricks workspace MLflow tracing is available and configured, emits MLflow
spans directly; otherwise persists spans in memory/local JSON store and exports
the complete run trace to `outputs/<company>/traces/<run_id>.json` and
`outputs/<company>/trace_latest.json`.
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class TraceSpan:
    span_id: str
    trace_id: str
    run_id: str
    name: str
    span_type: str  # A2A | MCP | LLM | GUARDRAIL | HITL | VERIFIER | ORCHESTRATOR
    started_at: str
    ended_at: str
    duration_ms: float
    status: str  # OK | ERROR
    attributes: dict[str, Any] = field(default_factory=dict)
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class RunTracer:
    """Collects one trace per run, mirroring to MLflow when workspace tracking is live."""

    def __init__(self, run_id: str, company_id: str) -> None:
        self.run_id = run_id
        self.company_id = company_id
        self.trace_id = f"tr-{uuid.uuid4().hex[:16]}"
        self.created_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.spans: list[TraceSpan] = []
        self.mlflow_backend = self._detect_mlflow_backend()

    @staticmethod
    def _detect_mlflow_backend() -> str:
        if os.environ.get("DATABRICKS_HOST") and os.environ.get("DATABRICKS_TOKEN"):
            try:
                import mlflow  # type: ignore[import-not-found]

                mlflow.set_tracking_uri("databricks")
                return "mlflow_databricks_workspace"
            except Exception:  # noqa: BLE001
                return "local_json_fallback"
        return "local_json_fallback"

    @contextmanager
    def span(
        self,
        name: str,
        span_type: str,
        *,
        inputs: dict[str, Any] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        span_id = f"sp-{uuid.uuid4().hex[:12]}"
        started_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        t0 = time.perf_counter()
        record = TraceSpan(
            span_id=span_id,
            trace_id=self.trace_id,
            run_id=self.run_id,
            name=name,
            span_type=span_type,
            started_at=started_iso,
            ended_at=started_iso,
            duration_ms=0.0,
            status="OK",
            attributes=dict(attributes or {}),
            inputs=dict(inputs or {}),
            outputs={},
        )
        mlflow_cm = None
        if self.mlflow_backend == "mlflow_databricks_workspace":
            try:
                import mlflow  # type: ignore[import-not-found]

                mlflow_cm = mlflow.start_span(name=name, span_type=span_type)
                mlflow_span = mlflow_cm.__enter__()
                if inputs:
                    mlflow_span.set_inputs(inputs)
                if attributes:
                    mlflow_span.set_attributes(attributes)
            except Exception:  # noqa: BLE001
                mlflow_cm = None

        try:
            yield record
        except Exception as exc:
            record.status = "ERROR"
            record.error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            record.duration_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            record.ended_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            self.spans.append(record)
            if mlflow_cm is not None:
                try:
                    mlflow_cm.__exit__(None, None, None)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("MLflow span exit ignored during fallback: %s", exc)

    def record_event(
        self,
        name: str,
        span_type: str,
        *,
        inputs: dict[str, Any] | None = None,
        outputs: dict[str, Any] | None = None,
        attributes: dict[str, Any] | None = None,
        status: str = "OK",
    ) -> TraceSpan:
        with self.span(name, span_type, inputs=inputs, attributes=attributes) as sp:
            sp.outputs.update(outputs or {})
            sp.status = status
        return sp

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "run_id": self.run_id,
            "company_id": self.company_id,
            "created_at": self.created_at,
            "tracing_backend": self.mlflow_backend,
            "span_count": len(self.spans),
            "spans": [asdict(s) for s in self.spans],
        }

    def export_json(self, output_dir: Path) -> Path:
        """Export full run trace JSON to `outputs/<company>/traces/<run_id>.json` & `trace_latest.json`."""
        traces_dir = output_dir / "traces"
        traces_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=2, sort_keys=True)
        run_path = traces_dir / f"{self.run_id}.json"
        latest_path = output_dir / "trace_latest.json"
        run_path.write_text(payload, encoding="utf-8")
        latest_path.write_text(payload, encoding="utf-8")
        return run_path


class TraceRegistry:
    """Registry holding one RunTracer per run_id across MCP, A2A, and orchestrator calls."""

    def __init__(self) -> None:
        self._tracers: dict[str, RunTracer] = {}

    def get_or_create(self, run_id: str, company_id: str = "unknown") -> RunTracer:
        if run_id not in self._tracers:
            self._tracers[run_id] = RunTracer(run_id=run_id, company_id=company_id)
        elif company_id != "unknown" and self._tracers[run_id].company_id == "unknown":
            self._tracers[run_id].company_id = company_id
        return self._tracers[run_id]

    def get(self, run_id: str) -> RunTracer | None:
        return self._tracers.get(run_id)
