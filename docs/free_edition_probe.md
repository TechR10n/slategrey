# Databricks Free Edition Capability Probe (Step 0)

This report records the Step 0 environment probe against Databricks Free Edition
before building the lakehouse semantic layer and orchestration pipeline.
Per architecture rules, **no probe failure blocks execution**: every unavailable
capability cleanly activates its documented deterministic fallback.

## Probe Environment

- **Probe timestamp (UTC):** `2026-12-18T14:41:01Z`
- **Databricks CLI (`databricks`):** `NOT INSTALLED`
- **Workspace credentials:** `none (neither DATABRICKS_HOST/DATABRICKS_TOKEN nor ~/.databrickscfg present)`
- **Live workspace reachable:** `no`

## Probe Results

| Capability | Probe Command / API | Status | Observed Result | Active Fallback |
|---|---|---|---|---|
| 1. Unity Catalog (`SHOW CATALOGS` & `CREATE SCHEMA`) | `POST /api/2.0/sql/statements — SHOW CATALOGS; CREATE SCHEMA IF NOT EXISTS workspace.slategrey_probe` | **UNCONFIGURED** | Databricks CLI=NOT INSTALLED; workspace auth=none (neither DATABRICKS_HOST/DATABRICKS_TOKEN nor ~/.databrickscfg present). Live workspace call skipped cleanly; configure DATABRICKS_HOST + DATABRICKS_TOKEN (or `databricks auth login`) and re-run `slategrey probe`. | Use local SQLite lakehouse mirror for deterministic CI/local runs; ship UC schema DDL in `databricks.yml` job `create_schemas`. |
| 2. Unity Catalog Metric Views (`CREATE VIEW ... WITH METRICS`) | `POST /api/2.0/sql/statements — CREATE VIEW ... WITH METRICS LANGUAGE YAML AS $$...$$` | **UNCONFIGURED** | Databricks CLI=NOT INSTALLED; workspace auth=none (neither DATABRICKS_HOST/DATABRICKS_TOKEN nor ~/.databrickscfg present). Live workspace call skipped cleanly; configure DATABRICKS_HOST + DATABRICKS_TOKEN (or `databricks auth login`) and re-run `slategrey probe`. | Commit UC Metric View YAML specs in `semantic/metric_views/*.yaml` AND materialize standard SQL views with identical names from `semantic/sql/views.sql`. |
| 3. Genie Agents & Genie/Unity Ontology APIs | `GET /api/2.0/genie/spaces and ontology endpoint probe` | **UNCONFIGURED** | Databricks CLI=NOT INSTALLED; workspace auth=none (neither DATABRICKS_HOST/DATABRICKS_TOKEN nor ~/.databrickscfg present). Live workspace call skipped cleanly; configure DATABRICKS_HOST + DATABRICKS_TOKEN (or `databricks auth login`) and re-run `slategrey probe`. | Ground all PE & forensic concepts in versioned `ontology/pe_forensic_ontology.yaml` loaded into `gold.ontology_concepts` (safe to replicate into Unity Ontology when available). |
| 4. Unity AI Gateway Model Services & MLflow Endpoint | ``databricks ai-gateway list-model-services --parent schemas/system.ai` + POST `<workspace>/ai-gateway/mlflow/v1/chat/completions`` | **UNCONFIGURED** | Databricks CLI=NOT INSTALLED; workspace auth=none (neither DATABRICKS_HOST/DATABRICKS_TOKEN nor ~/.databrickscfg present). Live workspace call skipped cleanly; configure DATABRICKS_HOST + DATABRICKS_TOKEN (or `databricks auth login`) and re-run `slategrey probe`. | Use pluggable `AIGatewayProposer` with deterministic local rule proposer fallback; invariant holds in both modes (models propose, deterministic Decimal code validates). |
| 5. MLflow Tracing | ``mlflow.set_tracking_uri('databricks')` + minimal span log` | **UNCONFIGURED** | Databricks CLI=NOT INSTALLED; workspace auth=none (neither DATABRICKS_HOST/DATABRICKS_TOKEN nor ~/.databrickscfg present). Live workspace call skipped cleanly; configure DATABRICKS_HOST + DATABRICKS_TOKEN (or `databricks auth login`) and re-run `slategrey probe`. | Record structured agent execution traces in `gold.agent_state` and local JSON audit logs; enable MLflow tracing automatically when workspace tracking URI is configured. |

## Fallback & Target Architecture Decisions

1. **Metric Views Fallback Active:** Because live `CREATE VIEW ... WITH METRICS` could not be verified
   without an authenticated Free Edition workspace in this build environment, the repository commits
   both the Unity Catalog Metric View YAML specifications (`semantic/metric_views/*.yaml`) AND
   equivalent standard SQL views with identical view names (`semantic/sql/views.sql`). The
   `apply_semantic_layer` Databricks Asset Bundle job attempts UC metric views first and
   automatically falls back to the identically named standard SQL views on Free Edition workspaces
   that do not support `WITH METRICS`.
2. **DSO & Forensic Detections:** Regardless of metric-view support, DSO (per-invoice as-of aging
   with null `paid_date` uncertainty flags) and forensic rules (strict GL-to-billing invoice matching,
   date-format-masked duplicate detection, prompt-injection quarantine) remain governed SQL/Python
   Decimal functions because of their per-entity semantics.
3. **Ontology Governance Split:** `ontology/pe_forensic_ontology.yaml` stores only sanitized, reusable
   PE and forensic accounting rules (safe to load into Unity Ontology). Portfolio company evidence,
   approval digests, and financial figures live strictly in restricted Delta/lakehouse tables.
4. **AI Gateway & Tracing:** `src/slategrey/agents/gateway.py` targets
   `<workspace>/ai-gateway/mlflow/v1` when configured, and falls back to the deterministic local
   proposer otherwise. **Core Invariant:** Models only propose mappings/explanations; deterministic
   Python `Decimal` and governed SQL code validate and compute every KPI and total.

## Re-running the Live Probe on Databricks Free Edition

```bash
export DATABRICKS_HOST="https://<your-free-edition-workspace>.cloud.databricks.com"
export DATABRICKS_TOKEN="<your-personal-access-token>"
uv run slategrey probe --write docs/free_edition_probe.md
```
