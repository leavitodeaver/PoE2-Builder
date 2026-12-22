"""MECHR64 (the manager 22 Dec 09:50, an OVERCOUNT): Sandblast's Sand Disk is up only what its own Glory pays: no Glory
toward the next one while it is up; the build's other Sand Disks make it last longer. And the Archon tornadoes' hits feed
Glory on real PoB's rows (useRates flags triggered Spells only), with a row without each feeder. Pure: stand-ins."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, decay_hits, mechr1, models

DURATION = 22.84
SAND = {"index": 6, "enabled": True, "gems": [{"name": "Sandblast"}], "mainActiveSkill": 1,
        "skills": [{"name": "Sandblast", "statSets": ["Sandblast", "Sand Disk"]}]}
MAIN = {"index": 1, "enabled": True, "gems": [{"name": "Tear Through Reality"}], "skills": [{"name": "Tear Through Reality"}]}


class Build(SimpleNamespace):
    def groups(self):
        return [MAIN, SAND]

    def main_group(self):
        return MAIN

    def call(self, method, **kw):
        if method == "groups":
            return {"groups": self.groups(), "mainSocketGroup": 1}
        if method == "useRates":
            return {"rates": [{"name": "Sandblast", "speed": 1.26, "hitChance": 100, "hitChanceUse": 100.0,
                               "duration": DURATION, "totalDPS": 1.26 * 962.0}]}
        if method == "activeSkills":
            return {"skills": [{"name": "Sandblast", "group": 6, "disabled": False, "levelStats": {}}]}
        if method == "stats":
            return {"SkillDPS": [{"name": "Sandblast", "dps": 1.26 * 962.0}]}
        if method == "setRates":
            return {"sets": [{"label": "Sand Disk"}]}
        return {}


def _build(**kw):
    return Build(objective=SimpleNamespace(press_scales={"Sandblast": 1 / DURATION / 1.26}, busy=lambda: 0.0), stats={}, **kw)


# --- the disk's life ------------------------------------------------------------------------------------------------------
def test_the_other_sand_disks_make_it_last_longer_up_to_double():
    assert mechr1.sandblast_life(20.0, [])[0] == 20.0
    life, how = mechr1.sandblast_life(20.0, [("Sand Scour", 0.3, "")])  # (0.21 m of radius a second)
    assert life == pytest.approx(20.0 * (1 + 0.10 * 0.21 * life)) and "Sand Scour" in how
    assert mechr1.sandblast_life(20.0, [("Sand Scour", 1.0, ""), ("Cyclone", 3.0, "")])[0] == 40.0
    assert mechr1.sandblast_life(20.0, [("Sand of the Dunes", 0.35, "")])[0] == 40.0  # (0.525 m/s: past the point it doubles)


def test_the_build_reads_the_sand_disk_sets_duration(monkeypatch):
    from builder.preview import buried
    monkeypatch.setattr(buried, "disk_supply", lambda *a, **k: SimpleNamespace(makers=[]))
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = _build()
    monkeypatch.setattr(assumptions.Assumptions, "skill_spot", lambda self, g, n: (6, 1))
    assert a.glory_instances() == {"Sandblast": DURATION}
    assert a.build.sandblast_life[0] == DURATION
    monkeypatch.setattr(mechr1, "SANDBLAST_INSTANCE", False)
    assert a.glory_instances() == {} and a.build.sandblast_life is None


# --- its uses: life + refill ----------------------------------------------------------------------------------------------
def _plan(main="Tear Through Reality", life=DURATION, rows=None):
    rows = rows or [{"name": "Cyclone", "index": 3, "hits": 1.0, "attack": True, "types": ["Chaos"], "how": "Cyclone"},
                    {"name": "Sandblast", "index": 6, "hits": 6.67, "attack": True, "types": ["Chaos"], "how": "its disk"}]
    skill = SimpleNamespace(name=main, attack=False, group=1, level_stats={}, cooldown=0.0, cooldown_recovery=1.0)
    own = SimpleNamespace(name="Sandblast", attack=True, group=6, level_stats={}, cooldown=0.0, cooldown_recovery=1.0)
    return models.glory_plan(["Sandblast"], {"Speed": 0.0, models.GLORY_ROWS: rows, "_glory_instances": {"Sandblast": life}},
                             skill, [own], [])


def test_a_use_waits_out_the_disk_then_the_refill():
    (uses, cost), how = _plan()[0]["Sandblast"], _plan()[1]
    refill = cost / (10.0 * models.merged_gains(0.0, 0.0, 1.0))  # (Cyclone's hits alone: its own disk's give it nothing)
    assert uses == pytest.approx(1 / (DURATION + refill), rel=1e-6)
    assert "no Glory while its 22.84 s instance is up" in how
    assert _plan(life=2 * DURATION)[0]["Sandblast"][0] == pytest.approx(1 / (2 * DURATION + refill), rel=1e-6)


def test_a_main_sandblast_waits_out_its_disk_too(monkeypatch):
    """(MECHR65: its disk's hits are counted now, tests/test_mechr65_sandblast_main.py, so the wait is charged)"""
    assert _plan(main="Sandblast")[0]["Sandblast"][0] == pytest.approx(_plan()[0]["Sandblast"][0], rel=1e-6)
    monkeypatch.setattr(models, "SANDBLAST_MAIN", False)
    assert _plan(main="Sandblast")[0]["Sandblast"][0] > 1 / DURATION  # (one hit a use, no wait: as before)


# --- the readers of the disk ----------------------------------------------------------------------------------------------
def test_every_reader_takes_the_same_uptime():
    b = _build(glory_pays={"Sandblast": 0.02}, sandblast_life=(40.0, "its life"))
    assert mechr1.sandblast_held(b, 1 / DURATION, DURATION) == (0.02, 40.0, "its life")
    assert decay_hits.sandblast_ticks(b, SAND, 1, b.objective.press_scales) == pytest.approx(0.8 / mechr1.DISK_HIT_S)
    total, notes = assumptions.sandblast_disk(b, None, {})
    counted = 1.26 * 962.0 * b.objective.press_scales["Sandblast"]
    assert total == pytest.approx(0.8 * 962.0 / mechr1.DISK_HIT_S - counted, rel=1e-3)
    basis = notes[0]["basis"]
    assert "up 80% of the fight" in basis and "row, up all fight" in basis
    assert mechr1.sandblast_disks(0.02, 40.0)[0] == pytest.approx(0.8 / mechr1.DISK_HIT_S)


def test_no_glory_plan_read_yet_keeps_the_given_uses():
    b = _build()
    assert mechr1.sandblast_held(b, 0.05, DURATION) == (0.05, DURATION, "")
    assert mechr1.sandblast_held(_build(sandblast_life=(40.0, "x")), 0.05, DURATION)[:2] == (0.05, 40.0)


# --- the tornadoes' row ---------------------------------------------------------------------------------------------------
ARCHON = {"index": 7, "enabled": True, "gems": [{"name": "Archon of Chayula"}],
          "skills": [{"name": "Archon of Chayula"}, {"name": models.CHAYULAS_WILL}]}


def test_every_glory_skill_reads_the_tornadoes_once():
    """THE USER's build, POE2T37156: the side rows held the tornado already, in the Archon's own group: the Archon's plan left
    it out as its own, and Sandblast's read it twice."""
    class WillBuild(Build):
        def groups(self):
            return [MAIN, SAND, ARCHON]

        def call(self, method, **kw):
            if method == "useRates" and kw["indices"] == [7]:
                return {"rates": [{"name": models.CHAYULAS_WILL, "speed": 17.0, "hitChance": 100, "HitChance": 100.0}]}
            if method == "activeSkills":
                return {"skills": [{"name": n, "group": g, "attack": True, "disabled": False,
                                    "triggered": n == models.CHAYULAS_WILL}
                                   for n, g in (("Sandblast", 6), ("Archon of Chayula", 7), (models.CHAYULAS_WILL, 7))]}
            return super().call(method, **kw)

    b = WillBuild(objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0), stats={}, side_rows=[
        {"name": models.CHAYULAS_WILL, "index": 7, "hits": 17.0, "types": ["Physical", "Chaos"], "ignite": 0.2, "how": "PoB's"}])
    rows = [r for r in conditions.glory_rows(b, SimpleNamespace(name="Tear Through Reality")) if r["name"] == models.CHAYULAS_WILL]
    assert len(rows) == 1 and rows[0]["types"] == ["Physical", "Chaos"] and rows[0]["ignite"] == 0.2
    skills = [SimpleNamespace(name=n, group=g) for n, g in (("Archon of Chayula", 7), ("Sandblast", 6))]
    for name, event in (("Archon of Chayula", "chaos hit"), ("Sandblast", "attack hit")):
        got = models._glory_with_rows({}, {event: 10}, {models.GLORY_ROWS: rows}, name, skills)[0]
        assert got[event] == pytest.approx(17.0)


# --- the tornadoes' note --------------------------------------------------------------------------------------------------
def test_the_tornado_note_says_what_each_feeder_is_worth():
    tornado = SimpleNamespace(group=1)
    mods, notes, _ = models.chayulas_will_model(tornado, 0.08, "how", 14.0, 10.0, without=[
        ("its own tornadoes' hits", 0.07), ("Sandblast's Sand Disk", 0.08)])
    note = notes[0]
    assert "without its own tornadoes' hits refilling its Glory: 14.70 attacks/s" in note["play"]
    assert "14.70 attacks/s" in note["basis"] and "Sandblast" not in note["play"]  # (worth nothing: no row)
    plain = models.chayulas_will_model(tornado, 0.08, "how", 14.0, 10.0)
    assert plain[0] == mods and "refilling" not in plain[1][0]["play"]
