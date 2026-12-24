"""Executive MSP Report Builder: aggregates KPIs into JSON and a standalone dark-mode HTML dashboard."""

from __future__ import annotations

import html
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from .models import Assignment, ExtensionAlert, RateAuditFinding


def build_metrics(
    assignments: list[Assignment],
    alerts: list[ExtensionAlert],
    findings: list[RateAuditFinding],
    as_of: date,
) -> dict:
    active = [a for a in assignments if a.status.lower() == "active"]
    weekly_spend = sum(a.bill_rate * a.weekly_hours for a in active)
    annualized_spend = weekly_spend * 50.0

    spend_by_supplier: dict[str, float] = defaultdict(float)
    hc_by_supplier: Counter[str] = Counter()
    for a in active:
        spend_by_supplier[a.supplier] += a.bill_rate * a.weekly_hours * 50.0
        hc_by_supplier[a.supplier] += 1

    urgency_counts = Counter(al.urgency_bucket for al in alerts)
    tenure_counts = Counter(al.tenure_flag for al in alerts)
    po_risk_count = sum(1 for al in alerts if al.po_burn_risk)
    fatigue_count = sum(1 for al in alerts if al.extension_fatigue)

    decision_counts = Counter(f.decision for f in findings)
    total_requests = len(findings)
    auto_approve = decision_counts.get("AUTO_APPROVE_READY", 0)
    auto_approve_pct = round((auto_approve / total_requests) * 100.0, 1) if total_requests else 0.0
    net_annualized_rc_impact = round(sum(f.annualized_delta for f in findings), 2)

    return {
        "as_of": as_of.isoformat(),
        "active_headcount": len(active),
        "weekly_spend": round(weekly_spend, 2),
        "annualized_spend": round(annualized_spend, 2),
        "urgency_counts": {
            "CRITICAL": urgency_counts.get("CRITICAL", 0),
            "URGENT": urgency_counts.get("URGENT", 0),
            "UPCOMING": urgency_counts.get("UPCOMING", 0),
            "PLANNING": urgency_counts.get("PLANNING", 0),
            "HEALTHY": urgency_counts.get("HEALTHY", 0),
        },
        "tenure_counts": {
            "HARD_CAP_24M": tenure_counts.get("HARD_CAP_24M", 0),
            "APPROACHING_18M": tenure_counts.get("APPROACHING_18M", 0),
            "OK": tenure_counts.get("OK", 0),
        },
        "po_burn_risk_count": po_risk_count,
        "extension_fatigue_count": fatigue_count,
        "rate_change_total": total_requests,
        "rate_change_decisions": {
            "AUTO_APPROVE_READY": decision_counts.get("AUTO_APPROVE_READY", 0),
            "ESCALATE_TO_MSP_LEAD": decision_counts.get("ESCALATE_TO_MSP_LEAD", 0),
            "REJECT_COMPLIANCE": decision_counts.get("REJECT_COMPLIANCE", 0),
        },
        "auto_approve_pass_rate_pct": auto_approve_pct,
        "net_annualized_rate_change_impact": net_annualized_rc_impact,
        "suppliers": [
            {
                "supplier": sup,
                "headcount": hc_by_supplier[sup],
                "annualized_spend": round(val, 2),
            }
            for sup, val in sorted(spend_by_supplier.items(), key=lambda kv: -kv[1])
        ],
    }


def _bar_rows(items: list[tuple[str, float, str, str]]) -> str:
    """Pure-CSS horizontal bars: (label, value, display_text, color_hex)."""
    max_val = max((v for _, v, _, _ in items), default=1.0) or 1.0
    rows = []
    for label, val, display, color in items:
        pct = max(2.0 if val > 0 else 0.0, (val / max_val) * 100.0)
        rows.append(
            f"""
            <div class="bar-row">
              <div class="bar-label">{html.escape(label)}</div>
              <div class="bar-track"><div class="bar-fill" style="width:{pct:.1f}%;background:{color};"></div></div>
              <div class="bar-val">{html.escape(display)}</div>
            </div>"""
        )
    return "\n".join(rows)


