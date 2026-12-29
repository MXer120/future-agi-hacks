/**
 * Optional @future-agi/omega TypeScript durable runner companion.
 *
 * Bridges an Omega long-running agent workflow with TraceGuard Studio's
 * SQLite WAL checkpoint, Protect guardrail, and OTLP evaluation API.
 *
 * Usage (with TraceGuard Studio running on http://127.0.0.1:8765):
 *   TRACEGUARD_URL=http://127.0.0.1:8765 node --experimental-strip-types agent.ts
 */

export interface TicketRequest {
  orderId: string;
  message: string;
  interruptAfterStep?: number;
}

export interface RunBundle {
  run: {
    run_id: string;
    status: string;
    current_step: number;
    decision: string | null;
    refund_cents: number;
    eval?: { overall_score: number; passed: boolean };
  };
  ledger_actions: Array<{ idempotency_key: string; status: string; amount_cents: number }>;
}

const STUDIO_URL = (process.env.TRACEGUARD_URL ?? "http://127.0.0.1:8765").replace(/\/$/, "");

export async function runDurableRefundJob(req: TicketRequest): Promise<RunBundle> {
  const startResp = await fetch(`${STUDIO_URL}/api/agent/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      order_id: req.orderId,
      message: req.message,
      agent_version: "v2",
      interrupt_after_step: req.interruptAfterStep ?? null,
    }),
  });
  if (!startResp.ok) {
    throw new Error(`TraceGuard start failed: HTTP ${startResp.status}`);
  }
  const first = (await startResp.json()) as RunBundle;

  if (first.run.status === "INTERRUPTED") {
    const resumeResp = await fetch(`${STUDIO_URL}/api/runs/${first.run.run_id}/resume`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    if (!resumeResp.ok) {
      throw new Error(`TraceGuard resume failed: HTTP ${resumeResp.status}`);
    }
    return (await resumeResp.json()) as RunBundle;
  }
  return first;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const result = await runDurableRefundJob({
    orderId: "ORD-1001",
    message: "Order ORD-1001 arrived cracked in transit. Please issue a full refund.",
    interruptAfterStep: 3,
  });
  console.log(
    JSON.stringify(
      {
        run_id: result.run.run_id,
        status: result.run.status,
        decision: result.run.decision,
        refund_usd: (result.run.refund_cents / 100).toFixed(2),
        ledger_writes: result.ledger_actions.length,
        eval_passed: result.run.eval?.passed ?? false,
      },
      null,
      2,
    ),
  );
}
