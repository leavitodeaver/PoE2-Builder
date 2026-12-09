"""MECHD25: the Configuration tab's custom modifier lines reach the models and condition readers (bridge.sourceLines),
so a request's or pasted build's "Gain 1 Power Charge every second" is a charge source (MECHBB4's 07:38 finding,
POE2T14359 / 14360: a Spell Totem raised no totem; an UNDERCOUNT)."""
import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import conditions
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

POWER_LINE = "Gain 1 Power Charge every second"


def test_a_timed_power_charge_line_is_a_source_at_its_rate():
    assert conditions._charge_rate(POWER_LINE, "Power", {})[0] == pytest.approx(1.0)


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_custom_lines_are_the_builds_source_lines(engine):
    payload = make_payload(BuildRequest(main_skill="Fireball", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build

    def custom():
        return [line["text"] for line in build.call("sourceLines")["lines"] if line["source"] == "config:custom"]

    assert custom() == []
    build.call("setConfig", vars={"customMods": f"  {POWER_LINE}  \n\n+10 to maximum Life"}, fields=[])
    try:
        assert custom() == [POWER_LINE, "+10 to maximum Life"]  # (trimmed, blank lines dropped, parsed or not)
        texts = [line["text"] for line in build.call("sourceLines")["lines"]]
        assert any(conditions._charge_rate(t, "Power", {}) for t in texts)
    finally:
        build.call("setConfig", vars={"customMods": "nil"}, fields=[])
    assert custom() == []


class _CryBuild:
    """Two Warcry groups (2 pressed on a 4 s cooldown, 3 triggered) for Assumptions.warcry_uses."""

    def __init__(self):
        self.ctx = type("C", (), {"all_gems": {"Infernal Cry": {"skillTypes": ["Warcry"]},
                                           "Seismic Cry": {"skillTypes": ["Warcry"]}}})()
        self.objective = type("O", (), {})()

    def groups(self):
        return [{"index": 2, "gems": [{"name": "Infernal Cry"}]}, {"index": 3, "gems": [{"name": "Seismic Cry"}]}]

    def call(self, what, **kw):
        assert what == "useRates"
        return {"rates": [{"index": 2, "name": "Infernal Cry", "cooldown": 4.0, "speed": 1.0},
                          {"index": 3, "name": "Seismic Cry", "cooldown": 4.0, "speed": 1.0, "triggered": True}]}


def test_a_triggered_warcry_is_no_warcry_use():
    from builder.search.assumptions import Assumptions

    me = type("A", (), {"build": _CryBuild()})()
    uses, how = Assumptions.warcry_uses(me)
    assert uses == pytest.approx(0.25, rel=0.2)  # (the pressed cry alone: its cooldown, the fight's ramp aside)
    assert "Seismic Cry triggered: not a use" in how
