import pytest

pytest_plugins = ["pytester"]

TEST = """
import re

PAGE = "<html><body><ul><li>1,00</li><li>2,00</li></ul><b>2</b></body></html>"

def careless(page):
    return re.findall("<li>(.*?)</li>", page)

def careful(page):
    if re.findall("<b>(.*?)</b>", page) != [str(len(careless(page)))]:
        raise ValueError("not sure")
    return len(careless(page))

def test_careful(brokenpage):
    assert brokenpage(careful, PAGE, refuse=ValueError).tried

def test_careless(brokenpage):
    brokenpage(careless, PAGE)
"""


@pytest.mark.parametrize("workers", [[], ["-n", "2"]], ids=["one process", "xdist"])
def test_the_fixture_fails_on_silent_errors_and_prints_a_summary(pytester: pytest.Pytester, workers: list[str]) -> None:
    if workers:
        pytest.importorskip("xdist")
    pytester.makepyfile(TEST)
    result = pytester.runpytest_subprocess(*workers)
    result.assert_outcomes(passed=1, failed=1)
    result.stdout.fnmatch_lines(
        ["*SilentErrors: test_careless:*", "*= brokenpage =*", "test_careful: * 0 silent errors", "test_careless: *"]
    )


def test_limit_option(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(TEST)
    result = pytester.runpytest_subprocess("--brokenpage-limit", "2", "-k", "careful")
    result.stdout.fnmatch_lines(["test_careful: 4 of * damaged pages*"])


def test_nothing_is_printed_when_it_is_not_used(pytester: pytest.Pytester) -> None:
    pytester.makepyfile("def test_nothing(): pass")
    pytester.runpytest_subprocess().stdout.no_fnmatch_line("*= brokenpage =*")
