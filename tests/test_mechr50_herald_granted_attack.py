"""MECHR50 row 3 (REFBUILD3 U1, an UNDERCOUNT of some 1% on a private build): the Herald of Chayula gem's side reader
dropped Chayula's Will (Archon of Chayula's tornadoes): a skill granted by another skill is in no gem table, so
skill_types_of gave [] and "Attack" wasn't found, though PoB's data marks it an Attack. Now PoB's live activeSkills
`attack` flag decides where the tables give no types. Pure: stand-in builds."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, models

WILL = {"name": models.CHAYULAS_WILL, "speed": 16.03, "HitChance": 83.0, "triggered": True}


def _run(monkeypatch, live_attack: bool, table_types=()):
    monkeypatch.setenv("POE2_RULES", "1.0")
    herald = {"index": 3, "enabled": True, "gems": [{"name": models.HERALD_OF_CHAYULA, "level": 20}],
              "skills": [{"name": models.HERALD_OF_CHAYULA}]}
    main = {"index": 1, "enabled": True, "gems": [], "skills": [{"name": "Tear Through Reality"}], "fullDPS": True}
    archon = {"index": 2, "enabled": True, "gems": [], "fullDPS": True,
              "skills": [{"name": "Archon of Chayula"}, {"name": models.CHAYULAS_WILL}]}
    groups = [main, archon, herald]

    class B(SimpleNamespace):
        def call(self, method, **kw):
            if method == "getConfig":
                return {"input": {}}
            if method == "useRates":
                if kw.get("indices") == [2] and kw.get("actives") == [2]:
                    return {"rates": [WILL]}
                return {"rates": [{"name": "Archon of Chayula", "speed": 0.0}]}
            if method == "groups":
                return {"groups": groups, "mainSocketGroup": 1}
            if method == "activeSkills":
                return {"skills": [{"name": models.CHAYULAS_WILL, "group": 2, "attack": live_attack, "triggered": True},
                                   {"name": "Archon of Chayula", "group": 2, "attack": False}]}
            return {}

        def groups(self):
            return groups

        def main_group(self):
            return main

    seen = {}

    def model(level, hits, other, resist, name, node, forbidden, herald_main, side_):
        seen["side"] = side_
        return 0.0, []

    monkeypatch.setattr(models, "herald_of_chayula_gem_model", model)
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: table_types)
    b = B(ctx=SimpleNamespace(), objective=SimpleNamespace(busy=lambda: 0.0, press_scales={}))
    assumptions.herald_of_chayula_gem(b, SimpleNamespace(name="Tear Through Reality", attack=False), {})
    return seen["side"]


def test_a_granted_attack_with_no_table_types_feeds_decay_by_the_live_flag(monkeypatch):
    side = _run(monkeypatch, live_attack=True)
    assert [n for n, _ in side] == ["Chayula's Will (group 2)"]
    assert side[0][1] == pytest.approx(16.03 * 0.83)  # (a triggered skill keeps PoB's trigger rate)


def test_the_live_flag_off_or_not_an_attack_leaves_it_out(monkeypatch):
    assert _run(monkeypatch, live_attack=False) == []
    monkeypatch.setattr(assumptions, "HERALD_LIVE_ATTACK", False)
    assert _run(monkeypatch, live_attack=True) == []


def test_table_types_still_decide_where_they_exist(monkeypatch):
    # (a skill whose table types say it is no Attack isn't overridden by the live flag)
    assert _run(monkeypatch, live_attack=True, table_types=("Spell",)) == []
