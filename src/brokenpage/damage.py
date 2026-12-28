"""The ways a page is damaged. Each function takes a page and yields (label, damaged page), one damage at a time.

The damaged page may also be a function that makes it, so that a page left out by `limit` costs nothing.
"""

import copy
import json
import re
from collections.abc import Callable, Iterator
from functools import partial
from html import escape
from typing import Any

from lxml import etree, html

Made = str | Callable[[], str]
Damage = Callable[[str], Iterator[tuple[str, Made]]]

LINKS = ("href", "src", "action", "name")
# 1.234,56 or 1,234.56 or 12.5, or a whole number right after a currency sign, as in R$ 1.299
AMOUNT = re.compile(
    r"\d[\d.]*,\d{2}\b|\d[\d,]*\.\d{1,2}\b|(?:(?<=[$€£¥])|(?<=[$€£¥]\s)|(?<=[$€£¥]&nbsp;))\d[\d.,]*\d\b"
)
# "price": 1299 or "salePrice": "1299"
WHOLE_PRICE = re.compile(
    r'"[^"\n]{0,40}(?:price|preco|preço|valor|amount|total)[^"\n]{0,40}"\s*:\s*"?(\d{2,})(?=["\s,}\]])', re.I
)
SCRIPT = re.compile(r"(<script\b[^>]*>)(.*?)(</script\s*>)", re.S | re.I)
JSON_START = re.compile(r"[{\[]")


def parse(page: str) -> Any:
    # lxml refuses text that declares an encoding, as XHTML pages do.
    return html.document_fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", page))


def serialize(root: Any, doctype: str) -> str:
    # lxml writes the spaces and accents of a link as %20 and %C3%A9. A parser that returns links would seem to read
    # something else, so each such link is put back as it was. `root` is always a copy, so changing it does no harm.
    links: list[str] = []
    for node in root.iter(etree.Element):
        for name in LINKS:
            value = node.get(name, "")
            if re.search(r"[^!-~]", value):
                node.set(name, f"brokenpage-link-{len(links)}-")
                links.append(value)
    text: str = html.tostring(root, encoding="unicode")
    text = re.sub(r"brokenpage-link-(\d+)-", lambda found: escape(links[int(found[1])]), text)
    return f"{doctype}\n{text}" if doctype else text


def describe(node: Any) -> str:
    names = f".{'.'.join(node.get('class').split())}" if node.get("class", "").strip() else ""
    return f"<{node.tag}{names}> at {node.getroottree().getpath(node)}"


def remove(node: Any) -> None:
    node.drop_tree()


def has_content(node: Any) -> bool:
    return bool(node.text) or len(node) > 0


def empty(node: Any) -> None:
    node.text = None
    for child in list(node):
        node.remove(child)


def rename(node: Any) -> None:
    node.tag = "div" if node.tag == "section" else "section"


def change_class(node: Any) -> None:
    node.set("class", "y" if node.get("class") == "x" else "x")


def drop_attributes(node: Any) -> None:
    for name in list(node.attrib):
        del node.attrib[name]


def repeat(node: Any) -> None:
    parent = node.getparent()
    twin = copy.deepcopy(node)
    # lxml keeps the text that comes after an element with it, and that text is not part of what repeats.
    twin.tail = None
    parent.insert(parent.index(node), twin)


STRUCTURAL = {
    "remove": remove,
    "empty": empty,
    "rename": rename,
    "change class of": change_class,
    "drop attributes of": drop_attributes,
    "repeat": repeat,
}


def damaged_tree(original: Any, doctype: str, i: int, damage: Callable[[Any], None]) -> str:
    tree = copy.deepcopy(original)
    damage(next(node for j, node in enumerate(tree.iter(etree.Element)) if j == i))
    return serialize(tree, doctype)


def structure(page: str) -> Iterator[tuple[str, Made]]:
    """Each element removed, emptied, renamed, repeated, or with its class or attributes changed."""
    original = parse(page)
    doctype = original.getroottree().docinfo.doctype
    for i, element in enumerate(original.iter(etree.Element)):
        if element is original:
            continue
        label = describe(element)
        for name, damage in STRUCTURAL.items():
            if (name == "drop attributes of" and not element.attrib) or (name == "empty" and not has_content(element)):
                continue
            yield f"{name} {label}", partial(damaged_tree, original, doctype, i, damage)


def replaced(page: str, start: int, end: int, new: str) -> str:
    return page[:start] + new + page[end:]


