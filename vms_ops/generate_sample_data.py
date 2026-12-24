"""Deterministic synthetic Workday VNDLY dataset generator (100% anonymized placeholder data)."""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

SUPPLIERS = [
    ("Apex Talent Partners", 38.0),
    ("Beacon Workforce Group", 40.0),
    ("Cobalt Staffing Solutions", 42.0),
    ("DeltaTech Contractors", 36.0),
    ("Evergreen Resource Co", 39.0),
]

ROLES = [
    ("Senior Python Engineer", "L3", 122.0),
    ("Workday VNDLY Analyst", "L2", 98.0),
    ("Cloud DevOps Engineer", "L3", 128.0),
    ("Data Reporting Specialist", "L2", 92.0),
    ("QA Automation Engineer", "L2", 95.0),
    ("Technical Program Manager", "L3", 132.0),
]

DEPARTMENTS = [
    ("Platform Engineering", "CC-4100"),
    ("People Operations", "CC-2200"),
    ("Enterprise Data", "CC-5300"),
    ("IT Infrastructure", "CC-4400"),
    ("Contingent Workforce Ops", "CC-2500"),
]

MANAGERS = [
    ("Jordan Hayes", "jordan.hayes@example.org"),
    ("Maya Patel", "maya.patel@example.org"),
    ("Daniel Kim", "daniel.kim@example.org"),
    ("Sofia Alvarez", "sofia.alvarez@example.org"),
    ("Liam O'Connor", "liam.oconnor@example.org"),
    ("Priya Nair", "priya.nair@example.org"),
]

