import re
from itertools import count
from typing import Any

import pytest

from brokenpage import BaselineError, SilentErrors, check, structure

PAGE = """<html><body><h1>2 fines</h1><table>
<tr class="fine"><td>A1</td><td>10,00</td></tr>
<tr class="fine"><td>B2</td><td>20,00</td></tr>
</table><p class="total">30,00</p></body></html>"""


class Refused(Exception):
    pass


def careless(page: str) -> list[tuple[str, str]]:
    return re.findall(r'<tr class="fine"><td>(\w+)</td><td>([\d,]+)</td></tr>', page)


def careful(page: str) -> list[tuple[str, str]]:
    fines = careless(page)
    announced = re.search(r"<h1>(\d+) fines</h1>", page)
    total = re.search(r'<p class="total">(\d+),00</p>', page)
    if not announced or not total or len(fines) != int(announced[1]):
        raise Refused
    if sum(int(value.split(",")[0]) for _, value in fines) != int(total[1]):
        raise Refused
    return fines


def test_a_careful_parser_passes() -> None:
    report = check(careful, PAGE, refuse=Refused)
    assert not report.silent and report.refused and report.unchanged
    assert report.tried == report.possible == report.refused + report.unchanged
    report.raise_for_silent()


def test_a_careless_parser_is_caught() -> None:
    report = check(careless, PAGE)
    labels = [silent.label for silent in report.silent]
    assert "remove <tr.fine> at /html/body/table/tr[2]" in labels
    assert "change 20,00 to 90,00 on line 3" in labels
    with pytest.raises(SilentErrors, match=r"expected: \[\('B2', '20,00'\)\]"):
        report.raise_for_silent()


def test_an_exception_that_is_not_a_refusal_goes_through() -> None:
    def crashes(page: str) -> list[str]:
        return [re.findall("<h1>(.*?)</h1>", page)[0]]

    with pytest.raises(IndexError):
        check(crashes, PAGE, refuse=Refused)
    assert check(crashes, PAGE).refused


def test_accepted_errors_are_counted_apart() -> None:
    report = check(careless, PAGE, accept=lambda silent: silent.damage == "structure")
    assert report.accepted and {silent.damage for silent in report.silent} == {"amounts"}
    assert f"{len(report.accepted)} accepted" in report.summary


def test_facts_choose_what_matters() -> None:
    report = check(careless, PAGE, facts=lambda fines: sorted(name for name, _ in fines))
    assert report.silent and all(silent.damage == "structure" for silent in report.silent)


def test_your_own_damage() -> None:
    def typo(page: str) -> Any:
        yield "typo", page.replace("fines", "fnes")

    report = check(careful, PAGE, refuse=Refused, damages=[typo])
    assert (report.tried, report.refused) == (1, 1)


def test_limit_spreads_over_the_page_and_says_so() -> None:
    report = check(careful, PAGE, refuse=Refused, limit=5, damages=[structure])
    assert report.tried == 5 < report.possible
    assert f"5 of {report.possible} damaged pages" in report.summary
    everything = check(careful, PAGE, refuse=Refused, limit=10_000)
    assert everything.tried == everything.possible
    with pytest.raises(ValueError, match="at least 1"):
        check(careful, PAGE, limit=0)


def test_pages_left_out_by_the_limit_are_never_made() -> None:
    made = []

    def costly(page: str) -> Any:
        for i in range(100):
            yield str(i), lambda i=i: made.append(i) or page

    check(careful, PAGE, refuse=Refused, damages=[costly], limit=4)
    assert made == [0, 26, 52, 78]


def test_a_parser_that_reads_nothing_is_not_approved() -> None:
    with pytest.raises(BaselineError, match="reads nothing"):
        check(lambda page: [], PAGE)


def test_a_page_with_no_results_can_be_tested() -> None:
    page = "<html><body><p>No fines found</p></body></html>"

    def trusting(page: str) -> list[str]:
        return re.findall("<li>(.*?)</li>", page)

    def confirms(page: str) -> list[str]:
        if "<p>No fines found</p>" not in page:
            raise Refused
        return []

    assert check(confirms, page, refuse=Refused, empty_ok=True).refused
    # It never looks at the message, but every damaged page is still read as empty: only a test that expects a
    # refusal can tell the two apart.
    assert check(trusting, page, empty_ok=True).refused == 0


