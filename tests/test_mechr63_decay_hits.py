"""MECHR63 row 1 (a private build): every hit that inflicts Herald of Chayula's Decay is counted once, with the 1.0
passive held or not; PoB's weapon-hit entry for the Herald comes out; the Archon tornadoes and the Sandblast disk feed
Glory. Pure: stand-in builds."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import new_nodes, soul
from builder.search import assumptions, conditions, decay_hits, mechr1, models

TYPES = {"Tear Through Reality": ("Attack",), "Cyclone": ("Attack",), "Volcanic Eruption": ("Attack",),
         "Sandblast": ("Attack",), "Moonbeam": ("Attack",), "Living Bolt": ("Attack",), "Valako's Charge": ("Spell",),
         "Lightning Strike": ("Attack",)}
MAIN = {"index": 1, "enabled": True, "gems": [{"name": "Tear Through Reality"}], "fullDPS": True,
        "skills": [{"name": "Tear Through Reality"}]}
HERALD = {"index": 2, "enabled": True, "gems": [{"name": models.HERALD_OF_CHAYULA, "level": 19}], "fullDPS": True,
          "skills": [{"name": models.HERALD_OF_CHAYULA}]}
CYCLONE = {"index": 3, "enabled": True, "fullDPS": True,
           "gems": [{"name": "Cyclone"}, {"name": "Volcanic Eruption", "support": True}],
           "skills": [{"name": "Cyclone"}, {"name": "Volcanic Eruption"}]}


class Build:
    def __init__(self, groups, rates, press=None, node=False, active=(), lines=(), level=89):
        self._groups, self._rates, self._active, self._lines = groups, rates, list(active), list(lines)
        self.objective = SimpleNamespace(busy=lambda: 0.0, press_scales=dict(press or {}), entry_scales={})
        self.ctx = SimpleNamespace(level=level)
        self.class_ascendancy = "Acolyte of Chayula"
        self.new_nodes = ["Herald of the Dreamer"] if node else []
        self.stats = {}

    def groups(self):
        return self._groups

    def main_group(self):
        return self._groups[0]

    def call(self, method, **kw):
        if method == "groups":
            return {"groups": self._groups, "mainSocketGroup": 1}
        if method == "stats":
            return {"Speed": 0.4, "HitChance": 100.0}
        if method == "useRates":
            return {"rates": [self._rates.get((i, a, tuple(kw.get("statSets") or ())), {})
                              for i, a in zip(kw["indices"], kw["actives"])]}
        if method == "activeSkills":
            return {"skills": self._active}
        if method == "getConfig":
            return {"input": {"enemyChaosResist": 0.0}}
        if method == "sourceLines":
            return {"lines": [{"text": t} for t in self._lines]}
        if method == "facts":
            return {"ascendClassName": self.class_ascendancy, "passives": [{"name": n} for n in self.new_nodes]}
        return {}


@pytest.fixture(autouse=True)
def _tables(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: TYPES.get(name, ()))
    monkeypatch.setattr(assumptions, "main_time_share", lambda build, main: 1.0)
    monkeypatch.setattr(assumptions, "main_use_cut", lambda *a, **k: 1.0)


def _row(name, speed, **more):
    return {"name": name, "speed": speed, "HitChance": 100.0, "TotalDPS": 10.0, **more}


MAIN_SKILL = SimpleNamespace(name="Tear Through Reality", attack=True)
RATES = {(3, 1, ()): _row("Cyclone", 4.0), (3, 2, ()): _row("Volcanic Eruption", 1.4)}


def test_the_passive_and_the_gem_read_the_same_hits():
    """A private build read a 24th of the DPS with the 1.0 tree on that it read with it off: one number now."""
    per = models.decay_from_hits(models.HERALD_OF_CHAYULA, 1.0, 19)
    want = (0.4 + 4.0 * 0.25 + 4.0 * 0.25) * per  # (the main, Cyclone at its press share, one Eruption a Cyclone hit)
    got = []
    for node in (False, True):
        b = Build([MAIN, CYCLONE, HERALD], RATES, {"Cyclone": 0.25}, node=node)
        dps, notes = assumptions.herald_of_chayula_gem(b, MAIN_SKILL, {})
        got.append(dps)
        assert "Cyclone (group 3) 1.00" in notes[0]["basis"] and "Volcanic Eruption (group 3) 1.00" in notes[0]["basis"]
        _m, node_notes, added = new_nodes.new_nodes_model(b, MAIN_SKILL, {})
        assert added == 0.0 and not any("explosions" in n["label"] for n in node_notes)
        if node:  # (Soul Extraction's reader gets the same Decay)
            assert b.decay_sources == [("Herald of Chayula", pytest.approx(want), 1.0)]
    assert got == [pytest.approx(want), pytest.approx(want)]


def test_the_passive_without_its_skill_in_a_group_still_counts():
    b = Build([MAIN, CYCLONE], RATES, {"Cyclone": 0.25}, node=True)
    assert assumptions.herald_of_chayula_gem(b, MAIN_SKILL, {})[0] == pytest.approx(
        2.4 * models.decay_from_hits(models.HERALD_OF_CHAYULA, 1.0, 19))
    assert assumptions.herald_of_chayula_gem(Build([MAIN, CYCLONE], RATES), MAIN_SKILL, {}) == (0.0, [])


def test_increased_decay_inflicted_reaches_the_heralds_own_decay_once(monkeypatch):
    plain = assumptions.herald_of_chayula_gem(Build([MAIN, HERALD], {}), MAIN_SKILL, {})[0]
    lines = ["17% increased Decay inflicted"] * 3
    b = Build([MAIN, HERALD], {}, node=True, lines=lines)
    new_nodes.new_nodes_model(b, MAIN_SKILL, {})  # (the passive's source is there too: the reader leaves it out)
    assert assumptions.herald_of_chayula_gem(b, MAIN_SKILL, {})[0] == pytest.approx(plain * 1.51)
    assert soul.decay_sources(b)[0][0][1] == pytest.approx(plain * 1.51)


def test_a_triggered_part_is_held_to_its_makers_hits_or_its_own_models_rate():
    frenzy = {"index": 4, "enabled": True, "gems": [{"name": "Combat Frenzy"}],
              "skills": [{"name": "Combat Frenzy"}, {"name": "Moonbeam"}]}
    b = Build([MAIN, frenzy], {(4, 1, ()): {"name": "Combat Frenzy", "speed": 0.0},
                               (4, 2, ()): _row("Moonbeam", 0.73, triggered=True)})
    assert decay_hits.attack_hits(b, MAIN_SKILL).side == [("Moonbeam (group 4)", pytest.approx(0.73))]  # (no model yet)
    decay_hits.publish(b, "Moonbeam", 0.001)
    assert decay_hits.attack_hits(b, MAIN_SKILL).side == [("Moonbeam (group 4)", pytest.approx(0.001))]
    # a rate this tool set itself (Chayula's Will's triggerRate) stands
    b = Build([MAIN, CYCLONE], RATES, {"Cyclone": 0.0})
    assert decay_hits.attack_hits(b, MAIN_SKILL).side == []  # (Cyclone never pressed: no Eruption either)
    b.trigger_rated = {"Volcanic Eruption"}
    assert decay_hits.attack_hits(b, MAIN_SKILL).side == [("Volcanic Eruption (group 3)", pytest.approx(1.4))]


@pytest.mark.parametrize("maker, want", [("Valako's Charge", []), ("Lightning Strike", [0.03])])
def test_a_spells_living_bolts_are_no_attack_hits(maker, want):
    """1.0: "the Matching one": a Spell's Living Lightning fires Spell Bolts. PoB lists one bolt of each kind."""
    g = {"index": 5, "enabled": True, "gems": [{"name": maker}],
         "skills": [{"name": maker}, {"name": "Living Bolt"}, {"name": "Living Bolt"}]}
    active = [{"group": 5, "name": maker, "attack": maker == "Lightning Strike"},
              {"group": 5, "name": "Living Bolt", "attack": True}, {"group": 5, "name": "Living Bolt", "attack": False}]
    b = Build([MAIN, g], {(5, 1, ()): _row(maker, 0.03, triggered=True), (5, 2, ()): _row("Living Bolt", 0.3, triggered=True),
                          (5, 3, ()): _row("Living Bolt", 0.3, triggered=True)}, active=active)
    assert [h for _n, h in decay_hits.attack_hits(b, MAIN_SKILL).side if _n.startswith("Living")] == [
        pytest.approx(w) for w in want]


