"""RAMP15 (real PoB; coverage, COVU4 family 1): a Supporting Fire main reaches fight_ramp.main_volleys end to end (the
bridge's group gem name, PoB's Minion.* use fields), and the real fight places its volleys. Needs the game-data dump."""
from __future__ import annotations

import faulthandler

import pytest


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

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


class _Obj:
    def __init__(self, dps):
        self.whole_scales, self._dps, self.life_factor, self.uptime_factor = {}, dps, 1.0, 1.0

    def dps(self, stats):
        return self._dps

    def whole(self):
        return 1.0


class _Real:
    """The engine's own answers behind main_uses_scale's build calls."""

    def __init__(self, engine, dps):
        self.engine, self.objective = engine, _Obj(dps)
        self.stats = {"Minion.CombinedDPS": dps, "CombinedDPS": 0.0}

    def call(self, what, **kw):
        return self.engine.call(what, **kw)

    def main_group(self):
        result = self.engine.call("groups")
        return result["groups"][result["mainSocketGroup"] - 1]


def test_supporting_fire_main_reaches_the_volley_model(engine, monkeypatch):
    from builder.search import conditions as C
    from builder.search import fight_ramp as fr

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Supporting Fire 20/0 1", main=True)
    b = _Real(engine, 1.0)
    assert fr.main_volleys(b) == ("Supporting Fire", 6, 0.75, 0.25), b.main_group()
    fields = [*fr.USES_FIELDS, *(f"Minion.{f}" for f in fr.USES_FIELDS), "Minion.UseTime"]
    st = engine.call("stats", fields=fields)
    print("Supporting Fire fields:", st)
    dps = float(st.get("Minion.CombinedDPS") or 0)
    assert dps > float(st.get("CombinedDPS") or 0) and float(st.get("Minion.Speed") or 0) > 0, st
    b = _Real(engine, dps)
    b.stats = {"Minion.CombinedDPS": dps, "CombinedDPS": float(st.get("CombinedDPS") or 0)}
    monkeypatch.setattr(C, "boss_pool", lambda name, reading=None: dps * 4.0)  # (a 4 s fight)
    notes = fr.main_uses_scale(b)
    print("note:", notes)
    assert notes and "6 volleys 0.75 s apart" in notes[0]["basis"]
    spread = b.objective.whole_scales[fr.USES_KEY]
    # (RAMP16, POE2T10647: real PoB's Supporting Fire is a 10 s cooldown main with one stored use ready at the start, so
    # a 4 s fight lands more than the steady 0.40 uses (x1.653 > 1): the volleys' effect is against PoB's all-at-once,
    # the same fight with the use landing whole, not against 1.0)
    at_once = _Real(engine, dps)
    at_once.stats = dict(b.stats)
    monkeypatch.setattr(fr, "VOLLEY_SKILLS", {})
    fr.main_uses_scale(at_once)
    whole = at_once.objective.whole_scales[fr.USES_KEY]
    print("volleys spread:", spread, "all at once:", whole)
    assert spread < whole


def test_a_reaver_main_reaches_the_enrage_model(engine):
    from builder.search import models
    from builder.search.assumptions import Assumptions

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Skeletal Reaver 20/20 1", main=True)  # (RAMP16, POE2T10648: the GEM's name)

    class B:
        def call(self, what, **kw):
            return engine.call(what, **kw)

        def main_group(self):
            result = engine.call("groups")
            return result["groups"][result["mainSocketGroup"] - 1]

        def groups(self):
            return engine.call("groups")["groups"]

    a = Assumptions.__new__(Assumptions)
    a.build = B()
    names = [s.get("name") for s in engine.call("activeSkills")["skills"]]
    assert models.ENRAGE_SUMMON in names, names
    mods, notes = a.reaver_enrage()
    print("Reaver:", notes)
    assert notes and notes[0]["entry"] == models.ENRAGE_ENTRY and "hits a second" in notes[0]["basis"]
    assert "x1.20 Rage effect from quality" in notes[0]["basis"], notes  # (RAMP16: the gem's 20% quality reaches it)
