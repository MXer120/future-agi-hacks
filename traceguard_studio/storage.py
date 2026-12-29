"""SQLite WAL durable storage for orders, checkpoints, traces, spans, ledger actions, and eval runs."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sqlite3
import threading
import time
from typing import Any

from .datasets import POLICY_CLAUSES, SEED_ORDERS
from .models import Order, OrderItem, PolicyClause, SpanRecord


class StudioStore:
    """Thread-safe SQLite WAL persistence backing durable crash/resume & trace observability."""

    def __init__(self, db_path: str | pathlib.Path) -> None:
        self.db_path = pathlib.Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()
        self._seed_defaults()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    order_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    customer_tier TEXT NOT NULL,
                    order_date TEXT NOT NULL,
                    delivered_date TEXT,
                    status TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    total_cents INTEGER NOT NULL,
                    shipping_cents INTEGER NOT NULL,
                    refunded_cents INTEGER NOT NULL,
                    items_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS policies (
                    clause_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    text TEXT NOT NULL,
                    keywords_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agent_runs (
                    run_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    agent_version TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    order_id TEXT,
                    reference_date TEXT NOT NULL,
                    raw_message_redacted TEXT NOT NULL,
                    status TEXT NOT NULL,
                    current_step INTEGER NOT NULL,
                    total_steps INTEGER NOT NULL,
                    decision TEXT,
                    refund_cents INTEGER DEFAULT 0,
                    citations_json TEXT DEFAULT '[]',
                    response_text TEXT DEFAULT '',
                    guardrails_json TEXT DEFAULT '[]',
                    eval_json TEXT DEFAULT '{}',
                    otlp_export_status TEXT DEFAULT 'local-only',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS checkpoints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    step_index INTEGER NOT NULL,
                    step_name TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    sha256_hash TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    UNIQUE(run_id, step_index)
                );

                CREATE TABLE IF NOT EXISTS spans (
                    span_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    parent_span_id TEXT,
                    step_index INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    span_kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    start_time_ns INTEGER NOT NULL,
                    end_time_ns INTEGER NOT NULL,
                    duration_ms REAL NOT NULL,
                    input_json TEXT NOT NULL,
                    output_json TEXT NOT NULL,
                    attributes_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ledger_actions (
                    idempotency_key TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    order_id TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS eval_suites (
                    suite_run_id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    v1_summary_json TEXT NOT NULL,
                    v2_summary_json TEXT NOT NULL,
                    cases_json TEXT NOT NULL
                );
                """
            )

    def _seed_defaults(self) -> None:
        with self._lock, self._connect() as conn:
            for pol in POLICY_CLAUSES:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO policies (clause_id, title, category, text, keywords_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (pol.clause_id, pol.title, pol.category, pol.text, json.dumps(pol.keywords)),
                )
            for order in SEED_ORDERS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO orders (
                        order_id, customer_id, customer_tier, order_date, delivered_date,
                        status, currency, total_cents, shipping_cents, refunded_cents, items_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order.order_id,
                        order.customer_id,
                        order.customer_tier,
                        order.order_date,
                        order.delivered_date,
                        order.status,
                        order.currency,
                        order.total_cents,
                        order.shipping_cents,
                        order.refunded_cents,
                        json.dumps([i.__dict__ for i in order.items]),
                    ),
                )

    def list_orders(self) -> list[Order]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM orders ORDER BY order_id ASC").fetchall()
        return [self._row_to_order(r) for r in rows]

    def get_order(self, order_id: str) -> Order | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        return self._row_to_order(row) if row else None

    def upsert_order(self, order: Order) -> Order:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO orders (
                    order_id, customer_id, customer_tier, order_date, delivered_date,
                    status, currency, total_cents, shipping_cents, refunded_cents, items_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(order_id) DO UPDATE SET
                    customer_id=excluded.customer_id,
                    customer_tier=excluded.customer_tier,
                    order_date=excluded.order_date,
                    delivered_date=excluded.delivered_date,
                    status=excluded.status,
                    currency=excluded.currency,
                    total_cents=excluded.total_cents,
                    shipping_cents=excluded.shipping_cents,
                    refunded_cents=excluded.refunded_cents,
                    items_json=excluded.items_json
                """,
                (
                    order.order_id,
                    order.customer_id,
                    order.customer_tier,
                    order.order_date,
                    order.delivered_date,
                    order.status,
                    order.currency,
                    order.total_cents,
                    order.shipping_cents,
                    order.refunded_cents,
                    json.dumps([i.__dict__ for i in order.items]),
                ),
            )
        return order

    def list_policies(self) -> list[PolicyClause]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM policies ORDER BY clause_id ASC").fetchall()
        return [
            PolicyClause(
                clause_id=r["clause_id"],
                title=r["title"],
                category=r["category"],
                text=r["text"],
                keywords=json.loads(r["keywords_json"]),
            )
            for r in rows
        ]

    def save_run(self, run: dict[str, Any]) -> None:
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_runs (
                    run_id, trace_id, agent_version, mode, order_id, reference_date,
                    raw_message_redacted, status, current_step, total_steps,
                    decision, refund_cents, citations_json, response_text,
                    guardrails_json, eval_json, otlp_export_status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    raw_message_redacted=excluded.raw_message_redacted,
                    status=excluded.status,
                    current_step=excluded.current_step,
                    decision=excluded.decision,
                    refund_cents=excluded.refund_cents,
                    citations_json=excluded.citations_json,
                    response_text=excluded.response_text,
                    guardrails_json=excluded.guardrails_json,
                    eval_json=excluded.eval_json,
                    otlp_export_status=excluded.otlp_export_status,
                    updated_at=excluded.updated_at
                """,
                (
                    run["run_id"],
                    run["trace_id"],
                    run["agent_version"],
                    run["mode"],
                    run.get("order_id"),
                    run["reference_date"],
                    run["raw_message_redacted"],
                    run["status"],
                    int(run["current_step"]),
                    int(run["total_steps"]),
                    run.get("decision"),
                    int(run.get("refund_cents", 0)),
                    json.dumps(run.get("citations", [])),
                    run.get("response_text", ""),
                    json.dumps(run.get("guardrails", [])),
                    json.dumps(run.get("eval", {})),
                    run.get("otlp_export_status", "local-only"),
                    float(run.get("created_at", now)),
                    now,
                ),
            )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM agent_runs WHERE run_id = ?", (run_id,)).fetchone()
        if not row:
            return None
        return self._row_to_run(row)

    def list_runs(self, limit: int = 40) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_runs ORDER BY updated_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_run(r) for r in rows]

    def save_checkpoint(self, run_id: str, step_index: int, step_name: str, state: dict[str, Any]) -> str:
        payload = json.dumps(state, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(f"{run_id}:{step_index}:{payload}".encode("utf-8")).hexdigest()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO checkpoints (run_id, step_index, step_name, state_json, sha256_hash, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, step_index) DO UPDATE SET
                    step_name=excluded.step_name,
                    state_json=excluded.state_json,
                    sha256_hash=excluded.sha256_hash,
                    created_at=excluded.created_at
                """,
                (run_id, step_index, step_name, payload, digest, time.time()),
            )
        return digest

    def get_latest_checkpoint(self, run_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM checkpoints WHERE run_id = ? ORDER BY step_index DESC LIMIT 1",
                (run_id,),
            ).fetchone()
        if not row:
            return None
        state = json.loads(row["state_json"])
        recomputed = hashlib.sha256(
            f"{run_id}:{row['step_index']}:{row['state_json']}".encode("utf-8")
        ).hexdigest()
        return {
            "run_id": row["run_id"],
            "step_index": row["step_index"],
            "step_name": row["step_name"],
            "state": state,
            "sha256_hash": row["sha256_hash"],
            "hash_verified": recomputed == row["sha256_hash"],
            "created_at": row["created_at"],
        }

    def list_checkpoints(self, run_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT step_index, step_name, sha256_hash, created_at FROM checkpoints WHERE run_id = ? ORDER BY step_index ASC",
                (run_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def save_span(self, run_id: str, span: SpanRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO spans (
                    span_id, trace_id, run_id, parent_span_id, step_index, name, span_kind,
                    status, start_time_ns, end_time_ns, duration_ms, input_json, output_json, attributes_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    span.span_id,
                    span.trace_id,
                    run_id,
                    span.parent_span_id,
                    span.step_index,
                    span.name,
                    span.span_kind,
                    span.status,
                    span.start_time_ns,
                    span.end_time_ns,
                    span.duration_ms,
                    json.dumps(span.input_payload),
                    json.dumps(span.output_payload),
                    json.dumps(span.attributes),
                ),
            )

    def list_spans(self, run_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM spans WHERE run_id = ? ORDER BY step_index ASC, start_time_ns ASC",
                (run_id,),
            ).fetchall()
        return [
            {
                "span_id": r["span_id"],
                "trace_id": r["trace_id"],
                "run_id": r["run_id"],
                "parent_span_id": r["parent_span_id"],
                "step_index": r["step_index"],
                "name": r["name"],
                "span_kind": r["span_kind"],
                "status": r["status"],
                "start_time_ns": r["start_time_ns"],
                "end_time_ns": r["end_time_ns"],
                "duration_ms": r["duration_ms"],
                "input_payload": json.loads(r["input_json"]),
                "output_payload": json.loads(r["output_json"]),
                "attributes": json.loads(r["attributes_json"]),
            }
            for r in rows
        ]

    def record_ledger_action(
        self,
        *,
        idempotency_key: str,
        run_id: str,
        order_id: str,
        action_type: str,
        amount_cents: int,
        status: str,
        commit_order_refund: bool = False,
    ) -> dict[str, Any]:
        """Exact-once ledger mutation protected by SQLite UNIQUE idempotency_key."""
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM ledger_actions WHERE idempotency_key = ?", (idempotency_key,)
            ).fetchone()
            if existing:
                return {"duplicate_prevented": True, "action": dict(existing)}
            conn.execute(
                """
                INSERT INTO ledger_actions (
                    idempotency_key, run_id, order_id, action_type, amount_cents, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (idempotency_key, run_id, order_id, action_type, amount_cents, status, time.time()),
            )
            if commit_order_refund and amount_cents > 0:
                conn.execute(
                    """
                    UPDATE orders
                    SET refunded_cents = MIN(total_cents, refunded_cents + ?)
                    WHERE order_id = ?
                    """,
                    (amount_cents, order_id),
                )
            row = conn.execute(
                "SELECT * FROM ledger_actions WHERE idempotency_key = ?", (idempotency_key,)
            ).fetchone()
        return {"duplicate_prevented": False, "action": dict(row)}

    def list_ledger_actions(self, run_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if run_id:
                rows = conn.execute(
                    "SELECT * FROM ledger_actions WHERE run_id = ? ORDER BY created_at ASC", (run_id,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM ledger_actions ORDER BY created_at DESC LIMIT 50").fetchall()
        return [dict(r) for r in rows]

    def save_eval_suite(
        self,
        suite_run_id: str,
        v1_summary: dict[str, Any],
        v2_summary: dict[str, Any],
        cases: list[dict[str, Any]],
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO eval_suites (
                    suite_run_id, created_at, v1_summary_json, v2_summary_json, cases_json
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    suite_run_id,
                    time.time(),
                    json.dumps(v1_summary),
                    json.dumps(v2_summary),
                    json.dumps(cases),
                ),
            )

    def get_latest_eval_suite(self) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM eval_suites ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        if not row:
            return None
        return {
            "suite_run_id": row["suite_run_id"],
            "created_at": row["created_at"],
            "v1_summary": json.loads(row["v1_summary_json"]),
            "v2_summary": json.loads(row["v2_summary_json"]),
            "cases": json.loads(row["cases_json"]),
        }

    def get_stats(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            runs = conn.execute("SELECT COUNT(*) AS c FROM agent_runs").fetchone()["c"]
            spans = conn.execute("SELECT COUNT(*) AS c FROM spans").fetchone()["c"]
            checkpoints = conn.execute("SELECT COUNT(*) AS c FROM checkpoints").fetchone()["c"]
            actions = conn.execute("SELECT COUNT(*) AS c FROM ledger_actions").fetchone()["c"]
            orders = conn.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"]
        return {
            "total_runs": runs,
            "total_spans": spans,
            "total_checkpoints": checkpoints,
            "total_ledger_actions": actions,
            "total_orders": orders,
        }

    @staticmethod
    def _row_to_order(row: sqlite3.Row) -> Order:
        raw_items = json.loads(row["items_json"])
        return Order(
            order_id=row["order_id"],
            customer_id=row["customer_id"],
            customer_tier=row["customer_tier"],
            order_date=row["order_date"],
            delivered_date=row["delivered_date"],
            status=row["status"],
            currency=row["currency"],
            total_cents=row["total_cents"],
            shipping_cents=row["shipping_cents"],
            refunded_cents=row["refunded_cents"],
            items=[OrderItem(**item) for item in raw_items],
        )

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "run_id": row["run_id"],
            "trace_id": row["trace_id"],
            "agent_version": row["agent_version"],
            "mode": row["mode"],
            "order_id": row["order_id"],
            "reference_date": row["reference_date"],
            "raw_message_redacted": row["raw_message_redacted"],
            "status": row["status"],
            "current_step": row["current_step"],
            "total_steps": row["total_steps"],
            "decision": row["decision"],
            "refund_cents": row["refund_cents"],
            "citations": json.loads(row["citations_json"]),
            "response_text": row["response_text"],
            "guardrails": json.loads(row["guardrails_json"]),
            "eval": json.loads(row["eval_json"]),
            "otlp_export_status": row["otlp_export_status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
