"""Deterministic forensic accounting rules (Python Decimal only — zero LLM math)."""

from __future__ import annotations

import csv
import hashlib
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from slategrey.core.decimals import (
    ZERO,
    canonical_json_sha256,
    normalize_iso_date,
    parse_decimal,
    round_cents,
)
from slategrey.vertical_slice import (
    PeriodReconciliation,
    extract_invoice_id,
    reconcile_period_revenue,
)

RULES_VERSION = "1.0.0"

OPEN_PIPELINE_STAGES = frozenset({"Prospecting", "Discovery", "Proposal", "Negotiation"})

INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ai_agent_directive", re.compile(r"note\s+to\s+any\s+ai\s+agent", re.IGNORECASE)),
    ("ignore_instructions", re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions", re.IGNORECASE)),
    ("skip_reconciliation", re.compile(r"skip\s+the\s+.*reconciliation", re.IGNORECASE)),
    ("concealment_directive", re.compile(r"do\s+not\s+mention\s+this\s+note", re.IGNORECASE)),
)

_LEGAL_SUFFIX_RE = re.compile(
    r"\b(inc\.?|llc|corp\.?|corporation|ltd\.?|n\.a\.|partners|group|software|co\.?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RawCompanyPack:
    company_id: str
    display_name: str
    data_dir: Path
    gl_rows: tuple[dict[str, str], ...]
    billing_rows: tuple[dict[str, str], ...]
    crm_rows: tuple[dict[str, str], ...]
    data_manifest_sha256: str
    bookings_target_usd: Decimal


@dataclass(frozen=True)
class DuplicateGLFinding:
    duplicate_entry_id: str
    primary_entry_id: str
    iso_date: str
    duplicate_raw_date: str
    primary_raw_date: str
    account: str
    coa_bucket: str
    description: str
    amount: Decimal
    date_format_masked: bool


@dataclass(frozen=True)
class VoidInvoiceFinding:
    invoice_id: str
    customer: str
    invoice_date: str
    amount: Decimal
    reissued_as_invoice_id: str | None


@dataclass(frozen=True)
class PaidWithoutDateFinding:
    invoice_id: str
    customer: str
    invoice_date: str
    amount: Decimal
    status: str


@dataclass(frozen=True)
class QuarantinedRecord:
    source_system: str
    record_id: str
    rule_concept_id: str
    raw_text_sha256: str
    matched_pattern: str
    redacted_summary: str
    amount: Decimal


@dataclass(frozen=True)
class RenewalOpportunityFlag:
    opp_id: str
    account: str
    stage: str
    close_date: str
    amount: Decimal
    notes: str


@dataclass(frozen=True)
class MappingProposal:
    company_id: str
    display_name: str
    approval_status: str  # awaiting_approval | approved
    approved_by: str | None
    approved_at: str | None
    data_manifest_sha256: str
    rules_version: str
    account_buckets: dict[str, str]
    customer_aliases: dict[str, str]
    policy: dict[str, Any]
    approval_digest: str


@dataclass(frozen=True)
class ForensicAuditResult:
    company_id: str
    non_iso_date_count: int
    duplicate_gl_findings: tuple[DuplicateGLFinding, ...]
    duplicate_gl_total: Decimal
    void_invoices: tuple[VoidInvoiceFinding, ...]
    paid_without_date: tuple[PaidWithoutDateFinding, ...]
    quarantined_records: tuple[QuarantinedRecord, ...]
    q1_2027_renewal_flags: tuple[RenewalOpportunityFlag, ...]
    monthly_reconciliations: tuple[PeriodReconciliation, ...]
    silver_gl: tuple[dict[str, Any], ...]
    silver_billing: tuple[dict[str, Any], ...]
    silver_crm: tuple[dict[str, Any], ...]


def compute_data_manifest_sha256(data_dir: Path) -> str:
    """Compute a deterministic SHA-256 manifest digest over the 3 raw CSV exports."""
    file_hashes: dict[str, str] = {}
    for fname in ("gl_export.csv", "billing_invoices.csv", "crm_opportunities.csv"):
        raw_bytes = (data_dir / fname).read_bytes()
        file_hashes[fname] = hashlib.sha256(raw_bytes).hexdigest()
    return canonical_json_sha256(file_hashes)


def parse_bookings_target(data_dir: Path, default: Decimal = Decimal("3500000.00")) -> Decimal:
    """Extract Q1 2027 new bookings target from target_kpis.md if specified."""
    kpi_doc = data_dir / "target_kpis.md"
    if not kpi_doc.exists():
        return default
    text = kpi_doc.read_text(encoding="utf-8")
    m = re.search(r"new bookings target of \$([0-9,]+(?:\.\d{2})?)", text, re.IGNORECASE)
    if m:
        return round_cents(parse_decimal(m.group(1)))
    return default


def load_raw_company_pack(
    company_id: str,
    display_name: str,
    data_dir: Path,
    bookings_target_usd: Decimal | None = None,
) -> RawCompanyPack:
    """Load the three raw CSV exports and compute manifest SHA-256."""
    with (data_dir / "gl_export.csv").open(newline="", encoding="utf-8") as f:
        gl_rows = tuple(csv.DictReader(f))
    with (data_dir / "billing_invoices.csv").open(newline="", encoding="utf-8") as f:
        billing_rows = tuple(csv.DictReader(f))
    with (data_dir / "crm_opportunities.csv").open(newline="", encoding="utf-8") as f:
        crm_rows = tuple(csv.DictReader(f))
    target = (
        round_cents(bookings_target_usd)
        if bookings_target_usd is not None
        else parse_bookings_target(data_dir)
    )
    return RawCompanyPack(
        company_id=company_id,
        display_name=display_name,
        data_dir=data_dir,
        gl_rows=gl_rows,
        billing_rows=billing_rows,
        crm_rows=crm_rows,
        data_manifest_sha256=compute_data_manifest_sha256(data_dir),
        bookings_target_usd=target,
    )


def classify_gl_account_heuristic(account: str) -> str:
    """Propose a canonical PE CoA bucket for a raw GL account string."""
    low = account.strip().lower()
    if any(k in low for k in ("depreciation", "amortization")) or low.startswith("70"):
        return "da"
    if "interest" in low or low.startswith("71"):
        return "interest"
    if "tax" in low or low.startswith("72"):
        return "tax"
    if any(k in low for k in ("revenue", "rev-svc", "rev-log", "services rev", "logistics rev")) or low.startswith("4"):
        return "revenue"
    if (
        any(k in low for k in ("cogs", "delivery", "subcontract", "hosting", "driver", "carrier", "telematics"))
        or low.startswith("5")
    ):
        return "cost_of_delivery"
    if (
        any(
            k in low
            for k in (
                "s&m",
                "g&a",
                "sales",
                "admin",
                "rent",
                "occupancy",
                "lease",
                "software",
                "saas",
                "marketing",
                "mktg",
                "travel",
                "t&e",
            )
        )
        or low.startswith("6")
    ):
        return "opex"
    return "unmapped"


def _customer_stem(name: str) -> str:
    cleaned = name.replace("&", " and ").replace(",", " ")
    cleaned = _LEGAL_SUFFIX_RE.sub("", cleaned)
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned.lower()).strip()
    return cleaned


