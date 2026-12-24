"""Rate Change Auditor: validates proposed bill/pay rates against rate cards, markup, dates, and PO."""

from __future__ import annotations

import csv
from dataclasses import fields
from datetime import date
from pathlib import Path

from .models import Assignment, RateAuditFinding, RateCard, RateChangeRequest

WORKING_WEEKS_PER_YEAR = 50.0


def audit_rate_changes(
    requests: list[RateChangeRequest],
    assignments_by_id: dict[str, Assignment],
    rate_cards: dict[tuple[str, str, str], RateCard],
    as_of: date,
) -> list[RateAuditFinding]:
    findings: list[RateAuditFinding] = []
    for req in requests:
        assignment = assignments_by_id.get(req.assignment_id)
        if assignment is None:
            findings.append(
                RateAuditFinding(
                    request_id=req.request_id,
                    assignment_id=req.assignment_id,
                    worker_name="UNKNOWN",
                    role_title="UNKNOWN",
                    tier="UNKNOWN",
                    supplier=req.supplier,
                    hiring_manager="UNKNOWN",
                    submitted_date=req.submitted_date.isoformat(),
                    effective_date=req.effective_date.isoformat(),
                    current_bill_rate=req.current_bill_rate,
                    proposed_bill_rate=req.proposed_bill_rate,
                    current_pay_rate=req.current_pay_rate,
                    proposed_pay_rate=req.proposed_pay_rate,
                    max_bill_rate=None,
                    max_markup_pct=None,
                    proposed_markup_pct=0.0,
                    weekly_delta=0.0,
                    annualized_delta=0.0,
                    po_remaining=0.0,
                    flags="ASSIGNMENT_NOT_FOUND",
                    decision="REJECT_COMPLIANCE",
                    reason=req.reason,
                )
            )
            continue

        key = (req.supplier.lower(), assignment.role_title.lower(), assignment.tier.lower())
        card = rate_cards.get(key)
        flags: list[str] = []

        if req.proposed_pay_rate <= 0:
            proposed_markup = 0.0
            flags.append("INVALID_PAY_RATE")
        else:
            proposed_markup = round(
                ((req.proposed_bill_rate - req.proposed_pay_rate) / req.proposed_pay_rate) * 100.0,
                2,
            )

        if req.proposed_bill_rate <= req.proposed_pay_rate:
            flags.append("NEGATIVE_MARGIN")

        if card is None:
            flags.append("RATE_CARD_MISSING")
        else:
            if req.proposed_bill_rate > card.max_bill_rate + 1e-6:
                flags.append("OVER_RATE_CARD")
            if proposed_markup > card.max_markup_pct + 1e-6:
                flags.append("EXCESS_MARKUP")

        if req.effective_date < as_of:
            flags.append("RETROACTIVE_DATE")

        weekly_delta = round((req.proposed_bill_rate - req.current_bill_rate) * assignment.weekly_hours, 2)
        annualized_delta = round(weekly_delta * WORKING_WEEKS_PER_YEAR, 2)

        if annualized_delta > 0 and annualized_delta > assignment.po_remaining:
            flags.append("PO_SHORTFALL")

        if "NEGATIVE_MARGIN" in flags or "INVALID_PAY_RATE" in flags:
            decision = "REJECT_COMPLIANCE"
        elif flags:
            decision = "ESCALATE_TO_MSP_LEAD"
        else:
            decision = "AUTO_APPROVE_READY"

        findings.append(
            RateAuditFinding(
                request_id=req.request_id,
                assignment_id=req.assignment_id,
                worker_name=assignment.worker_name,
                role_title=assignment.role_title,
                tier=assignment.tier,
                supplier=req.supplier,
                hiring_manager=assignment.hiring_manager,
                submitted_date=req.submitted_date.isoformat(),
                effective_date=req.effective_date.isoformat(),
                current_bill_rate=req.current_bill_rate,
                proposed_bill_rate=req.proposed_bill_rate,
                current_pay_rate=req.current_pay_rate,
                proposed_pay_rate=req.proposed_pay_rate,
                max_bill_rate=card.max_bill_rate if card else None,
                max_markup_pct=card.max_markup_pct if card else None,
                proposed_markup_pct=proposed_markup,
                weekly_delta=weekly_delta,
                annualized_delta=annualized_delta,
                po_remaining=assignment.po_remaining,
                flags="|".join(flags) if flags else "NONE",
                decision=decision,
                reason=req.reason,
            )
        )

    decision_order = {
        "REJECT_COMPLIANCE": 0,
        "ESCALATE_TO_MSP_LEAD": 1,
        "AUTO_APPROVE_READY": 2,
    }
    findings.sort(key=lambda f: (decision_order[f.decision], -abs(f.annualized_delta), f.request_id))
    return findings


def write_audit_csv(findings: list[RateAuditFinding], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    col_names = [f.name for f in fields(RateAuditFinding)]
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=col_names)
        writer.writeheader()
        for finding in findings:
            writer.writerow(finding.to_dict())
    return output_path
