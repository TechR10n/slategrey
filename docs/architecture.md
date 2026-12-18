[← Back to README](../README.md)

# Architecture, Ontology & Protocols

Every agent, SQL view, and UI screen is anchored to one sanitized domain ontology ([`ontology/pe_forensic_ontology.yaml`](../ontology/pe_forensic_ontology.yaml)) and a strict separation between **AI proposals** and **deterministic accounting execution**.

---

## System Overview

```mermaid
flowchart TB
    VP["VP Web UI (/) & Engineer Console (/engineer)<br/>React 19 + TypeScript"] -->|"REST (/api/*)"| ORCH["State-Machine Orchestrator<br/>A2A 1.0.0 Client · Max-2 Repair Circuit Breaker"]

    subgraph ONT["Sanitized PE & Forensic Ontology (ontology/pe_forensic_ontology.yaml)"]
        O1["14 Entities · 9 Forensic Concepts · 6 KPIs · 6 Signals<br/>Zero company evidence"]
    end

    ORCH -->|"A2A 1.0.0 (/a2a/*)"| AGENTS["4 Role Agent Servers<br/>Profiler · Schema Mapper · Reconciler (0 LLM) · Verifier/Reporter"]
    AGENTS -->|"Stateless HTTP MCP (/mcp)"| LAKE["Medallion Lakehouse<br/>Bronze -> Silver (+ Quarantine) -> Gold + Lineage<br/>Delta / SQLite + UC Metric Views (mv_*)"]
    AGENTS -->|"Pydantic-Validated Proposals"| GW["Unity AI Gateway Adapter<br/>/ai-gateway/mlflow/v1/responses<br/>(Deterministic Offline Fallback)"]

    ONT -.->|"Concept IDs & Rules"| AGENTS
    ONT -.->|"gold.ontology_concepts"| LAKE
    ORCH -.->|"1 Trace / Run"| TRACE["MLflow Tracing / JSON Export"]
```

---

## Protocol Boundaries

Each protocol handles a single layer so components stay independently testable and replaceable:

| Layer | Surface | Responsibility |
|---|---|---|
| **Web UI & Console** | `/`, `/engineer`, `/api/*` | Serves the 4-step VP workflow (`/`) and the read-only protocol console (`/engineer`) from one FastAPI app. |
| **Agent Orchestration** | **A2A 1.0.0** (`/a2a/<role>`, `/.well-known/agent-card.json`) | Drives 4 role servers (`profiler`, `mapper`, `reconciler`, `verifier_reporter`) via `SendMessage` / `GetTask`. Human sign-off maps directly to `TASK_STATE_INPUT_REQUIRED`. |
| **Tools & Data** | **Stateless MCP** (`POST /mcp`, spec `2026-07-28`) | Exposes 9 governed tools (`ontology_lookup`, `list_ontology_concepts`, `profile_sources`, `get_quality_findings`, `propose_mapping_context`, `compute_kpis`, `get_metric`, `get_lineage`, `verify_run`) with server-held sessions disabled; every call passes explicit `run_id` and `mapping_version`. |
| **Model Access** | **Unity AI Gateway** (`UnityGatewayModelAdapter`)[^1] | Sends structured Pydantic proposal requests to `<workspace>/ai-gateway/mlflow/v1/responses` (fallback `chat/completions`) targeting `system.ai.<model>`, with deterministic offline fallback. **The Reconciler makes zero LLM calls.** |
| **Approval Governance** | **SHA-256 Digest** | Locks `ApprovedMapping vN` to `SHA-256(data_manifest, mapping, rules_version, policy)`. Any `$0.01` drift or offsetting invoice mutation invalidates approval, blocks publication, and keeps the last certified snapshot visible with a stale notice. |

[^1]: Because model calls target a Unity Gateway model-service name (`system.ai.<model>`), the backing model can be swapped to any Databricks-hosted open-weight model or OpenAI-compatible endpoint without changing orchestration code.

---

## Orchestrator State Machine

Runs advance through eight explicit states persisted to SQLite/Delta:

```
INGESTED → PROFILED → MAPPING_PROPOSED → AWAITING_APPROVAL → APPROVED → RECONCILED → VERIFIED → REPORTED
```

- **Human gate:** Execution halts at `AWAITING_APPROVAL` (`TASK_STATE_INPUT_REQUIRED`). Baseline and memo endpoints return HTTP `403` until approval is recorded.
- **Repair loop:** If `verify_run` fails post-reconciliation checks, structured feedback routes back to the Schema Mapper up to a **max-2 retry circuit breaker**, preventing infinite agent loops.

---

## HTTP & Protocol Endpoint Reference

All routes are served from the single app URL (`http://127.0.0.1:8000` locally or `https://<app-host>.aws.databricksapps.com` on Databricks):

| Endpoint | Method | Purpose |
|---|---|---|
| `/` · `/engineer` | `GET` | 4-Step VP Web UI (`/`) and AI Engineer Console (`/engineer`) |
| `/healthz` · `/api/status` | `GET` | Liveness check and active protocol versions (`MCP 2026-07-28`, `A2A 1.0.0`) |
| `/api/engineering/telemetry` | `GET` | Live A2A cards/tasks, orchestrator state, trace spans, MCP tools, digests, and quarantine log |
| `/api/companies` · `/api/companies/{id}/workspace` | `GET` | Company switcher state and full 4-step workspace payload |
| `/api/companies/{id}/runs/start` | `POST` | Starts Profiler → Mapper run pausing at `TASK_STATE_INPUT_REQUIRED` |
| `/api/runs/{run_id}/preview` | `POST` | Deterministic `Decimal` live EBITDA impact preview and SHA-256 digest |
| `/api/runs/{run_id}/approve` | `POST` | Records `ApprovedMapping vN` and resumes Reconciler → Verifier/Reporter |
| `/api/companies/{id}/baseline` · `/lineage` | `GET` | Certified KPI baseline (HTTP `403` pre-approval) and Lineage Drawer payload |
| `/api/companies/{id}/memo` · `/memo.md` | `GET` | Grounded Operating Partner memo JSON and `.md` download (HTTP `403` pre-approval) |
| `/api/playbook/acquisition-2` | `POST` | Runs Acquisition #2 (**Southridge Logistics**) and returns reused vs. new approval items |
| `/mcp` | `POST` | Stateless Streamable HTTP MCP (`tools/list`, `tools/call`; `X-MCP-Session-Mode: stateless-disabled`) |
| `/.well-known/agent-card.json` · `/a2a/{role}/.well-known/agent-card.json` | `GET` | A2A 1.0.0 Directory Card and 4 role Agent Cards |
| `/a2a/{role}` | `POST` | A2A 1.0.0 JSON-RPC (`SendMessage`, `GetTask`) |

---

**Go deeper:** [Engineering Architecture Deck (PDF)](engineering_deck.pdf) · [Sanitized Ontology YAML](../ontology/pe_forensic_ontology.yaml) · [Databricks Deployment & Specs](databricks.md) · [Prompts & Trace Catalog](../prompts/README.md)
