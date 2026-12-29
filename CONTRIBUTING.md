# Contributing

Thanks for helping boro-pump-guard. Author and maintainer: Abu Samet Ibna Haque.

## Ground rules
- Keep the tool offline and standard-library-only unless a change truly needs
  a dependency; discuss it in an issue first.
- Sample data must be obviously fictional. Never commit real farmer names,
  phone numbers, or payment records.
- Every behaviour change needs a test in `tests/`.

## Development
```bash
python3 -m unittest discover -s tests -v
python3 -m boro_pump_guard examples/plots.csv examples/runs.csv --as-of 2027-02-01
```

## Pull requests
- One focused change per PR; describe the operator problem it solves.
- CI (compile + tests on Python 3.9/3.11/3.12) must pass.
