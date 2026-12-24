"""MECHR67 (the manager 24 Dec 05:50, an UNDERCOUNT x2 from 1.0.1's data on): dual wielding, a tick of Sandblast's Sand Disk is two
hits for everything that counts hits, and its damage is counted once a weapon, whether PoB alternates the hands on it (game
27491293) or doubles it itself (27643583 gives the set its "both weapons Hit separately" stat). Each case runs on the row PoB
gives under each export's own stats and must give the same numbers. Pure: stand-ins; the bridge's part on real PoB:
tests/test_engine_mechr67_101.py."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, decay_hits, mechr1, models, refbuild2

BOTH_STAT = "display_skill_hits_with_both_weapons_when_dual_wielding"  # (engine/data10_patch.lua: doubleHitsWhenDualWielding)
OLD, NEW = "27491293", "27643583"
LIFE, SPEED, HAND, IGNITE = 20.0, 1.25, 400.0, 1500.0  # (s; PoB's uses a second; one weapon's hit on the boss; one Ignite)
TICKS = 1 / 0.15
MAIN = {"index": 1, "enabled": True, "gems": [{"name": "Tear Through Reality"}], "fullDPS": True,
        "skills": [{"name": "Tear Through Reality"}]}
HERALD = {"index": 2, "enabled": True, "gems": [{"name": models.HERALD_OF_CHAYULA, "level": 19}], "fullDPS": True,
          "skills": [{"name": models.HERALD_OF_CHAYULA}]}
SAND = {"index": 6, "enabled": True, "gems": [{"name": "Sandblast"}], "mainActiveSkill": 1,
        "skills": [{"name": "Sandblast", "statSets": ["Sandblast", "Sand Disk"]}]}
MAIN_SKILL = SimpleNamespace(name="Tear Through Reality", attack=True)


def disk_stats(game):
    """The Sand Disk set's own stat ids in one export; None where this copy lacks it."""
    from builder import ROOT

    folder = next((p for p in sorted((ROOT / "data").glob(f"*{game}")) if (p / "tables" / "GrantedEffectStatSets.json").is_file()
                   and (p / "tables" / "Stats.json").is_file()), None)
    if folder is None:
        return None
    names = {r["_index"]: r["Id"] for r in json.loads((folder / "tables" / "Stats.json").read_bytes())}
    own = next(r for r in json.loads((folder / "tables" / "GrantedEffectStatSets.json").read_bytes())
               if r["Id"] == "SandblastSandDiskPlayer")
    return {names[i] for key in ("ImplicitStats", "ConstantStats") for i in own.get(key) or ()}


@pytest.mark.parametrize("game, doubled", [(OLD, False), (NEW, True)])
def test_each_export_says_who_doubles_the_disk(game, doubled):
    held = disk_stats(game)
    if held is None:
        pytest.skip(f"no export of game {game} here")
    assert (BOTH_STAT in held) is doubled and "sand_disks_use_both_hands_while_dual_wielding" in held
    assert "active_skill_damage_+%_final_while_dual_wielding" not in held  # (the other stat PoB doubles by)


def row(doubled, weapons=2):
    """The Sand Disk set's row as PoB gives it: its Speed is the uses; doubled, a "DPS" MORE 100 on its damage and stacks."""
    k = 2.0 if doubled and weapons == 2 else 1.0
    return {"name": "Sandblast", "speed": SPEED, "Speed": SPEED, "hitChance": 100, "HitChance": 100.0, "hitChanceUse": 100.0,
            "duration": LIFE, "totalDPS": SPEED * HAND * k, "TotalDPS": SPEED * HAND * k,
            "weapons": "main" if weapons == 1 else "both" if doubled else "alternate", **({"doubleHits": True} if k > 1 else {}),
            "IgniteDPS": IGNITE * 0.2 * k, "IgniteStackPotential": 0.2 * k, "IgniteStacksMax": 1.0, "IgniteDuration": 4.0,
            "ShockChancePerHit": 3.0, "IgniteChancePerHit": 3.0, "ShockDuration": 8.0, "ShockEffectMod": 1.0}


class Build:
    def __init__(self, doubled, weapons=2, groups=(MAIN, HERALD, SAND)):
        self._groups, self.row = list(groups), row(doubled, weapons)
        # one use a disk's life and a half: up two thirds of the fight
        self.objective = SimpleNamespace(press_scales={"Sandblast": 1 / (1.5 * LIFE) / SPEED}, busy=lambda: 0.0, entry_scales={})
        self.ctx, self.stats, self.sandblast_life = SimpleNamespace(level=89), {}, (LIFE, "its Duration")
        self.spread = 0.0

    def groups(self):
        return self._groups

    def main_group(self):
        return self._groups[0]

    def call(self, method, **kw):
        if method == "groups":
            return {"groups": self._groups, "mainSocketGroup": 1}
        if method == "useRates":
            return {"rates": [dict(self.row)]}
        if method == "setRates":
            return {"sets": [{"label": "Sand Disk", **self.row}]}
        if method == "stats":
            return {"Speed": 0.4, "HitChance": 100.0, "SkillDPS": [{"name": "Sandblast", "dps": self.row["totalDPS"]}],
                    **({models.SPREAD_HITS: self.spread} if self.spread else {})}
        if method == "getConfig":
            return {"input": {"enemyChaosResist": 0.0}}
        if method == "facts":
            return {"ascendClassName": "Acolyte of Chayula", "passives": []}
        return {"skills": []} if method == "activeSkills" else {"lines": []} if method == "sourceLines" else {}


@pytest.fixture(autouse=True)
def _tables(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: ("Attack",))
    monkeypatch.setattr(assumptions, "main_time_share", lambda build, main: 1.0)
    monkeypatch.setattr(assumptions, "main_use_cut", lambda *a, **k: 1.0)


