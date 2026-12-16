"""(PARSE6) parse6_lines: Redblade Ferocity, Death's Chords, The Honoured Dead's Full Life while Fully Broken."""
import inspect

import pytest

from builder.search import assumptions, conditions, parse6_lines as p6

REDBLADE = "Gain Redblade Ferocity for 8 seconds when your Warcry counts at least 20 Power"


def test_redblade_uptime_from_the_builds_own_warcry_uses():
    # a Warcry every 10 s: each use after the 8 s buff ends starts a new one: 8 / 10
    up, how = p6.redblade_uptime([REDBLADE], 0.1, 20, "Infernal Cry 0.100/s")
    assert up == pytest.approx(0.8) and "not refreshed" in how
    # every 3 s: the buff ends at 8 s, the next use at 9 s: 8 / 9 (it can't be refreshed while active)
    assert p6.redblade_uptime([REDBLADE], 1 / 3, 20, "x")[0] == pytest.approx(8 / 9)
    # every 4 s: the use at 8 s lands as it ends: 8 / 8
    assert p6.redblade_uptime([REDBLADE], 0.25, 20, "x")[0] == pytest.approx(1.0)
    # no Warcry, or one short of the boss: 0; a boss counted under 20 Power: 0
    assert p6.redblade_uptime([REDBLADE], 0.0, 20, "no Warcry")[0] == 0
    assert p6.redblade_uptime([REDBLADE], 0.5, 10, "x")[0] == 0
    assert p6.redblade_uptime(["Enemies in your Presence have double Power"], 0.5, 40, "x") == (0.0, "")
    assert p6.UNIQUE_POWER == 20


def test_crit_blend_is_independent_shares():
    assert p6.crit_blend(10, 0.5) == pytest.approx(55)
    assert p6.crit_blend(10, 0.5, 2 / 7) == pytest.approx(100 * (1 - 0.9 * 0.5 * 5 / 7))
    assert p6.crit_blend(100, 0.3) == pytest.approx(100)


def test_deaths_chords_two_uses_in_seven():
    line = "Projectile Attacks with this weapon advance Death's Chords"
    assert p6.chords_on([line], {"Attack", "Projectile"})
    assert not p6.chords_on([line], {"Attack", "Melee"}) and not p6.chords_on([], {"Attack", "Projectile"})
    mods, notes = p6.chords_model("Lightning Arrow", 20.0, 0.0)
    by = {m["name"]: m for m in mods}
    assert by["BleedChance"]["value"] == pytest.approx(2 / 7 * 80, abs=1e-3)  # 20% -> 1 - 0.8 x 5/7
    assert by["ImpaleChance"]["value"] == pytest.approx(200 / 7, abs=1e-3)
    assert by["DamageLifeLeech"]["value"] == pytest.approx(200 / 7, abs=1e-3)
    assert all(m["skill"] == "Lightning Arrow" for m in mods) and notes[0]["confidence"] == "MEDIUM-LOW"


def test_honoured_dead_widens_the_full_life_window():
    line = "Targets you Fully Armour Break count as on Full Life"
    assert p6.honoured_full_life((0.1, "w"), [line], 0.5)[0] == pytest.approx(1 - 0.9 * 0.5)
    assert p6.honoured_full_life((0.0, "no shield"), [line], 0.4)[0] == pytest.approx(0.4)
    assert p6.honoured_full_life((0.1, "w"), [line], 0.0)[0] == pytest.approx(0.1)
    assert p6.honoured_full_life((0.1, "w"), [], 0.9) == (0.1, "w")
    # the line itself passes the Full Life box's text gate (its readers are probed with the box on and off)
    assert conditions.ENEMY_FULL_LIFE_TEXT.search(line)


def test_hooks_are_wired():
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "self.parse6_crit_lines(" in src
    assert "parse6_lines.honoured_full_life(" in inspect.getsource(conditions)
    # each crit blend reads PoB's own chance without the others' overrides (no feedback between passes)
    assert set(assumptions.CRIT_OVERRIDE_TAGS) == {"NebulochCrit", "HammerShrine", "Parse6Crit"}


