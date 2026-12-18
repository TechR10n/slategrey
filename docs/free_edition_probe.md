# Databricks Free Edition Capability Probe (Step 0)

This report records the Step 0 environment probe against Databricks Free Edition
before building the lakehouse semantic layer and orchestration pipeline.
Per architecture rules, **no probe failure blocks execution**: every unavailable
capability cleanly activates its documented deterministic fallback.

## Probe Environment

- **Probe timestamp (UTC):** `2026-12-18T20:11:50Z`
- **Databricks CLI (`databricks`):** `Databricks CLI v1.32.0`
- **Workspace credentials:** `Databricks CLI OAuth U2M (`~/.databrickscfg` [DEFAULT])`
- **Live workspace reachable:** `yes`
- **SQL Warehouse:** `discovered (serverless SQL warehouse)`

## Probe Results

| Capability | Probe Command / API | Status | Observed Result | Active Fallback |
|---|---|---|---|---|
| 1. Unity Catalog (`SHOW CATALOGS` & `CREATE SCHEMA`) | `SHOW CATALOGS; CREATE SCHEMA IF NOT EXISTS workspace.slategrey_probe` | **PASS** | SHOW CATALOGS -> SUCCEEDED (3 rows): [['samples'], ['system'], ['workspace']] \| CREATE SCHEMA -> SUCCEEDED (0 rows): [] | Use default `workspace` catalog or local SQLite lakehouse mirror. |
| 2. Unity Catalog Metric Views (`CREATE VIEW ... WITH METRICS`) | `CREATE OR REPLACE VIEW workspace.slategrey_probe.tiny_mv WITH METRICS LANGUAGE YAML` | **PASS** | SUCCEEDED (0 rows): [] | Commit UC Metric View YAML specs in `semantic/metric_views/*.yaml` AND create standard SQL views with identical names (`semantic/sql/views.sql`). |
| 3. Genie Agents & Genie/Unity Ontology APIs | `GET /api/2.0/genie/spaces, /api/2.0/domains, /api/2.0/knowledge/pages` | **PASS** | genie/spaces HTTP 200 ({"spaces":[{"space_id":"01f1fb1ea27e1049ad67ea3053a1bd62","title":"Slate Grey Capital — PE Post-Clos); domains HTTP 200 ({"domains":[{"domain_id":"system-general-domain-275e8aab-ed4b-448e-8fd8-3d40b62b16f3","tag_key":"sys); knowledge/pages HTTP 200 ({"pages":[{"name":"pages/168fd48a-42b7-46fc-a4b0-55e553331708","domain":"domains/system-general-doma) | Maintain sanitized PE/forensic ontology in `ontology/pe_forensic_ontology.yaml` + `gold.ontology_concepts`. |
| 4. Unity AI Gateway Model Services & MLflow Endpoint | `databricks ai-gateway list-model-services --parent schemas/system.ai + <workspace>/ai-gateway/mlflow/v1` | **PASS** | CLI(ok=True)=11 model services in schemas/system.ai: system.ai.qwen3-embedding-0-6b, system.ai.llama-4-maverick, system.ai.bge-large-en, system.ai.gemma-3-12b, system.ai.gpt-oss-20b, system.ai.meta-llama-3-3-70b-instruct, system.ai.meta-llama-3-1-8b-instruct, system.ai.qwen3-next-80b-a3b-instruct \| Gateway /models HTTP 200 \| tiny call (system.ai.llama-4-maverick) HTTP 200: {"id":"chatcmpl_7cbf22aa-2aca-46fd-913d-3c461d7a82e9_c818135a-5d9a-4049-99c6-8a77021dcc17","object":"chat.completion","c | Deterministic local rule proposer fallback; LLM never computes KPIs or totals. |
| 5. MLflow Tracing | `mlflow.set_tracking_uri('databricks') + mlflow.start_span` | **FAIL** | ModuleNotFoundError: No module named 'mlflow' | Persist structured agent execution traces in `gold.agent_state`. |

## Fallback & Target Architecture Decisions

1. **Metric Views Verified Live:** Live `CREATE OR REPLACE VIEW ... WITH METRICS LANGUAGE YAML` succeeded on Databricks Free Edition. Both the Unity Catalog Metric View YAML specifications (`semantic/metric_views/*.yaml`) AND equivalent standard SQL views with identical names (`semantic/sql/views.sql`) remain committed so offline CI/local runs and workspaces without metric views work identically.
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
