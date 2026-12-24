#!/usr/bin/env python3
"""Single CLI entrypoint for the VMS / MSP Operations Automation Toolkit."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from vms_ops.extension_radar import analyze_extensions, write_extension_outputs
from vms_ops.generate_sample_data import generate_datasets
from vms_ops.models import load_assignments, load_rate_cards, load_rate_change_requests
from vms_ops.msp_report_builder import build_metrics, render_html_report, write_metrics_json
from vms_ops.rate_change_auditor import audit_rate_changes, write_audit_csv


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Automate Workday VNDLY / MSP extension tracking, rate-change auditing, and executive reporting."
    )
    parser.add_argument(
        "--as-of",
        default="2026-12-24",
        help="Reference ISO date (YYYY-MM-DD) for urgency, tenure, and retroactive checks.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Directory holding VNDLY CSV exports (generated automatically if missing).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output"),
        help="Directory where CSV, JSON, and HTML reports are written.",
    )
    parser.add_argument(
        "--regenerate-sample",
        action="store_true",
        help="Overwrite sample synthetic VNDLY CSV files before running.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    as_of = date.fromisoformat(args.as_of)

    assignments_csv = args.data_dir / "vndly_active_assignments.csv"
    cards_csv = args.data_dir / "supplier_rate_cards.csv"
    requests_csv = args.data_dir / "vndly_rate_change_requests.csv"

    if args.regenerate_sample or not (assignments_csv.exists() and cards_csv.exists() and requests_csv.exists()):
        generate_datasets(args.data_dir, as_of=as_of)

    assignments = load_assignments(assignments_csv)
    rate_cards = load_rate_cards(cards_csv)
    rate_requests = load_rate_change_requests(requests_csv)
    assignments_by_id = {a.assignment_id: a for a in assignments}

    alerts = analyze_extensions(assignments, as_of=as_of)
    ext_csv, nudges_json = write_extension_outputs(alerts, args.output_dir, as_of=as_of)

    findings = audit_rate_changes(rate_requests, assignments_by_id, rate_cards, as_of=as_of)
    audit_csv = write_audit_csv(findings, args.output_dir / "rate_change_audit.csv")

    metrics = build_metrics(assignments, alerts, findings, as_of=as_of)
    metrics_json = write_metrics_json(metrics, args.output_dir / "msp_metrics.json")
    report_html = render_html_report(metrics, alerts, findings, args.output_dir / "msp_executive_report.html")

    uc = metrics["urgency_counts"]
    tc = metrics["tenure_counts"]
    dc = metrics["rate_change_decisions"]

    print("=" * 64)
    print(f"VMS / MSP Ops Automation Summary  (as of {metrics['as_of']})")
    print("=" * 64)
    print(f"Active contractors        : {metrics['active_headcount']}")
    print(f"Weekly / Annualized spend : ${metrics['weekly_spend']:,.2f} / ${metrics['annualized_spend']:,.2f}")
    print(
        f"Expiry buckets            : CRITICAL={uc['CRITICAL']}  URGENT={uc['URGENT']}  "
        f"UPCOMING={uc['UPCOMING']}  PLANNING={uc['PLANNING']}  HEALTHY={uc['HEALTHY']}"
    )
    print(f"Tenure guardrails         : HARD_CAP_24M={tc['HARD_CAP_24M']}  APPROACHING_18M={tc['APPROACHING_18M']}")
    print(f"PO burn / Ext. fatigue    : PO_RISK={metrics['po_burn_risk_count']}  FATIGUE(3+)={metrics['extension_fatigue_count']}")
    print(
        f"Rate changes ({metrics['rate_change_total']:>2})         : "
        f"AUTO_APPROVE={dc['AUTO_APPROVE_READY']}  ESCALATE={dc['ESCALATE_TO_MSP_LEAD']}  REJECT={dc['REJECT_COMPLIANCE']}"
    )
    print(f"Net annualized RC impact  : ${metrics['net_annualized_rate_change_impact']:+,.2f}")
    print("-" * 64)
    print(f"Wrote: {ext_csv}")
    print(f"Wrote: {nudges_json}")
    print(f"Wrote: {audit_csv}")
    print(f"Wrote: {metrics_json}")
    print(f"Wrote: {report_html}")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
