"""Two readers of the same page. Both pass an ordinary test; only one notices when the page changes."""

from parsel import Selector

PAGE = """<!DOCTYPE html>
<html><body>
<h1>2 fines found</h1>
<table>
  <tr class="fine"><td class="id">A1</td><td class="value">10.00</td></tr>
  <tr class="fine"><td class="id">B2</td><td class="value">20.00</td></tr>
</table>
<p class="total">Total: 30.00</p>
</body></html>"""


class LayoutChanged(Exception):
    """The page is not what the reader knows, so its data cannot be trusted."""


def careless(page: str) -> dict[str, str | None]:
    rows = Selector(page).css("tr.fine")
    return {row.css(".id::text").get(""): row.css(".value::text").get() for row in rows}


def careful(page: str) -> dict[str, str]:
    root = Selector(page)
    rows = root.css("tr.fine")
    fines = {row.css(".id::text").get(""): row.css(".value::text").get("") for row in rows}
    announced = root.css("h1::text").re_first(r"^(\d+) fines found$")
    total = root.css("p::text").re_first(r"^Total: ([\d.]+)$")
    if announced is None or total is None or not len(rows) == len(fines) == int(announced):
        raise LayoutChanged("the number of fines does not match")
    if not all(fines) or not all(fines.values()):
        raise LayoutChanged("a fine has an empty field")
    if sum(float(value) for value in fines.values()) != float(total):
        raise LayoutChanged("the fines do not add up to the total")
    return fines
