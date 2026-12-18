# Runtime Specification · ReconcilerAgent (`reconciler_deterministic_v1`)

- **Role:** `reconciler` (`/a2a/reconciler`)
- **Version:** `v1.0.0`
- **Model Surface:** **NONE — Strictly Zero LLM Calls (`mode = "deterministic_only_no_llm"`)**
- **Protocol Boundary:** Invokes Stateless MCP `compute_kpis(run_id, mapping_version)` only after human approval is recorded and its SHA-256 digest matches `(data_manifest, mapping, rules, policy)`.

## Why This Role Has No LLM Prompt

Financial KPIs, GL-to-billing reconciliations, working-capital DSO aging, customer concentration shares, and row-level lineage must be 100% reproducible to the penny (`Decimal(18,2)`). By design:

1. **Human Gate Enforced:** Refuses with `MAPPING_NOT_APPROVED` or `STALE_APPROVAL_DIGEST` (`TASK_STATE_INPUT_REQUIRED`) whenever the mapping is unapproved or any input changed after approval.
2. **Exact Multiset Tie-Out:** Matches GL invoiced revenue to non-void billing on `(invoice_id, period, amount)` including multiplicity—never by amount alone.
3. **Accounting Posture:** Never posts an automatic adjusting entry and never asserts ASC 606 revenue recognition on manual unbilled accruals (`JE-70443` / `SR-JE-1015`). Discloses them separately for Controller SOW review.
