[← Back to README](../README.md)

# Testing, Verification & Committed Deliverables

Every financial figure, control gate, and protocol contract is covered by deterministic automated tests and committed artifacts for both acquisitions.

---

## Running Tests & Lint

```bash
# Lint + full 29-test suite
uv run ruff check src tests
uv run pytest -v

# Optional: rebuild React frontend bundle into src/slategrey/server/static
cd frontend && npm install && npm run build
```

For hot-reload frontend development, run `cd frontend && npm run dev` alongside `uv run slategrey serve` (Vite proxies `/api`, `/mcp`, and `/a2a` to `:8000`).

### Test Coverage Map

- [`tests/test_golden_northbeam.py`](../tests/test_golden_northbeam.py) — Penny-exact golden KPIs, 12-month sum, August tie-out, and committed output validation.
- [`tests/test_verification_and_controls.py`](../tests/test_verification_and_controls.py) — Ontology `concept_id` enforcement, lineage reconciliation, prompt-injection isolation spy, idempotency, and isolated **failed-control replays** (`+$0.01` invoice mutation and offsetting `+$100 / -$100` net-zero errors).
- [`tests/test_vp_app_ui.py`](../tests/test_vp_app_ui.py) — Unified UI + MCP + A2A checks, HTTP `403` human-gate enforcement, live EBITDA preview, approval lock, lineage drawer, stale-snapshot behavior, and Acquisition #2 replay.
- [`tests/test_protocols_and_orchestration.py`](../tests/test_protocols_and_orchestration.py) — A2A 1.0.0 Agent Cards, stateless MCP, digest staleness, repair loop & max-2 circuit breaker, and Databricks bundle/CI validation.
- [`tests/test_southridge.py`](../tests/test_southridge.py), [`tests/test_ontology.py`](../tests/test_ontology.py), [`tests/test_lakehouse.py`](../tests/test_lakehouse.py), [`tests/test_vertical_slice.py`](../tests/test_vertical_slice.py), [`tests/test_repo_hygiene.py`](../tests/test_repo_hygiene.py) — Acquisition #2 isolation, ontology schema, Medallion idempotency, and public-mirror hygiene.

See the full control replay results in [`outputs/verification.md`](../outputs/verification.md).

---

## Committed Deliverables

| Deliverable | Acquisition #1 · Northbeam Services | Acquisition #2 · Southridge Logistics |
|---|---|---|
| **Data Quality & Forensic Report** | [`outputs/northbeam/data_quality_report.md`](../outputs/northbeam/data_quality_report.md) | [`outputs/southridge/data_quality_report.md`](../outputs/southridge/data_quality_report.md) |
| **Approved Mapping (YAML)** | [`outputs/northbeam/approved_mapping.yaml`](../outputs/northbeam/approved_mapping.yaml) | [`outputs/southridge/approved_mapping.yaml`](../outputs/southridge/approved_mapping.yaml) |
| **Certified KPI Baseline** | [`outputs/northbeam/kpi_baseline.md`](../outputs/northbeam/kpi_baseline.md) | [`outputs/southridge/kpi_baseline.md`](../outputs/southridge/kpi_baseline.md) |
| **Row-Level Source Lineage** | [`outputs/northbeam/lineage.csv`](../outputs/northbeam/lineage.csv) (`2,419` rows) | [`outputs/southridge/lineage.csv`](../outputs/southridge/lineage.csv) (`75` rows) |
| **Operating Partner Memo** | [`outputs/northbeam/operating_partner_memo.md`](../outputs/northbeam/operating_partner_memo.md) | [`outputs/southridge/operating_partner_memo.md`](../outputs/southridge/operating_partner_memo.md) |
| **Execution Trace (JSON)** | [`outputs/northbeam/trace_latest.json`](../outputs/northbeam/trace_latest.json) | [`outputs/southridge/trace_latest.json`](../outputs/southridge/trace_latest.json) |

---

## Build Breakdown

Total focused build time for the Slate Grey Capital Databricks repository: **~6.5 hours** on Dec 18 across four gated phases with human architectural review at each step *(prior independent R&D on MCP/A2A/eval governance patterns from Dec 11–16 is archived separately in [Engineering Lab Notebook](engineering_lab_notebook.pdf); zero lab code or dependencies ship in this repo)*:

| Phase | Scope | Time |
|---|---|---:|
| **Phase 1 · Foundation & Forensics** | Free Edition probe, ontology design, August vertical slice, deterministic `Decimal` KPI & lineage core, Northbeam & Southridge tests | ~2.0 hrs |
| **Phase 2 · Protocols & Bundle** | Stateless MCP (`/mcp`), A2A 1.0.0 role servers (`/a2a/*`), Unity Gateway adapter, state machine + repair circuit breaker, tracing, `databricks.yml` | ~1.5 hrs |
| **Phase 3 · 4-Step VP App & Console** | FastAPI UI endpoints, React 19 + TypeScript 4-step app, live EBITDA preview, Lineage Drawer, Acquisition #2 UI, `/engineer` console | ~1.5 hrs |
| **Phase 4 · Verification & Ship** | Failed-control replays (`$0.01` & offsetting-zero), reuse analysis, prompt catalog, decks, hygiene checks, and live Free Edition deploy | ~1.5 hrs |

---

**Go deeper:** [Verification & Control Replay Report](../outputs/verification.md) · [Acquisition #2 Reuse Analysis](reuse.md) · [Engineering Lab Notebook (PDF)](engineering_lab_notebook.pdf)
