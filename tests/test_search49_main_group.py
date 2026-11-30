"""SEARCH49 (MECHB78's read of NINJA1 65c05d3477): gate4.damage_main_group picked Hollow Resonance, a bell rung by other
skills' Critical Hits that PoB rates at its Cooldown as if pressed, as a paste's main skill over the pressed skills. A
group whose active skill the player doesn't press (PoB types Triggered / InbuiltTrigger) now ranks after every pressed
group that deals damage, and is still taken when no pressed group does."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import gate4  # noqa: E402

BELL = ["Attack", "Area", "Cooldown", "Triggerable", "Triggered", "InbuiltTrigger", "AttackInPlace"]


class Engine:
    def __init__(self, groups, dps):
        self.groups, self.dps, self.main = groups, dps, 2

    def call(self, name, **kw):
        if name == "groups":
            return {"groups": [{"index": i, "enabled": True, "gems": [{"name": n, "support": False}]}
                               for i, (n, _) in self.groups.items()], "mainSocketGroup": 2}
        if name == "setGroup":
            self.main = kw["index"]
            return {}
        if name == "facts":
            return {"skillGroups": [{"index": i, "gems": [{"name": n, "support": False, "enabled": True, "skillTypes": t}]}
                                    for i, (n, t) in self.groups.items()], "main": self.main}
        raise AssertionError(name)


def _run(monkeypatch, groups, dps):
    engine = Engine(groups, dps)
    monkeypatch.setattr(gate4, "reference_request", lambda name, facts, keystones: facts["main"])
    monkeypatch.setattr(gate4, "own_config_dps", lambda engine_, main: dps[main])
    return gate4.damage_main_group(engine, "65c05d3477", [])


def test_a_pressed_damaging_group_beats_a_self_triggered_bell(monkeypatch):
    groups = {2: ("Shattering Palm", ["Attack"]), 7: ("Hollow Resonance", BELL), 15: ("Tempest Bell", ["Attack", "Area"])}
    best, rows = _run(monkeypatch, groups, {2: 0.0, 7: 900_000.0, 15: 120_000.0})
    assert best == 15
    assert {r["index"]: r["pressed"] for r in rows} == {7: False, 15: True}


def test_the_bell_is_still_taken_when_no_pressed_group_deals_damage(monkeypatch):
    groups = {2: ("Shattering Palm", ["Attack"]), 7: ("Hollow Resonance", BELL), 15: ("Tempest Bell", ["Attack"])}
    best, _ = _run(monkeypatch, groups, {2: 0.0, 7: 900_000.0, 15: 0.0})
    assert best == 7
