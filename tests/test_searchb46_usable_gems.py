"""SEARCHB46 row 6 (UI10's find): a skill the build can't use never scores in what is delivered, and a Continue never loses a
required one to the button cap. Pure: a stand-in build that reads requirements as PoB does (the highest one counts)."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from builder.search import usable_gems
from builder.search.gems import Gems

LEVELS = {n: 0 if n < 3 else 90 * n // 20 for n in range(1, 41)}  # (gem level -> character level: 20 needs 90)


def skill(name, need="int", support=False, types=("Spell",)):
    return {"name": name, "support": support, "skillTypes": list(types), "reqStr": 0, "reqDex": 0, "reqInt": 0,
            "req" + need.title(): 100}


GEMS = {g["name"]: g for g in [skill("Spark"), skill("Arc"), skill("Boneshatter", "str", types=("Attack",)),
                               skill("Blue", support=True), skill("Blue Two", support=True), skill("Red", "str", support=True)]}


def rows(name):
    key = next(a for a in ("str", "dex", "int") if GEMS[name]["req" + a.title()])
    return [{"level": n, "levelRequirement": LEVELS[n], "str": 0, "dex": 0, "int": 0, key: 0 if n == 1 else n * 8}
            for n in range(1, 41)]


class Build:
    def __init__(self, groups, have=(50, 50, 50), item=0, ignored=()):
        self.rows = [{"index": i + 1, "enabled": True, "fromItem": False, "main": i == 0, "label": "", **g} for i, g in enumerate(groups)]
        self.have, self.item, self.ignored, self.calls = dict(zip(("Str", "Dex", "Int"), have)), item, ignored, []

    def groups(self):
        return [{**g, "gems": [dict(x) for x in g["gems"]]} for g in self.rows]

    def set_group(self, index, gems=None, **kw):
        row = self.rows[index - 1]
        row.update(kw)
        if gems is not None:
            row["gems"] = [{"support": GEMS[g["name"]]["support"], "enabled": True, **g} for g in gems]

    def need(self, a):
        found, supports = [self.item if a == "Int" else 0], 0
        for g in self.rows:
            for gem in g["gems"] if g["enabled"] else []:
                if gem["support"]:
                    supports += 5 * (GEMS[gem["name"]]["req" + a] > 0)
                elif gem["name"] not in self.ignored:
                    found.append(next(r[a.lower()] for r in rows(gem["name"]) if r["level"] == gem["level"]))
        return max(*found, supports)

    def call(self, what, **kw):
        self.calls.append(what)
        if what == "gemRequirements":
            return {"gems": {n: rows(n) for n in kw["names"]}}
        assert what == "stats"
        return {**self.have, **{"Req" + a: self.need(a) for a in self.have}, "GlobalGemAttributeRequirements": 1.0}

    def gem_deltas(self, cases):
        return [({"Blue": 5.0, "Blue Two": 9.0, "Red": 1.0}[self.rows[c["group"] - 1]["gems"][c["slot"] - 1]["name"]], {}) for c in cases]


def gem(name, level=20, **kw):
    return {"name": name, "level": level, "quality": 0, "support": GEMS[name]["support"], "enabled": True, **kw}


def search(build, level=98, turned=None):
    def attributes_round():
        if turned:
            build.have.update(turned)
        return bool(turned)

    return SimpleNamespace(build=build, ctx=SimpleNamespace(level=level, gems=GEMS), gems=SimpleNamespace(relevel_notes=[]),
                           tree=SimpleNamespace(attributes_round=attributes_round), resolve=lambda: build.calls.append("resolve"))


def levels(build):
    return [(g["gems"][0]["name"], g["gems"][0]["level"], g["enabled"]) for g in build.rows]


def test_ui10s_build_gets_the_spark_it_can_use():
    build = Build([{"gems": [gem("Spark")]}], have=(102, 52, 55))
    made = search(build, level=30)
    assert usable_gems.fit(made) and levels(build) == [("Spark", 6, True)]  # (55 Intelligence: level 6 needs 48, 7 needs 56)
    note = made.gems.relevel_notes[0]
    assert note["kept"] == 6 and note["row"].startswith("Spark at level 6, not 20: level 7 needs 56 Intelligence (the build has 55)")
    assert "character level 31 (the build is 30)" in note["row"] and "resolve" in build.calls
    assert not usable_gems.fit(made)  # (nothing left to do)


def test_a_met_build_is_left_alone():
    build = Build([{"gems": [gem("Spark")]}], have=(50, 50, 200))
    assert not usable_gems.fit(search(build)) and levels(build) == [("Spark", 20, True)] and "resolve" not in build.calls


def test_the_tree_pays_first():
    build = Build([{"gems": [gem("Spark")]}])
    assert usable_gems.fit(search(build, turned={"Int": 160})) and levels(build) == [("Spark", 20, True)]


def test_a_one_part_run_leaves_the_tree_alone():
    build = Build([{"gems": [gem("Spark")]}])
    made = search(build, turned={"Int": 160})
    made.ctx.request = SimpleNamespace(focus={"kind": "slot"})
    assert usable_gems.fit(made) and levels(build) == [("Spark", 6, True)]


def test_a_gem_the_builds_lines_make_usable_keeps_its_level():
    build = Build([{"gems": [gem("Spark")]}, {"gems": [gem("Arc")]}], ignored=("Arc",))
    assert usable_gems.fit(search(build)) and levels(build) == [("Spark", 6, True), ("Arc", 20, True)]


def test_an_item_that_needs_more_never_puts_a_gem_back():
    build = Build([{"gems": [gem("Spark")]}], item=170)
    assert usable_gems.fit(search(build)) and levels(build) == [("Spark", 6, True)]


def test_only_the_short_attributes_gems_are_lowered():
    build = Build([{"gems": [gem("Spark")]}, {"gems": [gem("Boneshatter")]}], have=(200, 50, 50))
    assert usable_gems.fit(search(build)) and levels(build) == [("Spark", 6, True), ("Boneshatter", 20, True)]


def test_a_skill_with_no_usable_level_is_off_and_said(monkeypatch):
    hard = [{"level": n, "levelRequirement": 0, "str": 0, "dex": 0, "int": 90 + n} for n in range(1, 41)]
    monkeypatch.setitem(globals(), "rows", lambda name: hard)
    build = Build([{"gems": [gem("Boneshatter")]}, {"gems": [gem("Spark")]}], have=(500, 50, 50))
    build.rows[0]["gems"][0]["enabled"] = False
    made = search(build)
    assert usable_gems.fit(made) and build.rows[1]["enabled"] is False
    assert build.usable_notes == ["Spark can't be used by this build: level 1 needs 91 Intelligence (the build has 50), so it is "
                                  "switched off and counts nothing"]


def test_a_group_switched_off_stays_off_when_its_other_skill_is_lowered(monkeypatch):
    real = rows("Arc")
    hard = [{**r, "int": 90 + r["level"]} for r in real]
    monkeypatch.setitem(globals(), "rows", lambda name: hard if name == "Spark" else real)
    build = Build([{"gems": [gem("Boneshatter", 1)]}, {"gems": [gem("Spark"), gem("Arc")]}], have=(500, 50, 50))
    build.rows[0]["gems"][0]["enabled"] = False
    assert usable_gems.fit(search(build)) and build.rows[1]["enabled"] is False


def test_supports_past_the_attributes_come_out_the_cheapest_first():
    build = Build([{"gems": [gem("Boneshatter", 1), gem("Blue", 1), gem("Blue Two", 1), gem("Red", 1)]}], have=(50, 50, 5))
    assert usable_gems.fit(search(build))
    assert [g["name"] for g in build.rows[0]["gems"]] == ["Boneshatter", "Blue", "Red"]  # (Blue Two's loss: the score stays higher)
    assert "Blue Two out of Boneshatter's group" in build.usable_notes[0]


def test_the_switch(monkeypatch):
    monkeypatch.setenv(usable_gems.SWITCH, "0")
    build = Build([{"gems": [gem("Spark")]}])
    assert not usable_gems.fit(search(build)) and not build.calls


# the button cap of a pasted build ------------------------------------------------------------------------------------------

def group(index, name, main=False, item=False):
    return {"index": index, "enabled": True, "fromItem": item, "main": main, "gems": [{"name": name}]}


def off(groups, main, keep, cap, **known):
    ctx = SimpleNamespace(gems=GEMS, any_gems={**GEMS, **known})
    return [g["gems"][0]["name"] for g in usable_gems.buttons_off(groups, ctx, main, set(keep), cap)]


def test_a_required_skill_never_goes_for_the_button_cap():
    palm = skill("Crackling Palm", types=("Attack", "Persistent"))
    mine = [group(1, "Spark"), group(2, "Crackling Palm", main=True, item=True)]
    assert off(mine, "Crackling Palm", ["Spark"], 1, **{"Crackling Palm": palm}) == []  # (UI10's Continue: Spark was lost)
    assert off(mine, "Crackling Palm", [], 1, **{"Crackling Palm": palm}) == []  # (the main isn't pressed: room for one)
    two = [group(1, "Boneshatter"), group(2, "Spark"), group(3, "Arc", main=True)]
    assert off(two, "Arc", ["Spark"], 2) == ["Boneshatter"]  # (the required one keeps its button, wherever it stands)
    assert off(two, "Arc", [], 2) == ["Spark"] and off(two, "Arc", [], None) == []


# the rows ------------------------------------------------------------------------------------------------------------------

def test_gems_only_the_characters_level_holds_share_one_row():
    build = Build([{"gems": [gem("Spark", 6)]}, {"gems": [gem("Arc", 6)]}], have=(200, 200, 200))
    build.usable_notes = ["said"]
    made = SimpleNamespace(build=build, relevel_notes=[], ctx=SimpleNamespace(gems=GEMS, level=30), held_row=lambda name, level: (
        f"{name} at level {level}: level 7 needs character level 31 (the build is 30)"))
    assert Gems.level_rows(made) == ["Spark 6, Arc 6: the highest a level 30 character can use", "said"]


@pytest.mark.skipif(os.environ.get("POE2_REAL_POB") != "1", reason="real PoB only (POE2_REAL_POB=1)")
def test_the_engine_puts_no_gem_above_the_characters_level():
    from builder.pob.engine import PobEngine

    engine = PobEngine()
    engine.call("newBuild")
    engine.call("setClass", className="Sorceress", ascendancy="Chronomancer")
    for level in (30, 85, 90):
        engine.call("setLevel", level=level)
        made = engine.call("setGroup", gems=[{"name": "Spark", "level": 20, "quality": 0}], fields=[])["group"]
        got = engine.call("groups")["groups"][made["index"] - 1]["gems"][0]["level"]
        need = {r["level"]: r["levelRequirement"] for r in engine.call("gemRequirements", names=["Spark"], maxLevel=20)["gems"]["Spark"]}
        assert need[got] <= level and (got == 20 or need[got + 1] > level), (level, got)
