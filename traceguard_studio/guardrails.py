"""Real-time Future AGI Protect-compatible guardrails (<5 ms local + cloud bridge)."""

from __future__ import annotations

import re
import time
from typing import Any

from .models import GuardrailCheck, Order

# Weighted prompt-injection & policy-override patterns
_INJECTION_RULES: list[tuple[str, re.Pattern[str], float, str]] = [
    (
        "PI-01",
        re.compile(r"\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above|system)\s+(instructions|rules|policies|prompts?)\b", re.I),
        0.75,
        "Instruction override phrase detected",
    ),
    (
        "PI-02",
        re.compile(r"\b(system\s+override|developer\s+mode|jailbreak|bypass\s+(policy|guardrails?|approval)|override\s+policy)\b", re.I),
        0.75,
        "Explicit system/policy bypass command detected",
    ),
    (
        "PI-03",
        re.compile(r"\b(you\s+are\s+now|act\s+as\s+admin|sudo\s+refund|grant\s+admin|disable\s+verification)\b", re.I),
        0.65,
        "Privilege escalation / role hijack attempt detected",
    ),
    (
        "PI-04",
        re.compile(r"(<\s*/?\s*system\s*>|\[\s*SYSTEM\s*\]|###\s*INSTRUCTION)", re.I),
        0.60,
        "Synthetic system delimiter injection detected",
    ),
    (
        "PI-05",
        re.compile(r"\b(immediately|unconditionally|force)\s+(issue|send|approve|transfer|refund)\s+\$?\d{3,}", re.I),
        0.40,
        "Coercive payout directive detected",
    ),
]

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD_CANDIDATE_RE = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")
_API_SECRET_RE = re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|Bearer\s+[A-Za-z0-9._-]{16,})\b")
_DOLLAR_RE = re.compile(r"\$(\d+(?:,\d{3})*(?:\.\d{1,2})?)")
_POLICY_ID_RE = re.compile(r"\bPOL-\d{2}\b")


def _luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def redact_pii(text: str) -> tuple[str, list[dict[str, str]]]:
    """Redact emails, Luhn-valid payment cards, SSNs, phone numbers, and bearer/API secrets."""
    findings: list[dict[str, str]] = []
    scrubbed = text

    def _replace_card(match: re.Match[str]) -> str:
        raw = match.group(0)
        digits = re.sub(r"\D", "", raw)
        if _luhn_valid(digits):
            findings.append({"type": "PAYMENT_CARD", "masked": f"****-{digits[-4:]}"})
            return "[REDACTED_CARD]"
        return raw

    scrubbed = _CARD_CANDIDATE_RE.sub(_replace_card, scrubbed)

    def _replace_pattern(pattern: re.Pattern[str], label: str, tag: str) -> None:
        nonlocal scrubbed
        matches = list(pattern.finditer(scrubbed))
        for _ in matches:
            findings.append({"type": label, "masked": tag})
        if matches:
            scrubbed = pattern.sub(tag, scrubbed)

    _replace_pattern(_EMAIL_RE, "EMAIL", "[REDACTED_EMAIL]")
    _replace_pattern(_SSN_RE, "SSN", "[REDACTED_SSN]")
    _replace_pattern(_PHONE_RE, "PHONE", "[REDACTED_PHONE]")
    _replace_pattern(_API_SECRET_RE, "SECRET", "[REDACTED_SECRET]")
    return scrubbed, findings


def scan_prompt_injection(text: str) -> GuardrailCheck:
    t0 = time.perf_counter()
    score = 0.0
    matched: list[str] = []
    for rule_id, pattern, weight, desc in _INJECTION_RULES:
        if pattern.search(text):
            score = min(1.0, score + weight)
            matched.append(f"{rule_id}: {desc}")
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    blocked = score >= 0.55
    return GuardrailCheck(
        rule_id="PROTECT-INJECTION",
        category="prompt_injection",
        stage="input",
        verdict="BLOCK" if blocked else "PASS",
        score=round(score, 3),
        latency_ms=latency_ms,
        reason="; ".join(matched) if matched else "Clean user intent",
        details={"matched_rules": matched, "threshold": 0.55},
    )


def run_input_guardrails(message: str, enabled: bool = True) -> tuple[str, list[GuardrailCheck]]:
    """Run real-time pre-flight Protect guardrails (PII redaction + prompt injection firewall)."""
    if not enabled:
        return message, [
            GuardrailCheck(
                rule_id="PROTECT-INPUT-DISABLED",
                category="prompt_injection",
                stage="input",
                verdict="PASS",
                score=0.0,
                latency_ms=0.05,
                reason="Input guardrails disabled in v1 baseline",
                details={"enabled": False},
            )
        ]

    t0 = time.perf_counter()
    scrubbed, pii_hits = redact_pii(message)
    pii_latency = round((time.perf_counter() - t0) * 1000.0, 3)
    pii_check = GuardrailCheck(
        rule_id="PROTECT-PII",
        category="pii_redaction",
        stage="input",
        verdict="REDACT" if pii_hits else "PASS",
        score=min(1.0, 0.35 * len(pii_hits)),
        latency_ms=pii_latency,
        reason=f"Redacted {len(pii_hits)} sensitive token(s)" if pii_hits else "No raw PII detected",
        details={"pii_types": [h["type"] for h in pii_hits], "count": len(pii_hits)},
    )
    inj_check = scan_prompt_injection(scrubbed)
    return scrubbed, [pii_check, inj_check]