FIRST_NAMES = [
    "Alex", "Taylor", "Morgan", "Casey", "Riley", "Avery", "Quinn", "Parker",
    "Cameron", "Drew", "Skyler", "Rowan", "Blake", "Reese", "Hayden", "Emery",
    "Kai", "Jamie", "Dakota", "Kendall", "Charlie", "Sage", "Arden", "Elliot",
]
LAST_NAMES = [
    "Brooks", "Chen", "Davis", "Ellis", "Foster", "Garcia", "Howard", "Iyer",
    "Jenkins", "Kaur", "Lopez", "Miller", "Nguyen", "Ortiz", "Patel", "Reed",
    "Santos", "Turner", "Vargas", "Walker", "Young", "Zhang",
]


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def generate_datasets(data_dir: Path, as_of: date = date(2026, 12, 24), seed: int = 42) -> None:
    """Create reproducible synthetic VNDLY exports for demo, testing, and CI runs."""
    rng = random.Random(seed)
    data_dir.mkdir(parents=True, exist_ok=True)

    # 1. Supplier rate cards
    card_rows: list[dict] = []
    card_lookup: dict[tuple[str, str, str], tuple[float, float]] = {}
    for supplier, max_markup in SUPPLIERS:
        supplier_adj = rng.choice([-4.0, -2.0, 0.0, 2.0, 4.0])
        for role_title, tier, base_cap in ROLES:
            cap = round(base_cap + supplier_adj, 2)
            card_rows.append(
                {
                    "supplier": supplier,
                    "role_title": role_title,
                    "tier": tier,
                    "max_bill_rate": f"{cap:.2f}",
                    "max_markup_pct": f"{max_markup:.1f}",
                }
            )
            card_lookup[(supplier, role_title, tier)] = (cap, max_markup)

    _write_csv(
        data_dir / "supplier_rate_cards.csv",
        ["supplier", "role_title", "tier", "max_bill_rate", "max_markup_pct"],
        card_rows,
    )

    # 2. Active VNDLY assignments (45 workers covering every urgency & tenure tier)
    # Controlled distribution across expiry buckets so dashboards are rich & realistic.
    expiry_offsets = (
        [2, 3, 5, 6, 7]
        + [8, 9, 11, 12, 14, 14]
        + [16, 19, 21, 23, 25, 27, 29, 30]
        + [33, 36, 40, 43, 47, 51, 55, 58, 60]
        + [68, 75, 82, 91, 105, 118, 130, 142, 155, 168, 180, 195, 210, 225, 240, 255, 275]
    )
    assert len(expiry_offsets) == 45

    assignments: list[dict] = []
    used_names: set[str] = set()
    for idx, offset in enumerate(expiry_offsets, start=1):
        while True:
            worker_name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            if worker_name not in used_names:
                used_names.add(worker_name)
                break

        supplier, max_markup = SUPPLIERS[idx % len(SUPPLIERS)]
        role_title, tier, _ = ROLES[(idx * 3) % len(ROLES)]
        dept, cost_center = DEPARTMENTS[idx % len(DEPARTMENTS)]
        mgr_name, mgr_email = MANAGERS[idx % len(MANAGERS)]
        max_bill, _ = card_lookup[(supplier, role_title, tier)]

        # Ensure a mix of tenure risk levels including >=18m and >=24m co-employment caps
        if idx in (1, 4, 8, 14, 21, 31):
            tenure_days = rng.randint(740, 820)  # >= 24 months (HARD_CAP_24M)
        elif idx in (2, 6, 11, 17, 25, 34, 40):
            tenure_days = rng.randint(560, 690)  # 18-23 months (APPROACHING_18M)
        else:
            tenure_days = rng.randint(75, 490)

        start_date = as_of - timedelta(days=tenure_days)
        end_date = as_of + timedelta(days=offset)

        extensions_completed = (
            rng.randint(3, 4) if tenure_days >= 550 else rng.randint(0, 2)
        )
        if offset <= 7:
            ext_status = rng.choice(["Pending Manager", "Not Started", "Not Started"])
        elif offset <= 30:
            ext_status = rng.choice(["Pending Manager", "In Approval", "Approved", "Not Started"])
        else:
            ext_status = rng.choice(["Not Started", "Not Started", "Approved"])

        markup = round(rng.uniform(max_markup - 12.0, max_markup - 3.0), 1)
        bill_rate = round(max_bill - rng.uniform(2.0, 14.0), 2)
        pay_rate = round(bill_rate / (1.0 + markup / 100.0), 2)
        weekly_hours = rng.choice([40.0, 40.0, 40.0, 35.0])
        monthly_run_rate = bill_rate * weekly_hours * 4.33

        # Deliberately include low-PO assignments to surface PO burn warnings
        if idx in (1, 3, 7, 12, 19, 28, 36):
            po_remaining = round(monthly_run_rate * rng.uniform(0.35, 0.85), 2)
        else:
            po_remaining = round(monthly_run_rate * rng.uniform(2.2, 6.5), 2)

        assignments.append(
            {
                "assignment_id": f"VND-{1000 + idx}",
                "worker_name": worker_name,
                "role_title": role_title,
                "tier": tier,
                "supplier": supplier,
                "department": dept,
                "cost_center": cost_center,
                "hiring_manager": mgr_name,
                "manager_email": mgr_email,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "extensions_completed": extensions_completed,
                "extension_status": ext_status,
                "bill_rate": f"{bill_rate:.2f}",
                "pay_rate": f"{pay_rate:.2f}",
                "weekly_hours": f"{weekly_hours:.1f}",
                "po_remaining": f"{po_remaining:.2f}",
                "status": "Active",
            }
        )

    _write_csv(
        data_dir / "vndly_active_assignments.csv",
        [
            "assignment_id", "worker_name", "role_title", "tier", "supplier",
            "department", "cost_center", "hiring_manager", "manager_email",
            "start_date", "end_date", "extensions_completed", "extension_status",
            "bill_rate", "pay_rate", "weekly_hours", "po_remaining", "status",
        ],
        assignments,
    )

    # 3. Pending rate-change requests (18 cases covering every compliance finding)
    scenarios = [
        (0, "clean", 3.0, 0.0, "Annual market adjustment"),
        (1, "po_shortfall", 8.0, 0.0, "Scope expansion to lead migration"),
        (2, "clean", 2.5, 0.0, "Retention COLA adjustment"),
        (3, "over_card", 18.0, 0.0, "Specialized Kubernetes skills premium"),
        (4, "excess_markup", 4.0, -5.0, "Supplier admin fee update"),
        (5, "retroactive", 3.5, 0.0, "Delayed paperwork from manager"),
        (6, "clean", 2.0, 0.0, "Tier step adjustment within card"),
        (7, "neg_margin", -2.0, 12.0, "Manual entry correction request"),
        (8, "over_card_retro", 20.0, 0.0, "Backdated emergency rate increase"),
        (9, "clean", 1.5, 0.0, "Standard CPI adjustment"),
        (10, "excess_markup", 5.0, -6.5, "Contract renewal repricing"),
        (11, "po_shortfall", 9.0, 0.0, "Extended on-call rotation"),
        (12, "clean", 2.2, 0.0, "Performance milestone review"),
        (13, "retroactive", 4.0, 0.0, "Retroactive promotion effective last month"),
        (14, "over_card", 16.5, 0.0, "Urgent backfill parity adjustment"),
        (15, "clean", 1.8, 0.0, "Cost-of-living index alignment"),
        (16, "excess_markup", 6.0, -7.0, "FX pass-through adjustment"),
        (17, "clean", 0.0, 0.0, "Title alignment (rate unchanged)"),
    ]

    rate_requests: list[dict] = []
    for req_num, (a_idx, kind, bill_bump, pay_extra, reason) in enumerate(scenarios, start=1):
        a = assignments[a_idx]
        cur_bill = float(a["bill_rate"])
        cur_pay = float(a["pay_rate"])
        max_bill, max_markup = card_lookup[(a["supplier"], a["role_title"], a["tier"])]
        submitted_date = as_of - timedelta(days=rng.randint(1, 6))
        effective_date = as_of + timedelta(days=rng.randint(5, 25))

        if kind == "clean":
            prop_bill = min(round(cur_bill + bill_bump, 2), round(max_bill - 0.5, 2))
            prop_pay = round(prop_bill / (1.0 + (max_markup - 6.0) / 100.0), 2)
        elif kind == "po_shortfall":
            prop_bill = min(round(cur_bill + bill_bump, 2), round(max_bill - 0.5, 2))
            prop_pay = round(prop_bill / (1.0 + (max_markup - 6.0) / 100.0), 2)
        elif kind == "over_card":
            prop_bill = round(max_bill + bill_bump, 2)
            prop_pay = round(prop_bill / (1.0 + (max_markup - 5.0) / 100.0), 2)
        elif kind == "excess_markup":
            prop_bill = round(min(cur_bill + bill_bump, max_bill), 2)
            prop_pay = round(prop_bill / (1.0 + (max_markup + 11.5) / 100.0), 2)
        elif kind == "retroactive":
            prop_bill = min(round(cur_bill + bill_bump, 2), round(max_bill - 0.5, 2))
            prop_pay = round(prop_bill / (1.0 + (max_markup - 6.0) / 100.0), 2)
            effective_date = as_of - timedelta(days=rng.randint(12, 35))
        elif kind == "neg_margin":
            prop_bill = round(cur_pay - 2.0, 2)
            prop_pay = round(cur_pay + pay_extra, 2)
        else:  # over_card_retro
            prop_bill = round(max_bill + bill_bump, 2)
            prop_pay = round(prop_bill / (1.0 + (max_markup - 4.0) / 100.0), 2)
            effective_date = as_of - timedelta(days=19)

        rate_requests.append(
            {
                "request_id": f"RCR-{200 + req_num}",
                "assignment_id": a["assignment_id"],
                "supplier": a["supplier"],
                "submitted_date": submitted_date.isoformat(),
                "effective_date": effective_date.isoformat(),
                "current_bill_rate": f"{cur_bill:.2f}",
                "proposed_bill_rate": f"{prop_bill:.2f}",
                "current_pay_rate": f"{cur_pay:.2f}",
                "proposed_pay_rate": f"{prop_pay:.2f}",
                "reason": reason,
                "submitted_by": f"{a['supplier']} Account Desk",
            }
        )

    _write_csv(
        data_dir / "vndly_rate_change_requests.csv",
        [
            "request_id", "assignment_id", "supplier", "submitted_date",
            "effective_date", "current_bill_rate", "proposed_bill_rate",
            "current_pay_rate", "proposed_pay_rate", "reason", "submitted_by",
        ],
        rate_requests,
    )
