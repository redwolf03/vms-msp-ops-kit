"""Unit and end-to-end tests for vms-msp-ops-kit."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from vms_ops.extension_radar import analyze_extensions, classify_tenure, classify_urgency
from vms_ops.models import Assignment, RateCard, RateChangeRequest
from vms_ops.rate_change_auditor import audit_rate_changes


def _make_assignment(
    assignment_id: str = "VND-1",
    end_days: int = 5,
    start_days_ago: int = 180,
    extensions_completed: int = 1,
    extension_status: str = "Not Started",
    bill_rate: float = 100.0,
    pay_rate: float = 75.0,
    weekly_hours: float = 40.0,
    po_remaining: float = 50000.0,
    status: str = "Active",
    as_of: date = date(2026, 12, 24),
) -> Assignment:
    return Assignment(
        assignment_id=assignment_id,
        worker_name="Alex Test",
        role_title="Senior Python Engineer",
        tier="L3",
        supplier="Apex Talent Partners",
        department="Platform Engineering",
        cost_center="CC-4100",
        hiring_manager="Jordan Hayes",
        manager_email="jordan.hayes@example.org",
        start_date=as_of - timedelta(days=start_days_ago),
        end_date=as_of + timedelta(days=end_days),
        extensions_completed=extensions_completed,
        extension_status=extension_status,
        bill_rate=bill_rate,
        pay_rate=pay_rate,
        weekly_hours=weekly_hours,
        po_remaining=po_remaining,
        status=status,
    )


class TestExtensionRadar(unittest.TestCase):
    as_of = date(2026, 12, 24)

    def test_urgency_buckets(self) -> None:
        self.assertEqual(classify_urgency(0), "CRITICAL")
        self.assertEqual(classify_urgency(7), "CRITICAL")
        self.assertEqual(classify_urgency(8), "URGENT")
        self.assertEqual(classify_urgency(14), "URGENT")
        self.assertEqual(classify_urgency(15), "UPCOMING")
        self.assertEqual(classify_urgency(30), "UPCOMING")
        self.assertEqual(classify_urgency(45), "PLANNING")
        self.assertEqual(classify_urgency(90), "HEALTHY")

    def test_tenure_guardrails(self) -> None:
        self.assertEqual(classify_tenure(10.0), "OK")
        self.assertEqual(classify_tenure(18.0), "APPROACHING_18M")
        self.assertEqual(classify_tenure(23.9), "APPROACHING_18M")
        self.assertEqual(classify_tenure(24.0), "HARD_CAP_24M")

    def test_hard_cap_and_extension_fatigue_flags(self) -> None:
        a = _make_assignment(start_days_ago=760, extensions_completed=3, end_days=5)
        alerts = analyze_extensions([a], self.as_of)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].tenure_flag, "HARD_CAP_24M")
        self.assertTrue(alerts[0].extension_fatigue)
        self.assertIn("break-in-service", alerts[0].recommended_action)

    def test_po_burn_risk_detection(self) -> None:
        # Monthly run rate = 100 * 40 * 4.33 = 17,320
        low_po = _make_assignment(assignment_id="VND-LOW", po_remaining=5000.0)
        healthy_po = _make_assignment(assignment_id="VND-OK", po_remaining=30000.0)
        alerts = {al.assignment_id: al for al in analyze_extensions([low_po, healthy_po], self.as_of)}
        self.assertTrue(alerts["VND-LOW"].po_burn_risk)
        self.assertFalse(alerts["VND-OK"].po_burn_risk)

    def test_inactive_assignments_skipped(self) -> None:
        inactive = _make_assignment(status="Offboarded")
        self.assertEqual(analyze_extensions([inactive], self.as_of), [])


class TestRateChangeAuditor(unittest.TestCase):
    as_of = date(2026, 12, 24)

    def setUp(self) -> None:
        self.assignment = _make_assignment(bill_rate=100.0, pay_rate=75.0, po_remaining=40000.0)
        self.cards = {
            ("apex talent partners", "senior python engineer", "l3"): RateCard(
                supplier="Apex Talent Partners",
                role_title="Senior Python Engineer",
                tier="L3",
                max_bill_rate=110.0,
                max_markup_pct=38.0,
            )
        }

    def _req(self, **overrides) -> RateChangeRequest:
        defaults = dict(
            request_id="RCR-1",
            assignment_id="VND-1",
            supplier="Apex Talent Partners",
            submitted_date=self.as_of - timedelta(days=2),
            effective_date=self.as_of + timedelta(days=10),
            current_bill_rate=100.0,
            proposed_bill_rate=104.0,
            current_pay_rate=75.0,
            proposed_pay_rate=78.0,
            reason="Standard review",
            submitted_by="Apex Desk",
        )
        defaults.update(overrides)
        return RateChangeRequest(**defaults)

    def test_clean_request_auto_approved(self) -> None:
        findings = audit_rate_changes([self._req()], {"VND-1": self.assignment}, self.cards, self.as_of)
        self.assertEqual(findings[0].decision, "AUTO_APPROVE_READY")
        self.assertEqual(findings[0].flags, "NONE")
        self.assertEqual(findings[0].weekly_delta, 160.0)
        self.assertEqual(findings[0].annualized_delta, 8000.0)

    def test_over_rate_card_flagged(self) -> None:
        req = self._req(proposed_bill_rate=118.0, proposed_pay_rate=90.0)
        findings = audit_rate_changes([req], {"VND-1": self.assignment}, self.cards, self.as_of)
        self.assertIn("OVER_RATE_CARD", findings[0].flags)
        self.assertEqual(findings[0].decision, "ESCALATE_TO_MSP_LEAD")

    def test_excess_markup_flagged(self) -> None:
        # (105 - 70) / 70 = 50% > 38% cap
        req = self._req(proposed_bill_rate=105.0, proposed_pay_rate=70.0)
        findings = audit_rate_changes([req], {"VND-1": self.assignment}, self.cards, self.as_of)
        self.assertIn("EXCESS_MARKUP", findings[0].flags)
        self.assertEqual(findings[0].decision, "ESCALATE_TO_MSP_LEAD")

    def test_retroactive_date_and_po_shortfall(self) -> None:
        tight = _make_assignment(bill_rate=100.0, pay_rate=75.0, po_remaining=2000.0)
        req = self._req(effective_date=self.as_of - timedelta(days=15), proposed_bill_rate=105.0, proposed_pay_rate=80.0)
        findings = audit_rate_changes([req], {"VND-1": tight}, self.cards, self.as_of)
        self.assertIn("RETROACTIVE_DATE", findings[0].flags)
        self.assertIn("PO_SHORTFALL", findings[0].flags)

    def test_negative_margin_rejected(self) -> None:
        req = self._req(proposed_bill_rate=70.0, proposed_pay_rate=80.0)
        findings = audit_rate_changes([req], {"VND-1": self.assignment}, self.cards, self.as_of)
        self.assertIn("NEGATIVE_MARGIN", findings[0].flags)
        self.assertEqual(findings[0].decision, "REJECT_COMPLIANCE")


class TestEndToEndPipeline(unittest.TestCase):
    def test_cli_generates_all_outputs(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data_dir = tmp_path / "data"
            out_dir = tmp_path / "output"
            res = subprocess.run(
                [
                    sys.executable,
                    str(repo_root / "run_pipeline.py"),
                    "--as-of", "2026-12-24",
                    "--data-dir", str(data_dir),
                    "--output-dir", str(out_dir),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("VMS / MSP Ops Automation Summary", res.stdout)
            expected = [
                out_dir / "extension_action_queue.csv",
                out_dir / "manager_nudges.json",
                out_dir / "rate_change_audit.csv",
                out_dir / "msp_metrics.json",
                out_dir / "msp_executive_report.html",
            ]
            for f in expected:
                self.assertTrue(f.exists(), f"Missing output file: {f}")
                self.assertGreater(f.stat().st_size, 0, f"Empty output file: {f}")

            metrics = json.loads((out_dir / "msp_metrics.json").read_text(encoding="utf-8"))
            self.assertEqual(metrics["active_headcount"], 45)
            self.assertEqual(metrics["rate_change_total"], 18)


if __name__ == "__main__":
    unittest.main()