both_data = pytest.mark.parametrize("doubled", [False, True], ids=[f"game {OLD}", f"game {NEW}"])


@both_data
def test_the_heralds_decay_takes_two_hits_a_tick(doubled):
    main, up = 0.4, 2 / 3
    b = Build(doubled)
    assert decay_hits.sandblast_ticks(b, SAND, 1, b.objective.press_scales) == pytest.approx(2 * up * TICKS)
    got = decay_hits.attack_hits(b, MAIN_SKILL, (HERALD["index"],))
    assert got.main == pytest.approx(main) and got.side == [("Sandblast (group 6)", pytest.approx(2 * up * TICKS))]
    # the Decay a second: that of one hit, x the hits a second
    each = models.decay_from_hits(models.HERALD_OF_CHAYULA, 1.0, 19)
    assert assumptions.herald_of_chayula_gem(b, MAIN_SKILL, {})[0] == pytest.approx((main + 2 * up * TICKS) * each)
    one = Build(doubled, weapons=1)  # (one weapon: one hit a tick)
    assert decay_hits.sandblast_ticks(one, SAND, 1, one.objective.press_scales) == pytest.approx(up * TICKS)


@both_data
def test_its_damage_and_its_ignite_are_counted_once_a_weapon(doubled):
    b = Build(doubled)
    total, notes = assumptions.sandblast_disk(b, None, {})
    up = 2 / 3
    window = min(1.0, (LIFE + 4.0) / (1.5 * LIFE))  # (its Ignite: one stack, on the boss while a disk is and 4 s after it)
    counted = b.row["totalDPS"] * b.objective.press_scales["Sandblast"]  # (what Full DPS holds: both weapons where PoB doubles)
    if not doubled:
        assert counted == pytest.approx(HAND / (1.5 * LIFE))
    hits, burn = notes
    assert f"{2 * HAND * up * TICKS:,.1f} DPS" in hits["value"]
    assert total == pytest.approx(2 * HAND * up * TICKS - counted + IGNITE * window, rel=1e-6)
    assert f"the disk hits {2 * up * TICKS:.2f} times a second" in burn["basis"]


def test_the_ignites_stacks_a_second_are_the_same_and_only_the_count_is_named():
    alone, text = refbuild2.disk_ailment_model(row(False), 2 * 0.2 * TICKS, {}, None, None)
    both, named = refbuild2.disk_ailment_model(row(True), 0.2 * TICKS, {}, None, None, 2.0)
    assert both == pytest.approx(alone) and 0 < alone < IGNITE  # (PoB's own stacks hold both weapons already)
    assert "2.67 times a second" in text["basis"] and "2.67 times a second" in named["basis"]
    assert "scored as one hit), so its ailments' stack potential is 2.1x PoB's: Ignite" in text["basis"]
    assert "scored as the 2 hits of both weapons), so its ailments' stack potential is 1.1x PoB's: Ignite" in named["basis"]


@both_data
def test_what_a_tick_may_leave_on_the_boss_has_two_chances(doubled):
    held_by = lambda uses: (1 / 60, LIFE, "stub")  # noqa: E731
    share, how = conditions.disk_source(row(doubled), 0.03, 4.0, 0.2, held_by)
    want, _ = conditions.disk_source(row(False), 0.03, 4.0, 0.2, held_by)
    single, _ = conditions.disk_source(row(doubled, weapons=1), 0.03, 4.0, 0.2, held_by)
    assert share == pytest.approx(want) and share > single and f"{2 * TICKS:.3g} hits/s while up" in how
    rows, groups = {3: row(doubled)}, [{"index": 3, "gems": [{"name": "Sandblast"}]}]
    shocks = conditions.shock_others(rows, groups, {"Sandblast"}, 1, {}, 100.0, sandblast=held_by)[0]
    plain = conditions.shock_others({3: row(False)}, groups, {"Sandblast"}, 1, {}, 100.0, sandblast=held_by)[0]
    assert shocks[0][1:] == pytest.approx(plain[0][1:])


@both_data
def test_a_main_sandblasts_on_hit_readers_take_both_weapons_and_its_damage_once_each(doubled):
    disk = {**SAND, "index": 1}
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = Build(doubled, groups=(disk,))
    uses, use_hits = 1 / 60, LIFE * TICKS
    skills = [{"name": "Sandblast", "group": 1, "disabled": False}]
    one_line = 1.0  # (the "DPS" MORE line of the last pass, in PoB's own number for the set)
    for _ in range(3):  # (each pass reads PoB under the last pass's lines)
        a.build.row = row(doubled) | {"totalDPS": row(doubled)["totalDPS"] * one_line}
        mods, notes = a.sandblast_main(skills, "Sandblast", uses)
        line = 1 + next(m for m in mods if m.get("name") == "DPS")["value"] / 100
        spread = next(m["value"] for m in mods if m.get("key") == models.SPREAD_KEY)
        assert spread == pytest.approx(2 * use_hits, rel=1e-4)  # (the hits a use, on either data)
        assert row(doubled)["totalDPS"] * line == pytest.approx(2 * use_hits * HAND * SPEED, rel=1e-4)  # (its damage: once each)
        assert f"{2 * use_hits:.1f} hits a use" in notes[0]["value"] and f"x {HAND:,.0f} a hit" in notes[0]["basis"]
        one_line, a.build.spread = line, spread


def test_the_switch_off_is_one_hit_a_tick(monkeypatch):
    monkeypatch.setattr(mechr1, "DISK_BOTH_HANDS", False)
    assert mechr1.disk_hits(row(False)) == mechr1.disk_hits(row(True)) == mechr1.disk_hands(row(True)) == 1.0