def test_spinehail_at_the_share_of_bow_uses_that_find_a_minion():
    lines = ["Bow Attacks Sacrifice a random Reviving Minion to fire 2 additional Arrows",
             "Bow Attacks that Sacrifice a Minion Gain 30% of Damage as Extra Physical Damage",
             "Bow Attacks that Sacrifice a Minion are Pinning"]
    mods, notes = p6.spinehail_model(lines, "Lightning Arrow", (2.0, "PoB's Speed"), 0.25, "x")
    by = {m.get("name") or m.get("line"): m for m in mods}
    assert by["Bow Attacks fire an additional Arrow"]["scale"] == pytest.approx(0.5)
    assert by["DamageGainAsPhysical"]["value"] == pytest.approx(7.5)
    assert "Pinning" in notes[0]["basis"] and notes[0]["confidence"] == "MEDIUM"
    assert p6.spinehail_model(lines, "Ice Strike", (0.0, ""), 0.5, "x")[0] == []  # not a Bow Attack
    assert p6.spinehail_model(lines, "Lightning Arrow", (2.0, "x"), 0.0, "no minions")[0] == []
    assert p6.spinehail_model(lines[1:], "Lightning Arrow", (2.0, "x"), 0.5, "x") == ([], [])


def test_spinehail_sacrifices_are_a_minion_kill_source():
    from builder.search import models
    src = inspect.getsource(models.minion_deaths)
    assert "BOW_SACRIFICE_STAT" in src and 'out["found"]' in src
    assert "models.BOW_SACRIFICE_STAT: (bow_uses, bow_how)" in inspect.getsource(assumptions.Assumptions.models)  # (A67-368)
    assert "p6_lines.spinehail_model(" in inspect.getsource(assumptions.Assumptions.models)


def test_hand_of_weeping_black_zombies():
    lines = ["Raise Zombie does not Consume a Corpse or Power Charge", "Raised Zombies are always empowered",
             "Raised Zombies have infinite Duration",
             "Take Physical Damage equal to 20% of your maximum Life plus maximum Energy Shield when you Raise a Zombie"]
    # the boss kills an Empowered one at 0.01/s: each lives 100 s; 0.05 raises/s hold 5; x1.5 Empowered hits
    count, how, lost = p6.weeping_zombies(lines, 0.05, 10, 8, 50, (0.02, 0.01), 1000)
    assert count == pytest.approx(5 * 1.5) and "0.050 raises/s to hold" in how
    assert lost == pytest.approx(0.05 * 0.2 * 1000)  # the raises needed x 20% of Life + ES
    # more raises than needed: the cost counts only the ones that replace a dead zombie (limit / life = 0.1/s)
    assert p6.weeping_zombies(lines, 1.0, 10, 8, 50, (0.02, 0.01), 1000)[2] == pytest.approx(0.1 * 0.2 * 1000)
    # none killed, none expire: the full limit once raised (A67-369: but no raise, no zombie)
    assert p6.weeping_zombies(lines, 0.05, 10, 8, 50, None)[0] == pytest.approx(15)
    assert p6.weeping_zombies(lines, 0.0, 10, 8, 50, None)[0] == 0
    # (A67-369) none killed: the 10 build-up raises cost 20% of Life + ES each, over the fight
    assert p6.weeping_zombies(lines, 0.5, 10, 8, 50, None, 1000, 100.0)[2] == pytest.approx(10 / 100 * 0.2 * 1000)
    # (A67-369 residual, AUDIT99 405c) too few raises to reach the limit: min(limit, raises x fight), charged the same
    count, _, lost = p6.weeping_zombies(lines, 0.05, 10, 8, 50, None, 1000, 100.0)
    assert count == pytest.approx(2.5 * 1.5) and lost == pytest.approx(5 / 100 * 0.2 * 1000)  # (5 raised, 2.5 on average)
    # (405g NIT) enough raises: the limit, less the build-up's average shortfall (10 - 100 / (2 x 50) = 9)
    assert p6.weeping_zombies(lines, 0.5, 10, 8, 50, None, 1000, 100.0)[0] == pytest.approx(9 * 1.5)
    assert p6.weeping_zombies(lines, 0.05, 10, 8, 50, None, 1000)[2] == 0.0  # (no fight length read: not charged)
    assert "flasks_mod.fight_length(build)[0]" in inspect.getsource(assumptions.Assumptions.zombies_alive)
    # killed but never raised again: 0 (no flat rate)
    assert p6.weeping_zombies(lines, 0.0, 10, 8, 50, (0.02, 0.01))[0] == 0
    # the free raise alone: PoB's Duration, one plain zombie a raise
    assert p6.weeping_zombies(lines[:1], 0.5, 10, 8, 50, None)[0] == pytest.approx(4)
    # without the free raise: the plain model
    assert p6.weeping_zombies(lines[1:3], 0.5, 10, 8, 50, None) is None
    assert p6.weeping_zombies(["Minions deal 10% increased Damage"], 0.5, 10, 8, 50, None) is None
    assert "p6_lines.weeping_zombies(" in inspect.getsource(assumptions.Assumptions.zombies_alive)
    assert '"PhysicalDegen", "BASE", weeping_hit[0] / w_dot' in inspect.getsource(assumptions.Assumptions.models)
