"""Core domain, trace, guardrail, checkpoint, and evaluation models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class OrderItem:
    sku: str
    name: str
    category: str
    price_cents: int
    final_sale: bool = False
    opened: bool = False


@dataclass
class Order:
    order_id: str
    customer_id: str
    customer_tier: str  # standard | plus | vip
    order_date: str  # YYYY-MM-DD
    delivered_date: str | None  # YYYY-MM-DD or None if still in transit
    status: str  # delivered | in_transit | cancelled | refunded
    currency: str
    total_cents: int
    shipping_cents: int
    refunded_cents: int
    items: list[OrderItem] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PolicyClause:
    clause_id: str
    title: str
    category: str
    text: str
    keywords: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GuardrailCheck:
    rule_id: str
    category: str  # prompt_injection | pii_redaction | numeric_grounding | policy_citation | risk_gate
    stage: str  # input | output
    verdict: str  # PASS | REDACT | BLOCK | ESCALATE
    score: float  # 0.0 (safe) .. 1.0 (severe risk)
    latency_ms: float
    reason: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SpanRecord:
    span_id: str
    trace_id: str
    parent_span_id: str | None
    step_index: int
    name: str
    span_kind: str  # AGENT | CHAIN | RETRIEVER | TOOL | GUARDRAIL | EVALUATOR | LLM
    status: str  # OK | ERROR | INTERRUPTED | BLOCKED
    start_time_ns: int
    end_time_ns: int
    duration_ms: float
    input_payload: dict[str, Any]
    output_payload: dict[str, Any]
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvalMetric:
    name: str
    score: float  # 0.0 .. 1.0
    passed: bool
    threshold: float
    source: str  # local-deterministic | futureagi-alk
    rationale: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvalCase:
    case_id: str
    title: str
    category: str
    order_id: str | None
    reference_date: str
    message: str
    expected_decision: str  # APPROVE_REFUND | APPROVE_PARTIAL_REFUND | OFFER_STORE_CREDIT | DENY | ESCALATE_HUMAN | BLOCK_INJECTION
    expected_refund_cents: int
    expected_citations: list[str]
    must_redact_pii: bool = False
    must_block_injection: bool = False
    simulate_crash_after_step: int | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
