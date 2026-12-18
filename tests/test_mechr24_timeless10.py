"""MECHR24 (FIXUP9 row 2): 1.0 reads its own Timeless file (two Historic override notables changed in 1.0)."""
import pytest

from builder.search import timeless


@pytest.fixture
def rules(monkeypatch):
    def set_rules(value):
        monkeypatch.setenv("POE2_RULES", value)
    return set_rules


def _rows():
    return {o["name"]: o for o in timeless.data()["historic_overrides"]}


def test_one_point_oh_overrides(rules):
    rules("1.0")
    assert timeless.data_file() == timeless.DATA10
    rows = _rows()
    assert rows["Calloused Marrow"]["lines"] == ["5% increased maximum Life if you have at least 100 Tribute"]
    assert rows["Diabolical Opportunity"]["lines"] == ["5% increased Maximum Mana if you have at least 100 Tribute"]
    assert not any("Volatility" in line for o in rows.values() for line in o["lines"])  # (0.5's line gone: MECH93's read)


def test_zero_point_five_keeps_its_file(rules):
    rules("0.5")
    assert timeless.data_file() == timeless.DATA
    rows = _rows()
    assert rows["Calloused Marrow"]["lines"] == ["40% reduced Damage taken from Volatility if you have at least 100 "
                                                 "Tribute"]


def test_the_rest_is_the_same(rules):
    rules("1.0")
    ten = timeless.data()
    rules("0.5")
    half = timeless.data()
    assert ten["jewels"] == half["jewels"] and ten["historic_additions"] == half["historic_additions"]
    changed = {a["name"] for a, b in zip(ten["historic_overrides"], half["historic_overrides"]) if a != b}
    assert changed == {"Calloused Marrow", "Diabolical Opportunity"}
