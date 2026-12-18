"""Public GitHub mirror hygiene tests.

Tier 1 (Entire Repo — Zero Exceptions):
    Ensures zero tailnet URLs, LAN hostnames, tokens, credentials, local filesystem paths,
    or personal workspace URLs exist anywhere in repository files.

Tier 2 (Runtime & Product Boundary):
    Ensures zero pre-Databricks research-lab tool dependencies (Cognee, Opik, Virtus, etc.)
    exist anywhere in runtime code, ontology, frontend, SQL, or Databricks bundle configs,
    while allowing the archival Engineering Lab Notebook and compiled trace log to document
    the R&D history accurately.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {".git", ".venv", ".databricks", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}
ROOT_SKIP_DIRS = {"dist", "build"}
SKIP_FILES = {"test_repo_hygiene.py", ".env", ".databrickscfg"}

# Archival R&D notebook & compiled prompt/trace docs explicitly permitted to mention
# historical pre-Databricks research tools (still strictly bound by Tier 1 secret/URL checks).
ARCHIVAL_LAB_FILES = {
    "README.md",
    "docs/engineering_lab_notebook.md",
    "docs/engineering_lab_notebook.html",
    "prompts/README.md",
    "prompts/traces/compiled_trace_and_prompt_log.md",
}

# Tier 1: Strictly forbidden everywhere in the repository (zero exceptions).
GLOBAL_FORBIDDEN_PATTERNS = (
    re.compile(r"tail[0-9a-f]+\.ts\.net", re.IGNORECASE),
    re.compile(r"\.home\.arpa", re.IGNORECASE),
    re.compile(r"gitea\.", re.IGNORECASE),
    re.compile(r"\bdesk-linux\b", re.IGNORECASE),
    re.compile(r"\bdgx-spark-01\b", re.IGNORECASE),
    re.compile(r"\bk3s-dell-work\b", re.IGNORECASE),
    re.compile(r"dapi[0-9a-f]{20,}", re.IGNORECASE),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"/home/[A-Za-z0-9_-]+/"),
    re.compile(r"dbc-[0-9a-f]{8}-[0-9a-f]{4}\.cloud\.databricks\.com", re.IGNORECASE),
)

# Tier 2: Strictly forbidden in all product/runtime files (guarantees zero lab coupling).
PRODUCT_ONLY_FORBIDDEN_PATTERNS = (
    re.compile(r"\bvirtus\b", re.IGNORECASE),
    re.compile(r"\bopik\b", re.IGNORECASE),
    re.compile(r"\bcognee\b", re.IGNORECASE),
    re.compile(r"chaos[\s_-]?lab", re.IGNORECASE),
    re.compile(r"naics[\s_-]?specialist", re.IGNORECASE),
)


def test_no_forbidden_homelab_or_secret_references_in_repo() -> None:
    violations: list[str] = []
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(REPO_ROOT)
        rel_parts = rel.parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        if rel_parts and rel_parts[0] in ROOT_SKIP_DIRS:
            continue
        if path.name in SKIP_FILES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        rel_posix = rel.as_posix()
        for pat in GLOBAL_FORBIDDEN_PATTERNS:
            if pat.search(text):
                violations.append(f"{rel_posix} matched GLOBAL {pat.pattern}")

        if rel_posix not in ARCHIVAL_LAB_FILES:
            for pat in PRODUCT_ONLY_FORBIDDEN_PATTERNS:
                if pat.search(text):
                    violations.append(f"{rel_posix} matched PRODUCT {pat.pattern}")

    assert violations == [], f"Public-mirror hygiene violations found: {violations}"
