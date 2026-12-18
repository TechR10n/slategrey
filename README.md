# Slate Grey Capital — Blue Orange PE Day-1 Portfolio Accelerator

Clean, from-scratch implementation of the **Blue Orange PE Day-1 Portfolio Accelerator** for **Slate Grey Capital** on **Databricks Free Edition**, spanning Acquisition #1 (**Northbeam Services**) and Acquisition #2 (**Southridge Logistics**).

> **Core Invariant:** *Models propose, deterministic code validates. LLMs never compute KPIs or totals.*

---

## Protocol Boundaries (Each Protocol Does One Job)

| Layer | Protocol / Surface | Single Responsibility |
|---|---|---|
| **Tools & Data** | **Stateless MCP** (`POST /mcp`, Streamable HTTP, spec `2026-07-28`, sessions disabled) | Agents to governed tools/data (`ontology_lookup`, `list_ontology_concepts`, `profile_sources`, `get_quality_findings`, `propose_mapping_context`, `compute_kpis`, `get_metric`, `get_lineage`, `verify_run`). Explicit `run_id` / `mapping_version` arguments; zero server-held session state. |
| **Agent-to-Agent** | **A2A 1.0.0** (`/a2a/<role>` + `/.well-known/agent-card.json`) | Orchestrator client (`SendMessage` / `GetTask`) to four role servers (`profiler`, `mapper`, `reconciler`, `verifier_reporter`), persisted in `agent_state` / `a2a_tasks`. Human gate maps to `TASK_STATE_INPUT_REQUIRED`. |
| **Model Access** | **Unity Gateway** (`UnityGatewayModelAdapter.propose(...)`)[^1] | Structured Pydantic-validated proposals via `<workspace>/ai-gateway/mlflow/v1/responses` (fallback `chat/completions`) using a Unity Gateway model-service name (`system.ai.<model>`), or offline deterministic mode when no hosted model is configured. |
| **Governed Meaning** | **PE Forensic Ontology** (`ontology/pe_forensic_ontology.yaml`) | Sanitized, reusable PE entities, forensic rules, KPIs, and 6-row antipattern table (safe for Unity Ontology); company evidence and approvals live only in restricted Delta/lakehouse tables. |
| **Observability** | **MLflow Tracing** (`src/slategrey/observability/tracing.py`) | One trace per run with spans for A2A messages, MCP tool calls, model calls, injection quarantine, HITL pause/resume, and verifier repair; exports JSON to `outputs/<company>/traces/` when workspace tracing is unavailable. |

### Explicit Orchestrator State Machine

```text
INGESTED -> PROFILED -> MAPPING_PROPOSED -> AWAITING_APPROVAL (TASK_STATE_INPUT_REQUIRED)
         -> APPROVED -> RECONCILED -> VERIFIED -> REPORTED
                                 └──> REPAIR (Verifier -> Mapper, max 2 retries) -> FAILED (circuit breaker)
```

**Approval Binding:** Human approval records `(approver, timestamp, SHA-256(data_manifest, mapping, rules, policy))`. If any input changes afterwards, `compute_kpis` marks the approval `stale`, blocks publication, keeps the last approved snapshot readable, and returns the task to `TASK_STATE_INPUT_REQUIRED`.

---

## Local Quickstart

```bash
# Install dev environment
uv sync --extra dev

# 1. Run Step 0 Databricks Free Edition probe (non-blocking; updates docs/free_edition_probe.md)
uv run slategrey probe --write docs/free_edition_probe.md

# 2. Run the August 2026 vertical slice (strict GL-to-billing revenue tie-out)
uv run slategrey vertical-slice --data-dir data/northbeam

# 3. Launch unified FastAPI server (/mcp stateless MCP + /a2a/<role> A2A 1.0.0)
uv run slategrey serve --host 127.0.0.1 --port 8000

# 4. Run full test suite (golden tests, A2A cards, stateless MCP, approval digest gate, repair loop)
uv run pytest -v
```

---

## Deploy to Databricks Free Edition

No workspace host or credentials are hardcoded in `databricks.yml`. Both you and a reviewer can deploy to any Databricks Free Edition workspace using environment variables or a CLI profile:

### 1. Authenticate via Databricks CLI

```bash
# Optional: copy .env.example -> .env (gitignored) for local environment configuration
cp .env.example .env

# Authenticate to your Databricks Free Edition workspace via OAuth (creates ~/.databrickscfg)
export DATABRICKS_HOST="https://<your-workspace>.cloud.databricks.com"
databricks auth login --host "$DATABRICKS_HOST"
databricks current-user me
```

### 2. Sync the Public GitHub Repo to a Databricks Git Folder

```bash
# One-time prerequisite if using private repos or pushing from Databricks:
# Workspace Settings -> Linked accounts -> Link GitHub. Public repos can clone directly.
USER_EMAIL="$(databricks current-user me -o json | python3 -c 'import json,sys; print(json.load(sys.stdin)["userName"])')"
databricks repos create https://github.com/<owner>/slategrey gitHub \
  --path "/Workspace/Users/${USER_EMAIL}/slategrey"
# Subsequent syncs:
# databricks repos update "/Workspace/Users/${USER_EMAIL}/slategrey" --branch main
```

### 3. Validate & Deploy the Asset Bundle (`free` target)

```bash
databricks bundle validate -t free
databricks bundle deploy -t free
```

This provisions under the Free Edition `workspace` catalog:
- Unity Catalog schema `workspace.slategrey` and managed volume `workspace.slategrey.raw_exports`
- Four serverless jobs (`slategrey_create_schemas`, `slategrey_load_bronze`, `slategrey_apply_semantic_layer`, `slategrey_run_core`)
- The Databricks App (`app.yaml` -> `uvicorn slategrey.server.app:app`) serving `/healthz`, `/.well-known/agent-card.json`, `/a2a/<role>/.well-known/agent-card.json`, and `/mcp` *(note: Free Edition apps automatically stop 24 hours after deploy; re-run `databricks bundle deploy -t free` or start the app in the UI to wake it)*

### 4. Optional GitHub Actions Auto-Deploy

`.github/workflows/deploy-databricks.yml` runs Ruff + Pytest on every push to `main`, and automatically runs `databricks bundle validate -t free` and `databricks bundle deploy -t free` **only when** repository secrets `DATABRICKS_HOST` and `DATABRICKS_TOKEN` are configured.

---

## Key Artifacts

- **Databricks Asset Bundle & App:** `databricks.yml`, `app.yaml`, `docs/free_edition_probe.md`
- **Ontology & Semantic Layer:** `ontology/pe_forensic_ontology.yaml`, `semantic/metric_views/*.yaml`, `semantic/sql/views.sql`, `semantic/sql/forensic_and_dso.sql`
- **Northbeam Services (Acquisition #1):** `outputs/northbeam/{data_quality_report.md, approved_mapping.yaml, kpi_baseline.md, lineage.csv, operating_partner_memo.md, trace_latest.json}`
- **Southridge Logistics (Acquisition #2):** `outputs/southridge/{data_quality_report.md, approved_mapping.yaml, kpi_baseline.md, lineage.csv}`

[^1]: Because model calls target a Unity Gateway model-service name (`system.ai.<model>`), the backing model can be swapped to a Databricks-hosted open-weight model or an OpenAI-compatible open-weight endpoint (e.g., self-hosted NVIDIA NIM) without changing orchestration.
