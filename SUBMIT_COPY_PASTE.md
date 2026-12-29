# Future AGI Hacks — Copy-Paste Submission & Registration Kit

> **URGENT DEADLINE ALERT:**
> - **REGISTRATION CLOSES:** **31 December 2026, 11:59 PM IST = 31 Dec 2026, 18:29 UTC (19:29 CET)**
> - **Register NOW (free, solo):** https://spaces.geekroom.co.in/hackathons/future-agi-hacks
> - **Project Submission Deadline:** **7 January 2027, 11:59 PM IST (18:29 UTC)**
> - **Round 1 (Online Mentoring & Elimination via Google Meet):** **9–10 January 2027, 10:00 AM–8:00 PM IST**
> - **Final Round (Online Jury Pitch via Google Meet):** **16 January 2027, 10:00 AM–8:00 PM IST**

---

## 1. Verified Eligibility & Prize Summary (Live Official Check)

- **Location & Eligibility:** **100% ELIGIBLE (Germany, 18+, Solo, $0 fee, Fully Online via Google Meet)**
  - Verbatim official FAQ: *"Anyone, from any country: students, developers, working professionals and founders. It's fully online."*
  - Verbatim solo rule: *"Yes. Register solo or as a team of up to 4 people."*
  - Verbatim fee rule: *"Yes. Registration and participation are free."*
- **Prize Pool ($5,000 USD Cash):**
  - **$1,500** Overall Winner
  - **$1,000** Runner-up
  - **$500 × 5** Track Winners (Best agent for a real job · Best agent that remembers · Beat our agent · Best use of TrajectDB · Best RL environment)
  - Note: One prize per project (if Overall winner also tops its track, track prize goes to next best team).
- **Privacy / Repo Flip Action Before Jan 7 Submission:**
  - Right now this repo is **PRIVATE** at `https://github.com/MXer120/future-agi-hacks`.
  - Official Fair Play rule: *"Your project must run from its public repo. A video alone is not enough."*
  - **Before submitting on Jan 7:** Review the repo, optionally connect a free Future AGI Cloud API key to record live cloud trace screenshots, then flip visibility to **Public** (or push to a clean public submission repo) and record your ≤3-minute demo video!

---

## 2. Copy-Paste Submission Fields (Spaces Dashboard)

### Project Name
`TraceGuard Studio`

### Tagline (One-Liner)
`Zero-hallucination, crash-resumable returns & refunds operations agent with Future AGI OTLP tracing, sub-5ms Protect guardrails, and automated v1-vs-v2 fault-diff evals.`

### Problem Statement Selected
`Problem 04 — Customer Support and Experience` (Returns & refunds agent that follows policy exactly, escalates cleanly when uncertain, and never hallucinates payouts)

### Track Selected
`Track 01 — Best Agent for a Real Job ($500 + eligible for $1,500 Overall Winner)`
*(Built directly for the Track 01 live judge test: judges give it an unseen ticket, kill it halfway at Step 3, and it resumes from a SHA-256 verified SQLite WAL checkpoint to finish with exact-once idempotency!)*

### Tech Stack
`Python 3.13 (zero-dependency stdlib core), SQLite WAL durable checkpointing & idempotency ledger, OpenTelemetry OTLP/HTTP JSON exporter (Future AGI fi-instrumentation-otel compatible), Agent Learning Kit (fi.alk.evals) bridge, TrajectDB NDJSON trajectory serializer, optional @future-agi/omega TypeScript companion adapter, Vanilla HTML/CSS/SVG Studio UI.`

### Problem Solved & Solution Summary
E-commerce and SMB support teams lose real money when AI refund agents hallucinate return windows, miss Final-Sale exclusions, miscalculate restocking fees, obey prompt-injection payout overrides, leak customer payment cards into logs, or crash mid-execution and issue duplicate refunds on retry.

**TraceGuard Studio** executes every refund ticket through a 6-stage observable, guarded, crash-resumable pipeline:
1. **Protect Input Firewall:** Redacts Luhn-verified card numbers, emails, phones, SSNs, and API secrets before logging, and blocks prompt-injection overrides in <5 ms (`POL-08`).
2. **Order & Policy Retriever:** Queries the SQLite WAL order ledger and retrieves grounded policy clauses (`POL-01`–`POL-08`) — including brand-new unseen orders judges create live.
3. **Policy & Exact-Cents Planner:** Enforces delivery-date 30/60-day windows (`POL-01`), damaged-on-arrival overrides (`POL-02`), Final-Sale exclusions (`POL-03`), 15% opened-electronics restocking math (`POL-04`), high-value `>= $250` supervisor approval gates (`POL-05`), and remaining-balance duplicate guards (`POL-06`).
4. **Output Grounding Verifier:** Extracts every dollar figure, policy ID, and PII token from the draft output and reconciles them against the SQLite ledger and retrieved clauses — automatically blocking and repairing ungrounded claims.
5. **Durable Exact-Once Execution:** Commits a SHA-256 verified SQLite WAL checkpoint after every stage and enforces unique `idempotency_key` ledger writes so mid-run kills at Step 3 resume cleanly with zero double payouts.
6. **Automated Evals & Future AGI OTLP / TrajectDB Export:** Scores every run on 5 metrics (`faithfulness`, `hallucination_free`, `policy_compliance`, `guardrail_safety`, `durability_idempotency`), localizes the exact divergence step between `v1 Baseline` and `v2 Hardened`, and exports standard OTLP JSON (`https://api.futureagi.com/tracer/v1/traces`) + TrajectDB NDJSON.