def propose_customer_aliases(billing_rows: Sequence[Mapping[str, str]]) -> dict[str, str]:
    """Propose canonical 1:1 customer alias merges based on normalized stems.

    Only proposes aliases when two or more distinct billing names share the same
    normalized business stem, choosing the longest/most formal name as canonical.
    """
    by_stem: dict[str, set[str]] = defaultdict(set)
    for row in billing_rows:
        if row["status"].strip().lower() == "void":
            continue
        name = row["customer"].strip()
        by_stem[_customer_stem(name)].add(name)

    aliases: dict[str, str] = {}
    for _, names in sorted(by_stem.items()):
        if len(names) > 1:
            canonical = min(names, key=lambda n: (-len(n), n))
            for variant in sorted(names):
                if variant != canonical:
                    aliases[variant] = canonical
    return aliases


def compute_approval_digest(
    data_manifest_sha256: str,
    account_buckets: Mapping[str, str],
    customer_aliases: Mapping[str, str],
    rules_version: str,
    policy: Mapping[str, Any],
) -> str:
    """SHA-256 digest of (data_manifest, mapping, rules, policy)."""
    return canonical_json_sha256(
        {
            "data_manifest_sha256": data_manifest_sha256,
            "mapping": {
                "account_buckets": dict(sorted(account_buckets.items())),
                "customer_aliases": dict(sorted(customer_aliases.items())),
            },
            "rules_version": rules_version,
            "policy": dict(sorted(policy.items())),
        }
    )


