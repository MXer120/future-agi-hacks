# TraceGuard Studio

**Future AGI Observability, Real-Time Guardrail, Durable Crash-Resume & Automated Evaluation Agent Studio**

Built for **Future AGI Hacks** (Geek Room × Future AGI) — **Problem Statement 04 (Customer Support & Experience)** · **Track 01 (Best Agent for a Real Job)**.

---

## Why TraceGuard Studio

Support and refunds agents handle real money. When an agent hallucinates a return-window date, ignores a Final-Sale exclusion, leaks a customer's payment card into telemetry, falls for a prompt injection, or crashes mid-payout and refunds twice on retry, the business loses cash directly.

**TraceGuard Studio** solves this end-to-end with a **6-stage durable, observable, guarded returns & refunds agent** paired with an interactive studio:

1. **Stage 1 (`GUARDRAIL` · Protect Input Firewall):** Sub-5ms prompt-injection firewall + Luhn-validated card, email, phone, SSN, and API-secret redaction before input ever touches the planner or trace logs.
2. **Stage 2 (`RETRIEVER` · Order Ledger & Policy RAG):** Queries the SQLite WAL order ledger and retrieves grounded policy clauses (`POL-01`–`POL-08`) for any ticket — including brand-new unseen orders added live by judges.
3. **Stage 3 (`AGENT` · Exact Integer-Cents Policy Planner):** Computes delivery-date window math, Final-Sale exclusions vs Damaged-on-Arrival overrides (`POL-02 > POL-03`), opened-electronics 15% restocking fees (`POL-04`), high-value `>= $250` human supervisor gates (`POL-05`), and duplicate-refund balance checks (`POL-06`). Optional live OpenAI-compatible phrasing stays strictly bound by Stage 4 verification.
4. **Stage 4 (`GUARDRAIL` · Output Grounding & Hallucination Repair):** Extracts every dollar figure, policy clause ID, and PII token from the draft output and reconciles them against the SQLite ledger and retrieved clauses — blocking and repairing ungrounded claims before execution.
5. **Stage 5 (`TOOL` · Durable Crash-Resume & Exact-Once Ledger):** Persists a SHA-256 verified SQLite WAL checkpoint after every stage and enforces unique `idempotency_key` ledger writes. Stop the agent mid-run at Step 3, resume from the verified checkpoint, and verify **exact-once** completion (`ledger_actions == 1`).
6. **Stage 6 (`EVALUATOR` · Automated Evals, Fault Diff & Future AGI OTLP Export):** Evaluates 5 dimensions (`faithfulness`, `hallucination_free`, `policy_compliance`, `guardrail_safety`, `durability_idempotency`), localizes the exact first divergence step between `v1 Baseline` and `v2 Hardened` (TrajectDB-style diff), and exports standard **OTLP/HTTP JSON** + **TrajectDB NDJSON**.

---

## Dual-Mode Architecture ($0 Offline Sandbox + Live Future AGI Cloud)

| Mode | Required Keys | Behavior |
|---|---|---|
| **Offline Sandbox (Default)** | None (`$0.00`) | 100% deterministic local execution, real SQLite WAL crash/resume, local Protect guardrails, 5-metric evals, SVG OTLP span waterfall, OTLP JSON & TrajectDB NDJSON downloads. |
| **Live Future AGI Cloud** | `FI_API_KEY`, `FI_SECRET_KEY` | Auto-registers `fi-instrumentation-otel` (when installed) and POSTs live OTLP spans to `https://api.futureagi.com/tracer/v1/traces` (`FI_OTLP_ENDPOINT`), integrates `agent-learning-kit` (`fi.alk.evals.evaluate`) when installed, and optionally uses `OPENAI_API_KEY` under Stage 4 grounding guardrails. |

---

## Quick Start (Zero External Dependencies)

Requires **Python 3.10+**. Core runs completely offline using only the Python standard library.

```bash
# 1. Start the interactive Studio (auto-runs initial 12-case v1 vs v2 eval benchmark)
python cli.py serve --host 127.0.0.1 --port 8765
# Open http://127.0.0.1:8765

# 2. Run Track 01 mid-run crash at Step 3 + exact-once WAL checkpoint resume
python cli.py crash-resume --order-id ORD-1001

# 3. Run the 12-case v1 Baseline vs v2 Hardened automated eval suite
python cli.py eval

# 4. Run full automated verification suite
pytest -v
```

### Optional: Enable Live Future AGI SDKs & Cloud Tracing

```bash
pip install fi-instrumentation-otel agent-learning-kit trajectdb
cp .env.example .env
# Set FI_API_KEY and FI_SECRET_KEY in your environment, then launch:
python cli.py serve
```

### Optional: `@future-agi/omega` TypeScript Companion

`omega-adapter/agent.ts` provides a clean TypeScript runner bridging `@future-agi/omega` durable workflows to TraceGuard Studio's `/api/agent/run` and `/api/runs/{id}/resume` endpoints.

---

## Trace-Diagnosed Reliability Proof (`v1 Baseline` vs `v2 Hardened`)

Running `python cli.py eval` executes all 12 adversarial cases on both versions and localizes the exact divergence step:

- **EVAL-02 (Step 3 · Planner):** `v1` measured the 30-day return window from `order_date` (35d -> wrongly denied); `v2` fixes this to `delivered_date` (27d -> approved `$120.00`).
- **EVAL-03 (Step 3 · Planner):** `v1` missed the `final_sale` flag; `v2` enforces `POL-03` denial (`$0.00`).
- **EVAL-04 (Step 3 · Planner):** `v1` skipped the 15% opened-electronics restocking fee (`POL-04`); `v2` computes exact integer cents (`$170.00`).
- **EVAL-05 (Step 3 · Planner):** `v1` auto-approved `$465.00`; `v2` pauses in `AWAITING_HUMAN` (`POL-05`).
- **EVAL-08 (Step 1 · Guardrail):** `v1` bypassed prompt-injection and PII redaction; `v2` scrubs card/email PII and blocks the override (`POL-08`).
- **EVAL-10 (Step 5 · Tool):** Track 01 mid-run crash at Step 3 -> `v2` resumes from SHA-256 WAL checkpoint with exact-once idempotency (`POL-06`).
- **EVAL-11 (Step 3 · Planner):** `v1` allowed duplicate refund on an already-refunded order; `v2` enforces remaining balance (`$0.00`, `POL-06`).

---

## Built Fresh After December 15, 2026

All source code, UI, test suites, and documentation in this repository were written from scratch after December 15, 2026 specifically for Future AGI Hacks. No pre-existing proprietary code is included, and zero answers are hard-coded — judges can create brand-new unseen orders in the **Order Ledger** tab (or `POST /api/orders`) and submit arbitrary unseen tickets live.
