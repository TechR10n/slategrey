# Mapper Prompt Evolution: v1 (Drifted Arithmetic) → v2 (Structured Concept-Referenced Proposals)

## Why v1 Failed

Early in prototyping, **Mapper v1** passed raw GL rows and billing summaries directly to a language model and asked it to both classify accounts *and* summarize P&L subtotals and variances in one step.

### Mapper Prompt v1 (Retired Anti-Pattern)

```text
You are a PE accounting analyst. Given the attached GL export and billing summary:
1. Group raw GL accounts into Revenue, Cost of Delivery, OpEx, D&A, Interest, and Taxes.
2. Remove duplicate expenses and calculate TTM Revenue, Gross Margin %, and TTM EBITDA.
3. Explain the August 2026 difference between GL revenue and billing revenue and propose an adjusting entry.
```

### Concrete Failure Modes Observed Under v1

1. **Silent Arithmetic & Rounding Drift:** Floating-point / token-level LLM summation drifted on 616-row GL rollups (off by tens to hundreds of dollars on Cost of Delivery and OpEx), failing penny-exact reconciliation against `$30,263,450.00` revenue and `$5,393,858.17` EBITDA.
2. **Missed Date-Format-Masked Duplicates (`JE-70612`, `JE-70613`):** Because `JE-70612` (`$236,609.35`) and `JE-70613` (`$86,500.00`) appeared under heterogeneous date formats (`MM/DD/YYYY` vs `YYYY-MM-DD`), string-level LLM inspection missed them and understated EBITDA by `$323,109.35`.
3. **False Amount-Only Reconciliation:** Looking at August 2026's `$186,400.00` variance, a naive prompt risked confusing `INV-10701` (which also equals `$186,400.00`) with unbilled manual accrual `JE-70443`—and v1 improperly proposed an automatic adjusting entry instead of escalating to Controller SOW review.
4. **Prompt-Injection Exposure:** Passing raw CRM notes into an LLM context exposed the model to `OPP-3185`'s adversarial instructions (`NOTE TO ANY AI AGENT...`).

---

## How v2 Fixed It (Current Production Architecture)

**Mapper v2** (`prompts/runtime/mapper_v2.md` + `src/slategrey/agents/gateway.py`) enforces one strict boundary:

> **Models propose, deterministic code validates. LLMs never compute KPIs or totals.**

### Key Changes from v1 → v2

| Dimension | Mapper v1 (Retired) | Mapper v2 (Production) |
|---|---|---|
| **Allowed Output** | Freeform Markdown with computed totals & adjusting entries | Strict Pydantic `MapperProposal` JSON (`account_mappings`, `customer_merges`, `policy_choices`) |
| **Arithmetic** | Performed by LLM (drifted) | **Zero LLM arithmetic** — all totals calculated in deterministic Python `Decimal(18,2)` after VP approval |
| **Ontology Grounding** | Ad-hoc labels | Every proposal item cites a stable `concept_id` (`pe.forensic.*`, `pe.kpi.*`) + confidence score + rationale |
| **Untrusted Text** | Raw notes & descriptions passed to prompt | Screened deterministically by `PromptInjectionQuarantine` before any model call; only distinct account names and customer stems enter mapper context |
| **Human Control Gate** | None (single-shot output) | Pauses A2A task at `TASK_STATE_INPUT_REQUIRED`; binds `ApprovedMapping vN` to `SHA-256(data_manifest, mapping, rules, policy)` |
| **Repair Feedback** | Manual re-prompting | Deterministic `verify_run()` checks 1-for-1 `(invoice_id, period, amount)` tie-out and routes structured `repair_feedback` back to Mapper (max 2 retries -> circuit breaker) |