def _badge(text: str) -> str:
    palette = {
        "CRITICAL": "#ef4444",
        "URGENT": "#f97316",
        "UPCOMING": "#eab308",
        "PLANNING": "#3b82f6",
        "HEALTHY": "#22c55e",
        "HARD_CAP_24M": "#dc2626",
        "APPROACHING_18M": "#f59e0b",
        "REJECT_COMPLIANCE": "#ef4444",
        "ESCALATE_TO_MSP_LEAD": "#f59e0b",
        "AUTO_APPROVE_READY": "#22c55e",
    }
    color = palette.get(text, "#64748b")
    return f'<span class="badge" style="border-color:{color};color:{color};">{html.escape(text)}</span>'


def render_html_report(
    metrics: dict,
    alerts: list[ExtensionAlert],
    findings: list[RateAuditFinding],
    output_path: Path,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    uc = metrics["urgency_counts"]
    urgency_bars = _bar_rows(
        [
            ("CRITICAL (<=7d)", uc["CRITICAL"], str(uc["CRITICAL"]), "#ef4444"),
            ("URGENT (8-14d)", uc["URGENT"], str(uc["URGENT"]), "#f97316"),
            ("UPCOMING (15-30d)", uc["UPCOMING"], str(uc["UPCOMING"]), "#eab308"),
            ("PLANNING (31-60d)", uc["PLANNING"], str(uc["PLANNING"]), "#3b82f6"),
            ("HEALTHY (>60d)", uc["HEALTHY"], str(uc["HEALTHY"]), "#22c55e"),
        ]
    )
    supplier_bars = _bar_rows(
        [
            (s["supplier"], s["annualized_spend"], f"${s['annualized_spend']:,.0f} ({s['headcount']})", "#38bdf8")
            for s in metrics["suppliers"]
        ]
    )

    priority_alerts = [al for al in alerts if al.urgency_bucket in ("CRITICAL", "URGENT")][:12]
    ext_rows = "\n".join(
        f"""
        <tr>
          <td>{html.escape(al.assignment_id)}</td>
          <td>{html.escape(al.worker_name)}</td>
          <td>{html.escape(al.supplier)}</td>
          <td>{al.end_date} ({al.days_remaining}d)</td>
          <td>{_badge(al.urgency_bucket)}</td>
          <td>{al.tenure_months:.1f}m {_badge(al.tenure_flag) if al.tenure_flag != 'OK' else ''}</td>
          <td>{html.escape(al.extension_status)}</td>
          <td>{'YES' if al.po_burn_risk else 'No'}</td>
        </tr>"""
        for al in priority_alerts
    )

    flagged = [f for f in findings if f.decision != "AUTO_APPROVE_READY"]
    rc_rows = "\n".join(
        f"""
        <tr>
          <td>{html.escape(f.request_id)}</td>
          <td>{html.escape(f.assignment_id)}</td>
          <td>{html.escape(f.supplier)}</td>
          <td>${f.current_bill_rate:.2f} → ${f.proposed_bill_rate:.2f}</td>
          <td>{f.proposed_markup_pct:.1f}%</td>
          <td>${f.annualized_delta:+,.0f}</td>
          <td>{html.escape(f.flags.replace('|', ', '))}</td>
          <td>{_badge(f.decision)}</td>
        </tr>"""
        for f in flagged
    )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MSP &amp; VNDLY Executive Report — {html.escape(metrics['as_of'])}</title>
<style>
  :root {{ --bg:#0f172a; --card:#1e293b; --line:#334155; --txt:#e2e8f0; --muted:#94a3b8; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:28px; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--txt); }}
  .wrap {{ max-width:1240px; margin:0 auto; }}
  header {{ display:flex; justify-content:space-between; align-items:flex-end; border-bottom:1px solid var(--line); padding-bottom:16px; margin-bottom:24px; flex-wrap:wrap; gap:12px; }}
  h1 {{ margin:0; font-size:26px; letter-spacing:-0.02em; }}
  .sub {{ color:var(--muted); font-size:14px; margin-top:4px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:14px; margin-bottom:22px; }}
  .kpi {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px; }}
  .kpi .lbl {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:0.06em; }}
  .kpi .val {{ font-size:26px; font-weight:700; margin-top:6px; }}
  .kpi .note {{ color:var(--muted); font-size:12px; margin-top:4px; }}
  .grid2 {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(420px,1fr)); gap:16px; margin-bottom:22px; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:18px; margin-bottom:18px; overflow-x:auto; }}
  h2 {{ margin:0 0 14px; font-size:16px; }}
  .bar-row {{ display:grid; grid-template-columns:180px 1fr 125px; gap:10px; align-items:center; margin-bottom:10px; font-size:13px; }}
  .bar-track {{ height:10px; background:#0b1220; border-radius:999px; overflow:hidden; }}
  .bar-fill {{ height:100%; border-radius:999px; }}
  .bar-val {{ text-align:right; color:var(--muted); font-variant-numeric:tabular-nums; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid var(--line); white-space:nowrap; }}
  th {{ color:var(--muted); font-weight:600; font-size:11px; text-transform:uppercase; letter-spacing:0.05em; }}
  .badge {{ display:inline-block; padding:2px 7px; border-radius:999px; border:1px solid; font-size:11px; font-weight:600; }}
  footer {{ color:var(--muted); font-size:12px; text-align:center; margin-top:20px; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>VMS / MSP Operations Executive Report</h1>
      <div class="sub">Workday VNDLY Automation Demo &bull; Synthetic anonymized dataset &bull; As of {html.escape(metrics['as_of'])}</div>
    </div>
    <div class="sub">Generated by <code>vms-msp-ops-kit</code></div>
  </header>

  <section class="kpis">
    <div class="kpi"><div class="lbl">Active Contractors</div><div class="val">{metrics['active_headcount']}</div><div class="note">${metrics['weekly_spend']:,.0f}/wk run rate</div></div>
    <div class="kpi"><div class="lbl">Annualized Spend</div><div class="val">${metrics['annualized_spend']:,.0f}</div><div class="note">50 working weeks</div></div>
    <div class="kpi"><div class="lbl">Critical / Urgent Expiries</div><div class="val" style="color:#f97316;">{uc['CRITICAL'] + uc['URGENT']}</div><div class="note">{uc['CRITICAL']} critical (&le;7d), {uc['URGENT']} urgent (8-14d)</div></div>
    <div class="kpi"><div class="lbl">Tenure Cap Alerts</div><div class="val" style="color:#ef4444;">{metrics['tenure_counts']['HARD_CAP_24M']}</div><div class="note">{metrics['tenure_counts']['APPROACHING_18M']} approaching 18m</div></div>
    <div class="kpi"><div class="lbl">PO Burn Risks</div><div class="val" style="color:#eab308;">{metrics['po_burn_risk_count']}</div><div class="note">&lt;1 month PO remaining</div></div>
    <div class="kpi"><div class="lbl">Rate-Change Auto-Approve</div><div class="val" style="color:#22c55e;">{metrics['auto_approve_pass_rate_pct']:.1f}%</div><div class="note">{metrics['rate_change_decisions']['AUTO_APPROVE_READY']}/{metrics['rate_change_total']} clean ({metrics['net_annualized_rate_change_impact']:+,.0f}/yr)</div></div>
  </section>

  <section class="grid2">
    <div class="card"><h2>Extension Pipeline by Urgency</h2>{urgency_bars}</div>
    <div class="card"><h2>Annualized Spend by Supplier (HC)</h2>{supplier_bars}</div>
  </section>

  <section class="card">
    <h2>Priority Extension Action Queue (Critical &amp; Urgent)</h2>
    <table>
      <thead><tr><th>ID</th><th>Worker</th><th>Supplier</th><th>End Date</th><th>Urgency</th><th>Tenure</th><th>Status</th><th>PO Risk</th></tr></thead>
      <tbody>{ext_rows}</tbody>
    </table>
  </section>

  <section class="card">
    <h2>Flagged Rate-Change Audit Requests</h2>
    <table>
      <thead><tr><th>Request</th><th>Assignment</th><th>Supplier</th><th>Bill Rate</th><th>Markup</th><th>Annual Impact</th><th>Flags</th><th>Decision</th></tr></thead>
      <tbody>{rc_rows}</tbody>
    </table>
  </section>

  <footer>Zero-dependency Python &bull; Pure anonymized synthetic Workday VNDLY data &bull; MIT License</footer>
</div>
</body>
</html>
"""
    output_path.write_text(doc, encoding="utf-8")
    return output_path


def write_metrics_json(metrics: dict, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return output_path