SAND = {"index": 6, "enabled": True, "gems": [{"name": "Sandblast"}], "fullDPS": True,
        "skills": [{"name": "Sandblast", "statSets": ["Base", "Sand Disk"]}]}
SAND_RATES = {(6, 1, ()): _row("Sandblast", 1.0), (6, 1, (2,)): _row("Sandblast", 1.0, duration=20.0, weapons="alternate")}


def test_the_sandblast_disk_counts_its_ticks_not_one_hit_a_use():
    for press, up in ((0.05, 1.0), (0.025, 0.5), (0.0, 0.0)):
        side = decay_hits.attack_hits(Build([MAIN, SAND], SAND_RATES, {"Sandblast": press}), MAIN_SKILL).side
        assert sum(h for _n, h in side) == pytest.approx(up / mechr1.DISK_HIT_S * 2)  # (both weapons a tick)


def test_a_spell_main_beside_attacks_still_explodes_but_a_decay_remover_doesnt():
    dps = models.herald_of_chayula_gem_model
    assert dps(20, 0.0, [], 0.0, "Fireball", side=[("Cyclone", 2.0)])[0] == pytest.approx(216.0)
    assert dps(20, 0.0, [("Contagion", 47.0, 1.0)], 0.0, "Fireball")[0] == 0.0  # (as before: no Attack hits at all)
    assert dps(20, 0.0, [], 0.0, "Soul Extraction", side=[("Cyclone", 2.0)], remover_main=True)[0] == 0.0