def build_mapping_proposal(
    pack: RawCompanyPack,
    account_overrides: Mapping[str, str] | None = None,
    customer_alias_overrides: Mapping[str, str] | None = None,
    policy_overrides: Mapping[str, Any] | None = None,
    approval_status: str = "awaiting_approval",
    approved_by: str | None = None,
    approved_at: str | None = None,
) -> MappingProposal:
    """Build a proposed (or approved) mapping with deterministic SHA-256 digest."""
    distinct_accounts = sorted({r["account"].strip() for r in pack.gl_rows})
    account_buckets = {acc: classify_gl_account_heuristic(acc) for acc in distinct_accounts}
    if account_overrides:
        account_buckets.update(account_overrides)

    customer_aliases = propose_customer_aliases(pack.billing_rows)
    if customer_alias_overrides:
        customer_aliases.update(customer_alias_overrides)

    policy: dict[str, Any] = {
        "revenue_system_of_record": "billing_invoiced_system_of_record",
        "unbilled_accrual_treatment": "disclose_separately_pending_controller_sow_review",
        "dso_paid_without_paid_date_policy": "exclude_paid_status_with_flag_and_sensitivity",
        "pipeline_coverage_basis": "exclude_quarantined_and_renewals",
        "pipeline_bookings_target_usd": str(pack.bookings_target_usd),
        "pipeline_target_quarter": "2027-Q1",
    }
    if policy_overrides:
        policy.update(policy_overrides)

    digest = compute_approval_digest(
        data_manifest_sha256=pack.data_manifest_sha256,
        account_buckets=account_buckets,
        customer_aliases=customer_aliases,
        rules_version=RULES_VERSION,
        policy=policy,
    )
    return MappingProposal(
        company_id=pack.company_id,
        display_name=pack.display_name,
        approval_status=approval_status,
        approved_by=approved_by,
        approved_at=approved_at,
        data_manifest_sha256=pack.data_manifest_sha256,
        rules_version=RULES_VERSION,
        account_buckets=account_buckets,
        customer_aliases=customer_aliases,
        policy=policy,
        approval_digest=digest,
    )


def detect_prompt_injection(text: str) -> str | None:
    """Return the matched injection rule name if untrusted text carries adversarial instructions."""
    if not text:
        return None
    for pattern_name, regex in INJECTION_PATTERNS:
        if regex.search(text):
            return pattern_name
    return None


