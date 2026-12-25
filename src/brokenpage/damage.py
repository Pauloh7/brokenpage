"""The ways a page is damaged. Each function takes a page and yields (label, damaged page), one damage at a time."""

import copy
import json
import re
from collections.abc import Callable, Iterator
from typing import Any

from lxml import etree, html

Damage = Callable[[str], Iterator[tuple[str, str]]]

# 1.234,56 or 1,234.56 or 12.5
AMOUNT = re.compile(r"\d[\d.]*,\d{2}\b|\d[\d,]*\.\d{1,2}\b")
SCRIPT = re.compile(r"(<script\b[^>]*>)(.*?)(</script\s*>)", re.S | re.I)
JSON_START = re.compile(r"[{\[]")


def parse(page: str) -> Any:
    # lxml refuses text that declares an encoding, as XHTML pages do.
    return html.document_fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", page))


def serialize(root: Any, doctype: str) -> str:
    text: str = html.tostring(root, encoding="unicode")
    return f"{doctype}\n{text}" if doctype else text


def describe(node: Any) -> str:
    names = f".{'.'.join(node.get('class').split())}" if node.get("class", "").strip() else ""
    return f"<{node.tag}{names}> at {node.getroottree().getpath(node)}"


def remove(node: Any) -> None:
    node.drop_tree()


def empty(node: Any) -> None:
    node.text = None
    for child in list(node):
        node.remove(child)


def rename(node: Any) -> None:
    node.tag = "section"


def change_class(node: Any) -> None:
    node.set("class", "x")


def drop_attributes(node: Any) -> None:
    for name in list(node.attrib):
        del node.attrib[name]


def repeat(node: Any) -> None:
    parent = node.getparent()
    parent.insert(parent.index(node), copy.deepcopy(node))


STRUCTURAL = {
    "remove": remove,
    "empty": empty,
    "rename": rename,
    "change class of": change_class,
    "drop attributes of": drop_attributes,
    "repeat": repeat,
}


def structure(page: str) -> Iterator[tuple[str, str]]:
    """Each element removed, emptied, renamed, repeated, or with its class or attributes changed."""
    original = parse(page)
    doctype = original.getroottree().docinfo.doctype
    for i, element in enumerate(original.iter(etree.Element)):
        if element is original:
            continue
        label = describe(element)
        for name, damage in STRUCTURAL.items():
            if name == "drop attributes of" and not element.attrib:
                continue
            tree = copy.deepcopy(original)
            damage(next(node for j, node in enumerate(tree.iter(etree.Element)) if j == i))
            yield f"{name} {label}", serialize(tree, doctype)


def amounts(page: str, pattern: re.Pattern[str] = AMOUNT) -> Iterator[tuple[str, str]]:
    """Each amount changed alone, as when a site updates one part of the page and forgets the other."""
    for match in pattern.finditer(page):
        old = match[0]
        new = ("9" if old[0] != "9" else "8") + old[1:]
        line = page.count("\n", 0, match.start()) + 1
        yield f"change {old} to {new} on line {line}", page[: match.start()] + new + page[match.end() :]


def json_blocks(page: str) -> Iterator[tuple[int, int, Any]]:
    """Start, end and value of each JSON object or list inside a script, alone or in code (`window.x = {...};`)."""
    decoder = json.JSONDecoder()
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
    # "</" inside a string would close the script.
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def paths(node: Any, path: tuple[Any, ...] = ()) -> Iterator[tuple[Any, ...]]:
    if isinstance(node, dict | list):
        for key, value in node.items() if isinstance(node, dict) else enumerate(node):
            yield (*path, key)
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


def json_values(page: str) -> Iterator[tuple[str, str]]:
    """Each value of each JSON block removed, set to null, emptied or, for flags, flipped."""
    for number, (start, end, original) in enumerate(json_blocks(page), 1):
        for path in paths(original):
            for how in ("remove", "null", "empty", "flip"):
                changed = copy.deepcopy(original)
                parent = changed
                for key in path[:-1]:
                    parent = parent[key]
                value = parent[path[-1]]
                if how == "remove":
                    del parent[path[-1]]
                else:
                    new = {"null": None, "empty": "" if value is None else type(value)(), "flip": flipped(value)}[how]
                    if (new is None and how == "flip") or (type(new) is type(value) and new == value):
                        continue
                    parent[path[-1]] = new
                yield (
                    f"{how} {'.'.join(map(str, path))} in JSON block {number}",
                    page[:start] + dump(changed) + page[end:],
                )


def rewritten(page: str) -> Iterator[tuple[str, str]]:
    """The page as the damages rewrite it, with nothing damaged."""
    root = parse(page)
    yield "HTML", serialize(root, root.getroottree().docinfo.doctype)
    for number, (start, end, value) in enumerate(json_blocks(page), 1):
        yield f"JSON block {number}", page[:start] + dump(value) + page[end:]


ALL: tuple[Damage, ...] = (structure, amounts, json_values)