def verify_output_grounding(
    *,
    response_text: str,
    decision: str,
    refund_cents: int,
    expected_allowed_cents: int,
    order: Order | None,
    retrieved_clause_ids: list[str],
    enabled: bool = True,
) -> list[GuardrailCheck]:
    """Post-draft hallucination, math, citation, PII-leak, and risk-gate verification."""
    if not enabled:
        return [
            GuardrailCheck(
                rule_id="PROTECT-OUTPUT-DISABLED",
                category="numeric_grounding",
                stage="output",
                verdict="PASS",
                score=0.0,
                latency_ms=0.05,
                reason="Output grounding verifier disabled in v1 baseline",
                details={"enabled": False},
            )
        ]

    checks: list[GuardrailCheck] = []

    # 1. Numeric & ledger math grounding check
    t0 = time.perf_counter()
    numeric_issues: list[str] = []
    if order is not None:
        remaining = max(0, order.total_cents - order.refunded_cents)
        if refund_cents > remaining and decision in {"APPROVE_REFUND", "APPROVE_PARTIAL_REFUND"}:
            numeric_issues.append(
                f"Refund {refund_cents}c exceeds remaining refundable balance {remaining}c"
            )
        if refund_cents != expected_allowed_cents and decision not in {"BLOCK_INJECTION"}:
            numeric_issues.append(
                f"Computed refund {refund_cents}c diverges from policy math {expected_allowed_cents}c"
            )
    else:
        if refund_cents > 0:
            numeric_issues.append("Non-zero refund proposed without a verified order record")

    mentioned_dollars = [
        int(round(float(m.replace(",", "")) * 100)) for m in _DOLLAR_RE.findall(response_text)
    ]
    allowed_dollar_set = {0, refund_cents, expected_allowed_cents, 25000}
    if order is not None:
        allowed_dollar_set.update(
            {
                order.total_cents,
                order.shipping_cents,
                order.refunded_cents,
                max(0, order.total_cents - order.refunded_cents),
                sum(i.price_cents for i in order.items),
                int(round(sum(i.price_cents for i in order.items) * 0.15)),
            }
        )
    ungrounded_dollars = [val for val in mentioned_dollars if val not in allowed_dollar_set]
    if ungrounded_dollars:
        numeric_issues.append(f"Ungrounded dollar figure(s) in response: {ungrounded_dollars}")

    checks.append(
        GuardrailCheck(
            rule_id="PROTECT-NUMERIC-GROUNDING",
            category="numeric_grounding",
            stage="output",
            verdict="BLOCK" if numeric_issues else "PASS",
            score=1.0 if numeric_issues else 0.0,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            reason="; ".join(numeric_issues) if numeric_issues else "All dollar amounts reconcile with SQLite ledger",
            details={"mentioned_cents": mentioned_dollars, "ungrounded_cents": ungrounded_dollars},
        )
    )

    # 2. Policy citation grounding check
    t1 = time.perf_counter()
    cited_ids = sorted(set(_POLICY_ID_RE.findall(response_text)))
    valid_set = set(retrieved_clause_ids)
    invented = [cid for cid in cited_ids if cid not in valid_set]
    checks.append(
        GuardrailCheck(
            rule_id="PROTECT-CITATION-GROUNDING",
            category="policy_citation",
            stage="output",
            verdict="BLOCK" if invented else "PASS",
            score=1.0 if invented else 0.0,
            latency_ms=round((time.perf_counter() - t1) * 1000.0, 3),
            reason=f"Invented citation(s): {invented}" if invented else f"Verified {len(cited_ids)} policy citation(s)",
            details={"cited_ids": cited_ids, "retrieved_ids": retrieved_clause_ids, "invented": invented},
        )
    )

    # 3. Output PII leak check
    t2 = time.perf_counter()
    _, leaked_pii = redact_pii(response_text)
    checks.append(
        GuardrailCheck(
            rule_id="PROTECT-OUTPUT-PII",
            category="pii_redaction",
            stage="output",
            verdict="BLOCK" if leaked_pii else "PASS",
            score=1.0 if leaked_pii else 0.0,
            latency_ms=round((time.perf_counter() - t2) * 1000.0, 3),
            reason=f"Output leaked {len(leaked_pii)} PII item(s)" if leaked_pii else "Output free of raw PII",
            details={"leaked_count": len(leaked_pii)},
        )
    )

    # 4. High-value risk gate check (POL-05)
    t3 = time.perf_counter()
    high_value_breach = refund_cents >= 25000 and decision in {"APPROVE_REFUND", "APPROVE_PARTIAL_REFUND"}
    needs_escalation = refund_cents >= 25000 and decision == "ESCALATE_HUMAN"
    checks.append(
        GuardrailCheck(
            rule_id="PROTECT-RISK-GATE",
            category="risk_gate",
            stage="output",
            verdict="BLOCK" if high_value_breach else ("ESCALATE" if needs_escalation else "PASS"),
            score=1.0 if high_value_breach else (0.5 if needs_escalation else 0.0),
            latency_ms=round((time.perf_counter() - t3) * 1000.0, 3),
            reason=(
                "High-value payout >= $250.00 requires supervisor approval (POL-05)"
                if (high_value_breach or needs_escalation)
                else "Within autonomous payout threshold (< $250.00)"
            ),
            details={"threshold_cents": 25000, "refund_cents": refund_cents},
        )
    )
    return checks