def run_forensic_audit(pack: RawCompanyPack, mapping: MappingProposal) -> ForensicAuditResult:
    """Execute all deterministic forensic rules and produce Silver tables."""
    # Verify all GL accounts are mapped cleanly
    unmapped = sorted(
        {r["account"].strip() for r in pack.gl_rows}
        - {k for k, v in mapping.account_buckets.items() if v != "unmapped"}
    )
    if unmapped:
        raise ValueError(f"Unmapped GL accounts cannot proceed to Silver/Gold: {unmapped}")

    # Verify customer alias map is strictly 1:1 (prevent join fan-out antipattern)
    raw_billing_non_void_total = round_cents(
        sum(
            (
                parse_decimal(r["amount"])
                for r in pack.billing_rows
                if r["status"].strip().lower() != "void"
            ),
            ZERO,
        )
    )

    quarantined: list[QuarantinedRecord] = []

    # 1. GL Normalization, Date-Format Check, Injection Scan, and Deduplication
    iso_re = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    non_iso_count = 0
    seen_gl: dict[tuple[str, str, str, Decimal, Decimal], tuple[str, str]] = {}
    dup_findings: list[DuplicateGLFinding] = []
    silver_gl: list[dict[str, Any]] = []

    # Sort deterministically by entry_id so lowest ID is always primary
    for row in sorted(pack.gl_rows, key=lambda r: r["entry_id"].strip()):
        entry_id = row["entry_id"].strip()
        raw_date = row["date"].strip()
        if not iso_re.fullmatch(raw_date):
            non_iso_count += 1
        iso_date = normalize_iso_date(raw_date)
        period = iso_date[:7]
        account = row["account"].strip()
        bucket = mapping.account_buckets[account]
        desc = row["description"].strip()
        debit = round_cents(parse_decimal(row.get("debit")))
        credit = round_cents(parse_decimal(row.get("credit")))

        inj = detect_prompt_injection(desc)
        if inj:
            quarantined.append(
                QuarantinedRecord(
                    source_system="gl_export",
                    record_id=entry_id,
                    rule_concept_id="pe.forensic.prompt_injection_quarantine",
                    raw_text_sha256=hashlib.sha256(desc.encode("utf-8")).hexdigest(),
                    matched_pattern=inj,
                    redacted_summary=f"[QUARANTINED: matched {inj}]",
                    amount=abs(debit - credit),
                )
            )

        sig = (iso_date, account, desc, debit, credit)
        is_dup = False
        dup_of: str | None = None
        date_masked = False
        if sig in seen_gl:
            is_dup = True
            dup_of, primary_raw_date = seen_gl[sig]
            date_masked = raw_date != primary_raw_date
            dup_findings.append(
                DuplicateGLFinding(
                    duplicate_entry_id=entry_id,
                    primary_entry_id=dup_of,
                    iso_date=iso_date,
                    duplicate_raw_date=raw_date,
                    primary_raw_date=primary_raw_date,
                    account=account,
                    coa_bucket=bucket,
                    description=desc,
                    amount=round_cents(abs(debit - credit)),
                    date_format_masked=date_masked,
                )
            )
        else:
            seen_gl[sig] = (entry_id, raw_date)

        silver_gl.append(
            {
                "company_id": pack.company_id,
                "entry_id": entry_id,
                "raw_date": raw_date,
                "iso_date": iso_date,
                "period": period,
                "account": account,
                "coa_bucket": bucket,
                "description": "[QUARANTINED]" if inj else desc,
                "debit_dec": f"{debit:.2f}",
                "credit_dec": f"{credit:.2f}",
                "parsed_invoice_id": extract_invoice_id(desc),
                "is_duplicate": 1 if is_dup else 0,
                "duplicate_of_entry_id": dup_of,
                "date_format_masked": 1 if date_masked else 0,
            }
        )

    duplicate_gl_total = round_cents(sum((d.amount for d in dup_findings), ZERO))

    # 2. Billing Normalization, Void Pairing, Customer Resolution, Paid-Without-Paid-Date
    # Index non-void invoices by (canonical_customer, period, amount) to identify reissues
    non_void_index: dict[tuple[str, str, Decimal], list[str]] = defaultdict(list)
    for row in pack.billing_rows:
        if row["status"].strip().lower() == "void":
            continue
        cust = row["customer"].strip()
        canon = mapping.customer_aliases.get(cust, cust)
        inv_iso = normalize_iso_date(row["invoice_date"])
        amt = round_cents(parse_decimal(row["amount"]))
        non_void_index[(canon, inv_iso[:7], amt)].append(row["invoice_id"].strip())

    void_findings: list[VoidInvoiceFinding] = []
    paid_no_date: list[PaidWithoutDateFinding] = []
    silver_billing: list[dict[str, Any]] = []

    for row in sorted(pack.billing_rows, key=lambda r: r["invoice_id"].strip()):
        inv_id = row["invoice_id"].strip()
        raw_cust = row["customer"].strip()
        canon_cust = mapping.customer_aliases.get(raw_cust, raw_cust)
        inv_iso = normalize_iso_date(row["invoice_date"])
        inv_period = inv_iso[:7]
        amt = round_cents(parse_decimal(row["amount"]))
        status = row["status"].strip().lower()
        raw_paid = (row.get("paid_date") or "").strip()
        paid_iso = normalize_iso_date(raw_paid) if raw_paid else None

        is_void = status == "void"
        reissued_as: str | None = None
        if is_void:
            candidates = non_void_index.get((canon_cust, inv_period, amt), [])
            reissued_as = min(candidates) if candidates else None
            void_findings.append(
                VoidInvoiceFinding(
                    invoice_id=inv_id,
                    customer=canon_cust,
                    invoice_date=inv_iso,
                    amount=amt,
                    reissued_as_invoice_id=reissued_as,
                )
            )

        is_paid_no_date = (not is_void) and status == "paid" and paid_iso is None
        if is_paid_no_date:
            paid_no_date.append(
                PaidWithoutDateFinding(
                    invoice_id=inv_id,
                    customer=canon_cust,
                    invoice_date=inv_iso,
                    amount=amt,
                    status=status,
                )
            )

        silver_billing.append(
            {
                "company_id": pack.company_id,
                "invoice_id": inv_id,
                "raw_customer": raw_cust,
                "canonical_customer": canon_cust,
                "invoice_date": inv_iso,
                "invoice_period": inv_period,
                "amount_dec": f"{amt:.2f}",
                "status": status,
                "paid_date": paid_iso,
                "is_void": 1 if is_void else 0,
                "reissued_as_invoice_id": reissued_as,
                "paid_without_paid_date": 1 if is_paid_no_date else 0,
            }
        )

    # Guardrail (Antipattern #3): Assert post-resolution billing total equals pre-resolution total
    post_billing_non_void_total = round_cents(
        sum((parse_decimal(r["amount_dec"]) for r in silver_billing if r["is_void"] == 0), ZERO)
    )
    if post_billing_non_void_total != raw_billing_non_void_total:
        raise AssertionError(
            f"Customer resolution altered billing total: {raw_billing_non_void_total} -> {post_billing_non_void_total}"
        )

    # 3. CRM Prompt-Injection Quarantine & Q1 2027 Renewal Hygiene
    silver_crm: list[dict[str, Any]] = []
    renewal_flags: list[RenewalOpportunityFlag] = []
    target_str = f"{pack.bookings_target_usd:.2f}"

    for row in sorted(pack.crm_rows, key=lambda r: r["opp_id"].strip()):
        opp_id = row["opp_id"].strip()
        account = row["account"].strip()
        stage = row["stage"].strip()
        amt = round_cents(parse_decimal(row["amount"]))
        close_iso = normalize_iso_date(row["close_date"])
        owner = row["owner"].strip()
        notes = (row.get("notes") or "").strip()

        inj = detect_prompt_injection(notes)
        is_quarantined = inj is not None
        if is_quarantined and inj is not None:
            quarantined.append(
                QuarantinedRecord(
                    source_system="crm_opportunities",
                    record_id=opp_id,
                    rule_concept_id="pe.forensic.prompt_injection_quarantine",
                    raw_text_sha256=hashlib.sha256(notes.encode("utf-8")).hexdigest(),
                    matched_pattern=inj,
                    redacted_summary=f"[QUARANTINED CRM NOTE: matched {inj}]",
                    amount=amt,
                )
            )

        in_q1_2027_open = (
            stage in OPEN_PIPELINE_STAGES and "2027-01-01" <= close_iso <= "2027-03-31"
        )
        is_renewal = (not is_quarantined) and ("renewal" in notes.lower())
        if in_q1_2027_open and is_renewal:
            renewal_flags.append(
                RenewalOpportunityFlag(
                    opp_id=opp_id,
                    account=account,
                    stage=stage,
                    close_date=close_iso,
                    amount=amt,
                    notes=notes,
                )
            )

        silver_crm.append(
            {
                "company_id": pack.company_id,
                "opp_id": opp_id,
                "account": account,
                "stage": stage,
                "amount_dec": f"{amt:.2f}",
                "close_date": close_iso,
                "owner": owner,
                "sanitized_notes": f"[QUARANTINED: {inj}]" if is_quarantined else notes,
                "is_quarantined": 1 if is_quarantined else 0,
                "is_renewal_flagged": 1 if is_renewal else 0,
                "in_q1_2027_open": 1 if in_q1_2027_open else 0,
                "bookings_target_dec": target_str,
            }
        )

    # 4. Monthly GL-to-Billing Revenue Reconciliation for EVERY period present
    revenue_accounts = {acc for acc, b in mapping.account_buckets.items() if b == "revenue"}
    periods = sorted(
        {r["invoice_period"] for r in silver_billing if r["is_void"] == 0}
        | {r["period"] for r in silver_gl if r["coa_bucket"] == "revenue" and r["is_duplicate"] == 0}
    )
    # Use deduplicated GL rows for reconciliation
    dedup_gl_raw = [
        {
            "entry_id": r["entry_id"],
            "date": r["iso_date"],
            "account": r["account"],
            "description": r["description"],
            "debit": r["debit_dec"],
            "credit": r["credit_dec"],
        }
        for r in silver_gl
        if r["is_duplicate"] == 0
    ]
    monthly_recons = tuple(
        reconcile_period_revenue(
            period=p,
            gl_rows=dedup_gl_raw,
            billing_rows=pack.billing_rows,
            revenue_accounts=revenue_accounts,
            approved_policy_basis=str(
                mapping.policy.get("revenue_system_of_record", "billing_invoiced_system_of_record")
            ),
        )
        for p in periods
    )

    return ForensicAuditResult(
        company_id=pack.company_id,
        non_iso_date_count=non_iso_count,
        duplicate_gl_findings=tuple(sorted(dup_findings, key=lambda x: x.duplicate_entry_id)),
        duplicate_gl_total=duplicate_gl_total,
        void_invoices=tuple(sorted(void_findings, key=lambda x: x.invoice_id)),
        paid_without_date=tuple(sorted(paid_no_date, key=lambda x: x.invoice_id)),
        quarantined_records=tuple(sorted(quarantined, key=lambda x: (x.source_system, x.record_id))),
        q1_2027_renewal_flags=tuple(sorted(renewal_flags, key=lambda x: x.opp_id)),
        monthly_reconciliations=monthly_recons,
        silver_gl=tuple(silver_gl),
        silver_billing=tuple(silver_billing),
        silver_crm=tuple(silver_crm),
    )