def test_a_refused_page_is_not_a_baseline() -> None:
    with pytest.raises(BaselineError, match="refuses the undamaged page"):
        check(careful, PAGE.replace("2 fines", "3 fines"), refuse=Refused)


def test_an_unstable_parser_is_not_a_baseline() -> None:
    numbers = count()
    with pytest.raises(BaselineError, match="in two ways"):
        check(lambda page: [next(numbers)], PAGE)


def test_a_parser_that_depends_on_how_the_page_is_written_is_not_a_baseline() -> None:
    page = "<html><body><P>one</P></body></html>"
    with pytest.raises(BaselineError, match="HTML is only rewritten"):
        check(lambda page: [re.findall("<P>(.*?)</P>", page)], page)


def test_no_damage_is_not_a_pass() -> None:
    with pytest.raises(BaselineError, match="nothing was tested"):
        check(careful, PAGE, damages=[])


def test_a_feed_is_refused_with_a_reason() -> None:
    with pytest.raises(BaselineError, match="XML feed"):
        check(len, '<?xml version="1.0"?>\n<rss><channel><link>x</link></channel></rss>')


def test_a_parser_that_returns_the_same_list_every_time_is_checked() -> None:
    fines: list[tuple[str, str]] = []

    def reuses(page: str) -> list[tuple[str, str]]:
        fines[:] = careless(page)
        return fines

    again, fresh = check(reuses, PAGE), check(careless, PAGE)
    assert fresh.silent
    assert [(s.label, s.expected, s.got) for s in again.silent] == [(s.label, s.expected, s.got) for s in fresh.silent]


@pytest.mark.parametrize(
    ("parser", "facts"),
    [
        (lambda page: {"price": 10}, lambda result: result),
        (lambda page: {"price": None}, lambda result: result),
        (careless, lambda result: result.sort()),
    ],
    ids=["constant", "nothing in the fields", "facts that return None"],
)
def test_a_result_that_does_not_depend_on_the_page_is_not_a_baseline(parser: Any, facts: Any) -> None:
    with pytest.raises(BaselineError, match="the same for an empty page"):
        check(parser, PAGE, facts=facts)


def test_facts_that_fail_on_a_wrong_result_are_not_a_refusal() -> None:
    def price(page: str) -> dict[str, str | None]:
        found = re.search(r'<p class="total">([\d,]+)</p>', page)
        return {"total": found[1] if found else None}

    plain = check(price, PAGE)
    strict = check(price, PAGE, facts=lambda result: result["total"].replace(",", "."))  # type: ignore[union-attr]
    assert plain.silent and not plain.refused
    assert len(strict.silent) == len(plain.silent) and not strict.refused
    assert "on which facts fails with AttributeError" in str(strict)


def test_a_generator_refuses_inside_facts() -> None:
    def lazy(page: str) -> Any:
        yield from careful(page)

    assert check(lazy, PAGE, facts=list).summary == check(careful, PAGE, name="lazy").summary


def test_limit_does_not_fall_on_one_kind_of_damage() -> None:
    page = (
        '<!DOCTYPE html>\n<html lang="x"><body id="b">'
        + "".join(f'<b id="i{i}">{i}</b>' for i in range(98))
        + "</body></html>"
    )

    def seen(limit: int) -> set[str]:
        report = check(lambda p: p, page, damages=[structure], limit=limit)
        return {silent.label.split(" <")[0] for silent in report.silent}

    total = check(lambda p: p, page, damages=[structure]).possible
    assert total % 99 == 0
    assert len(seen(total // 6)) == len(seen(total // 12)) == 6


def test_a_parser_that_reads_numbers_as_text_can_be_tested() -> None:
    page = '<html><body><script>{"price": 10.50, "stock": 3}</script></body></html>'
    assert check(lambda text: re.findall(r'"price": ([\d.]+)', text), page).silent


def test_wrong_results_that_differ_only_far_from_the_start_are_shown_apart() -> None:
    page = "<html><body><b>1</b><b>2</b><b>3</b></body></html>"
    report = check(lambda text: "z" * 400 + str(re.findall(r"<b>(\d)</b>", text)), page, damages=[structure])
    different = {silent.got for silent in report.silent}
    shown = [line for line in str(report).splitlines() if line.startswith("    got:")]
    assert len(shown) == len(set(shown)) == min(10, len(different)) > 3
