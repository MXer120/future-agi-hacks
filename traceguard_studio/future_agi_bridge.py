"""Dual-mode Future AGI SDK, OTLP/HTTP trace exporter, TrajectDB NDJSON serializer & optional LLM client."""

from __future__ import annotations

import importlib.util
import json
import os
import urllib.error
import urllib.request
from typing import Any


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:
        return False


class FutureAGIBridge:
    """Bridges local deterministic traces/evals with live Future AGI Cloud & SDKs when configured."""

    def __init__(self) -> None:
        self.api_key = os.getenv("FI_API_KEY", "").strip()
        self.secret_key = os.getenv("FI_SECRET_KEY", "").strip()
        self.project_name = os.getenv("FI_PROJECT_NAME", "traceguard-refunds-agent").strip()
        self.project_type = os.getenv("FI_PROJECT_TYPE", "OBSERVE").strip().upper()
        self.otlp_endpoint = os.getenv(
            "FI_OTLP_ENDPOINT", "https://api.futureagi.com/tracer/v1/traces"
        ).strip()
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
        self.openai_base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
        self.trajectdb_url = os.getenv("TRAJECTDB_URL", "").strip()

        self.has_fi_otel_sdk = _has_module("fi_instrumentation")
        self.has_alk_sdk = _has_module("fi.alk.evals")
        self.has_trajectdb_sdk = _has_module("trajectdb")
        self._sdk_provider_ready = False

        if self.is_live_tracing_enabled and self.has_fi_otel_sdk:
            self._try_register_sdk_provider()

    @property
    def is_live_tracing_enabled(self) -> bool:
        return bool(self.api_key and self.secret_key)

    @property
    def is_live_llm_enabled(self) -> bool:
        return bool(self.openai_api_key)

    def status(self) -> dict[str, Any]:
        return {
            "mode": "live-cloud" if self.is_live_tracing_enabled else "offline-sandbox",
            "live_tracing_enabled": self.is_live_tracing_enabled,
            "live_llm_enabled": self.is_live_llm_enabled,
            "project_name": self.project_name,
            "project_type": self.project_type,
            "otlp_endpoint": self.otlp_endpoint,
            "sdks_detected": {
                "fi_instrumentation_otel": self.has_fi_otel_sdk,
                "agent_learning_kit": self.has_alk_sdk,
                "trajectdb": self.has_trajectdb_sdk,
            },
            "sdk_provider_registered": self._sdk_provider_ready,
        }

    def _try_register_sdk_provider(self) -> None:
        try:
            from fi_instrumentation import register  # type: ignore
            from fi_instrumentation.fi_types import ProjectType  # type: ignore

            ptype = ProjectType.EXPERIMENT if self.project_type == "EXPERIMENT" else ProjectType.OBSERVE
            register(project_name=self.project_name, project_type=ptype)
            self._sdk_provider_ready = True
        except Exception:
            self._sdk_provider_ready = False

    def build_otlp_payload(self, run: dict[str, Any], spans: list[dict[str, Any]]) -> dict[str, Any]:
        """Build spec-compliant OTLP/HTTP JSON payload matching Future AGI / OpenInference conventions."""
        otlp_spans: list[dict[str, Any]] = []
        for sp in spans:
            attrs = [
                {"key": "fi.span.kind", "value": {"stringValue": sp["span_kind"]}},
                {"key": "fi.project.name", "value": {"stringValue": self.project_name}},
                {"key": "fi.project.type", "value": {"stringValue": self.project_type}},
                {"key": "traceguard.run_id", "value": {"stringValue": run["run_id"]}},
                {"key": "traceguard.agent_version", "value": {"stringValue": run["agent_version"]}},
                {"key": "traceguard.step_index", "value": {"intValue": str(sp["step_index"])}},
                {"key": "input.value", "value": {"stringValue": json.dumps(sp["input_payload"])}},
                {"key": "output.value", "value": {"stringValue": json.dumps(sp["output_payload"])}},
            ]
            for k, v in sp.get("attributes", {}).items():
                if isinstance(v, bool):
                    attrs.append({"key": str(k), "value": {"boolValue": v}})
                elif isinstance(v, int):
                    attrs.append({"key": str(k), "value": {"intValue": str(v)}})
                elif isinstance(v, float):
                    attrs.append({"key": str(k), "value": {"doubleValue": v}})
                else:
                    attrs.append({"key": str(k), "value": {"stringValue": str(v)}})

            otlp_span: dict[str, Any] = {
                "traceId": sp["trace_id"],
                "spanId": sp["span_id"],
                "name": sp["name"],
                "kind": 1,
                "startTimeUnixNano": str(sp["start_time_ns"]),
                "endTimeUnixNano": str(sp["end_time_ns"]),
                "attributes": attrs,
                "status": {
                    "code": 1 if sp["status"] == "OK" else 2,
                    "message": sp["status"],
                },
            }
            if sp.get("parent_span_id"):
                otlp_span["parentSpanId"] = sp["parent_span_id"]
            otlp_spans.append(otlp_span)

        return {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "service.name", "value": {"stringValue": self.project_name}},
                            {"key": "service.version", "value": {"stringValue": run["agent_version"]}},
                            {"key": "futureagi.project.type", "value": {"stringValue": self.project_type}},
                        ]
                    },
                    "scopeSpans": [
                        {
                            "scope": {"name": "traceguard.futureagi.otel", "version": "1.0.0"},
                            "spans": otlp_spans,
                        }
                    ],
                }
            ]
        }

    def export_otlp(self, run: dict[str, Any], spans: list[dict[str, Any]]) -> dict[str, Any]:
        """Export OTLP trace to Future AGI Cloud when FI_API_KEY + FI_SECRET_KEY are configured."""
        payload = self.build_otlp_payload(run, spans)
        if not self.is_live_tracing_enabled:
            return {
                "exported": False,
                "status": "local-sandbox-ready",
                "endpoint": self.otlp_endpoint,
                "span_count": len(spans),
                "payload": payload,
            }

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.otlp_endpoint,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "fi-api-key": self.api_key,
                "fi-secret-key": self.secret_key,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                return {
                    "exported": 200 <= resp.status < 300,
                    "status": f"cloud-http-{resp.status}",
                    "endpoint": self.otlp_endpoint,
                    "span_count": len(spans),
                }
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return {
                "exported": False,
                "status": f"cloud-fallback-local ({type(exc).__name__})",
                "endpoint": self.otlp_endpoint,
                "span_count": len(spans),
            }

    def build_trajectdb_ndjson(self, run: dict[str, Any], spans: list[dict[str, Any]]) -> str:
        """Build TrajectDB-compatible trajectory NDJSON records for step-level fault analysis."""
        lines: list[str] = []
        for sp in spans:
            rec = {
                "schema": "trajectdb.step.v1",
                "project": self.project_name,
                "trajectory_id": run["trace_id"],
                "run_id": run["run_id"],
                "agent_version": run["agent_version"],
                "step_index": sp["step_index"],
                "span_id": sp["span_id"],
                "parent_span_id": sp.get("parent_span_id"),
                "span_kind": sp["span_kind"],
                "step_name": sp["name"],
                "status": sp["status"],
                "duration_ms": sp["duration_ms"],
                "input": sp["input_payload"],
                "output": sp["output_payload"],
                "attributes": sp["attributes"],
                "outcome": {
                    "decision": run.get("decision"),
                    "refund_cents": run.get("refund_cents", 0),
                    "eval_score": run.get("eval", {}).get("overall_score"),
                },
            }
            lines.append(json.dumps(rec, separators=(",", ":")))
        return "\n".join(lines) + ("\n" if lines else "")

    def try_alk_evaluate(self, metric_name: str, output: str, context: str) -> dict[str, Any] | None:
        """Invoke official Future AGI agent-learning-kit evaluator when installed."""
        if not self.has_alk_sdk:
            return None
        try:
            from fi.alk.evals import evaluate  # type: ignore

            res = evaluate(metric_name, output=output, context=context)
            return {
                "score": float(getattr(res, "score", 1.0 if getattr(res, "passed", False) else 0.0)),
                "passed": bool(getattr(res, "passed", False)),
                "source": "futureagi-alk",
            }
        except Exception:
            return None

    def try_llm_draft(self, system_prompt: str, user_prompt: str) -> str | None:
        """Optional live OpenAI-compatible draft generation when OPENAI_API_KEY is explicitly set."""
        if not self.is_live_llm_enabled:
            return None
        payload = {
            "model": self.openai_model,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        req = urllib.request.Request(
            f"{self.openai_base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.openai_api_key}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"].strip()
        except Exception:
            return None
