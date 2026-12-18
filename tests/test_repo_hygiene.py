"""Public GitHub mirror hygiene tests.

Ensures zero tailnet URLs, tokens, credentials, homelab references, or forbidden
internal platform names exist anywhere in repository files.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {".git", ".venv", ".databricks", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}
ROOT_SKIP_DIRS = {"dist", "build"}
SKIP_FILES = {"test_repo_hygiene.py", ".env", ".databrickscfg"}

FORBIDDEN_PATTERNS = (
    re.compile(r"tail[0-9a-f]+\.ts\.net", re.IGNORECASE),
    re.compile(r"\.home\.arpa", re.IGNORECASE),
    re.compile(r"gitea\.", re.IGNORECASE),
    re.compile(r"\bvirtus\b", re.IGNORECASE),
    re.compile(r"\bopik\b", re.IGNORECASE),
    re.compile(r"\bcognee\b", re.IGNORECASE),
    re.compile(r"chaos[\s_-]?lab", re.IGNORECASE),
    re.compile(r"naics[\s_-]?specialist", re.IGNORECASE),
    re.compile(r"dapi[0-9a-f]{20,}", re.IGNORECASE),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"/home/[A-Za-z0-9_-]+/"),
    re.compile(r"dbc-[0-9a-f]{8}-[0-9a-f]{4}\.cloud\.databricks\.com", re.IGNORECASE),
)


def test_no_forbidden_homelab_or_secret_references_in_repo() -> None:
    violations: list[str] = []
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(REPO_ROOT).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        if rel_parts and rel_parts[0] in ROOT_SKIP_DIRS:
            continue
        # Do not scan this test file itself or gitignored local env/config files
        if path.name in SKIP_FILES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pat in FORBIDDEN_PATTERNS:
            if pat.search(text):
                violations.append(f"{path.relative_to(REPO_ROOT)} matched {pat.pattern}")
    assert violations == [], f"Public-mirror hygiene violations found: {violations}"
