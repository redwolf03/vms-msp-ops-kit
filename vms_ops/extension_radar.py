"""Extension Radar: flags expiring VNDLY assignments, tenure caps, fatigue, and PO risk."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from dataclasses import fields
from datetime import date
from pathlib import Path

from .models import Assignment, ExtensionAlert

URGENCY_ORDER = {
    "CRITICAL": 0,
    "URGENT": 1,
    "UPCOMING": 2,
    "PLANNING": 3,
    "HEALTHY": 4,
}


def classify_urgency(days_remaining: int) -> str:
    if days_remaining <= 7:
        return "CRITICAL"
    if days_remaining <= 14:
        return "URGENT"
    if days_remaining <= 30:
        return "UPCOMING"
    if days_remaining <= 60:
        return "PLANNING"
    return "HEALTHY"


def classify_tenure(tenure_months: float) -> str:
    if tenure_months >= 24.0:
        return "HARD_CAP_24M"
    if tenure_months >= 18.0:
        return "APPROACHING_18M"
    return "OK"


def _recommend_action(
    urgency: str,
    ext_status: str,
    tenure_flag: str,
    extension_fatigue: bool,
    po_burn_risk: bool,
) -> str:
    actions: list[str] = []
    if tenure_flag == "HARD_CAP_24M":
        actions.append("Block auto-extension; initiate mandatory break-in-service or FTE review")
    elif tenure_flag == "APPROACHING_18M":
        actions.append("Flag co-employment compliance review before extending")

    if po_burn_risk:
        actions.append("Request PO top-up / budget amendment")

    if extension_fatigue and tenure_flag == "OK":
        actions.append("Confirm long-term headcount need (3+ extensions completed)")

    if urgency in ("CRITICAL", "URGENT") and ext_status.lower() != "approved":
        actions.append("Send immediate hiring manager decision nudge")
    elif urgency == "UPCOMING" and ext_status.lower() == "not started":
        actions.append("Open extension workflow & notify supplier/manager")

    if not actions:
        return "Monitor on weekly MSP cadence"
    return "; ".join(actions)


def analyze_extensions(assignments: list[Assignment], as_of: date) -> list[ExtensionAlert]:
    alerts: list[ExtensionAlert] = []
    for a in assignments:
        if a.status.lower() != "active":
            continue
        days_remaining = (a.end_date - as_of).days
        tenure_months = round(max(0, (as_of - a.start_date).days) / 30.4375, 1)
        urgency = classify_urgency(days_remaining)
        tenure_flag = classify_tenure(tenure_months)
        extension_fatigue = a.extensions_completed >= 3
        monthly_run_rate = round(a.bill_rate * a.weekly_hours * 4.33, 2)
        po_burn_risk = a.po_remaining < monthly_run_rate
        recommended = _recommend_action(
            urgency, a.extension_status, tenure_flag, extension_fatigue, po_burn_risk
        )
        alerts.append(
            ExtensionAlert(
                assignment_id=a.assignment_id,
                worker_name=a.worker_name,
                role_title=a.role_title,
                tier=a.tier,
                supplier=a.supplier,
                department=a.department,
                cost_center=a.cost_center,
                hiring_manager=a.hiring_manager,
                manager_email=a.manager_email,
                start_date=a.start_date.isoformat(),
                end_date=a.end_date.isoformat(),
                days_remaining=days_remaining,
                urgency_bucket=urgency,
                tenure_months=tenure_months,
                tenure_flag=tenure_flag,
                extensions_completed=a.extensions_completed,
                extension_status=a.extension_status,
                extension_fatigue=extension_fatigue,
                bill_rate=a.bill_rate,
                weekly_hours=a.weekly_hours,
                monthly_run_rate=monthly_run_rate,
                po_remaining=a.po_remaining,
                po_burn_risk=po_burn_risk,
                recommended_action=recommended,
            )
        )

    alerts.sort(key=lambda x: (URGENCY_ORDER[x.urgency_bucket], x.days_remaining, x.assignment_id))
    return alerts


def write_extension_outputs(alerts: list[ExtensionAlert], output_dir: Path, as_of: date) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "extension_action_queue.csv"
    col_names = [f.name for f in fields(ExtensionAlert)]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=col_names)
        writer.writeheader()
        for alert in alerts:
            writer.writerow(alert.to_dict())

    # Group actionable (CRITICAL/URGENT/UPCOMING and unapproved) nudges by hiring manager
    grouped: dict[tuple[str, str], list[ExtensionAlert]] = defaultdict(list)
    for alert in alerts:
        if alert.urgency_bucket in ("CRITICAL", "URGENT", "UPCOMING") and alert.extension_status.lower() != "approved":
            grouped[(alert.hiring_manager, alert.manager_email)].append(alert)

    nudges: list[dict] = []
    for (manager, email), items in sorted(grouped.items()):
        lines = [
            f"- {it.assignment_id} | {it.worker_name} ({it.role_title}, {it.supplier}) "
            f"| Ends {it.end_date} ({it.days_remaining}d) | [{it.urgency_bucket}]"
            + (f" | {it.tenure_flag}" if it.tenure_flag != "OK" else "")
            + (" | PO_RISK" if it.po_burn_risk else "")
            for it in items
        ]
        nudges.append(
            {
                "as_of": as_of.isoformat(),
                "hiring_manager": manager,
                "manager_email": email,
                "item_count": len(items),
                "subject": f"[Action Needed] {len(items)} Contractor Extension Decision(s) Due",
                "body": (
                    f"Hi {manager},\n\n"
                    "The following contingent assignments are approaching end dates in Workday VNDLY "
                    "and need an extend/offboard decision:\n\n"
                    + "\n".join(lines)
                    + "\n\nPlease reply with your decision or update VNDLY directly.\n\n"
                    "Thanks,\nMSP Program Office"
                ),
            }
        )

    json_path = output_dir / "manager_nudges.json"
    json_path.write_text(json.dumps(nudges, indent=2), encoding="utf-8")
    return csv_path, json_path
