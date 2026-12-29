"""Zero-dependency HTTP REST API & static SPA server for TraceGuard Studio."""

from __future__ import annotations

import json
import mimetypes
import pathlib
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from .agent import DurableRefundAgent
from .datasets import EVAL_SUITE_12
from .future_agi_bridge import FutureAGIBridge
from .guardrails import run_input_guardrails, verify_output_grounding
from .models import Order, OrderItem
from .storage import StudioStore

WEB_DIR = pathlib.Path(__file__).resolve().parent / "web"


class StudioContext:
    def __init__(self, db_path: str | pathlib.Path) -> None:
        self.store = StudioStore(db_path)
        self.bridge = FutureAGIBridge()
        self.agent = DurableRefundAgent(self.store, self.bridge)
        # Ensure an initial v1 vs v2 eval suite snapshot exists on fresh boot so dashboards open rich
        if self.store.get_latest_eval_suite() is None:
            self.agent.run_eval_comparison_suite()


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    db_path: str | pathlib.Path = "data/runtime/traceguard.db",
) -> tuple[ThreadingHTTPServer, StudioContext]:
    ctx = StudioContext(db_path)

    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_text(self, text: str, content_type: str, filename: str | None = None) -> None:
            body = text.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8") or "{}")

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            if path == "/api/health":
                self._send_json({"ok": True, "bridge": ctx.bridge.status(), "stats": ctx.store.get_stats()})
                return
            if path == "/api/overview":
                self._send_json(
                    {
                        "bridge": ctx.bridge.status(),
                        "stats": ctx.store.get_stats(),
                        "latest_eval": ctx.store.get_latest_eval_suite(),
                        "recent_runs": ctx.store.list_runs(limit=25),
                        "orders": [o.to_dict() for o in ctx.store.list_orders()],
                        "policies": [p.to_dict() for p in ctx.store.list_policies()],
                        "presets": [c.to_dict() for c in EVAL_SUITE_12],
                    }
                )
                return
            if path == "/api/orders":
                self._send_json({"orders": [o.to_dict() for o in ctx.store.list_orders()]})
                return
            if path == "/api/policies":
                self._send_json({"policies": [p.to_dict() for p in ctx.store.list_policies()]})
                return
            if path == "/api/runs":
                limit = int(qs.get("limit", ["30"])[0])
                self._send_json({"runs": ctx.store.list_runs(limit=min(limit, 100))})
                return
            if path.startswith("/api/runs/") and path.endswith("/otlp"):
                run_id = path.split("/")[3]
                try:
                    bundle = ctx.agent.get_run_bundle(run_id)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
                    return
                self._send_text(
                    json.dumps(bundle["otlp_preview"], indent=2),
                    "application/json; charset=utf-8",
                    filename=f"{run_id}.otlp.json",
                )
                return
            if path.startswith("/api/runs/") and path.endswith("/trajectdb"):
                run_id = path.split("/")[3]
                try:
                    bundle = ctx.agent.get_run_bundle(run_id)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
                    return
                ndjson = ctx.bridge.build_trajectdb_ndjson(bundle["run"], bundle["spans"])
                self._send_text(
                    ndjson,
                    "application/x-ndjson; charset=utf-8",
                    filename=f"{run_id}.trajectdb.ndjson",
                )
                return
            if path.startswith("/api/runs/"):
                run_id = path.split("/")[3]
                try:
                    self._send_json(ctx.agent.get_run_bundle(run_id))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
                return
            if path == "/api/eval/latest":
                latest = ctx.store.get_latest_eval_suite()
                self._send_json(latest or {"cases": []})
                return

            if path == "/favicon.ico":
                self.send_response(HTTPStatus.NO_CONTENT)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

            # Static SPA files
            rel = "index.html" if path in {"/", ""} else path.lstrip("/")
            candidate = (WEB_DIR / rel).resolve()
            if not str(candidate).startswith(str(WEB_DIR.resolve())) or not candidate.is_file():
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            mime, _ = mimetypes.guess_type(str(candidate))
            body = candidate.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json()
            except json.JSONDecodeError:
                self._send_json({"error": "Invalid JSON body"}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/orders":
                try:
                    order_id = str(body["order_id"]).strip().upper()
                    items = [
                        OrderItem(
                            sku=str(i.get("sku", "SKU-CUSTOM")),
                            name=str(i.get("name", "Custom Item")),
                            category=str(i.get("category", "general")),
                            price_cents=int(i["price_cents"]),
                            final_sale=bool(i.get("final_sale", False)),
                            opened=bool(i.get("opened", False)),
                        )
                        for i in body.get("items", [])
                    ]
                    if not items:
                        raise ValueError("At least one item is required")
                    shipping_cents = int(body.get("shipping_cents", 0))
                    total_cents = int(body.get("total_cents", sum(i.price_cents for i in items) + shipping_cents))
                    order = Order(
                        order_id=order_id,
                        customer_id=str(body.get("customer_id", "CUST-CUSTOM")),
                        customer_tier=str(body.get("customer_tier", "standard")),
                        order_date=str(body["order_date"]),
                        delivered_date=body.get("delivered_date"),
                        status=str(body.get("status", "delivered")),
                        currency=str(body.get("currency", "USD")),
                        total_cents=total_cents,
                        shipping_cents=shipping_cents,
                        refunded_cents=int(body.get("refunded_cents", 0)),
                        items=items,
                    )
                    ctx.store.upsert_order(order)
                    self._send_json({"order": order.to_dict()}, HTTPStatus.CREATED)
                except (KeyError, ValueError, TypeError) as exc:
                    self._send_json({"error": f"Invalid order payload: {exc}"}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/agent/run":
                message = str(body.get("message", "")).strip()
                if not message:
                    self._send_json({"error": "message is required"}, HTTPStatus.BAD_REQUEST)
                    return
                interrupt_step = body.get("interrupt_after_step")
                if interrupt_step is not None:
                    interrupt_step = int(interrupt_step)
                bundle = ctx.agent.run_ticket(
                    message=message,
                    order_id=body.get("order_id"),
                    reference_date=str(body.get("reference_date", "2026-12-29")),
                    agent_version=str(body.get("agent_version", "v2")),
                    interrupt_after_step=interrupt_step,
                    commit_order_mutation=bool(body.get("commit_order_mutation", False)),
                )
                self._send_json(bundle)
                return

            if path.startswith("/api/runs/") and path.endswith("/resume"):
                run_id = path.split("/")[3]
                try:
                    bundle = ctx.agent.resume_run(run_id)
                    self._send_json(bundle)
                except (ValueError, RuntimeError) as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path.startswith("/api/runs/") and path.endswith("/human-decision"):
                run_id = path.split("/")[3]
                try:
                    bundle = ctx.agent.human_decide(
                        run_id,
                        approve=bool(body.get("approve", True)),
                        reviewer_note=str(body.get("reviewer_note", "")),
                    )
                    self._send_json(bundle)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
                return

            if path == "/api/eval/run":
                result = ctx.agent.run_eval_comparison_suite()
                self._send_json(result)
                return

            if path == "/api/guardrails/test":
                text = str(body.get("text", ""))
                draft_response = str(body.get("draft_response", ""))
                order_id = body.get("order_id")
                proposed_cents = int(body.get("proposed_refund_cents", 0))
                scrubbed, in_checks = run_input_guardrails(text, enabled=True)
                out_checks = []
                if draft_response:
                    order = ctx.store.get_order(str(order_id).upper()) if order_id else None
                    out_checks = [
                        c.to_dict()
                        for c in verify_output_grounding(
                            response_text=draft_response,
                            decision="APPROVE_REFUND" if proposed_cents > 0 else "DENY",
                            refund_cents=proposed_cents,
                            expected_allowed_cents=min(
                                proposed_cents,
                                max(0, order.total_cents - order.refunded_cents) if order else 0,
                            ),
                            order=order,
                            retrieved_clause_ids=[p.clause_id for p in ctx.store.list_policies()],
                            enabled=True,
                        )
                    ]
                self._send_json(
                    {
                        "scrubbed_text": scrubbed,
                        "input_checks": [c.to_dict() for c in in_checks],
                        "output_checks": out_checks,
                    }
                )
                return

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    server = ThreadingHTTPServer((host, port), StudioHandler)
    return server, ctx
