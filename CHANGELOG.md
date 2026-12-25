# Changelog

## 0.1.0

First version.

- Three kinds of damage: `structure`, `amounts` and `json_values`.
- `check`, which returns a report, and the `brokenpage` fixture for pytest, which fails on silent errors.
- `--brokenpage-limit N`, for a quick run.
- `BaselineError` when the undamaged page would prove nothing.
