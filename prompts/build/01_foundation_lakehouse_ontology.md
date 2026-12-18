# Build Prompt 01 · Foundation, Ontology, Vertical Slice & Lakehouse Core

## Build Goal
Bootstrap the clean `slategrey` repository for **Slate Grey Capital** on Databricks Free Edition:
1. **Step 0 Capability Probe:** Non-blocking probe of Databricks Free Edition (Unity Catalog, UC Metric Views, Genie/Unity Ontology APIs, Unity AI Gateway model services, MLflow tracing) writing `docs/free_edition_probe.md` and activating clean deterministic fallbacks wherever unavailable.
2. **PE & Forensic Accounting Ontology (`ontology/pe_forensic_ontology.yaml`):** 14 PE entities, 9 forensic accounting concepts, 6 KPI definitions, and a 6-row signal/antipattern table—strictly sanitized of any company-specific financial evidence so it is safe for Unity Ontology replication.
3. **August 2026 Vertical Slice (`src/slategrey/vertical_slice.py`):** Deterministic Python `Decimal` proof answering why August GL revenue (`$2,748,650.00`) exceeds non-void billing (`$2,562,250.00`) by `$186,400.00` via strict `(invoice_id, period, amount)` multiset matching, isolating `JE-70443` with `$0.00` unexplained residual and zero automatic accounting adjustments.
4. **Idempotent Bronze/Silver/Gold Lakehouse & Semantic Layer:** SQLite local mirror + Databricks SQL DDL + UC Metric View YAML specs (`semantic/metric_views/*.yaml`) + equivalent standard SQL views (`semantic/sql/views.sql`, `semantic/sql/forensic_and_dso.sql`).
5. **Northbeam Services & Southridge Logistics:** Full golden verification on Northbeam (TTM Revenue `$30,263,450.00`, GM `38.41%`, EBITDA `$5,393,858.17` / `17.82%`, Nov DSO `57.34d`, Top-10 `52.20%`, Pipeline `2.30x` / `1.82x`) plus synthetic Acquisition #2 Southridge Logistics proving ontology reuse and strict `company_id` tenant isolation.
