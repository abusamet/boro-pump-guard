# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
"""Offline boro irrigation-pump season audit for Bangladesh.

A shallow-tubewell / low-lift pump owner typically serves dozens of small
plots in one boro season, billing some farmers per bigha for the season,
some per hour, and some per irrigation. Diesel is the dominant cost and
its price moves mid-season. This module reconciles a plot list against a
pump-run log: what each farmer owes, who paid an advance but got no
water, whose field has gone dry too long, which runs burned abnormal
fuel, and whether the season actually made money.

Everything is computed from the operator's own CSV records. No rates,
prices, or agronomic advice are hard-coded as facts; thresholds are
configurable and every taka figure comes from the input files.
"""

from __future__ import annotations

import csv
import statistics
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

BILLING_MODES = ("season_per_bigha", "hourly", "per_irrigation")
RUN_STATUSES = ("completed", "partial", "missed")

CRITICAL_FLAGS = {
    "OVERDUE",
    "NO_WATER_YET",
    "UNKNOWN_PLOT_RUN",
    "DUPLICATE_PLOT",
    "DUPLICATE_RUN",
    "OVERPAID",
}


def _f(row: dict, key: str, default: float = 0.0) -> float:
    raw = (row.get(key) or "").strip()
    if raw == "":
        return default
    return float(raw.replace(",", ""))


def _d(raw: str) -> Optional[date]:
    raw = (raw or "").strip()
    if not raw:
        return None
    return date.fromisoformat(raw)


def mask_phone(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) < 7:
        return "***" if digits else ""
    return digits[:3] + "****" + digits[-3:]


@dataclass
class Plot:
    plot_id: str
    farmer: str
    phone: str
    area_bigha: float
    crop: str
    billing_mode: str
    rate_taka: float
    advance_taka: float
    paid_taka: float
    joined_date: Optional[date]


@dataclass
class Run:
    run_id: str
    plot_id: str
    run_date: Optional[date]
    hours: float
    diesel_litres: float
    diesel_price_taka: float
    operator_taka: float
    status: str


@dataclass
class PlotResult:
    plot: Plot
    runs: int = 0
    completed: int = 0
    partial: int = 0
    missed: int = 0
    hours: float = 0.0
    billable_taka: float = 0.0
    collected_taka: float = 0.0
    due_taka: float = 0.0
    last_run: Optional[date] = None
    days_since_water: Optional[int] = None
    flags: List[str] = field(default_factory=list)

    @property
    def hours_per_bigha(self) -> float:
        if self.plot.area_bigha <= 0:
            return 0.0
        return self.hours / self.plot.area_bigha


@dataclass
class Audit:
    as_of: date
    season_end: Optional[date]
    gap_days: int
    plots: List[PlotResult]
    orphan_runs: List[Run]
    duplicate_plot_ids: List[str]
    duplicate_run_ids: List[str]
    fuel_outlier_run_ids: List[str]
    total_hours: float
    total_diesel_litres: float
    diesel_cost_taka: float
    operator_cost_taka: float
    maintenance_taka: float
    total_billable_taka: float
    total_collected_taka: float
    total_due_taka: float
    total_area_bigha: float

    @property
    def total_cost_taka(self) -> float:
        return self.diesel_cost_taka + self.operator_cost_taka + self.maintenance_taka

    @property
    def profit_taka(self) -> float:
        return self.total_billable_taka - self.total_cost_taka

    @property
    def collection_rate_pct(self) -> float:
        if self.total_billable_taka <= 0:
            return 0.0
        return 100.0 * self.total_collected_taka / self.total_billable_taka

    @property
    def cost_per_hour_taka(self) -> float:
        if self.total_hours <= 0:
            return 0.0
        return self.total_cost_taka / self.total_hours

    @property
    def break_even_hourly_taka(self) -> float:
        """Hourly rate that would exactly cover season cost at actual hours."""
        return self.cost_per_hour_taka

    @property
    def litres_per_hour(self) -> float:
        if self.total_hours <= 0:
            return 0.0
        return self.total_diesel_litres / self.total_hours

    @property
    def critical_count(self) -> int:
        n = len(self.orphan_runs) + len(self.duplicate_plot_ids) + len(self.duplicate_run_ids)
        for pr in self.plots:
            n += sum(1 for f in pr.flags if f in CRITICAL_FLAGS)
        return n


def load_plots(path: str | Path) -> List[Plot]:
    plots: List[Plot] = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            plot_id = (row.get("plot_id") or "").strip()
            if not plot_id:
                continue
            mode = (row.get("billing_mode") or "season_per_bigha").strip().lower()
            if mode not in BILLING_MODES:
                raise ValueError(f"plot {plot_id}: unknown billing_mode {mode!r}")
            area = _f(row, "area_bigha")
            if area <= 0:
                raise ValueError(f"plot {plot_id}: area_bigha must be positive")
            plots.append(
                Plot(
                    plot_id=plot_id,
                    farmer=(row.get("farmer") or "").strip(),
                    phone=(row.get("phone") or "").strip(),
                    area_bigha=area,
                    crop=(row.get("crop") or "").strip(),
                    billing_mode=mode,
                    rate_taka=_f(row, "rate_taka"),
                    advance_taka=_f(row, "advance_taka"),
                    paid_taka=_f(row, "paid_taka"),
                    joined_date=_d(row.get("joined_date") or ""),
                )
            )
    return plots


