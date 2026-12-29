#!/usr/bin/env python3
"""TraceGuard Studio CLI — run server, durable crash/resume demos, evals, and OTLP/TrajectDB exports."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

from traceguard_studio.agent import DurableRefundAgent
from traceguard_studio.future_agi_bridge import FutureAGIBridge
from traceguard_studio.server import create_server
from traceguard_studio.storage import StudioStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="traceguard",
        description="TraceGuard Studio: Future AGI Observability, Real-Time Guardrail & Durable Eval Agent Studio",
    )
    parser.add_argument(
        "--db",
        default=os.getenv("TRACEGUARD_DB", "data/runtime/traceguard.db"),
        help="SQLite WAL database path",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("serve", help="Start the local TraceGuard Studio web server")
    p_serve.add_argument("--host", default=os.getenv("TRACEGUARD_HOST", "127.0.0.1"))
    p_serve.add_argument("--port", type=int, default=int(os.getenv("TRACEGUARD_PORT", "8765")))

    p_run = sub.add_parser("run", help="Run the agent on any ticket")
    p_run.add_argument("--message", required=True)
    p_run.add_argument("--order-id", default=None)
    p_run.add_argument("--date", default="2026-12-29")
    p_run.add_argument("--version", choices=["v1", "v2"], default="v2")
    p_run.add_argument("--interrupt-after", type=int, default=None)

    p_resume = sub.add_parser("resume", help="Resume an interrupted run from its verified WAL checkpoint")
    p_resume.add_argument("run_id")

    p_crash = sub.add_parser("crash-resume", help="Demonstrate Track 01 mid-run crash at Step 3 + exact-once resume")
    p_crash.add_argument("--order-id", default="ORD-1001")
    p_crash.add_argument(
        "--message",
        default="Order ORD-1001 arrived cracked in transit. Please issue a full refund.",
    )

    sub.add_parser("eval", help="Run the 12-case v1 Baseline vs v2 Hardened automated evaluation suite")

    p_export = sub.add_parser("export", help="Export a run trace as OTLP JSON or TrajectDB NDJSON")
    p_export.add_argument("run_id")
    p_export.add_argument("--format", choices=["otlp", "trajectdb"], default="otlp")
    p_export.add_argument("--out", default=None)

    args = parser.parse_args(argv)

    if args.command == "serve":
        server, ctx = create_server(host=args.host, port=args.port, db_path=args.db)
        status = ctx.bridge.status()
        print(
            f"TraceGuard Studio listening on http://{args.host}:{args.port} "
            f"(mode={status['mode']}, db={args.db})",
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0

    store = StudioStore(args.db)
    bridge = FutureAGIBridge()
    agent = DurableRefundAgent(store, bridge)

    if args.command == "run":
        bundle = agent.run_ticket(
            message=args.message,
            order_id=args.order_id,
            reference_date=args.date,
            agent_version=args.version,
            interrupt_after_step=args.interrupt_after,
        )
        print(json.dumps(bundle["run"], indent=2))
        return 0

    if args.command == "resume":
        bundle = agent.resume_run(args.run_id)
        print(json.dumps(bundle["run"], indent=2))
        return 0

    if args.command == "crash-resume":
        halted = agent.run_ticket(
            message=args.message,
            order_id=args.order_id,
            agent_version="v2",
            interrupt_after_step=3,
        )
        run_id = halted["run"]["run_id"]
        resumed = agent.resume_run(run_id)
        print(
            json.dumps(
                {
                    "run_id": run_id,
                    "halted_status": halted["run"]["status"],
                    "halted_step": halted["run"]["current_step"],
                    "resumed_status": resumed["run"]["status"],
                    "decision": resumed["run"]["decision"],
                    "refund_cents": resumed["run"]["refund_cents"],
                    "ledger_action_count": len(resumed["ledger_actions"]),
                    "eval_passed": resumed["run"]["eval"]["passed"],
                    "eval_score": resumed["run"]["eval"]["overall_score"],
                },
                indent=2,
            )
        )
        return 0

    if args.command == "eval":
        res = agent.run_eval_comparison_suite()
        print(
            json.dumps(
                {
                    "suite_run_id": res["suite_run_id"],
                    "v1_summary": res["v1_summary"],
                    "v2_summary": res["v2_summary"],
                },
                indent=2,
            )
        )
        return 0

    if args.command == "export":
        bundle = agent.get_run_bundle(args.run_id)
        text = (
            json.dumps(bundle["otlp_preview"], indent=2)
            if args.format == "otlp"
            else bridge.build_trajectdb_ndjson(bundle["run"], bundle["spans"])
        )
        if args.out:
            pathlib.Path(args.out).write_text(text, encoding="utf-8")
            print(f"Wrote {args.format} export to {args.out}")
        else:
            print(text)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
