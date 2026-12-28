"""Runs a parser on every damaged page and sorts the results."""

import re
from collections.abc import Callable, Iterator, Sequence
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, TypeVar

from brokenpage.damage import ALL, Damage, Made, rewritten

SHOWN = 10
BLANK = "<!DOCTYPE html><html><head><title></title></head><body></body></html>"
T = TypeVar("T")


class BaselineError(Exception):
    """The parser cannot be judged: it does not read the undamaged page in a stable, non-empty way."""


class SilentErrors(AssertionError):
    """The parser returned wrong data, without failing, for at least one damaged page."""


@dataclass(frozen=True)
class Silent:
    """A damaged page that was read differently without any error."""

    damage: str
    label: str
    expected: Any
    got: Any
    page: str = field(repr=False)

    def __str__(self) -> str:
        return f"[{self.damage}] {self.label}\n{self.difference}"

    @property
    def difference(self) -> str:
        return difference(self.expected, self.got)


@dataclass
class Report:
    """What happened to the damaged pages."""

    name: str
    possible: int = 0
    tried: int = 0
    refused: int = 0
    unchanged: int = 0
    accepted: list[Silent] = field(default_factory=list)
    silent: list[Silent] = field(default_factory=list)

    @property
    def summary(self) -> str:
        tried = f"{self.tried} of {self.possible}" if self.tried < self.possible else str(self.tried)
        accepted = f", {len(self.accepted)} accepted" if self.accepted else ""
        return (
            f"{self.name}: {tried} damaged pages, {self.refused} refused, {self.unchanged} read as before{accepted}, "
            f"{len(self.silent)} silent errors"
        )

    def __str__(self) -> str:
        # Many damages lead to the same wrong result: each result is shown once, with the first damage that causes it.
        groups: dict[str, list[Silent]] = {}
        for silent in self.silent:
            groups.setdefault(difference(silent.expected, silent.got, whole=True), []).append(silent)
        lines = [self.summary]
        for same in list(groups.values())[:SHOWN]:
            more = f"\n    and {len(same) - 1} more with this result" if len(same) > 1 else ""
            lines.append(f"{same[0]}{more}")
        if len(groups) > SHOWN:
            lines.append(f"... and {len(groups) - SHOWN} more wrong results")
        return "\n\n".join(lines)

    def raise_for_silent(self) -> None:
        if self.silent:
            raise SilentErrors(str(self))


