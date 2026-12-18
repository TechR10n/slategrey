"""Semantic Layer loader: UC Metric View YAML specs + standard SQL views fallback."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from slategrey.lakehouse.catalog import LakehouseCatalog

DEFAULT_SEMANTIC_DIR = Path(__file__).resolve().parents[3] / "semantic"

EXPECTED_METRIC_VIEWS = (
    "mv_revenue",
    "mv_cost_of_delivery",
    "mv_gross_margin",
    "mv_ebitda",
    "mv_top10_concentration",
    "mv_pipeline_coverage",
)


def load_metric_view_specs(semantic_dir: Path = DEFAULT_SEMANTIC_DIR) -> dict[str, dict[str, Any]]:
    """Load and validate all committed UC Metric View YAML specifications."""
    mv_dir = semantic_dir / "metric_views"
    specs: dict[str, dict[str, Any]] = {}
    for view_name in EXPECTED_METRIC_VIEWS:
        path = mv_dir / f"{view_name}.yaml"
        if not path.exists():
            raise FileNotFoundError(f"Missing metric view spec: {path}")
        spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        for req in ("view_name", "display_name", "concept_id", "synonyms", "comment", "measures"):
            if req not in spec:
                raise ValueError(f"Metric view {view_name} missing required key {req!r}")
        specs[view_name] = spec
    return specs


def render_uc_metric_view_ddl(spec: dict[str, Any], catalog: str, schema: str) -> str:
    """Render Databricks Unity Catalog `CREATE OR REPLACE VIEW ... WITH METRICS` DDL."""
    view_name = spec["view_name"]
    body = yaml.safe_dump(spec, sort_keys=False).replace("${catalog}", catalog).replace("${schema}", schema)
    return (
        f"CREATE OR REPLACE VIEW {catalog}.{schema}.{view_name}\n"
        f"WITH METRICS\n"
        f"LANGUAGE YAML\n"
        f"AS $$\n{body}$$"
    )


def apply_sql_semantic_layer(
    lakehouse: LakehouseCatalog,
    semantic_dir: Path = DEFAULT_SEMANTIC_DIR,
) -> list[str]:
    """Apply standard SQL views (identical names to metric views) + governed forensic views."""
    views_sql = (semantic_dir / "sql" / "views.sql").read_text(encoding="utf-8")
    forensic_sql = (semantic_dir / "sql" / "forensic_and_dso.sql").read_text(encoding="utf-8")
    lakehouse.conn.executescript(views_sql)
    lakehouse.conn.executescript(forensic_sql)
    lakehouse.conn.commit()
    rows = lakehouse.conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'view' ORDER BY name"
    ).fetchall()
    return [str(r["name"]) for r in rows]
