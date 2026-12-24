"""Data models and strict CSV loaders matching Workday VNDLY export schemas."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class Assignment:
    assignment_id: str
    worker_name: str
    role_title: str
    tier: str
    supplier: str
    department: str
    cost_center: str
    hiring_manager: str
    manager_email: str
    start_date: date
    end_date: date
    extensions_completed: int
    extension_status: str
    bill_rate: float
    pay_rate: float
    weekly_hours: float
    po_remaining: float
    status: str


@dataclass(frozen=True)
class RateCard:
    supplier: str
    role_title: str
    tier: str
    max_bill_rate: float
    max_markup_pct: float


@dataclass(frozen=True)
class RateChangeRequest:
    request_id: str
    assignment_id: str
    supplier: str
    submitted_date: date
    effective_date: date
    current_bill_rate: float
    proposed_bill_rate: float
    current_pay_rate: float
    proposed_pay_rate: float
    reason: str
    submitted_by: str


@dataclass(frozen=True)
class ExtensionAlert:
    assignment_id: str
    worker_name: str
    role_title: str
    tier: str
    supplier: str
    department: str
    cost_center: str
    hiring_manager: str
    manager_email: str
    start_date: str
    end_date: str
    days_remaining: int
    urgency_bucket: str
    tenure_months: float
    tenure_flag: str
    extensions_completed: int
    extension_status: str
    extension_fatigue: bool
    bill_rate: float
    weekly_hours: float
    monthly_run_rate: float
    po_remaining: float
    po_burn_risk: bool
    recommended_action: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class RateAuditFinding:
    request_id: str
    assignment_id: str
    worker_name: str
    role_title: str
    tier: str
    supplier: str
    hiring_manager: str
    submitted_date: str
    effective_date: str
    current_bill_rate: float
    proposed_bill_rate: float
    current_pay_rate: float
    proposed_pay_rate: float
    max_bill_rate: float | None
    max_markup_pct: float | None
    proposed_markup_pct: float
    weekly_delta: float
    annualized_delta: float
    po_remaining: float
    flags: str
    decision: str
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def _require_columns(reader: csv.DictReader, required: set[str], path: Path) -> None:
    actual = set(reader.fieldnames or [])
    missing = sorted(required - actual)
    if missing:
        raise ValueError(f"{path} is missing required column(s): {', '.join(missing)}")


def _parse_date(raw: str, field_name: str, path: Path) -> date:
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date '{raw}' in {path} column '{field_name}'") from exc


def load_assignments(path: Path) -> list[Assignment]:
    required = {
        "assignment_id",
        "worker_name",
        "role_title",
        "tier",
        "supplier",
        "department",
        "cost_center",
        "hiring_manager",
        "manager_email",
        "start_date",
        "end_date",
        "extensions_completed",
        "extension_status",
        "bill_rate",
        "pay_rate",
        "weekly_hours",
        "po_remaining",
        "status",
    }
    rows: list[Assignment] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        _require_columns(reader, required, path)
        for row in reader:
            rows.append(
                Assignment(
                    assignment_id=row["assignment_id"].strip(),
                    worker_name=row["worker_name"].strip(),
                    role_title=row["role_title"].strip(),
                    tier=row["tier"].strip(),
                    supplier=row["supplier"].strip(),
                    department=row["department"].strip(),
                    cost_center=row["cost_center"].strip(),
                    hiring_manager=row["hiring_manager"].strip(),
                    manager_email=row["manager_email"].strip(),
                    start_date=_parse_date(row["start_date"], "start_date", path),
                    end_date=_parse_date(row["end_date"], "end_date", path),
                    extensions_completed=int(row["extensions_completed"]),
                    extension_status=row["extension_status"].strip(),
                    bill_rate=float(row["bill_rate"]),
                    pay_rate=float(row["pay_rate"]),
                    weekly_hours=float(row["weekly_hours"]),
                    po_remaining=float(row["po_remaining"]),
                    status=row["status"].strip(),
                )
            )
    return rows


def load_rate_cards(path: Path) -> dict[tuple[str, str, str], RateCard]:
    required = {"supplier", "role_title", "tier", "max_bill_rate", "max_markup_pct"}
    cards: dict[tuple[str, str, str], RateCard] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        _require_columns(reader, required, path)
        for row in reader:
            card = RateCard(
                supplier=row["supplier"].strip(),
                role_title=row["role_title"].strip(),
                tier=row["tier"].strip(),
                max_bill_rate=float(row["max_bill_rate"]),
                max_markup_pct=float(row["max_markup_pct"]),
            )
            key = (card.supplier.lower(), card.role_title.lower(), card.tier.lower())
            cards[key] = card
    return cards


def load_rate_change_requests(path: Path) -> list[RateChangeRequest]:
    required = {
        "request_id",
        "assignment_id",
        "supplier",
        "submitted_date",
        "effective_date",
        "current_bill_rate",
        "proposed_bill_rate",
        "current_pay_rate",
        "proposed_pay_rate",
        "reason",
        "submitted_by",
    }
    rows: list[RateChangeRequest] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        _require_columns(reader, required, path)
        for row in reader:
            rows.append(
                RateChangeRequest(
                    request_id=row["request_id"].strip(),
                    assignment_id=row["assignment_id"].strip(),
                    supplier=row["supplier"].strip(),
                    submitted_date=_parse_date(row["submitted_date"], "submitted_date", path),
                    effective_date=_parse_date(row["effective_date"], "effective_date", path),
                    current_bill_rate=float(row["current_bill_rate"]),
                    proposed_bill_rate=float(row["proposed_bill_rate"]),
                    current_pay_rate=float(row["current_pay_rate"]),
                    proposed_pay_rate=float(row["proposed_pay_rate"]),
                    reason=row["reason"].strip(),
                    submitted_by=row["submitted_by"].strip(),
                )
            )
    return rows