def amounts(page: str, pattern: re.Pattern[str] = AMOUNT) -> Iterator[tuple[str, Made]]:
    """Each amount changed alone, as when a site updates one part of the page and forgets the other."""
    spans = {match.span() for match in pattern.finditer(page)}
    if pattern is AMOUNT:
        spans |= {match.span(1) for match in WHOLE_PRICE.finditer(page)}
    for start, end in sorted(spans):
        old = page[start:end]
        new = ("9" if old[0] != "9" else "8") + old[1:]
        line = page.count("\n", 0, start) + 1
        yield f"change {old} to {new} on line {line}", partial(replaced, page, start, end, new)


class Written(float):
    """A number with a decimal point that remembers how the page writes it: 10.50 is not the same text as 10.5."""

    text: str

    def __new__(cls, text: str = "0.0") -> "Written":
        number = super().__new__(cls, text)
        number.text = text
        return number

    def __deepcopy__(self, memo: Any) -> "Written":
        return self


def json_blocks(page: str) -> Iterator[tuple[int, int, Any]]:
    """Start, end and value of each JSON object or list inside a script, alone or in code (`window.x = {...};`)."""
    decoder = json.JSONDecoder(parse_float=Written)
    for script in SCRIPT.finditer(page):
        text, position = script[2], 0
        while found := JSON_START.search(text, position):
            try:
                value, end = decoder.raw_decode(text, found.start())
            except (ValueError, RecursionError):
                position = found.end()
                continue
            if value:
                yield script.start(2) + found.start(), script.start(2) + end, value
            position = end


def dump(value: Any) -> str:
    numbers: list[str] = []

    def marked(node: Any) -> Any:
        if isinstance(node, dict):
            return {key: marked(item) for key, item in node.items()}
        if isinstance(node, list):
            return [marked(item) for item in node]
        if isinstance(node, Written):
            numbers.append(node.text)
            return f"brokenpage-number-{len(numbers) - 1}-"
        return node

    text = json.dumps(marked(value), ensure_ascii=False)
    text = re.sub(r'"brokenpage-number-(\d+)-"', lambda found: numbers[int(found[1])], text)
    # "</" inside a string would close the script.
    return text.replace("</", "<\\/")


def paths(node: Any, path: tuple[Any, ...] = ()) -> Iterator[tuple[tuple[Any, ...], Any]]:
    if isinstance(node, dict | list):
        for key, value in node.items() if isinstance(node, dict) else enumerate(node):
            yield (*path, key), value
            yield from paths(value, (*path, key))


def flipped(value: Any) -> Any:
    """The opposite of a flag or of a schema.org stock state, or None when there is no opposite."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, str):
        for one, other in (("InStock", "OutOfStock"), ("OutOfStock", "InStock")):
            if value == one or value.endswith(f"/{one}"):
                return value.removesuffix(one) + other
    return None


def damaged_json(page: str, start: int, end: int, original: Any, path: tuple[Any, ...], how: str, new: Any) -> str:
    changed = copy.deepcopy(original)
    parent = changed
    for key in path[:-1]:
        parent = parent[key]
    if how == "remove":
        del parent[path[-1]]
    else:
        parent[path[-1]] = new
    return page[:start] + dump(changed) + page[end:]


def json_values(page: str) -> Iterator[tuple[str, Made]]:
    """Each value of each JSON block removed, set to null, emptied or, for flags, flipped."""
    for number, (start, end, original) in enumerate(json_blocks(page), 1):
        for path, value in paths(original):
            label = f"{'.'.join(map(str, path))} in JSON block {number}"
            changes = {"null": None, "empty": "" if value is None else type(value)(), "flip": flipped(value)}
            yield f"remove {label}", partial(damaged_json, page, start, end, original, path, "remove", None)
            for how, new in changes.items():
                if (new is None and how == "flip") or (type(new) is type(value) and new == value):
                    continue
                yield f"{how} {label}", partial(damaged_json, page, start, end, original, path, how, new)


def rewritten(page: str) -> Iterator[tuple[str, str]]:
    """The page as the damages rewrite it, with nothing damaged."""
    root = parse(page)
    yield "HTML", serialize(root, root.getroottree().docinfo.doctype)
    for number, (start, end, value) in enumerate(json_blocks(page), 1):
        yield f"JSON block {number}", page[:start] + dump(value) + page[end:]


ALL: tuple[Damage, ...] = (structure, amounts, json_values)
