# Slate Grey Capital — Blue Orange PE Day-1 Portfolio Accelerator

Clean, from-scratch implementation of the **Blue Orange PE Day-1 Portfolio Accelerator** for **Slate Grey Capital** on **Databricks Free Edition**, spanning Acquisition #1 (**Northbeam Services**) and Acquisition #2 (**Southridge Logistics**).

> **Core Invariant:** *Models propose, deterministic code validates. LLMs never compute KPIs or totals.*

---

## Architecture Overview

1. **Sanitized PE & Forensic Ontology (`ontology/pe_forensic_ontology.yaml`):**
   - Defines 14 core PE/accounting entities, 9 forensic detection concepts (with deterministic rules, severities, and human-decision flags), all 6 KPI definitions matching `data/northbeam/target_kpis.md`, and the 6-row Signal / Antipattern / Recommended Check table.
   - **Governance Split:** The ontology holds **only** sanitized, reusable PE & forensic rules (safe to replicate into Databricks Unity Ontology). Company evidence, approval digests, and financial figures live strictly in restricted Delta/lakehouse tables.
2. **Medallion Lakehouse & Semantic Layer (`src/slategrey/lakehouse/`, `semantic/`):**
   - **Bronze (`bronze_gl`, `bronze_billing`, `bronze_crm`):** Idempotent loads keyed by `(company_id, record_id)` and `manifest_sha256` — re-running a batch never doubles rows.
   - **Silver (`silver_gl`, `silver_billing`, `silver_crm`, `silver_quarantine`):** ISO-normalized dates, canonical PE CoA buckets via approved mapping, quarantined prompt-injection payloads, deduplicated GL lines retaining both primary and duplicate IDs.
   - **Gold (`gold_kpis`, `gold_reconciliation`, `lineage`, `approved_mappings`, `agent_state`, `ontology_concepts`):** Every approval stores a SHA-256 digest of `(data_manifest, mapping, rules_version, policy)`; any material edit invalidates prior approval.
   - **Semantic Layer:** Unity Catalog Metric View YAML specs (`semantic/metric_views/mv_*.yaml`) with `display_name`, `synonyms`, and `comment` tied to ontology `concept_id`s, paired with identically named standard SQL views (`semantic/sql/views.sql`) as a Free Edition fallback, plus governed SQL views for as-of DSO and forensic detections (`semantic/sql/forensic_and_dso.sql`).
3. **Orchestrated Multi-Agent Pipeline (`src/slategrey/agents/`, `prompts/`):**
   - Four distinct agents persisted to `gold.agent_state`: `ProfilerAgent` -> `SchemaMapperAgent` -> `ReconcilerAgent` -> `VerifierAgent`.
   - **Verifier Feedback Loop:** If `VerifierAgent` detects unmapped accounts or a non-zero unexplained GL-to-billing invoiced residual, it rejects the mapping and routes structured feedback back to `SchemaMapperAgent`.
   - **Human-in-the-Loop Gate:** Pauses with `approved_mapping.yaml` marked `awaiting_approval` until approved or edited and sealed with its SHA-256 digest.
4. **Databricks Asset Bundle (`databricks.yml`):**
   - Defines four jobs: `slategrey_create_schemas`, `slategrey_load_bronze`, `slategrey_apply_semantic_layer`, and `slategrey_run_core`.
   - Step 0 Free Edition capability probe findings and fallback decisions are documented in [docs/free_edition_probe.md](docs/free_edition_probe.md).

---

## Quickstart

```bash
# Install dev environment
uv sync --extra dev

# 1. Run Step 0 Databricks Free Edition probe (non-blocking; updates docs/free_edition_probe.md)
uv run slategrey probe --write docs/free_edition_probe.md

# 2. Run the August 2026 vertical slice (strict GL-to-billing revenue tie-out)
uv run slategrey vertical-slice --data-dir data/northbeam

# 3. Run the orchestrated pipeline (pauses for human approval if --require-approval is passed)
uv run slategrey run --company northbeam --display-name "Northbeam Services" \
  --data-dir data/northbeam --output-dir outputs/northbeam --require-approval

# 4. Review/edit outputs/northbeam/approved_mapping.yaml, then approve and compute certified KPIs
uv run slategrey approve --mapping outputs/northbeam/approved_mapping.yaml --approver "controller@slategrey.example"
uv run slategrey run --company northbeam --display-name "Northbeam Services" \
  --data-dir data/northbeam --output-dir outputs/northbeam \
  --mapping outputs/northbeam/approved_mapping.yaml --require-approval

# 5. Run full test suite (vertical slice, ontology, lakehouse, Northbeam golden, Southridge, hygiene)
uv run pytest -v
```

---

## Key Outputs

- **Northbeam Services (Acquisition #1):**
  - `outputs/northbeam/data_quality_report.md`
  - `outputs/northbeam/approved_mapping.yaml`
  - `outputs/northbeam/kpi_baseline.md`
  - `outputs/northbeam/lineage.csv`
- **Southridge Logistics (Acquisition #2 — Synthetic Reuse Benchmark):**
  - `outputs/southridge/data_quality_report.md`
  - `outputs/southridge/approved_mapping.yaml`
  - `outputs/southridge/kpi_baseline.md`
  - `outputs/southridge/lineage.csv`