def test_the_old_reading_is_one_switch_away(monkeypatch):
    monkeypatch.setattr(decay_hits, "ONE_READER", False)
    side = decay_hits.attack_hits(Build([MAIN, CYCLONE, SAND], {**RATES, **SAND_RATES}, {"Cyclone": 0.25}), MAIN_SKILL).side
    assert [round(h, 3) for _n, h in side] == [1.0, 1.4, 1.0]


# --- Glory: the Archon tornadoes and the Sandblast disk -----------------------------------------------------------------
ARCHON = {"index": 7, "enabled": True, "gems": [{"name": "Archon of Chayula"}],
          "skills": [{"name": "Archon of Chayula"}, {"name": models.CHAYULAS_WILL}]}


def _glory_build(will_speed):
    names = ["Tear Through Reality", "Archon of Chayula", models.CHAYULAS_WILL, "Sandblast"]
    # (MECHR64: the real rows' shape: useRates flags a triggered Spell only, activeSkills flags the tornado, an Attack)
    b = Build([MAIN, ARCHON, SAND], {**SAND_RATES, (7, 2, ()): _row(models.CHAYULAS_WILL, will_speed, ChaosHitAverage=5.0)},
              {"Sandblast": 0.05}, active=[{"name": n, "attack": True, "disabled": False, "group": 7,
                                            "triggered": n == models.CHAYULAS_WILL} for n in names])
    b.side_rows = [{"name": "Sandblast", "index": 6, "hits": 0.05, "types": ["Chaos"], "how": "Sandblast"}]
    return b


def test_the_tornadoes_and_the_disk_feed_glory(monkeypatch):
    rows = {r["name"]: r for r in conditions.glory_rows(_glory_build(15.0), MAIN_SKILL)}
    assert rows[models.CHAYULAS_WILL]["hits"] == pytest.approx(15.0) and rows[models.CHAYULAS_WILL]["types"] == ["Chaos"]
    assert rows["Sandblast"]["hits"] == pytest.approx(2 / mechr1.DISK_HIT_S)
    events, uses, how = models._glory_with_rows({}, {"chaos hit": 20}, {models.GLORY_ROWS: list(rows.values())},
                                                models.ARCHON_OF_CHAYULA)
    assert events["chaos hit"] == pytest.approx(15.0 + 2 / mechr1.DISK_HIT_S) and "tornadoes" in how
    # an Archon never called makes no tornadoes: no row, so it can't start itself
    assert models.CHAYULAS_WILL not in {r["name"] for r in conditions.glory_rows(_glory_build(0.0), MAIN_SKILL)}
    # Sandblast's own disk doesn't feed Sandblast (an instance of it is active)
    assert models._glory_with_rows({}, {"attack hit": 10}, {models.GLORY_ROWS: list(rows.values())},
                                   "Sandblast")[0]["attack hit"] == pytest.approx(15.0)
    monkeypatch.setattr(models, "WILL_FEEDS_GLORY", False)
    assert models.CHAYULAS_WILL not in {r["name"] for r in conditions.glory_rows(_glory_build(15.0), MAIN_SKILL)}


def test_beside_a_decay_remover_each_press_loses_a_second_of_decay(monkeypatch):
    """MECHR65, an OVERCOUNT: a press Consumes the Decay, which leaves the boss immune to it for 1 s; at the indicator's
    cadence (a Decay remover in the build) that second's Decay is lost, and the press comes a second later."""
    from builder.search import flasks, persist_press

    monkeypatch.setattr(persist_press, "decay_removers", lambda build: ("Soulrend",))
    monkeypatch.setattr(flasks, "fight_length", lambda build, boss: (100.0, "a stand-in"))
    rates, dps, notes = {}, {}, {}
    monkeypatch.setattr(persist_press, "record", lambda build, name, rate, how: rates.__setitem__(on, rate))
    for on in (False, True):
        monkeypatch.setattr(persist_press, "DECAY_IMMUNE", on)
        dps[on], notes[on] = assumptions.herald_of_chayula_gem(Build([MAIN, CYCLONE, HERALD], RATES), MAIN_SKILL, {})
    assert rates[True] == pytest.approx(1 / (1 / rates[False] + 1)) and 0 < rates[True] < rates[False]
    assert dps[True] == pytest.approx(dps[False] * (1 - rates[True]))
    assert notes[True][0]["value"] == f"{dps[True]:,.1f} DPS" and "immune to Decay" in notes[True][0]["basis"]
    assert "immune to Decay" not in notes[False][0]["basis"]