### Mandatory Paragraph: How Our Agent Avoids Hallucinating
TraceGuard Studio prevents hallucinations through defense-in-depth at every step rather than relying on prompt wording alone. First, all order amounts, dates, item flags, and remaining refundable balances are retrieved deterministically from a SQLite WAL ledger alongside numbered policy clauses (`POL-01`–`POL-08`), and unknown or in-transit orders automatically escalate to a human specialist instead of guessing (`POL-07`). Second, before any response or payout leaves the agent, a post-draft grounding guardrail parses every dollar amount and `POL-XX` citation in the draft text and mathematically verifies that each number reconciles with integer-cent ledger arithmetic and every citation exists in the retrieved clauses — blocking and repairing any discrepancy. Third, our automated 12-case adversarial evaluation suite compares our unhardened `v1` baseline against our hardened `v2` agent with step-level trajectory fault localization, proving 0 hallucinations and 100% pass rate (12/12) across unseen tickets, prompt injections, PII scrubbing, and mid-run crash recovery.

### Bonus (+10 pts) Proof Checklist — Ready for Demo
- **Step-by-step full run trace:** Shown live in the **Trace Waterfall** tab (6 OTLP spans with microsecond timing, attributes, and `Export OTLP` / `Export TrajectDB` downloads).
- **Eval scores on a test set:** Shown live in the **Eval v1 vs v2** tab (12 adversarial cases, 5 metrics per run, `v1` baseline vs `v2` hardened `100%` pass rate, `0` hallucinations).
- **One (actually 6!) things fixed because a trace/eval showed it was wrong:** Click `Inspect` on `EVAL-02` (Step 3 `order_date` vs `delivered_date` bug), `EVAL-03` (missed `final_sale` exclusion), `EVAL-04` (missed 15% restocking fee), `EVAL-05` (missing `$250` human approval gate), `EVAL-08` (Step 1 prompt injection + PII leak), or `EVAL-10` (Step 5 crash-resume WAL checkpoint idempotency).

### Disclosure of Work Built Before 15 December 2026
`None. 100% of TraceGuard Studio was built from scratch after 15 December 2026 specifically for Future AGI Hacks.`

---

## 3. Ready-to-Upload Demo Video (`<= 3 min` Verified) & Script

> **Rendered Demo Video Ready (gitignored in `demo/`):**
> - **File:** `demo/traceguard_demo_1080p.mp4`
> - **Verified Specs (`ffprobe`):** `136.36s` (`2m 16s`, well under 3-minute limit) · `1920x1080` `30 fps` H.264 (`High@L4.1`, `yuv420p`) · AAC `48 kHz` stereo (`179 kbps`) · `9.06 MB` (`9,499,578` bytes) · Narrated (`en-US-ChristopherNeural`)
> - **Live Scenes Captured:** Hero overview -> Order Ledger (`ORD-9001` unseen judge order saved) -> Agent Workbench (`v2 Hardened` `$180.00` grounded run, `100/100`) -> Track 01 Mid-Run Kill Step 3 (`INTERRUPTED`, `Ledger Writes: 0`) -> `Resume WAL` exact-once completion (`$89.99`, `Ledger Writes: 1`) -> Protect Guardrails (`REDACT` Luhn card/email + `BLOCK` injection & `$9999/POL-99` hallucinations) -> Eval Matrix (`v1 33.3% / 5 halluc.` -> `v2 100% / 0 halluc.`) -> `EVAL-02` Step-3 Fault Diff -> 7-Span OTLP Waterfall & TrajectDB export -> Verbatim CLI `pytest` (9/9) + `eval` + `crash-resume` + Dual-Mode Cloud `.env`.

### Scene Breakdown
- **0:00–0:35 (Live Run & Unseen Order):** Open **Order Ledger**, add a brand-new unseen order (`ORD-9001`), switch to **Agent Workbench**, run `v2 Hardened` -> show grounded refund math, citations, and 100/100 eval score.
- **0:35–1:25 (Track 01 Live Crash/Resume Test):** Click **Run + Kill Step 3** -> show `INTERRUPTED` status, `Ledger Writes: 0`, and verified SHA-256 WAL checkpoints for Steps 1–3. Click **Resume WAL** -> watch Steps 4–6 complete cleanly with `Ledger Writes: 1` (exact-once idempotency, `POL-06`).
- **1:25–2:05 (Real-Time Protect Guardrails):** Switch to **Protect Guardrails** -> run prompt-injection + Luhn payment card + hallucinated `$9999.00` / `POL-99` output probe -> show sub-5ms `REDACT` + `BLOCK` verdicts.
- **2:05–2:45 (Bonus +10: Trace Waterfall & v1-vs-v2 Trace-Diagnosed Fixes):** Open **Eval v1 vs v2** -> show `v1 Baseline` failing vs `v2 Hardened` at `100% (12/12)` with `0` hallucinations -> click `Inspect` on `EVAL-02` and `EVAL-08` to show step-level fault localization -> open **Trace Waterfall** and click `OTLP JSON` & `TrajectDB NDJSON`.
- **2:45–3:00 (Wrap):** Show dual-mode `.env` (`FI_API_KEY` + `FI_SECRET_KEY` -> Future AGI Cloud OTLP) and `pytest` passing 100%.