def load_runs(path: str | Path) -> List[Run]:
    runs: List[Run] = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            run_id = (row.get("run_id") or "").strip()
            if not run_id:
                continue
            status = (row.get("status") or "completed").strip().lower()
            if status not in RUN_STATUSES:
                raise ValueError(f"run {run_id}: unknown status {status!r}")
            hours = _f(row, "hours")
            litres = _f(row, "diesel_litres")
            if hours < 0 or litres < 0:
                raise ValueError(f"run {run_id}: hours/diesel_litres cannot be negative")
            runs.append(
                Run(
                    run_id=run_id,
                    plot_id=(row.get("plot_id") or "").strip(),
                    run_date=_d(row.get("run_date") or ""),
                    hours=hours,
                    diesel_litres=litres,
                    diesel_price_taka=_f(row, "diesel_price_taka"),
                    operator_taka=_f(row, "operator_taka"),
                    status=status,
                )
            )
    return runs


def audit(
    plots: List[Plot],
    runs: List[Run],
    as_of: date,
    season_end: Optional[date] = None,
    gap_days: int = 12,
    maintenance_taka: float = 0.0,
    fuel_outlier_factor: float = 1.5,
) -> Audit:
    seen_plots: Dict[str, int] = {}
    for p in plots:
        seen_plots[p.plot_id] = seen_plots.get(p.plot_id, 0) + 1
    duplicate_plot_ids = sorted(k for k, v in seen_plots.items() if v > 1)

    seen_runs: Dict[str, int] = {}
    for r in runs:
        seen_runs[r.run_id] = seen_runs.get(r.run_id, 0) + 1
    duplicate_run_ids = sorted(k for k, v in seen_runs.items() if v > 1)

    by_id: Dict[str, PlotResult] = {}
    results: List[PlotResult] = []
    for p in plots:
        pr = PlotResult(plot=p)
        if p.plot_id in duplicate_plot_ids:
            pr.flags.append("DUPLICATE_PLOT")
        results.append(pr)
        by_id.setdefault(p.plot_id, pr)

    orphan_runs: List[Run] = []
    total_hours = 0.0
    total_litres = 0.0
    diesel_cost = 0.0
    operator_cost = 0.0
    burn_rates: List[float] = []

    for r in runs:
        if r.status != "missed":
            total_hours += r.hours
            total_litres += r.diesel_litres
            diesel_cost += r.diesel_litres * r.diesel_price_taka
            operator_cost += r.operator_taka
            if r.hours > 0 and r.diesel_litres > 0:
                burn_rates.append(r.diesel_litres / r.hours)
        pr = by_id.get(r.plot_id)
        if pr is None:
            orphan_runs.append(r)
            continue
        pr.runs += 1
        if r.status == "completed":
            pr.completed += 1
        elif r.status == "partial":
            pr.partial += 1
        else:
            pr.missed += 1
        if r.status != "missed":
            pr.hours += r.hours
            if r.run_date and (pr.last_run is None or r.run_date > pr.last_run):
                pr.last_run = r.run_date

    # Fuel-burn outliers versus the pump's own median litres/hour.
    fuel_outliers: List[str] = []
    if len(burn_rates) >= 4:
        median_burn = statistics.median(burn_rates)
        if median_burn > 0:
            for r in runs:
                if r.status != "missed" and r.hours > 0 and r.diesel_litres > 0:
                    if r.diesel_litres / r.hours > fuel_outlier_factor * median_burn:
                        fuel_outliers.append(r.run_id)

    season_over = season_end is not None and as_of > season_end

    for pr in results:
        p = pr.plot
        if p.billing_mode == "season_per_bigha":
            pr.billable_taka = p.area_bigha * p.rate_taka
        elif p.billing_mode == "hourly":
            pr.billable_taka = pr.hours * p.rate_taka
        else:  # per_irrigation: partial still delivered water, so it bills
            pr.billable_taka = (pr.completed + pr.partial) * p.rate_taka
        pr.collected_taka = p.advance_taka + p.paid_taka
        pr.due_taka = pr.billable_taka - pr.collected_taka

        if pr.due_taka < -0.005:
            pr.flags.append("OVERPAID")
        if pr.completed + pr.partial == 0:
            if p.advance_taka > 0 or p.billing_mode == "season_per_bigha":
                pr.flags.append("NO_WATER_YET")
        if pr.missed > 0:
            pr.flags.append("MISSED_RUN")
        if pr.partial > 0:
            pr.flags.append("PARTIAL_RUN")
        if pr.last_run is not None:
            pr.days_since_water = (as_of - pr.last_run).days
            if not season_over and pr.days_since_water > gap_days:
                pr.flags.append("DRY_GAP")
        elif p.joined_date is not None and not season_over:
            pr.days_since_water = (as_of - p.joined_date).days
            if pr.days_since_water > gap_days and "NO_WATER_YET" not in pr.flags:
                pr.flags.append("DRY_GAP")
        if pr.due_taka > 0.005:
            pr.flags.append("OVERDUE" if season_over else "DUE")
        pr.flags = sorted(set(pr.flags))

    return Audit(
        as_of=as_of,
        season_end=season_end,
        gap_days=gap_days,
        plots=results,
        orphan_runs=orphan_runs,
        duplicate_plot_ids=duplicate_plot_ids,
        duplicate_run_ids=duplicate_run_ids,
        fuel_outlier_run_ids=sorted(fuel_outliers),
        total_hours=round(total_hours, 2),
        total_diesel_litres=round(total_litres, 2),
        diesel_cost_taka=round(diesel_cost, 2),
        operator_cost_taka=round(operator_cost, 2),
        maintenance_taka=maintenance_taka,
        total_billable_taka=round(sum(pr.billable_taka for pr in results), 2),
        total_collected_taka=round(sum(pr.collected_taka for pr in results), 2),
        total_due_taka=round(sum(max(pr.due_taka, 0.0) for pr in results), 2),
        total_area_bigha=round(sum(pr.plot.area_bigha for pr in results), 2),
    )
