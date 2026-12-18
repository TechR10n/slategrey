"""CLI entrypoint for the Slate Grey Capital PE Post-Close Portfolio Accelerator."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

from slategrey.agents.orchestrator import PortfolioOrchestrator
from slategrey.core.forensic import MappingProposal
from slategrey.core.reports import load_mapping_from_yaml, render_approved_mapping_yaml
from slategrey.databricks.ontology_sync import sync_all_databricks_ontology_and_genie
from slategrey.databricks.probe import write_probe_report
from slategrey.lakehouse.catalog import LakehouseCatalog
from slategrey.vertical_slice import run_august_2026_vertical_slice


def _cmd_probe(args: argparse.Namespace) -> int:
    out = Path(args.write)
    checks = write_probe_report(out)
    for c in checks:
        print(f"[{c.status}] {c.capability}")
    print(f"Wrote probe report to {out}")
    return 0


def _cmd_vertical_slice(args: argparse.Namespace) -> int:
    rec = run_august_2026_vertical_slice(Path(args.data_dir))
    print(rec.decision_summary)
    print(f"Accounting posture: {rec.accounting_posture}")
    return 0


def _cmd_approve(args: argparse.Namespace) -> int:
    path = Path(args.mapping)
    loaded = load_mapping_from_yaml(path)
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    sealed = MappingProposal(
        company_id=loaded.company_id,
        display_name=loaded.display_name,
        approval_status="approved",
        approved_by=args.approver,
        approved_at=now,
        data_manifest_sha256=loaded.data_manifest_sha256,
        rules_version=loaded.rules_version,
        account_buckets=loaded.account_buckets,
        customer_aliases=loaded.customer_aliases,
        policy=loaded.policy,
        approval_digest=loaded.approval_digest,
    )
    path.write_text(render_approved_mapping_yaml(sealed), encoding="utf-8")
    print(f"Approved {path} (digest={sealed.approval_digest}, by={args.approver})")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    lh = LakehouseCatalog(Path(args.db))
    try:
        orch = PortfolioOrchestrator(lh)
        approved_mapping: MappingProposal | None = None
        if args.mapping and Path(args.mapping).exists():
            approved_mapping = load_mapping_from_yaml(Path(args.mapping))
            if approved_mapping.approval_status == "approved":
                lh.record_mapping_approval(approved_mapping)

        result = orch.run_company(
            company_id=args.company,
            display_name=args.display_name,
            data_dir=Path(args.data_dir),
            output_dir=Path(args.output_dir),
            approved_mapping=approved_mapping,
            require_human_approval=args.require_approval,
        )
        print(
            f"Run {result.run_id} ({result.company_id}): status={result.status}, "
            f"attempts={result.attempts}, digest={result.mapping.approval_digest}"
        )
        for name, path in sorted(result.output_paths.items()):
            print(f"  wrote {name}: {path}")
        return 0
    finally:
        lh.close()


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from slategrey.server.app import create_app

    runtime = create_app(
        db_path=Path(args.db),
        data_root=Path(args.data_root),
        outputs_root=Path(args.outputs_root),
    )
    uvicorn.run(runtime.app, host=args.host, port=args.port)
    return 0


def _cmd_sync_databricks(args: argparse.Namespace) -> int:
    import json

    result = sync_all_databricks_ontology_and_genie(
        catalog=args.catalog,
        schema=args.schema,
    )
    print(json.dumps(result, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="slategrey",
        description="PE Post-Close Portfolio Accelerator for Slate Grey Capital",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_probe = sub.add_parser("probe", help="Run Step 0 Databricks Free Edition capability probe")
    p_probe.add_argument("--write", default="docs/free_edition_probe.md")
    p_probe.set_defaults(func=_cmd_probe)

    p_vs = sub.add_parser("vertical-slice", help="Run August 2026 GL-to-billing vertical slice")
    p_vs.add_argument("--data-dir", default="data/northbeam")
    p_vs.set_defaults(func=_cmd_vertical_slice)

    p_app = sub.add_parser("approve", help="Approve an edited approved_mapping.yaml and seal SHA-256 digest")
    p_app.add_argument("--mapping", required=True)
    p_app.add_argument("--approver", required=True)
    p_app.set_defaults(func=_cmd_approve)

    p_run = sub.add_parser("run", help="Run orchestrated deterministic pipeline for a portfolio company")
    p_run.add_argument("--company", default="northbeam")
    p_run.add_argument("--display-name", default="Northbeam Services")
    p_run.add_argument("--data-dir", default="data/northbeam")
    p_run.add_argument("--output-dir", default="outputs/northbeam")
    p_run.add_argument("--db", default=".slategrey_local.db")
    p_run.add_argument("--mapping", default=None)
    p_run.add_argument("--require-approval", action="store_true")
    p_run.set_defaults(func=_cmd_run)

    p_srv = sub.add_parser("serve", help="Run unified FastAPI app (/mcp stateless + /a2a/<role> 1.0.0)")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8000)
    p_srv.add_argument("--db", default=".slategrey_local.db")
    p_srv.add_argument("--data-root", default="data")
    p_srv.add_argument("--outputs-root", default="outputs")
    p_srv.set_defaults(func=_cmd_serve)

    p_sync = sub.add_parser(
        "sync-databricks",
        help="Publish sanitized Unity/Genie Ontology Knowledge Pages, UC Metric Views, and Genie Space",
    )
    p_sync.add_argument("--catalog", default="workspace")
    p_sync.add_argument("--schema", default=None)
    p_sync.set_defaults(func=_cmd_sync_databricks)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
