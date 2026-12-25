"""The pytest side: the `brokenpage` fixture, the --brokenpage-limit option and the summary."""

from collections.abc import Callable
from typing import Any

import pytest

from brokenpage.checking import Report, check

PROPERTY = "brokenpage"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.getgroup("brokenpage").addoption(
        "--brokenpage-limit",
        type=int,
        default=None,
        metavar="N",
        help="try at most N damaged pages for each kind of damage (default: all of them)",
    )


@pytest.fixture
def brokenpage(request: pytest.FixtureRequest) -> Callable[..., Report]:
    """Call it like `brokenpage.check`. The test fails if there is any silent error."""

    def run(parser: Callable[[str], Any], page: str, **options: Any) -> Report:
        limit = request.config.getoption("--brokenpage-limit")
        if limit is not None:
            options["limit"] = limit
        options.setdefault("name", request.node.name)
        report = check(parser, page, **options)
        request.node.user_properties.append((PROPERTY, report.summary))
        report.raise_for_silent()
        return report

    return run


def pytest_terminal_summary(terminalreporter: Any) -> None:
    # Read from the test reports, which also arrive from the workers of pytest-xdist.
    summaries = [
        value
        for reports in terminalreporter.stats.values()
        for report in reports
        if getattr(report, "when", None) == "call"
        for name, value in report.user_properties
        if name == PROPERTY
    ]
    if summaries:
        terminalreporter.section("brokenpage")
        for summary in sorted(summaries):
            terminalreporter.line(summary)