def short(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= 300 else text[:300] + "..."


def short_pair(one: Any, other: Any) -> tuple[str, str]:
    """Both texts, cut when they are long. If they only differ far from the start, the start is what is left out."""
    texts = repr(one), repr(other)
    same = next((i for i, (a, b) in enumerate(zip(*texts, strict=False)) if a != b), min(map(len, texts)))
    skip = same - 50 if same > 250 else 0
    start = "..." if skip else ""
    first, second = (start + text[skip : skip + 300] + "..." * (len(text) > skip + 300) for text in texts)
    return first, second


def difference(expected: Any, got: Any, whole: bool = False) -> str:
    """Only the items that changed, when both results are lists or both are dicts."""
    if isinstance(expected, dict) and isinstance(got, dict):
        missing = object()
        keys = [k for k in {**expected, **got} if expected.get(k, missing) != got.get(k, missing)]
        expected, got = ({k: side[k] for k in keys if k in side} for side in (expected, got))
    elif isinstance(expected, list) and isinstance(got, list):
        lost, added = [x for x in expected if x not in got], [x for x in got if x not in expected]
        if lost or added:
            expected, got = lost, added
    first, second = (repr(expected), repr(got)) if whole else short_pair(expected, got)
    return f"    expected: {first}\n    got:      {second}"


def check(
    parser: Callable[[str], T],
    page: str,
    *,
    refuse: type[Exception] | tuple[type[Exception], ...] = Exception,
    damages: Sequence[Damage] = ALL,
    facts: Callable[[T], Any] = lambda result: result,
    accept: Callable[[Silent], bool] | None = None,
    limit: int | None = None,
    empty_ok: bool = False,
    name: str = "",
) -> Report:
    """Run `parser` on every damaged version of `page`.

    Args:
        parser: Takes the page as text and returns the data.
        page: A real page, saved from the site.
        refuse: What the parser raises when it does not trust the page. Any other exception goes through.
        damages: Functions that yield (label, damaged page). Yours can be added to `ALL`.
        facts: Turns a result into what must not change. Use it to ignore order, or fields that do not matter.
        accept: Returns True for a silent error that is known and accepted. It is counted apart.
        limit: At most this many pages for each damage function, spread evenly over all of them.
        empty_ok: Set it for a page that says there are no results, where an empty result is the right one.
        name: How the page is called in the report.

    Raises:
        BaselineError: The undamaged page is refused, read as nothing, or read differently from one time to the next.
    """
    expected = baseline(parser, page, facts, refuse, empty_ok)
    report = Report(name or getattr(parser, "__name__", type(parser).__name__))
    for damage in damages:
        pages = list(damage(page))
        report.possible += len(pages)
        for label, made in pages if limit is None else spread(pages, limit):
            damaged = made if isinstance(made, str) else made()
            report.tried += 1
            try:
                result = parser(damaged)
            except refuse:
                report.refused += 1
                continue
            try:
                got = facts(result)
            except refuse as error:
                # The parser returned something, and it is `facts` that failed on it: the parser refused nothing.
                # Unless it is a generator, which only runs, and refuses, inside `facts`.
                if refuse is not Exception or isinstance(result, Iterator):
                    report.refused += 1
                    continue
                got = f"{short(result)}, on which facts fails with {error!r}"
            if got == expected:
                report.unchanged += 1
                continue
            silent = Silent(getattr(damage, "__name__", str(damage)), label, expected, copied(got), damaged)
            (report.accepted if accept and accept(silent) else report.silent).append(silent)
    if not report.tried:
        raise BaselineError("no damaged page was made, so nothing was tested")
    return report


def spread(pages: list[tuple[str, Made]], limit: int) -> list[tuple[str, Made]]:
    if limit < 1:
        raise ValueError("limit must be at least 1")
    if len(pages) <= limit:
        return pages
    # The kinds of damage come in turns, so a constant step could fall on the same kind every time.
    step = len(pages) // limit
    return [pages[i * len(pages) // limit + i % step] for i in range(limit)]


def copied(value: Any) -> Any:
    """A parser may return the same list every time, filled again: only a copy keeps what it read before."""
    try:
        return deepcopy(value)
    except Exception:
        return value


def reads_the_same(parser: Callable[[str], Any], facts: Callable[[Any], Any], page: str, expected: Any) -> bool:
    try:
        return bool(facts(parser(page)) == expected)
    except Exception:
        return False


def baseline(
    parser: Callable[[str], T],
    page: str,
    facts: Callable[[T], Any],
    refuse: type[Exception] | tuple[type[Exception], ...],
    empty_ok: bool,
) -> Any:
    try:
        first = parser(page)
        expected = copied(facts(first))
        again = facts(parser(page))
    except refuse as error:
        raise BaselineError(f"the parser refuses the undamaged page: {error!r}") from error
    if not empty_ok and (first is None or (hasattr(first, "__len__") and not len(first))):
        raise BaselineError(
            "the parser reads nothing from the undamaged page; if that is right, as in a page with no results, "
            "pass empty_ok=True"
        )
    if again != expected:
        raise BaselineError(f"the parser reads the same page in two ways\n{difference(expected, again)}")
    if re.match(r"\s*(<\?xml[^>]*>\s*)?<(rss|feed|urlset|sitemapindex)\b", page):
        raise BaselineError("the page is an XML feed; brokenpage only knows how to damage HTML and the JSON inside it")
    if not empty_ok and reads_the_same(parser, facts, BLANK, expected):
        raise BaselineError(
            f"the parser and `facts` give the same for an empty page, so no damage would be noticed: {short(expected)}"
        )
    for part, same in rewritten(page):
        try:
            got = facts(parser(same))
        except refuse as error:
            raise BaselineError(f"the parser refuses the page when its {part} is only rewritten: {error!r}") from error
        if got != expected:
            raise BaselineError(
                f"the parser reads the page differently when its {part} is only rewritten, with the same content\n"
                f"{difference(expected, got)}"
            )
    return expected
