# vms-msp-ops-kit

**Zero-dependency Python automation toolkit for MSP & Workday VNDLY contingent workforce operations.**

Built to eliminate the repetitive spreadsheet triage MSP Program Coordinators and VMS Admins handle daily: tracking expiring contractor assignments, flagging tenure-cap/co-employment risks, auditing supplier rate-change requests, drafting manager decision nudges, and compiling executive spend reports.

> All included datasets are **100% synthetic and anonymized** — zero real worker, supplier, or client data.

---

## Architecture

```mermaid
flowchart LR
    A["Workday VNDLY CSV Exports\n(Active Assignments, Rate Cards,\nRate-Change Requests)"] --> B["vms_ops/models.py\nStrict Schema Validation"]
    B --> C["extension_radar.py\nExpiry Buckets · Tenure Caps\nPO Burn · Fatigue"]
    B --> D["rate_change_auditor.py\nRate Card · Markup · Retro Date\nNegative Margin · PO Headroom"]
    C --> E["msp_report_builder.py\nKPI Aggregator & HTML Report"]
    D --> E
    C --> F["extension_action_queue.csv\nmanager_nudges.json"]
    D --> G["rate_change_audit.csv"]
    E --> H["msp_metrics.json\nmsp_executive_report.html"]
```

---

## Core Modules

| Module | What It Automates | Key Outputs |
| --- | --- | --- |
| **`vms_ops/extension_radar.py`** | Buckets active assignments into `CRITICAL (<=7d)`, `URGENT (8-14d)`, `UPCOMING (15-30d)`, `PLANNING (31-60d)`, `HEALTHY (>60d)`. Flags `APPROACHING_18M` & `HARD_CAP_24M` tenure guardrails, extension fatigue (`3+` extensions), and `<1 month` PO burn risk. Groups unapproved reminders per hiring manager. | `output/extension_action_queue.csv`, `output/manager_nudges.json` |
| **`vms_ops/rate_change_auditor.py`** | Validates proposed bill/pay rates against supplier rate cards and markup caps, catches retroactive effective dates, PO shortfalls, and negative/zero margins, calculates weekly & 50-week annualized cost impact, and assigns `AUTO_APPROVE_READY`, `ESCALATE_TO_MSP_LEAD`, or `REJECT_COMPLIANCE`. | `output/rate_change_audit.csv` |
| **`vms_ops/msp_report_builder.py`** | Computes executive KPIs (active headcount, weekly/annualized spend, supplier spend breakdown, auto-approve pass rate, net annualized rate-change impact) and renders a standalone dark-mode HTML dashboard with pure-CSS charts — zero external CDN or JS dependencies. | `output/msp_metrics.json`, `output/msp_executive_report.html` |
| **`vms_ops/generate_sample_data.py`** | Generates deterministic, anonymized Workday VNDLY-style CSV exports (`45` active contractors, `30` supplier rate-card rows, `18` rate-change requests) so anyone can clone and test immediately. | `data/*.csv` |

---

## Quickstart (Zero Installs Required)

Requires **Python 3.10+** (standard library only — no `pip install` needed).

```bash
git clone https://github.com/redwolf03/vms-msp-ops-kit.git
cd vms-msp-ops-kit
python run_pipeline.py --as-of 2026-12-24
```

Then open **`output/msp_executive_report.html`** in any browser to view the interactive executive dashboard.

### Sample Output

```text
================================================================
VMS / MSP Ops Automation Summary  (as of 2026-12-24)
================================================================
Active contractors        : 45
Weekly / Annualized spend : $168,953.10 / $8,447,655.00
Expiry buckets            : CRITICAL=5  URGENT=6  UPCOMING=8  PLANNING=9  HEALTHY=17
Tenure guardrails         : HARD_CAP_24M=6  APPROACHING_18M=7
PO burn / Ext. fatigue    : PO_RISK=7  FATIGUE(3+)=13
Rate changes (18)         : AUTO_APPROVE=7  ESCALATE=10  REJECT=1
Net annualized RC impact  : $+181,087.50
----------------------------------------------------------------
Wrote: output\extension_action_queue.csv
Wrote: output\manager_nudges.json
Wrote: output\rate_change_audit.csv
Wrote: output\msp_metrics.json
Wrote: output\msp_executive_report.html
================================================================
```

### CLI Options

```text
--as-of YYYY-MM-DD    Reference date for urgency, tenure, and retroactive checks (default: 2026-12-24)
--data-dir PATH       Directory with VNDLY CSV exports (default: data/)
--output-dir PATH     Output directory for CSV/JSON/HTML artifacts (default: output/)
--regenerate-sample   Regenerate synthetic sample CSVs before running
```

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

CI runs automatically via **GitHub Actions** (`.github/workflows/ci.yml`) on every push and pull request to `main`.

---

## Project Layout

```text
vms-msp-ops-kit/
├── .github/workflows/ci.yml       # Automated test + smoke pipeline
├── data/                          # Anonymized synthetic VNDLY exports
│   ├── supplier_rate_cards.csv
│   ├── vndly_active_assignments.csv
│   └── vndly_rate_change_requests.csv
├── tests/
│   └── test_vms_ops.py            # Unit & end-to-end tests
├── vms_ops/
│   ├── __init__.py
│   ├── models.py                  # Dataclasses & strict CSV loaders
│   ├── generate_sample_data.py    # Deterministic sample generator
│   ├── extension_radar.py         # Expiry, tenure, fatigue & manager nudges
│   ├── rate_change_auditor.py     # Compliance & spend impact auditor
│   └── msp_report_builder.py      # KPI JSON + standalone HTML report
├── run_pipeline.py                # Single CLI entrypoint
├── LICENSE                        # MIT License
└── README.md
```

---

## Extending to Real Workday VNDLY Exports

Export your scheduled reports from **Workday VNDLY** (Active Assignments, Rate Cards, Rate Change Requests) and map the column headers listed in `vms_ops/models.py` (or adjust the loader dictionary). No changes to the audit or reporting logic are required.

---

## License

MIT — see [LICENSE](LICENSE).
