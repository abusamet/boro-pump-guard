# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2026-12-29

### Added
- Offline boro pump season audit from `plots.csv` + `runs.csv`.
- Three billing modes: season per bigha, hourly, per irrigation.
- DUE/OVERDUE/OVERPAID, NO_WATER_YET, DRY_GAP, MISSED_RUN, PARTIAL_RUN flags.
- Fuel-burn outlier detection against the pump's own median litres/hour.
- Pump economics: diesel/operator/maintenance cost, cost per hour, collection
  rate, season profit.
- EN/BN text report with draft due-messages, JSON and CSV outputs, `--strict`.
- Agent prompts, banner/architecture assets, tests and CI.
