"""MECHD31 (9 Dec): AUDIT66 A66-92, the extra Command presses (R102-8) charged to the player's time."""
import pytest

from builder.search import models


def test_twelve_minions_extra_presses_cost_the_player_main_skill_its_time(monkeypatch):
    """(0.5's 8 s Shattering Roar; 1.0's 3 s where the 1.0 Command table is merged: 2/3 charged)
Twelve Brutes on an 8 s cooldown: 1.0 Roars a second of a 1 s Command (test_mechd28's case). The 7/8 of the
    player's time above one a cooldown is charged to a player main skill (a "DPS" MORE of -87.5 with the ledger's time
    key); one Brute charges nothing; each Command is a press for the button cap's record."""
    twelve = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 12, "persistent": True})
    main = models.Skill("Fireball", group=1)
    if hasattr(models, "COMMANDS_1_0"):
        monkeypatch.setenv("POE2_RULES", "1.0")
        assert models.command_press_time([twelve, main], main, general=False)[0][0]["value"] == pytest.approx(-100 * 2 / 3, abs=1e-3)
    monkeypatch.setenv("POE2_RULES", "0.5")
    mods, notes, presses = models.command_press_time([twelve, main], main, general=False)
    assert len(mods) == 1
    assert mods[0][models.PLAYER_TIME_KEY] and mods[0]["value"] == pytest.approx(-100 * (1.0 - 1 / 8), abs=1e-3)
    assert presses["Command: Skeletal Brute"][0] == pytest.approx(1.0)
    assert "A66-92" in notes[0]["basis"]
    one = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 1, "persistent": True})
    mods, _, presses = models.command_press_time([one, main], main, general=False)
    assert mods == [] and presses["Command: Skeletal Brute"][0] == pytest.approx(1 / 8)
    # (a minion main: the ledger's marker taken by no model, TIME2's minion-main rule)
    minion_main = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 12, "persistent": True})
    mods, _, _ = models.command_press_time([minion_main], minion_main, general=False)
    assert mods[0].get(models.TIME_DEDUCTED) and mods[0].get(models.TIME_TAKEN) is False
    assert mods[0][models.PLAYER_TIME_SHARE] == pytest.approx(7 / 8)


def test_command_readers_share_one_budget_and_self_charged_commands_are_skipped(monkeypatch):
    """(0.5's Command cooldowns.) Brutes + Storm Mages over 100% of the player's time: one fit across Shattering Roar and command_uses; the extra
    time charged is the room left after the one-a-cooldown presses. Frost Mages' extra presses only when a command_uses
    reader is on; a Sniper whose own model charges its presses is skipped."""
    twelve = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 12, "persistent": True})
    mages = models.Skill("Skeletal Storm Mage Minion", group=4, summon={"limit": 3, "persistent": True})
    main = models.Skill("Fireball", group=1)
    monkeypatch.setenv("POE2_RULES", "0.5")
    fit = models.command_fit([twelve, mages])
    base = 1 / 8 + 2.0 / models.DEATH_STORM_COOLDOWN
    assert 0 < fit < 1
    mods, _, _ = models.command_press_time([twelve, mages, main], main, general=True)
    assert -mods[0]["value"] / 100 == pytest.approx(1.0 - base)
    up, how = models.shattering_roar([twelve, mages], main, {})
    assert up == pytest.approx(min(1.0, 4.0 * (1 / 8 + (1.0 - 1 / 8) * fit)))
    frost = models.Skill("Skeletal Frost Mage Minion", group=5, summon={"limit": 6, "persistent": True})
    assert models.command_press_time([frost, main], main, general=False)[0] == []
    assert models.command_press_time([frost, main], main, general=True)[0]
    sniper = models.Skill("Skeletal Sniper Minion", group=6, summon={"limit": 6, "persistent": True})
    assert models.command_press_time([sniper, main], main, general=True,
                                     pressed={"Command: Skeletal Sniper": (0.8, "")})[0] == []
    assert models.command_press_time([sniper, main], main, general=True)[0]


def test_the_rows_charge_nothing(monkeypatch):
    """POE2_COMMAND_SEVERAL=0 (one a cooldown) and POE2_COMMAND_TIME=0: no charge."""
    twelve = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 12, "persistent": True})
    main = models.Skill("Fireball", group=1)
    monkeypatch.setattr(models, "COMMAND_TIME", False)
    assert models.command_press_time([twelve, main], main, general=False)[0] == []


def test_the_rods_1_0_default_is_not_added_twice_once_pobs_data_carries_it(monkeypatch):
    """A66-93: the gem's own stat above its quality's 0.5 a point means PoB's data carries line 888's default: ROD_GAIN_10
    is not added (PoB's Buff, cut to the Rod's share, gives it); quality alone (PoB 0.5's data) keeps it."""
    assert models.rod_data_default({models.ROD_STAT: 10}, 20) == 0
    assert models.rod_data_default({}, 0) == 0
    assert models.rod_data_default({models.ROD_STAT: 30}, 20) == pytest.approx(20)
    ea = models.Skill("Electrocuting Arrow", attack=True, cast_time=0.8)
    none = {"Speed": 2.0, "HitChance": 100, "ElectrocuteBuildupAvg": 0}
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert [m["name"] for m in models.rod_model([ea], none, ea)[0]] == ["DamageGainAsLightning"]
    mods, notes = models.rod_model([ea], none, ea, data_default=20)
    assert mods == [] and "not added again" in notes[0]["basis"]


def test_the_bosss_poison_and_your_reflected_poison_combine_as_independent():
    """A66-100: two inflicters of one kind: rho summed (u = 1 - (1 - u1)(1 - u2)), the starts summed, each at its own
    length; two lines of one inflicter: the larger, as before."""
    import math

    from builder.search import boss_hits

    notes = [{"label": "boss", boss_hits.DOT_UPTIME_KEY: ("Poison", 0.3, 2.0)},
             {"label": "you", boss_hits.DOT_UPTIME_KEY: ("Poison", 0.5, 3.0), boss_hits.DOT_SOURCE_KEY: "you"}]
    got = boss_hits.pop_dot_uptimes(notes)
    r1, r2 = -math.log(0.7), -math.log(0.5)
    assert got["Poison"][0] == pytest.approx(1 - 0.7 * 0.5)
    assert got["Poison"][1] == pytest.approx((r1 + r2) / (r1 / 2.0 + r2 / 3.0))
    assert all(boss_hits.DOT_SOURCE_KEY not in n and boss_hits.DOT_UPTIME_KEY not in n for n in notes)
    same = [{"label": "a", boss_hits.DOT_UPTIME_KEY: ("Poison", 0.3, 2.0)},
            {"label": "b", boss_hits.DOT_UPTIME_KEY: ("Poison", 0.5, 2.0)}]
    assert boss_hits.pop_dot_uptimes(same) == {"Poison": (0.5, 2.0)}
