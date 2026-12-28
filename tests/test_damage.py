import json

import pytest
from lxml import html

from brokenpage import damage
from brokenpage.damage import flipped, json_blocks, rewritten

PAGE = """<!DOCTYPE html>
<html><head><title>Shop</title></head><body>
<p class="price big" id="p">R$ 1.234,56</p> tail
</body></html>"""


def structure(page: str) -> list[tuple[str, str]]:
    return [(label, made()) for label, made in damage.structure(page)]


def amounts(page: str) -> list[tuple[str, str]]:
    return [(label, made()) for label, made in damage.amounts(page)]


def json_values(page: str) -> list[tuple[str, str]]:
    return [(label, made()) for label, made in damage.json_values(page)]


def script(text: str) -> str:
    return f"<html><body><script>{text}</script></body></html>"


def test_structure_damages_one_element_at_a_time() -> None:
    pages = dict(structure(PAGE))
    where = "<p.price.big> at /html/body/p"
    assert "1.234,56" not in pages[f"remove {where}"] and "tail" in pages[f"remove {where}"]
    assert '<p class="price big" id="p"></p>' in pages[f"empty {where}"]
    assert '<section class="price big" id="p">' in pages[f"rename {where}"]
    assert '<p class="x" id="p">' in pages[f"change class of {where}"]
    assert "<p>R$" in pages[f"drop attributes of {where}"]
    assert pages[f"repeat {where}"].count("1.234,56") == 2
    assert not any("<title>" not in page for label, page in pages.items() if where in label)


def test_every_structural_damage_changes_the_page() -> None:
    _, same = next(rewritten(PAGE))
    assert all(page != same for _, page in structure(PAGE))


def test_every_structural_damage_changes_a_page_already_like_the_damage() -> None:
    page = '<html><body><section class="x"><br>a</section><p></p></body></html>'
    _, same = next(rewritten(page))
    pages = dict(structure(page))
    assert all(damaged != same for damaged in pages.values())
    assert "empty <br> at /html/body/section/br" not in pages and "remove <br> at /html/body/section/br" in pages


def test_repeat_leaves_the_text_around_alone() -> None:
    pages = dict(structure("<html><body><div>a <b>1</b> tail</div></body></html>"))
    assert "<div>a <b>1</b><b>1</b> tail</div>" in pages["repeat <b> at /html/body/div/b"]


def test_doctype_is_kept() -> None:
    assert all(page.startswith("<!DOCTYPE html>") for _, page in structure(PAGE))


def test_a_page_that_declares_an_encoding_can_be_damaged() -> None:
    assert list(structure('<?xml version="1.0" encoding="utf-8"?>\n' + PAGE))


@pytest.mark.parametrize(
    ("old", "new"), [("1.234,56", "9.234,56"), ("1,234.56", "9,234.56"), ("99.9", "89.9"), ("9,90", "8,90")]
)
def test_amounts_change_the_first_digit(old: str, new: str) -> None:
    assert amounts(f"\n<b>{old}</b>") == [(f"change {old} to {new} on line 2", f"\n<b>{new}</b>")]


@pytest.mark.parametrize(
    ("before", "old", "new", "after"),
    [
        ("<b>R$ ", "1.299", "9.299", "</b>"),
        ("<b>R$\u00a0", "1.299", "9.299", ".</b>"),
        ("<b>R$&nbsp;", "90", "80", "</b>"),
        ("<b>$", "1,299", "9,299", "</b>"),
        ('{"price": ', "1299", "9299", "}"),
        ('{"salePrice": "', "1299", "9299", '"}'),
    ],
)
def test_amounts_without_cents(before: str, old: str, new: str, after: str) -> None:
    assert amounts(before + old + after) == [(f"change {old} to {new} on line 1", before + new + after)]


def test_amounts_ignore_other_numbers() -> None:
    assert not amounts("<b>2026</b> <i>12345</i> <u>10:30</u>")
    assert not amounts('{"priceValidUntil": "2026-12-28", "stock": 1299} "a".replace(/(b)/, "$1")')
    assert len(amounts('{"price": 1299.50} R$ 1.299,50')) == 2


@pytest.mark.parametrize(
    "text",
    ['{"a": 1}', 'window.x = {"a": 1};', 'push({"a": 1})', 'if (y) { go(); } var x = {"a": 1}; var z = [];'],
)
def test_json_is_found_alone_and_inside_code(text: str) -> None:
    page = script(text)
    [(start, end, value)] = json_blocks(page)
    assert value == {"a": 1} and page[start:end] == '{"a": 1}'


def test_json_values() -> None:
    page = script('{"price": 10.5, "on": true, "stock": "https://schema.org/InStock", "none": null}')
    found = {}
    for label, damaged in json_values(page):
        [(_, _, value)] = json_blocks(damaged)
        found[label.removesuffix(" in JSON block 1")] = value
    assert "price" not in found["remove price"]
    assert found["null price"]["price"] is None and found["empty price"]["price"] == 0
    assert found["flip on"]["on"] is False
    assert found["flip stock"]["stock"] == "https://schema.org/OutOfStock"
    assert "null none" not in found and "flip price" not in found
    # Emptying True gives False, which is a real change.
    assert found["empty on"]["on"] is False


def test_numbers_are_kept_as_they_are_written() -> None:
    page = script('{"price": 10.50, "big": 1E3, "list": [2.0, {"a": 0.10}], "on": true}')
    assert dict(rewritten(page))["JSON block 1"] == page
    pages = dict(json_values(page))
    assert '"price": 10.50' in pages["flip on in JSON block 1"]
    assert '"price": 0.0' in pages["empty price in JSON block 1"]


def test_damaged_json_does_not_close_the_script() -> None:
    page = script('{"a": "<b>x<\\/b>", "c": "<\\/script>"}')
    for _, damaged in [*json_values(page), *rewritten(page)]:
        assert len(html.document_fromstring(damaged).findall(".//script")) == 1


@pytest.mark.parametrize(("value", "opposite"), [("InStock", "OutOfStock"), ("NotInStock", None), (1, None)])
def test_flipped(value: object, opposite: object) -> None:
    assert flipped(value) == opposite


def test_json_dump_is_valid() -> None:
    assert (
        json.loads(next(json_blocks(script('{"é": ["</p>"]}'.replace("</", "<\\/"))))[2]["é"][0].join('""')) == "</p>"
    )


def test_links_are_kept_as_they_are_written() -> None:
    link = "files/United States v. Peña &amp; Co (1).pdf?a=1&amp;b=2"
    page = f'<html><body><a href="{link}">x</a><p>y</p></body></html>'
    assert all(link in same for _, same in rewritten(page))
    assert link in dict(structure(page))["remove <p> at /html/body/p"]
