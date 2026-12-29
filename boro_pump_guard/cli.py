# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
"""Command-line interface: text (EN/BN), JSON and CSV reports."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from datetime import date
from typing import List, Optional

from .core import Audit, audit, load_plots, load_runs, mask_phone

FLAG_LABELS = {
    "DUE": ("payment due", "টাকা বাকি"),
    "OVERDUE": ("overdue after season end", "মৌসুম শেষে বকেয়া"),
    "OVERPAID": ("paid more than billable", "বিলের বেশি দেওয়া হয়েছে"),
    "NO_WATER_YET": ("advance/season plot with no water delivered", "অগ্রিম/মৌসুমি প্লটে পানি পৌঁছায়নি"),
    "DRY_GAP": ("too many days since last irrigation", "শেষ সেচের পর অনেক দিন"),
    "MISSED_RUN": ("a scheduled run was missed", "নির্ধারিত সেচ মিস হয়েছে"),
    "PARTIAL_RUN": ("a run was only partial", "আংশিক সেচ হয়েছে"),
    "DUPLICATE_PLOT": ("duplicate plot_id", "একই plot_id দুইবার"),
}


def _money(v: float) -> str:
    return f"Tk {v:,.0f}" if abs(v - round(v)) < 0.005 else f"Tk {v:,.2f}"


def render_text(a: Audit, lang: str = "en") -> str:
    bn = lang == "bn"
    lines: List[str] = []
    lines.append("বোরো পাম্প গার্ড — মৌসুম অডিট" if bn else "Boro Pump Guard — season audit")
    lines.append(f"{'তারিখ' if bn else 'As of'}: {a.as_of.isoformat()}")
    lines.append("")
    for pr in sorted(a.plots, key=lambda x: x.plot.plot_id):
        p = pr.plot
        head = f"{p.plot_id}  {p.farmer}"
        if p.phone:
            head += f"  {mask_phone(p.phone)}"
        lines.append(head)
        lines.append(
            f"  {p.area_bigha:g} bigha · {p.crop or '-'} · {p.billing_mode} @ {_money(p.rate_taka)}"
        )
        lines.append(
            f"  runs {pr.completed}+{pr.partial} partial/{pr.missed} missed · "
            f"{pr.hours:g} h ({pr.hours_per_bigha:.1f} h/bigha)"
            + (f" · last water {pr.last_run.isoformat()}" if pr.last_run else " · no water yet")
        )
        lines.append(
            f"  billable {_money(pr.billable_taka)} · collected {_money(pr.collected_taka)}"
            f" · due {_money(max(pr.due_taka, 0.0))}"
        )
        for flag in pr.flags:
            label = FLAG_LABELS.get(flag, (flag, flag))[1 if bn else 0]
            lines.append(f"  ! {flag}: {label}")
    lines.append("")
    lines.append("পাম্পের হিসাব" if bn else "Pump economics")
    lines.append(f"  plots {len(a.plots)} · area {a.total_area_bigha:g} bigha · hours {a.total_hours:g}")
    lines.append(
        f"  diesel {a.total_diesel_litres:g} L ({a.litres_per_hour:.2f} L/h) = {_money(a.diesel_cost_taka)}"
    )
    lines.append(f"  operator {_money(a.operator_cost_taka)} · maintenance {_money(a.maintenance_taka)}")
    lines.append(f"  total cost {_money(a.total_cost_taka)} · cost/hour {_money(a.cost_per_hour_taka)}")
    lines.append(
        f"  billable {_money(a.total_billable_taka)} · collected {_money(a.total_collected_taka)}"
        f" ({a.collection_rate_pct:.1f}%) · due {_money(a.total_due_taka)}"
    )
    lines.append(f"  season profit on billable: {_money(a.profit_taka)}")
    if a.orphan_runs:
        lines.append(f"  ! UNKNOWN_PLOT_RUN: {', '.join(r.run_id for r in a.orphan_runs)}")
    if a.duplicate_run_ids:
        lines.append(f"  ! DUPLICATE_RUN: {', '.join(a.duplicate_run_ids)}")
    if a.fuel_outlier_run_ids:
        lines.append(f"  ! FUEL_OUTLIER runs: {', '.join(a.fuel_outlier_run_ids)}")
    lines.append("")
    lines.append(
        "খসড়া বার্তা (নিজে যাচাই করে পাঠান):" if bn else "Draft messages (check before sending):"
    )
    for pr in a.plots:
        if pr.due_taka > 0.005:
            if bn:
                lines.append(
                    f"  {pr.plot.farmer}: আসসালামু আলাইকুম, সেচের বাবদ {_money(pr.due_taka)} বাকি আছে।"
                    " সুবিধামতো পরিশোধ করলে উপকৃত হব।"
                )
            else:
                lines.append(
                    f"  {pr.plot.farmer}: Assalamu alaikum, {_money(pr.due_taka)} is due for"
                    " irrigation this season. Please pay when convenient."
                )
    return "\n".join(lines) + "\n"


def render_json(a: Audit) -> str:
    data = {
        "as_of": a.as_of.isoformat(),
        "season_end": a.season_end.isoformat() if a.season_end else None,
        "plots": [
            {
                "plot_id": pr.plot.plot_id,
                "farmer": pr.plot.farmer,
                "phone_masked": mask_phone(pr.plot.phone),
                "area_bigha": pr.plot.area_bigha,
                "billing_mode": pr.plot.billing_mode,
                "hours": pr.hours,
                "billable_taka": round(pr.billable_taka, 2),
                "collected_taka": round(pr.collected_taka, 2),
                "due_taka": round(max(pr.due_taka, 0.0), 2),
                "last_run": pr.last_run.isoformat() if pr.last_run else None,
                "flags": pr.flags,
            }
            for pr in a.plots
        ],
        "pump": {
            "total_hours": a.total_hours,
            "total_diesel_litres": a.total_diesel_litres,
            "litres_per_hour": round(a.litres_per_hour, 3),
            "diesel_cost_taka": a.diesel_cost_taka,
            "operator_cost_taka": a.operator_cost_taka,
            "maintenance_taka": a.maintenance_taka,
            "total_cost_taka": round(a.total_cost_taka, 2),
            "cost_per_hour_taka": round(a.cost_per_hour_taka, 2),
            "total_billable_taka": a.total_billable_taka,
            "total_collected_taka": a.total_collected_taka,
            "total_due_taka": a.total_due_taka,
            "collection_rate_pct": round(a.collection_rate_pct, 1),
            "profit_taka": round(a.profit_taka, 2),
        },
        "orphan_run_ids": [r.run_id for r in a.orphan_runs],
        "duplicate_plot_ids": a.duplicate_plot_ids,
        "duplicate_run_ids": a.duplicate_run_ids,
        "fuel_outlier_run_ids": a.fuel_outlier_run_ids,
        "critical_count": a.critical_count,
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def render_csv(a: Audit) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        ["plot_id", "farmer", "area_bigha", "billing_mode", "hours",
         "billable_taka", "collected_taka", "due_taka", "last_run", "flags"]
    )
    for pr in a.plots:
        w.writerow(
            [pr.plot.plot_id, pr.plot.farmer, pr.plot.area_bigha, pr.plot.billing_mode,
             pr.hours, round(pr.billable_taka, 2), round(pr.collected_taka, 2),
             round(max(pr.due_taka, 0.0), 2),
             pr.last_run.isoformat() if pr.last_run else "", ";".join(pr.flags)]
        )
    return buf.getvalue()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="boro-pump-guard",
        description="Audit a boro irrigation pump season from plot and run CSVs.",
    )
    parser.add_argument("plots_csv")
    parser.add_argument("runs_csv")
    parser.add_argument("--as-of", default=date.today().isoformat(),
                        help="audit date YYYY-MM-DD (default: today)")
    parser.add_argument("--season-end", default=None,
                        help="season end YYYY-MM-DD; dues after it are OVERDUE")
    parser.add_argument("--gap-days", type=int, default=12,
                        help="flag DRY_GAP after this many days without water (default 12)")
    parser.add_argument("--maintenance-taka", type=float, default=0.0,
                        help="season maintenance/repair cost in taka")
    parser.add_argument("--lang", choices=["en", "bn"], default="en")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    parser.add_argument("--csv", metavar="PATH", help="also write per-plot CSV summary to PATH")
    parser.add_argument("--strict", action="store_true",
                        help="exit 2 if any critical flag is present")
    args = parser.parse_args(argv)

    try:
        result = audit(
            load_plots(args.plots_csv),
            load_runs(args.runs_csv),
            as_of=date.fromisoformat(args.as_of),
            season_end=date.fromisoformat(args.season_end) if args.season_end else None,
            gap_days=args.gap_days,
            maintenance_taka=args.maintenance_taka,
        )
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(render_json(result) if args.json else render_text(result, args.lang), end="")
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            fh.write(render_csv(result))
    if args.strict and result.critical_count > 0:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
