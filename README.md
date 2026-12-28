# brokenpage

[![PyPI](https://img.shields.io/pypi/v/brokenpage)](https://pypi.org/project/brokenpage/)
[![CI](https://github.com/Pauloh7/brokenpage/actions/workflows/ci.yml/badge.svg)](https://github.com/Pauloh7/brokenpage/actions/workflows/ci.yml)

*[Leia em português](https://github.com/Pauloh7/brokenpage/blob/main/README.pt-BR.md)*

**Your scraper passes its tests. Would it notice if the page changed?**

A scraper that crashes is easy to fix. The expensive one keeps running and returns the wrong price, or one row less.
`brokenpage` takes a page you saved and your parser, damages the page in every small way it knows, one at a time, and
reports each damage that gave **wrong data and no error**.

## Example

[`examples/fines.py`](https://github.com/Pauloh7/brokenpage/blob/main/examples/fines.py) has two readers of the same page. Both pass an ordinary test.

```python
def test_careless(brokenpage):
    brokenpage(careless, PAGE)
```

```
careless: 60 damaged pages, 0 refused, 28 read as before, 32 silent errors

[structure] remove <tr.fine> at /html/body/table/tr[1]
    expected: {'A1': '10.00'}
    got:      {}
    and 3 more with this result

[structure] remove <td.value> at /html/body/table/tr[1]/td[2]
    expected: {'A1': '10.00'}
    got:      {'A1': None}
    and 3 more with this result
```

*(2 of the 11 wrong results it lists.)* The other reader compares what it read with the number of fines and the total
that the page announces, and raises an exception when they do not match:

```
careful: 60 damaged pages, 43 refused, 17 read as before, 0 silent errors
```

## Use

Python 3.11 or later.

```bash
pip install brokenpage
```

With pytest, use the `brokenpage` fixture. The test fails if there is any silent error, and the counts are printed at
the end of the run.

```python
def test_reader(brokenpage):
    page = Path("tests/pages/product.html").read_text("utf-8")
    brokenpage(read_product, page, refuse=LayoutChanged)
```

Without pytest, `check` takes the same arguments and returns a report:

```python
from brokenpage import check

report = check(read_product, page, refuse=LayoutChanged)
print(report)
```

| Argument | What it is for |
|---|---|
| `refuse` | What your parser raises when it does not trust the page. Any other exception goes through, so a crash is not taken for a careful refusal. The default accepts any exception. |
| `facts` | Turns the result into what must not change, for example to ignore the order or a timestamp. An exception in it is a silent error, unless you set `refuse`. |
| `accept` | Returns `True` for a silent error you know and accept. It is counted apart, not hidden. |
| `empty_ok` | For a page that says there are no results. |
| `limit` | At most this many pages for each kind of damage, spread over all of them. The report says how many were left out. |
| `damages` | Which damages to use. Add your own function, which yields `(label, damaged page)`; the page can be a function that makes it. |

`pytest --brokenpage-limit 200` sets the limit for a quick run.

## What it does to the page

- **`structure`**: each element is removed, emptied, renamed, repeated, or has its class or attributes changed.
- **`amounts`**: each amount, such as `1.234,56`, `1,234.56`, `R$ 1.299` or `"price": 1299`, is changed alone. A whole
  number needs a currency sign or a name such as `price` before it.
- **`json_values`**: each value of the JSON inside scripts is removed, set to null, emptied or, for flags and
  schema.org stock states, flipped. It finds JSON alone and inside code, as in `window.data = {...};`.

It also refuses to approve a test that proves nothing. You get a `BaselineError` if the parser reads nothing from the
undamaged page, reads it in two ways, gives the same result for an empty page, or depends on how the HTML is written
and not on what it says.

## Where it comes from

The idea comes from [price-witness](https://github.com/Pauloh7/price-witness), a price monitor that has this test for
its own readers. On Dec 24, 2026, `brokenpage` ran on the 69 real pages kept there: 44,073 damaged pages, 8,992 refused
and 2 silent errors. They are the same 2 that the project already knew: one store shows a sold-out size in a single
place on the page.

## Limits

- A silent error is not always a bug in your parser. If the page shows something in one place only, nothing there can
  prove that it is missing. The report shows where that happens; you decide whether to accept it.
- It tests one saved page. It does not tell you that the site changed today.
- Zero silent errors means that none of these damages went unnoticed, not that no change ever will.
- It does not swap two values, damage attributes one by one, or read JSON that is written as a string inside a script.
- It does not damage XML feeds, such as RSS; it refuses them with a message.
- The parser runs once for each damaged page, so a slow parser or a large page needs `limit`.

## Development

```bash
pip install -e ".[dev]"
pytest -n auto
```

MIT license.
