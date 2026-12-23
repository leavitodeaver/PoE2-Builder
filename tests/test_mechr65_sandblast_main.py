"""MECHR65 row 1 (the manager 22 Dec 13:50, a large UNDERCOUNT): a MAIN Sandblast's Sand Disk hits every 0.15 s over its life,
both weapons a tick while dual wielding (exactly x2), up only what its Glory pays; its ailments and on-hit readers take the
same hits; a Glory-gated main needs only its own uses' time. And (an OVERCOUNT) what the disk leaves on the boss is there at
most while the disk is up and one duration after it. Pure: stand-ins; real PoB POE2T37240 / 37241 / 37243."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, mechr1, models, refbuild2

LIFE = 13.0
DISK = {"index": 1, "enabled": True, "mainActiveSkill": 1, "gems": [{"name": "Sandblast"}],
        "skills": [{"name": "Sandblast", "statSets": ["Sandblast", "Sand Disk"]}]}
COPY = {**DISK, "index": 6}


class Build(SimpleNamespace):
    def groups(self):
        return self.listed

    def main_group(self):
        return DISK

    def call(self, method, **kw):
        if method == "groups":
            return {"groups": self.groups(), "mainSocketGroup": 1}
        if method == "useRates":
            return {"rates": [{"name": "Sandblast", "speed": 0.04, "duration": LIFE, "totalDPS": 0.04 * 100.0,
                               "weapons": self.weapons}]}
        if method == "stats":
            return dict(self.out)
        return {}


def _main(listed=(DISK,), weapons="main", out=None, uses=0.04, copies=1):
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = Build(listed=list(listed), weapons=weapons, out=out or {"Speed": uses}, sandblast_life=(LIFE, "its Duration"),
                    objective=SimpleNamespace(press_scales={}), stats={})
    skills = [{"name": "Sandblast", "group": 1 + 5 * i, "disabled": False} for i in range(copies)]
    return a, *a.sandblast_main(skills, "Sandblast", uses)


def _dps(mods):
    return next(m for m in mods if m.get("name") == "DPS")


# --- its hits -------------------------------------------------------------------------------------------------------------
def test_a_use_hits_every_tick_of_the_disks_life_and_both_swords_exactly_double():
    up, k = mechr1.sandblast_main_hits(0.04, LIFE)
    assert up == pytest.approx(0.04 * LIFE) and k == pytest.approx(LIFE / 0.15)
    assert mechr1.sandblast_main_hits(0.04, LIFE, 2.0) == (up, pytest.approx(2 * k))
    assert mechr1.sandblast_main_hits(0.0, LIFE) == (0.0, 0.0)  # (no Glory source: no use, no hit)
    up, k = mechr1.sandblast_main_hits(0.2, LIFE)  # (one disk at a time: never more than up all fight)
    assert up == 1.0 and 0.2 * k == pytest.approx(1 / 0.15)


def test_the_build_puts_them_on_its_damage_and_on_the_on_hit_readers():
    a, mods, notes = _main()
    k = LIFE / 0.15
    assert _dps(mods)["value"] == pytest.approx(100 * (k - 1), rel=1e-4) and "group" not in _dps(mods)
    keys = {m["key"]: m["value"] for m in mods if m["kind"] == "SkillData"}
    assert keys == {models.SPREAD_KEY: pytest.approx(k, rel=1e-4), models.SPREAD_LIFE_KEY: LIFE}
    assert models.hit_cut_of(mods, None, "Sandblast") == 1.0  # (hits over the disk's life: not a cut or raise of its time)
    assert a.build.sand_disks[0] == pytest.approx(0.04 * LIFE / 0.15) and a.build.sand_disks[3] == "Sandblast"
    assert "x 100 a hit" in notes[0]["basis"] and "up 52% of the fight" in notes[0]["basis"]
    two = _main(weapons="alternate")
    assert _dps(two[1])["value"] + 100 == pytest.approx(2 * (_dps(mods)["value"] + 100), rel=1e-4)
    assert "one hand a tick" in two[2][0]["basis"]


def test_the_damage_a_hit_is_read_without_the_line_already_in_pob():
    k = LIFE / 0.15
    _, _, notes = _main(out={"Speed": 0.04, models.SPREAD_HITS: k})
    assert f"x {100 / k:,.0f} a hit" in notes[0]["basis"]


def test_no_use_no_set_another_main_or_the_switch_off_is_nothing(monkeypatch):
    assert _main(uses=0.0)[1:] == ([], [])
    a = _main()[0]
    assert a.sandblast_main([], "Tear Through Reality", 0.04) == ([], [])
    monkeypatch.setattr(models, "SANDBLAST_MAIN", False)
    assert _main()[1:] == ([], [])


def test_a_second_copy_never_takes_the_mains_line_nor_adds_a_second_disk():
    assert _dps(_main(listed=(DISK, COPY), copies=2)[1])["group"] == 1
    b = Build(listed=[DISK, COPY], weapons="main", out={}, objective=SimpleNamespace(press_scales={"Sandblast": 1.0}), stats={})
    total, notes = assumptions.sandblast_disk(b, SimpleNamespace(name="Sandblast"), {})
    assert total == 0.0 and len(notes) == 1 and "UNDERCOUNT" in notes[0]["basis"]


# --- who reads them -------------------------------------------------------------------------------------------------------
MAIN = {"Speed": 0.04, "HitChance": 100.0, "CritChance": 10.0, models.SPREAD_HITS: 80.0, models.SPREAD_LIFE: 12.0}


def test_the_hit_readers_count_them_and_the_use_readers_dont():
    assert models.hits_per_second(MAIN) == pytest.approx(3.2) and models.crits_per_second(MAIN) == pytest.approx(0.32)
    assert models.at_main_share({**MAIN, "_main_share": 0.5})["Speed"] == pytest.approx(0.02)
    assert models.hits_per_second(models.at_main_share({**MAIN, "_main_share": 0.5})) == pytest.approx(1.6)
    assert models.hits_per_second({**MAIN, "LedgerNoHit": 1}) == 0.0
    assert models.spread_hits({}) == 1.0 and models.spread_hits({models.SPREAD_HITS: "x"}) == 1.0


def test_an_ailment_ends_with_the_disk_and_its_own_duration():
    sure = {**MAIN, "ShockChancePerHit": 100.0, "ShockDuration": 8.0}
    assert conditions.ailment_uptime(sure, "Shock") == pytest.approx(0.04 * (12.0 + 8.0))  # (was 100%: hits read as even)
    small = {**sure, "ShockChancePerHit": 1.0}
    even = 1 - conditions.periodic_absent(0.01, 3.2 * 8.0)
    assert conditions.ailment_uptime(small, "Shock") == pytest.approx(min(even, 0.8))
    plain = {k: v for k, v in sure.items() if k not in (models.SPREAD_HITS, models.SPREAD_LIFE)}
    assert conditions.ailment_uptime(plain, "Shock") == pytest.approx(0.04 * 8.0)  # (any other main: as before)


def test_pobs_even_ignite_is_held_to_the_same_share():
    st = {**MAIN, "IgniteChancePerHit": 50.0, "IgniteDuration": 4.0, "IgniteStackPotential": 6.4}
    scale, how = conditions.flammability_ignite_scale(st)
    assert scale == pytest.approx(0.04 * (12.0 + 4.0)) and how


def test_its_bleeding_and_poison_are_held_too():
    out = {"Speed": 0.04, "BleedStackPotential": 0.5, "PoisonStackPotential": 0.0001}
    mods = _main(out=out)[1]
    held = [m for m in mods if m.get("name") == "AilmentMagnitude"]
    assert [m["keywordFlags"] for m in held] == [["Bleed"]]  # (Poison's few stacks are under its share: PoB's own)
    assert held[0]["value"] == pytest.approx(100 * (0.04 * (LIFE + 5.0) - 1), rel=1e-4)


def test_the_side_disks_ailments_too():
    row = {"Speed": 1.0, "IgniteDPS": 100.0, "IgniteStackPotential": 1.0, "IgniteStacksMax": 1}
    assert refbuild2.disk_ailment_model(row, 3.0, {})[0] == pytest.approx(100.0)
    added, note = refbuild2.disk_ailment_model(row, 3.0, {}, None, {"Ignite": 0.6})
    assert added == pytest.approx(60.0) and "held to 60% of the fight" in note["basis"]
    assert mechr1.disk_window(0.04, 12.0, "Ignite", {}) == pytest.approx(0.64)
    assert mechr1.disk_window(0.04, 12.0, "Ignite", {"IgniteDuration": 8.0}) == pytest.approx(0.8)


# --- its time -------------------------------------------------------------------------------------------------------------
def test_a_glory_gated_main_needs_only_its_uses_time():
    row = {"index": 1, "name": "Sandblast", "speed": 0.04, "castTime": 0.75, "totalDPS": 50.0, "combinedDPS": 50.0}
    side = {"index": 7, "name": "Cyclone", "speed": 2.0, "totalDPS": 90.0, "combinedDPS": 90.0}
    assert models.main_need(row) is None and models.main_need(row, True) == pytest.approx(0.03)
    assert models.main_need({**row, "castRate": 2.0}, True) == pytest.approx(0.02)
    spent = lambda: [{"rate": side, "ratio": 0.4, "time": 0.4, "weight": 90.0, "full": 90.0}]
    scales, notes = models.player_time_ledger([row, side], row, spent(), {}, [], models.TimeAsks(free="", paced=True))
    assert scales["Sandblast"] == pytest.approx(1.0) and scales[models.MAIN_SHARE] == pytest.approx(1.0)
    assert scales["Cyclone"] == pytest.approx(0.4) and "its Glory leaves the rest" in notes[-1]["basis"]
    scales, _ = models.player_time_ledger([row, side], row, spent(), {}, [], models.TimeAsks(free=""))
    assert scales["Sandblast"] == pytest.approx(0.6)  # (before: it lost the presses' share)


# --- timed buffs and gains on a cooldown (AUDIT109 A67-555) ---------------------------------------------------------------
# 0.03 uses a second, a 14.5 s disk: up 43.5% of the fight, 200 hits a use
SPREAD = {"Speed": 0.03, "HitChance": 100.0, "CritChance": 5.0, models.SPREAD_HITS: 200.0, models.SPREAD_LIFE: 14.5}
EVEN = {"Speed": 6.0, "HitChance": 100.0, "CritChance": 5.0}  # (the same 6 hits a second, evenly)
SIDE = {"_side_rows": [{"name": "Cyclone", "index": 2, "hits": 3.0, "crits": 0.1, "melee": True, "flagged": False,
                        "how": "Cyclone 3.00 hits/s"}]}


def test_an_on_hit_buff_is_up_while_the_disk_or_another_skill_hits():
    line = "Gain Onslaught for 4 seconds on Hit"
    assert conditions._onslaught_source(line, [], dict(EVEN))[0] == 1.0
    alone = conditions._onslaught_source(line, [], dict(SPREAD))[0]
    assert alone == pytest.approx(0.03 * (14.5 + 4))
    assert conditions._onslaught_source(line, [], {**SPREAD, **SIDE})[0] == pytest.approx(1.0)  # (the gap filled)
    assert conditions._onslaught_source("Gain Onslaught for 4 seconds when Hit", [], dict(SPREAD)) == \
        conditions._onslaught_source("Gain Onslaught for 4 seconds when Hit", [], dict(EVEN))  # (the boss's hits)


def test_rage_on_hit_is_gained_while_the_disk_is_up():
    line = "Gain 1 Rage on Melee Hit"
    assert conditions._rage_gain(line, dict(EVEN), True)[1] == pytest.approx(2.0)
    assert conditions._rage_gain(line, dict(SPREAD), True)[1] == pytest.approx(0.435 * 2)
    assert conditions._rage_gain(line, {**SPREAD, **SIDE}, True)[1] == pytest.approx(2.0)


def test_a_gain_held_to_one_each_few_seconds():
    assert conditions.spread_gains(EVEN, 6.0, 0.5, 1.0) == 1.0
    assert conditions.spread_gains(SPREAD, 6.0, 0.5, 1.0) == pytest.approx(0.435 * 1.0 + 0.565 * 0.5)
    assert conditions.spread_gains(SPREAD, 0.1, 0.2, 1.0) == pytest.approx(0.3)  # (under the cap: every one counts)


def test_the_window_never_raises_an_uptime():
    assert conditions.spread_up(0.2, SPREAD, 1.0, 4.0) == 0.2
    assert conditions.spread_up(1.0, EVEN, 1.0, 4.0) == 1.0


def test_the_disk_feeds_another_glory_skill_as_often_as_glory_allows():
    """AUDIT109 A67-556: one gain each 0.5 s (four 0.15 s ticks) while it is up, not one a use."""
    assert models.main_merged_gains(EVEN, 6.0, 0.4) == models.merged_gains(6.0, 6.0, 0.4)
    alone = models.main_merged_gains(SPREAD, 6.0, 0.0)
    assert alone == pytest.approx(0.435 / 0.6)  # (before: 0.03, one a use)
    # the other skills' events run through the gaps too, and never more than one gain each 0.5 s
    both = models.main_merged_gains(SPREAD, 6.0, 1.0)
    assert models.merged_gains(0.0, 0.0, 1.0) < both < 2.0 and both > alone
    # a source that makes an event on a quarter of the ticks: fewer gains than every tick, more than one a use
    some = models.main_merged_gains(SPREAD, 0.435 / 0.15 / 4, 0.0)
    assert 0.03 < some < alone
