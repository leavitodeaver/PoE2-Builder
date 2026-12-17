"""MECHD28 (9 Dec): RESEARCH102's answers applied."""
import pytest

from builder.search import models


def test_a_command_press_goes_to_a_ready_minion_of_the_kind(monkeypatch):
    """R102-8: k minions of a kind each on its own cooldown: presses a second = min(k / period, 1 / the player's Command
    use time); one minion, or POE2_COMMAND_SEVERAL=0's row, one a cooldown; the player's time on all Commands held to
    100% (only the extra presses scaled). 0.5's 8 s Shattering Roar (TRAIN173: MECHBB1's 1.0 3 s, line 984, below)."""
    monkeypatch.setenv("POE2_RULES", "0.5")
    one = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 1, "persistent": True})
    four = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 4, "persistent": True})
    assert models.command_uses([one])[0] == pytest.approx(1 / 8)
    uses, parts = models.command_uses([four])
    assert uses == pytest.approx(4 / 8) and "R102-8" in parts[0]
    assert models.command_rate(four, models.SKELETAL_BRUTE, 8.0, 1.0, several=False)[0] == pytest.approx(1 / 8)
    # (the player's 1 s Command caps it: 12 Brutes on 8 s would be 1.5 presses a second)
    twelve = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 12, "persistent": True})
    assert models.command_uses([twelve])[0] == pytest.approx(1.0)
    # (two kinds over 100% of the player's time: base presses 1/8 x 1 + 1/5 x 2 = 0.525 s a second kept, the rest
    # scaled so the total is 1)
    mages = models.Skill("Skeletal Storm Mage Minion", group=4, summon={"limit": 3, "persistent": True})
    uses, parts = models.command_uses([twelve, mages])
    brute_one, mage_one = 1 / 8, 1 / models.DEATH_STORM_COOLDOWN
    brute_k, mage_k = 1.0, min(3 * mage_one, 1 / 2.0)
    base = brute_one * 1.0 + mage_one * 2.0
    fit = (1 - base) / (brute_k * 1.0 + mage_k * 2.0 - base)
    assert uses == pytest.approx(brute_one + (brute_k - brute_one) * fit + mage_one + (mage_k - mage_one) * fit)
    assert "scaled to" in parts[0]
    # (a chosen press rate keeps command_every's)
    chosen = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 4, "persistent": True, "pressRate": 0.1})
    assert models.command_uses([chosen])[0] == pytest.approx(0.1)
    # (1.0, TRAIN173's merge with MECHBB1's command_table: one Brute every 3 s, four in turn 4 / 3 capped by the 1 s Command)
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert models.command_uses([one])[0] == pytest.approx(1 / 3)
    assert models.command_uses([four])[0] == pytest.approx(1.0)


def test_several_arsonists_detonate_in_turn():
    """R102-8 for Explosive Demise: 3 Arsonists on a 3 s cooldown give 1 press a second (the player's 0.6 s Command
    allows 1.67); one Arsonist one a cooldown; a chosen rate under the most is kept."""
    three = models.Skill(models.ARSONIST, summon={"limit": 3, "duration": 0, "persistent": True, "undead": True})
    assert models.demise_most(three) == pytest.approx(1.0)
    one = models.Skill(models.ARSONIST, summon={"limit": 1, "duration": 0, "persistent": True, "undead": True})
    assert models.demise_most(one) == pytest.approx(1 / 3)
    chosen = models.Skill(models.ARSONIST, summon={**three.summon, "pressRate": 0.8})
    assert models.command_rate(chosen, "Skeletal Arsonist", models.EXPLOSIVE_DEMISE_COOLDOWN,
                               models.EXPLOSIVE_DEMISE_CAST)[0] == pytest.approx(0.8)


