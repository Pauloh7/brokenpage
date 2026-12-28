# Changelog

## 0.1.1

Fixed, all cases where a careless parser could be approved or its errors counted as refusals:

- A parser that returns the same list or dict every time, filled again, always passed.
- A parser, or `facts`, whose result does not depend on the page passed. It is now a `BaselineError`.
- An exception in `facts` counted as a refusal by the parser. With the default `refuse`, it is now a silent error.
- `limit` could try only one kind of damage, when the number of damages was a multiple of it.

A test that passed only for one of these reasons will now fail.

## 0.1.0

First version.

- Three kinds of damage: `structure`, `amounts` and `json_values`.
- `check`, which returns a report, and the `brokenpage` fixture for pytest, which fails on silent errors.
- `--brokenpage-limit N`, for a quick run.
- `BaselineError` when the undamaged page would prove nothing.
