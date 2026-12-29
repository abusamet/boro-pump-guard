# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from boro_pump_guard.cli import main, render_csv, render_json, render_text
from boro_pump_guard.core import Plot, Run, audit, load_plots, load_runs, mask_phone

ROOT = Path(__file__).resolve().parents[1]


def plot(**kw):
    base = dict(plot_id="P1", farmer="Demo", phone="01710000001", area_bigha=2.0,
                crop="boro", billing_mode="season_per_bigha", rate_taka=4500.0,
                advance_taka=0.0, paid_taka=0.0, joined_date=date(2026, 12, 20))
    base.update(kw)
    return Plot(**base)


def run(**kw):
    base = dict(run_id="R1", plot_id="P1", run_date=date(2027, 1, 10), hours=4.0,
                diesel_litres=6.0, diesel_price_taka=115.0, operator_taka=200.0,
                status="completed")
    base.update(kw)
    return Run(**base)


class BillingTests(unittest.TestCase):
    def test_season_per_bigha(self):
        a = audit([plot(advance_taka=3000)], [run()], date(2027, 1, 12))
        self.assertEqual(a.plots[0].billable_taka, 9000)
        self.assertEqual(a.plots[0].due_taka, 6000)
        self.assertIn("DUE", a.plots[0].flags)

    def test_hourly_billing(self):
        a = audit([plot(billing_mode="hourly", rate_taka=220)],
                  [run(hours=5), run(run_id="R2", hours=5, status="partial")],
                  date(2027, 1, 12))
        self.assertEqual(a.plots[0].billable_taka, 2200)
        self.assertIn("PARTIAL_RUN", a.plots[0].flags)

    def test_per_irrigation_missed_not_billed(self):
        a = audit([plot(billing_mode="per_irrigation", rate_taka=900)],
                  [run(), run(run_id="R2", status="missed", hours=0, diesel_litres=0)],
                  date(2027, 1, 12))
        self.assertEqual(a.plots[0].billable_taka, 900)
        self.assertIn("MISSED_RUN", a.plots[0].flags)

    def test_overpaid_flag(self):
        a = audit([plot(billing_mode="per_irrigation", rate_taka=900, advance_taka=1000)],
                  [run()], date(2027, 1, 12))
        self.assertIn("OVERPAID", a.plots[0].flags)
        self.assertEqual(a.total_due_taka, 0)

    def test_overdue_after_season_end(self):
        a = audit([plot()], [run()], date(2027, 4, 5), season_end=date(2027, 3, 31))
        self.assertIn("OVERDUE", a.plots[0].flags)
        self.assertNotIn("DUE", a.plots[0].flags)

    def test_no_water_yet_with_advance(self):
        a = audit([plot(advance_taka=4500)], [], date(2027, 1, 12))
        self.assertIn("NO_WATER_YET", a.plots[0].flags)
        self.assertGreater(a.critical_count, 0)

    def test_dry_gap(self):
        a = audit([plot()], [run(run_date=date(2027, 1, 1))], date(2027, 1, 20), gap_days=12)
        self.assertIn("DRY_GAP", a.plots[0].flags)
        self.assertEqual(a.plots[0].days_since_water, 19)

    def test_no_dry_gap_after_season(self):
        a = audit([plot(paid_taka=9000)], [run(run_date=date(2027, 1, 1))],
                  date(2027, 4, 5), season_end=date(2027, 3, 31))
        self.assertNotIn("DRY_GAP", a.plots[0].flags)


class PumpEconomicsTests(unittest.TestCase):
    def test_diesel_and_profit(self):
        a = audit([plot(paid_taka=9000)], [run()], date(2027, 1, 12),
                  maintenance_taka=1000)
        self.assertEqual(a.diesel_cost_taka, 690)
        self.assertEqual(a.total_cost_taka, 690 + 200 + 1000)
        self.assertEqual(a.profit_taka, 9000 - 1890)
        self.assertEqual(a.collection_rate_pct, 100.0)

    def test_missed_run_costs_excluded(self):
        a = audit([plot()], [run(status="missed")], date(2027, 1, 12))
        self.assertEqual(a.total_hours, 0)
        self.assertEqual(a.diesel_cost_taka, 0)

    def test_fuel_outlier(self):
        runs = [run(run_id=f"R{i}") for i in range(4)]
        runs.append(run(run_id="R9", diesel_litres=20))
        a = audit([plot()], runs, date(2027, 1, 12))
        self.assertEqual(a.fuel_outlier_run_ids, ["R9"])

    def test_orphan_and_duplicates(self):
        a = audit([plot(), plot()], [run(), run(), run(run_id="R7", plot_id="PX")],
                  date(2027, 1, 12))
        self.assertEqual(a.duplicate_plot_ids, ["P1"])
        self.assertEqual(a.duplicate_run_ids, ["R1"])
        self.assertEqual([r.run_id for r in a.orphan_runs], ["R7"])


class IoTests(unittest.TestCase):
    def test_examples_load_and_audit(self):
        plots = load_plots(ROOT / "examples" / "plots.csv")
        runs = load_runs(ROOT / "examples" / "runs.csv")
        a = audit(plots, runs, date(2027, 2, 1), season_end=date(2027, 3, 31),
                  maintenance_taka=8000)
        self.assertEqual(a.total_billable_taka, 30100)
        self.assertEqual(a.total_due_taka, 6200)
        self.assertEqual(a.fuel_outlier_run_ids, ["R06"])

    def test_bad_billing_mode_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "p.csv"
            p.write_text("plot_id,area_bigha,billing_mode\nP1,2,weekly\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_plots(p)

    def test_negative_hours_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "r.csv"
            p.write_text("run_id,plot_id,hours\nR1,P1,-2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_runs(p)

    def test_mask_phone(self):
        self.assertEqual(mask_phone("01710000001"), "017****001")
        self.assertEqual(mask_phone(""), "")

    def test_reports(self):
        a = audit([plot(advance_taka=1000)], [run()], date(2027, 1, 12))
        self.assertIn("Pump economics", render_text(a))
        self.assertIn("পাম্পের হিসাব", render_text(a, "bn"))
        data = json.loads(render_json(a))
        self.assertEqual(data["pump"]["total_due_taka"], 8000)
        self.assertIn("plot_id,farmer", render_csv(a))
        self.assertNotIn("01710000001", render_text(a))

    def test_cli_strict_exit(self):
        code = main([str(ROOT / "examples" / "plots.csv"),
                     str(ROOT / "examples" / "runs.csv"),
                     "--as-of", "2027-02-01", "--strict"])
        self.assertEqual(code, 2)

    def test_cli_missing_file(self):
        self.assertEqual(main(["nope.csv", "nope2.csv"]), 1)


if __name__ == "__main__":
    unittest.main()
