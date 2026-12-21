"""GEMR31 (RESEARCH125 B6(b), MECHR26 row 209): Sulphite Intoxication on you from your own Sulphite Grenades, from the
build's own grenade rate, only while you stand in the blast (or a side group fired at your feet)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import r10_gemr1 as g


class _Build:
    def __init__(self, metres, speed=0.25, main_index=None):
        self.metres = metres
        self.speed = speed

    def groups(self):
        return [{"index": 1, "enabled": True, "gems": [{"name": "Galvanic Shards"}]},
                {"index": 2, "enabled": True, "gems": [{"name": g.SULPHITE}]}]

    def call(self, name, **kw):
        if name == "useRates":
            return {"rates": [{"name": g.SULPHITE, "index": 2, "speed": self.speed, "cooldown": 4.0,
                               "areaRadius": 22}]}
        if name == "getConfig":
            return {"input": {"enemyDistance": self.metres * 10}}
        return {}


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.setattr(g.rules10, "on", lambda: True)
    from builder.search import conditions, models
    monkeypatch.setattr(models, "press_choices", lambda b: {})
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, ch: (1 / 4.0, "its 4 s cooldown", False))


def test_uptime():
    assert g.sulphite_uptime(0.25) == 1.0 and g.sulphite_uptime(0.1) == pytest.approx(0.6)
    assert g.sulphite_uptime(0.0) == 0.0


def _gain(mods):
    return next(m["value"] for m in mods if m["name"] == "DamageGainAsLightning")


def test_main_in_the_blast_gets_it_beyond_gets_none():
    main = SimpleNamespace(name=g.SULPHITE, group=2)
    mods, notes = g.sulphite_for(SimpleNamespace(build=_Build(1.5, speed=0.1)), main)
    assert _gain(mods) == pytest.approx(30 * 0.6) and "within its 2.2 m blast" in notes[0]["basis"]
    mods, notes = g.sulphite_for(SimpleNamespace(build=_Build(6.0, speed=0.1)), main)
    assert mods == [] and "at your feet instead would give 60%" in notes[0]["basis"]


def test_side_group_fired_at_your_feet():
    main = SimpleNamespace(name="Galvanic Shards", group=1)
    mods, notes = g.sulphite_for(SimpleNamespace(build=_Build(6.0)), main)
    assert _gain(mods) == pytest.approx(30.0) and "own feet" in notes[0]["basis"]
    assert {m["name"] for m in mods} == {"DamageGainAsLightning", "ElementalResist", "MovementSpeed"}
    assert g.sulphite_for(SimpleNamespace(build=_Build(6.0)), main, frozenset({g.SULPHITE_ENTRY})) == ([], [])


class _FullBuild(_Build):
    def groups(self):
        return [{**gr, "fullDPS": True} for gr in super().groups()]


def test_a_side_group_at_your_feet_counts_only_the_rest_in_full_dps():
    # (GEMR37, AUDIT106 409v NIT) 0.25 grenades/s, 1/6 a second at your feet keeps 100% uptime; 1/3 of its uses
    # (0.0833 of 0.25) leave the boss, so its Full DPS entry x 1/3 ... the rest (2/3) at the boss
    main = SimpleNamespace(name="Galvanic Shards", group=1)
    mods, notes = g.sulphite_for(SimpleNamespace(build=_FullBuild(6.0)), main)
    assert _gain(mods) == pytest.approx(30.0)  # (the uptime unchanged)
    assert notes[0]["full_dps"] == {g.SULPHITE: pytest.approx(1 - (1 / 6) / 0.25)}
    assert any("not both ways" in r for r in notes[0]["rows"])
    # not in Full DPS (the group isn't scored), in the blast, or a main: no cut
    assert "full_dps" not in g.sulphite_for(SimpleNamespace(build=_Build(6.0)), main)[1][0]
    assert "full_dps" not in g.sulphite_for(SimpleNamespace(build=_FullBuild(1.5)), main)[1][0]
    main = SimpleNamespace(name=g.SULPHITE, group=2)
    assert "full_dps" not in g.sulphite_for(SimpleNamespace(build=_FullBuild(6.0, speed=0.1)), main)[1][0]
