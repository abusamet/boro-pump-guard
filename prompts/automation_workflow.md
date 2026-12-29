# Automation workflow — weekly pump-season check

Run once a week during boro season (and once at season end). No network or
API keys are needed; `.env.example` documents the optional defaults.

## Steps

1. Export/refresh `plots.csv` and `runs.csv` from the khata or sheet. Keep one
   row per plot and one row per pump run; use `partial`/`missed` honestly.
2. Run the audit:
   `python3 -m boro_pump_guard plots.csv runs.csv --as-of <today> --season-end <season end> --maintenance-taka <season maintenance> --csv summary.csv`
3. Act on flags in order:
   - `NO_WATER_YET` / `DRY_GAP`: schedule water before anything else.
   - `OVERDUE` / `DUE`: send the drafted due-message yourself, or record the
     payment in `paid_taka` when it arrives.
   - `FUEL_OUTLIER`: check that run's log entry, the pump, and the diesel
     measure before assuming loss.
   - Duplicates / unknown-plot runs: fix the CSV, never delete history rows
     without noting why.
4. Save the JSON report with the date (`--json > reports/<date>.json`) so the
   season can be compared week to week.
5. In scripts or CI, add `--strict` so unresolved critical flags fail loudly.

## Guardrails

- Sample/demo data must stay fictional; real farmer data never goes into a
  public repository.
- The tool drafts messages; a human always sends them.
