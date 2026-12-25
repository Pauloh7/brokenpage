import pytest
from fines import PAGE, LayoutChanged, careful, careless

from brokenpage import check


@pytest.mark.parametrize("read", [careless, careful])
def test_ordinary(read):
    assert read(PAGE) == {"A1": "10.00", "B2": "20.00"}


def test_careful(brokenpage):
    brokenpage(careful, PAGE, refuse=LayoutChanged)


def test_careless_is_caught():
    assert check(careless, PAGE).silent
