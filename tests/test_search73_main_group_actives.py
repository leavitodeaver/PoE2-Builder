"""(SEARCH73; GLANCE1's lead (a) via the manager 10 Dec 05:24) gate4.damage_main_group, the fallback for a reference whose
saved main deals nothing, tried only each group's FIRST active gem and skipped the saved group: a totem's or meta gem's
socketed spell (Spell Totem's Grim Pillars, the group's second skill) was never tried. Now every active skill of every
group is tried (setGroup's mainActiveSkill), the saved group's other skills too, and the kept skill's position reaches
fair_reference. No engine needed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import gate4  # noqa: E402


class Engine:
    def __init__(self, groups, saved=1):
        self.groups, self.main, self.active, self.calls = groups, saved, {}, []

    def call(self, name, **kw):
        if name == "groups":
            return {"groups": [{"index": i, "enabled": True, "mainActiveSkill": self.active.get(i, 1),
                                "gems": [{"name": gems[0], "support": False}],
                                "skills": [{"name": s} for s in skills]}
                               for i, (gems, skills) in self.groups.items()], "mainSocketGroup": self.main}
        if name == "setGroup":
            self.calls.append(kw)
            self.main = kw["index"]
            if "mainActiveSkill" in kw:
                self.active[kw["index"]] = kw["mainActiveSkill"]
            return {}
        if name == "facts":
            return {"skillGroups": [{"index": i, "gems": [{"name": g[0], "support": False, "enabled": True,
                                                           "skillTypes": ["Spell"]}]} for i, g in self.groups.items()],
                    "main": (self.main, self.active.get(self.main, 1))}
        raise AssertionError(name)


def _run(monkeypatch, engine, dps):
    monkeypatch.setattr(gate4, "reference_request", lambda name, facts, keystones: facts["main"])
    monkeypatch.setattr(gate4, "own_config_dps", lambda engine_, main: dps.get(main, 0.0))
    return gate4.damage_main_group(engine, "2b75a", [])


def test_a_totems_socketed_spell_in_the_saved_group_is_tried(monkeypatch):
    # saved main group 1: Spell Totem (0) with Grim Pillars as its second skill; group 2 Lingering Illusion (0)
    engine = Engine({1: (["Spell Totem"], ["Spell Totem", "Grim Pillars"]),
                     2: (["Lingering Illusion"], ["Lingering Illusion"])})
    best, rows = _run(monkeypatch, engine, {(1, 2): 328.0})
    assert best == 1
    assert [(r["index"], r["skill"], r["active"]) for r in rows] == [(1, "Grim Pillars", 2), (2, "Lingering Illusion", 1)]
    assert next(r for r in rows if r.get("chosen"))["active"] == 2
    assert engine.calls[-1] == {"index": 1, "main": True, "mainActiveSkill": 2} and engine.active[1] == 2


def test_a_side_groups_second_skill_beats_its_first(monkeypatch):
    engine = Engine({1: (["Herald of Ice"], ["Herald of Ice"]),
                     3: (["Spell Totem"], ["Spell Totem", "Fireball"])})
    best, rows = _run(monkeypatch, engine, {(3, 1): 10.0, (3, 2): 5_000.0})
    assert best == 3 and next(r for r in rows if r.get("chosen"))["active"] == 2


def test_none_deals_damage_the_saved_main_and_its_skill_are_put_back(monkeypatch):
    engine = Engine({1: (["Spell Totem"], ["Spell Totem", "Grim Pillars"]), 2: (["Aura"], ["Aura"])})
    best, rows = _run(monkeypatch, engine, {})
    assert best is None and engine.main == 1 and engine.active[1] == 1
    assert not any(r.get("chosen") for r in rows)
