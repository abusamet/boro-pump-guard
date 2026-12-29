<p align="center"><img src="assets/banner.svg" alt="boro-pump-guard banner" width="100%"></p>

<h1 align="center">boro-pump-guard</h1>

<p align="center"><strong>Every bigha watered. Every taka accounted.</strong></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT"></a>
  <a href="https://github.com/abusamet/boro-pump-guard/actions/workflows/ci.yml"><img src="https://github.com/abusamet/boro-pump-guard/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/version-0.1.0-blue.svg" alt="Version 0.1.0">
  <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB.svg" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs Welcome">
</p>

An offline season audit for a Bangladesh boro irrigation-pump operator — the
shallow-tubewell or low-lift pump owner who waters dozens of small plots in one
season. It reconciles your plot list against your pump-run log and answers, in
English or Bangla: who owes what, who paid an advance but got no water, whose
field has gone dry too long, which runs burned abnormal diesel, and whether the
season actually made money after fuel, operator and maintenance.

## Why this exists

One pump commonly serves the same village three different ways at once: some
farmers pay a fixed rate per bigha for the season, some pay per hour, some pay
per irrigation. Advances come in cash, diesel prices move mid-season, a run is
missed or cut short, and by harvest nobody agrees on the khata. Generic farm
apps assume one billing model and a smartphone per farmer; a spreadsheet cannot
flag a dry gap or a fuel-burn outlier. This tool reads the two CSVs you already
keep (or can export from a sheet) and does that reconciliation deterministically
— no account, no network, no invented rates. Every taka figure comes from your
own records.

## Key features

- **Three billing modes in one season**: `season_per_bigha`, `hourly`, and
  `per_irrigation` (partial runs bill, missed runs do not).
- **Dues that age honestly**: `DUE` during the season becomes `OVERDUE` after
  your `--season-end`; `OVERPAID` when collections exceed the billable amount.
- **Water-delivery flags**: `NO_WATER_YET` (advance or season plot with zero
  delivered runs), `DRY_GAP` (more than `--gap-days`, default 12, since last
  water), `MISSED_RUN`, `PARTIAL_RUN`.
- **Fuel accountability**: total litres, litres/hour, diesel cost at the price
  recorded on each run, and `FUEL_OUTLIER` runs burning over 1.5× your pump's
  own median litres/hour.
- **Pump economics**: total cost (diesel + operator + `--maintenance-taka`),
  cost per hour, billable vs collected, collection rate, season profit.
- **Data hygiene**: duplicate plot/run IDs and runs pointing at unknown plots
  are reported, never silently merged. Phone numbers are masked in reports.
- **EN/BN text report** with polite draft due-messages you check and send
  yourself, plus `--json` and `--csv` outputs and a `--strict` exit code for
  scripts and AI agents.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="Architecture: plots.csv and runs.csv into the audit engine, out to EN/BN, JSON and CSV reports" width="100%"></p>

`plots.csv` (who, how much land, which billing mode, advance/paid) and
`runs.csv` (each pump run: hours, diesel, price, status) feed a pure-Python,
standard-library-only audit engine (`boro_pump_guard/core.py`). The CLI
(`boro_pump_guard/cli.py`) renders the same result as text, JSON or CSV.
Nothing leaves the machine.

## Quick start

Requires Python 3.9+. No dependencies, nothing to install from a package index.

```bash
git clone https://github.com/abusamet/boro-pump-guard.git
cd boro-pump-guard
python3 -m boro_pump_guard examples/plots.csv examples/runs.csv \
  --as-of 2027-02-01 --season-end 2027-03-31 --maintenance-taka 8000
```

Expected output (abridged, verified against the bundled examples):

```text
Boro Pump Guard — season audit
As of: 2027-02-01

P01  Demo Farmer One  017****001
  3 bigha · boro · season_per_bigha @ Tk 4,500
  runs 2+0 partial/0 missed · 12 h (4.0 h/bigha) · last water 2027-01-16
  billable Tk 13,500 · collected Tk 13,500 · due Tk 0
  ! DRY_GAP: too many days since last irrigation
...
Pump economics
  plots 5 · area 9.5 bigha · hours 33
  diesel 57 L (1.73 L/h) = Tk 6,585
  total cost Tk 16,235 · cost/hour Tk 491.97
  billable Tk 30,100 · collected Tk 24,000 (79.7%) · due Tk 6,200
  season profit on billable: Tk 13,865
  ! FUEL_OUTLIER runs: R06
```

Bangla report, JSON, CSV summary and strict mode:

```bash
python3 -m boro_pump_guard examples/plots.csv examples/runs.csv --as-of 2027-02-01 --lang bn
python3 -m boro_pump_guard examples/plots.csv examples/runs.csv --as-of 2027-02-01 --json
python3 -m boro_pump_guard examples/plots.csv examples/runs.csv --as-of 2027-02-01 --csv summary.csv --strict
```

### Input format

`plots.csv` columns: `plot_id, farmer, phone, area_bigha, crop, billing_mode,
rate_taka, advance_taka, paid_taka, joined_date`.
`runs.csv` columns: `run_id, plot_id, run_date, hours, diesel_litres,
diesel_price_taka, operator_taka, status` where status is `completed`,
`partial` or `missed`. See `examples/` for fictional demo data.

Run the tests:

```bash
python3 -m unittest discover -s tests -v
```

## Agentic prompts & automation

Ready-to-use prompts for AI assistants live in [`prompts/`](prompts/):

- [`prompts/system_agent.md`](prompts/system_agent.md) — a system prompt that
  turns an assistant into a careful pump-season auditor: it must run this tool
  for every number, never invent a rate or a due, mask phone numbers, and only
  draft messages for the operator to send.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) — a weekly
  workflow: export the two CSVs, run the audit, review `DRY_GAP`/`NO_WATER_YET`
  first, then dues, then fuel outliers, and log decisions.

## Roadmap

- Electric-pump mode (kWh instead of diesel litres) behind the same reports.
- Rotation queue suggestion ordered by dry-gap severity.
- Season-over-season comparison from two JSON reports.
- Optional Bangla-digit CSV input.

## Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
Please keep sample data obviously fictional and never commit real farmer names,
phone numbers or payment records.

## Limitations

- This is a reconciliation tool, not agronomic advice: `--gap-days` is your
  threshold, not a watering recommendation for any crop or soil.
- It trusts your CSVs. A run that was never logged cannot be flagged.
- Profit is computed on billable amounts; uncollected dues are shown separately
  so you can judge cash reality yourself.
- Not published on PyPI; run it from a clone as shown above.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Abu Samet Ibna Haque.
