[← Back to README](../README.md)

# Databricks Deployment & Workspace Guide

This repo deploys as a parameterized Databricks Asset Bundle ([`databricks.yml`](../databricks.yml)) with zero hardcoded workspace hosts or tokens. Live Free Edition verification results are recorded in [Free Edition Capability Probe](free_edition_probe.md).

---

## Deploy in 2 Commands

Databricks Apps enforce workspace OAuth and cannot be exposed anonymously; deploying to your own Free Edition or enterprise workspace takes ~60 seconds:

```bash
export DATABRICKS_HOST="https://<your-workspace>.cloud.databricks.com"
databricks auth login --host "$DATABRICKS_HOST"
databricks bundle validate -t free
databricks bundle deploy -t free && databricks bundle run slategrey_app -t free

# Publish the 17 Genie / Unity Ontology Knowledge Pages, UC tables + Metric Views, and Genie Space
uv run slategrey sync-databricks
```

This deploys under `workspace.slategrey` (`dev_<user>_slategrey` in dev mode): managed volume `raw_exports`, 4 serverless jobs, and **one** Databricks App (`slategrey-pe-accelerator` via [`app.yaml`](../app.yaml)) serving `/`, `/engineer`, `/mcp`, and `/a2a/<role>`.

> Free Edition apps stop automatically 24 hours after deploy. Re-run `databricks bundle run slategrey_app -t free` or start the app from **Compute → Apps** to wake it.

---

## Workspace Capabilities & Where to Click

| Component | Implementation | Free Edition Status | Where to Navigate in Databricks UI |
|---|---|---|---|
| **Databricks App** (`slategrey-pe-accelerator`) | Single FastAPI/Uvicorn app (`app.yaml`, port `8000`) serving `/`, `/engineer`, `/api/*`, `/mcp`, and `/a2a/<role>`. | **Live & Verified** | **Compute → Apps → `slategrey-pe-accelerator`** → App URL `/` or **Engineer Dashboard** (`/engineer`) |
| **Unity Catalog Schema & Volume** | Catalog `workspace`, schema `slategrey` (`dev_<user>_slategrey` in `free` target), managed volume `raw_exports`. | **Live & Verified** | **Catalog → `workspace` → `dev_<user>_slategrey`** (Volumes, Tables, Views) |
| **UC Metric Views & SQL Views** | 6 UC Metric Views ([`semantic/metric_views/mv_*.yaml`](../semantic/metric_views/)) + 12 SQL views ([`semantic/sql/`](../semantic/sql/)) mirrored identically in SQLite. | **Live & Verified** | **Catalog → `workspace` → `dev_<user>_slategrey` → Views**, or **SQL Editor** (`SELECT * FROM mv_ebitda`) |
| **Serverless Bundle Jobs (4)** | Wheel tasks (`slategrey-jobs`): `01 Create Schemas & Load Ontology`, `02 Idempotent Bronze Load`, `03 Apply Semantic Layer`, `04 Run Deterministic Core & Generate Baseline`. | **Deployed & Verified** | **Jobs & Pipelines → Jobs** → filter `SlateGrey` |
| **Unity AI Gateway** | Calls `<workspace>/ai-gateway/mlflow/v1/responses` (`system.ai.<model>`, default `meta-llama-3-3-70b-instruct`) with Pydantic validation and deterministic offline fallback. | **Live & Verified** (11 `system.ai.*` services discovered) | **Serving / AI Gateway** (or `databricks ai-gateway list-model-services --parent schemas/system.ai`) |
| **MLflow Tracing** | `RunTracer` emits 10 span types per `run_id` (`a2a.*`, `mcp.tool_call`, `model.propose`, quarantine, HITL, repair). | **Dual-Mode** (JSON default; live MLflow when configured) | **Experiments → `<experiment>` → Traces**, or in-app at `/engineer` |
| **Genie Space & Unity Ontology Pages** | `slategrey sync-databricks` publishes **17 sanitized PUBLISHED Knowledge Pages** (`POST /api/2.0/knowledge/pages` covering all 35 ontology concepts), materializes 9 Silver/Gold tables + all 6 UC Metric Views, and creates the **Slate Grey Capital — PE Post-Close Portfolio Accelerator** Genie Space. Agents read live pages via `/mcp` (`SLATEGREY_UNITY_ONTOLOGY_PASSTHROUGH=1`, enabled in `app.yaml`) with offline YAML fallback. | **Live & Verified** (`GET /api/2.0/domains`, `/api/2.0/knowledge/pages`, and `/api/2.0/genie/spaces` all HTTP 200; 17 published pages + Genie Space live) | **Sidebar → Genie → `Slate Grey Capital — PE Post-Close Portfolio Accelerator`** · **Unity Ontology / Knowledge Pages** (`Slate Grey KPI — ...`, `Slate Grey Control — ...`) |
| **Asset Bundle & CI** | Parameterized [`databricks.yml`](../databricks.yml) (`free` + `prod` targets) and [`.github/workflows/deploy-databricks.yml`](../.github/workflows/deploy-databricks.yml). | **Live & Verified** | **Workspace → Users → `<email>` → `.bundle/slategrey-pe-accelerator/free/files`** |

---

## Enabling Live Workspace MLflow Tracing

By default, `uv sync` stays lightweight and writes MLflow-compatible trace JSON to `outputs/<company>/traces/<run_id>.json`. To stream spans directly into **Databricks Experiments → Traces**:

```bash
uv sync --extra databricks

export DATABRICKS_HOST="https://<your-workspace>.cloud.databricks.com"
export DATABRICKS_TOKEN="<your-token-or-oauth-token>"
export MLFLOW_EXPERIMENT_NAME="/Users/<your-email>/slategrey-pe-accelerator"

uv run slategrey serve --host 127.0.0.1 --port 8000
```

Open **Experiments → `slategrey-pe-accelerator` → Traces** to inspect per-run spans (`A2A`, `MCP`, `LLM`, `GUARDRAIL`, `HITL`, `VERIFIER`).

---

## Enterprise Scale Path (Beyond Free Edition)

1. **Unity Ontology Domains & Pages:** Promote [`ontology/pe_forensic_ontology.yaml`](../ontology/pe_forensic_ontology.yaml) directly into fund-wide Unity Ontology Domains (already sanitized of company evidence).
2. **Genie Spaces:** Bind Genie to governed UC Metric Views (`mv_revenue`, `mv_gross_margin`, `mv_ebitda`, `mv_top10_concentration`, `mv_pipeline_coverage`) and `v_governed_monthly_dso` for ad-hoc Operating Partner Q&A.
3. **Unity AI Gateway Governance:** Route all `propose()` calls through managed endpoints with PII/injection guardrails, rate limits, fallback routing, and Inference Tables audit logging.
4. **Multi-PortCo Lakehouse & Registered MCP:** Register `/mcp` in Unity Catalog as a governed service, enforce per-company row-level security / separate catalogs (`company_id`), and orchestrate Acquisitions #3..N via Serverless Workflows or Delta Live Tables.

---

**Go deeper:** [Free Edition Capability Probe](free_edition_probe.md) · [Architecture & Protocols](architecture.md) · [`databricks.yml`](../databricks.yml)
