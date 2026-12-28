# Changelog

## Unreleased

- `amounts` also changes prices without cents, after a currency sign (`R$ 1.299`) or in JSON (`"price": 1299`). A test
  that passed only because these were left alone will now fail.
- A number such as `10.50` in JSON is kept as the page writes it. A parser that reads it as text was refused with a
  `BaselineError`.
- The report shows wrong results apart when they differ only far from the start. They were counted as one.
- `structure` repeats an element without the text that comes after it, and no longer counts damages that change nothing,
  such as emptying an empty element.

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