def test_several_snipers_fire_gas_arrows_in_turn(monkeypatch):
    """R102-8 for the Skeletal Sniper's Gas Arrow: 3 Snipers on a 6 s cooldown: 0.5 presses a second (the 1.25 s
    Command allows 0.8); one Sniper every 6 s. 0.5's 6 s (TRAIN173: under 1.0 MECHBB1's sniper_cooldown_scale makes PoB's
    6 s a 4 s, line 986: one every 4 s, three 0.75 a second, below)."""
    monkeypatch.setenv("POE2_RULES", "0.5")
    impact = {"AverageDamage": 1000.0, "Cooldown": 6.0, "CastRate": 1.0}
    cloud = {"PoisonDPS": 0.0, "Duration": 8.0}
    one = models.sniper_gas_arrow_model(impact, cloud, {}, 0.0, "", True, 0.0, 0.0, 0.0)[2][0]
    three = models.sniper_gas_arrow_model(impact, cloud, {}, 0.0, "", True, 0.0, 0.0, 0.0, 0.0, 3)[2][0]
    assert one["uses"] == pytest.approx(1 / 6) and three["uses"] == pytest.approx(0.5) and "R102-8" in three["basis"]
    monkeypatch.setenv("POE2_RULES", "1.0")
    # (FIXUP9: STALE, as FIXUP8's test_r10_mechbb1: sniper_cooldown_scale's x4/6 applies on PoB's 0.5 data only; the
    # 1.0.0c overlay data/pob-data-1_0/game-27464856 Skills/minion.lua 166 gives GasShotSkeletonSniperMinion cooldown 4
    # itself: pinned to the 0.5 data (impact's Cooldown 6), then the 1.0 data's own 4 read as it is)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    one = models.sniper_gas_arrow_model(impact, cloud, {}, 0.0, "", True, 0.0, 0.0, 0.0)[2][0]
    three = models.sniper_gas_arrow_model(impact, cloud, {}, 0.0, "", True, 0.0, 0.0, 0.0, 0.0, 3)[2][0]
    assert one["uses"] == pytest.approx(1 / 4) and three["uses"] == pytest.approx(0.75)
    monkeypatch.setattr(models, "POB_DATA_05", False)
    impact10 = {**impact, "Cooldown": 4.0}
    one = models.sniper_gas_arrow_model(impact10, cloud, {}, 0.0, "", True, 0.0, 0.0, 0.0)[2][0]
    three = models.sniper_gas_arrow_model(impact10, cloud, {}, 0.0, "", True, 0.0, 0.0, 0.0, 0.0, 3)[2][0]
    assert one["uses"] == pytest.approx(1 / 4) and three["uses"] == pytest.approx(0.75)


def test_riven_armour_on_a_merged_shotgun_hit_counts_each_fragment():
    """1.0 line 1675 (R102-9's note): a Merged hit carries the unscalable added damage once per fragment."""
    main = models.Skill("Fragmentation Rounds", group=1, attack=True)
    stats = {"Speed": 2.0, "HitChance": 100.0}
    one, _ = models.riven_armour_model(1000.0, 0.5, main, stats, 1.0)
    three, notes = models.riven_armour_model(1000.0, 0.5, main, stats, 1.0, merged=3.0)
    assert three == pytest.approx(3 * one) and "1675" in notes[0]["basis"]


def test_archon_of_undeath_gains_from_several_reavers_in_turn():
    """R102-8: 2 Reavers' Enrage (4 s each, the player's 1 s Command) are 0.5 presses a second, so 15% of them gains
    0.075 a second: a mean 13.3 s after the 20 s recovery, 10 s up."""
    two = models.Skill(name="Raise Zombie: Skeletal Reaver", group=1, summon={"limit": 2, "persistent": True})
    notable = "15% chance to gain Archon of Undeath when you use a Command skill"
    _, notes = models.archon_of_undeath_model([two], [notable])
    assert notes[0]["value"] == pytest.approx(round(25 * 10 / (10 + 20 + 1 / (0.15 * 0.5)), 2))
