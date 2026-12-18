"""Databricks Asset Bundle job entrypoints (runnable both on Databricks and locally)."""

from __future__ import annotations

import argparse
from pathlib import Path

from slategrey.agents.orchestrator import PortfolioOrchestrator
from slategrey.core.forensic import load_raw_company_pack
from slategrey.lakehouse.catalog import LakehouseCatalog
from slategrey.lakehouse.semantic import (
    apply_sql_semantic_layer,
    load_metric_view_specs,
    render_uc_metric_view_ddl,
)

COMPANIES: tuple[tuple[str, str], ...] = (
    ("northbeam", "Northbeam Services"),
    ("southridge", "Southridge Logistics"),
)


def job_create_schemas(db_path: Path, catalog: str, schema: str) -> None:
    """Create Bronze/Silver/Gold schemas and seed sanitized ontology_concepts."""
    lh = LakehouseCatalog(db_path)
    try:
        count = lh.load_ontology_concepts()
        print(f"[create_schemas] catalog={catalog} schema={schema} ontology_concepts={count}")
    finally:
        lh.close()


def job_load_bronze(db_path: Path, data_root: Path) -> None:
    """Idempotently load raw CSV exports for Northbeam and Southridge into bronze tables."""
    lh = LakehouseCatalog(db_path)
    try:
        for cid, name in COMPANIES:
            pack = load_raw_company_pack(cid, name, data_root / cid)
            counts = lh.load_bronze(pack)
            print(f"[load_bronze] company={cid} manifest={pack.data_manifest_sha256[:12]} counts={counts}")
    finally:
        lh.close()


def job_apply_semantic_layer(db_path: Path, catalog: str, schema: str) -> None:
    """Apply UC metric views when supported, or identical-name SQL views fallback."""
    specs = load_metric_view_specs()
    for name, spec in specs.items():
        ddl = render_uc_metric_view_ddl(spec, catalog=catalog, schema=schema)
        print(f"[apply_semantic_layer] prepared UC metric view DDL for {name} ({len(ddl)} bytes)")
    lh = LakehouseCatalog(db_path)
    try:
        views = apply_sql_semantic_layer(lh)
        print(f"[apply_semantic_layer] active SQL views ({len(views)}): {', '.join(views)}")
    finally:
        lh.close()


def job_run_core(db_path: Path, data_root: Path, outputs_root: Path) -> None:
    """Run the deterministic core & orchestration for all portfolio companies."""
    lh = LakehouseCatalog(db_path)
    try:
        orch = PortfolioOrchestrator(lh)
        for cid, name in COMPANIES:
            res = orch.run_company(
                company_id=cid,
                display_name=name,
                data_dir=data_root / cid,
                output_dir=outputs_root / cid,
                require_human_approval=False,
            )
            assert res.baseline is not None
            print(
                f"[run_core] company={cid} status={res.status} "
                f"ttm_rev={res.baseline.ttm_revenue} ebitda={res.baseline.ttm_ebitda} "
                f"lineage_rows={len(res.baseline.lineage)}"
            )
    finally:
        lh.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Slate Grey Databricks Asset Bundle job runner")
    parser.add_argument(
        "task",
        choices=("create_schemas", "load_bronze", "apply_semantic_layer", "run_core"),
    )
    parser.add_argument("--catalog", default="workspace")
    parser.add_argument("--schema", default="slategrey")
    parser.add_argument("--db-path", default=".slategrey_bundle.db")
    parser.add_argument("--data-root", default="data")
    parser.add_argument("--outputs-root", default="outputs")
    args = parser.parse_args(argv)

    db_path = Path(args.db_path)
    if args.task == "create_schemas":
        job_create_schemas(db_path, args.catalog, args.schema)
    elif args.task == "load_bronze":
        job_load_bronze(db_path, Path(args.data_root))
    elif args.task == "apply_semantic_layer":
        job_apply_semantic_layer(db_path, args.catalog, args.schema)
    elif args.task == "run_core":
        job_run_core(db_path, Path(args.data_root), Path(args.outputs_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
