"""Optional Databricks Unity AI Gateway model proposer.

CORE INVARIANT:
Models ONLY propose account/alias mappings or narrative explanations.
Deterministic Python `Decimal` and governed SQL code ALWAYS validate mappings
and compute every KPI, reconciliation, and total.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from typing import Any

from slategrey.core.forensic import classify_gl_account_heuristic

ALLOWED_COA_BUCKETS = frozenset({"revenue", "cost_of_delivery", "opex", "da", "interest", "tax"})


class AIGatewayProposer:
    """Calls `<workspace>/ai-gateway/mlflow/v1/chat/completions` when configured; falls back cleanly."""

    def __init__(
        self,
        host: str | None = None,
        token: str | None = None,
        model: str | None = None,
    ) -> None:
        self.host = (host or os.environ.get("DATABRICKS_HOST") or "").rstrip("/")
        self.token = token or os.environ.get("DATABRICKS_TOKEN") or ""
        self.model = model or os.environ.get("DATABRICKS_AI_GATEWAY_MODEL", "databricks-meta-llama-3-3-70b-instruct")

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.token)

    def propose_account_buckets(
        self,
        accounts: Sequence[str],
        verifier_feedback: str | None = None,
    ) -> tuple[dict[str, str], str]:
        """Return `(proposed_buckets, source_engine)`.

        Even if an LLM returns invalid/hallucinated buckets, deterministic code
        strips invalid buckets and falls back to audited heuristics.
        """
        heuristic = {acc: classify_gl_account_heuristic(acc) for acc in accounts}
        if not self.is_configured:
            return heuristic, "deterministic_heuristic_fallback"

        prompt = (
            "Map each raw GL account label to exactly one canonical PE CoA bucket in "
            "{revenue, cost_of_delivery, opex, da, interest, tax}. Return strict JSON object only.\n"
            f"Accounts: {json.dumps(list(accounts))}\n"
        )
        if verifier_feedback:
            prompt += f"Previous verifier rejection feedback to fix: {verifier_feedback}\n"

        payload = {
            "model": self.model,
            "temperature": 0.0,
            "messages": [
                {
                    "role": "system",
                    "content": "You are a PE accounting schema mapper. Propose JSON mappings only. Never compute financial totals.",
                },
                {"role": "user", "content": prompt},
            ],
        }
        req = urllib.request.Request(
            f"{self.host}/ai-gateway/mlflow/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data: Mapping[str, Any] = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            proposed = json.loads(content)
            validated: dict[str, str] = {}
            for acc in accounts:
                candidate = str(proposed.get(acc, "")).strip().lower()
                validated[acc] = candidate if candidate in ALLOWED_COA_BUCKETS else heuristic[acc]
            return validated, f"databricks_ai_gateway:{self.model}"
        except (urllib.error.URLError, KeyError, ValueError, json.JSONDecodeError):
            return heuristic, "deterministic_heuristic_fallback_after_gateway_error"
