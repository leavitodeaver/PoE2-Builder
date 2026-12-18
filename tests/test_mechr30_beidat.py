"""MECHR30: Covenant of Beidat's sacrifice (KeywordPopups BeidatBuff): Tribute stacks from the Undead minions sacrificed,
spent one a main Spell cast at 2% per stack against Pinned; the minions' damage lost while dead (an OVERCOUNT before)."""
import pytest

from builder.preview import covenant


def test_tribute_seconds_from_the_data():
    assert covenant.tribute_seconds(1) == pytest.approx(20.2)
    assert covenant.tribute_seconds(20) == pytest.approx(24.0)


def test_no_undead_minions_nothing():
    assert covenant.beidat_sacrifice(30.0, [], 24.0, 2.0) == (0.0, 0.0, 0.0)


def test_stacks_spent_one_a_cast():
    # 2 skeletons revive in 7.5 s, Beidat every 30 s, the main casts 2 a second: casts find 2 then 1 stacks
    gain, lost, stacks = covenant.beidat_sacrifice(30.0, [("Skeletal Warrior", 2, 7.5, 100.0)], 24.0, 2.0)
    assert stacks == 2
    assert gain == pytest.approx(2.0 * (2 + 1) / (2.0 * 30.0))
    assert lost == pytest.approx(100.0 * 7.5 / 30.0)
    lower, _, _ = covenant.beidat_sacrifice(30.0, [("Skeletal Warrior", 2, 7.5, 100.0)], 24.0, 2.0,
                                            consumed_counts=False)
    assert lower == pytest.approx(2.0 * (1 + 0) / (2.0 * 30.0))


def test_slow_revive_misses_casts():
    # revive 25 s against a 10 s recast: sacrificed every 3rd cast, dead 25 of every 30 s
    gain, lost, stacks = covenant.beidat_sacrifice(10.0, [("Skeletal Warrior", 3, 25.0, 90.0)], 24.0, 1.0)
    assert stacks == pytest.approx(1.0)
    assert lost == pytest.approx(90.0 * 25.0 / 30.0)
    assert gain == pytest.approx(2.0 * (3 + 2 + 1) / (1.0 * 10.0 * 3))


def test_few_casts_spend_few_stacks():
    # a slow main: 0.1 casts a second over the 24 s Tribute = 2.4 casts for 6 stacks
    gain, _, _ = covenant.beidat_sacrifice(30.0, [("Skeletal Warrior", 6, 7.5, 0.0)], 24.0, 0.1)
    found = 6 + 5 + 0.4 * 4
    assert gain == pytest.approx(2.0 * found / (0.1 * 30.0))


def test_tribute_cast_share():
    # 2 stacks, 2 casts a second over a 24 s Tribute every 30 s: 2 of 60 casts find a stack
    assert covenant.tribute_cast_share(30.0, [("Skeletal Warrior", 2, 7.5, 0.0)], 24.0, 2.0) == pytest.approx(2 / 60)
    # a slow main spends fewer than it has
    assert covenant.tribute_cast_share(30.0, [("Skeletal Warrior", 9, 7.5, 0.0)], 24.0, 0.1) == pytest.approx(2.4 / 3)
    assert covenant.tribute_cast_share(30.0, [], 24.0, 2.0) == 0.0


def test_native_pin_guard():
    from types import SimpleNamespace
    spark = SimpleNamespace(name="Spark")
    assert covenant.native_pin(spark, ["Grants Skill: Covenant of Beidat"], ["Arcane Tempo"]) == ""
    assert "Bone Cage" in covenant.native_pin(SimpleNamespace(name="Bone Cage"), [], [])
    assert covenant.native_pin(spark, [], ["Pin II"]) == "a Pin support"
    assert "Projectile Damage builds Pin" in covenant.native_pin(spark, ["Projectile Damage builds Pin"], [])
    assert covenant.native_pin(spark, ["20% increased Damage against Pinned Enemies"], []) == ""


def test_temporary_undead_minions_sacrificed():
    # 6 Raging Spirits alive, 5 s duration, recast every 30 s: 6 stacks a cast, their damage lost over half the ramp
    ks, lost = covenant.temporary_sacrifice(30.0, [("Raging Spirits", 6.0, 5.0, 60.0)])
    assert ks == [(1, 6.0)] and lost == pytest.approx(60.0 * 5.0 / 60.0)
    # a ramp longer than the recast: only what rebuilt is there to sacrifice
    ks, lost = covenant.temporary_sacrifice(10.0, [("Raise Zombie", 4.0, 20.0, 40.0)])
    assert ks == [(1, 2.0)] and lost == pytest.approx(40.0 * (1 - 10.0 / 40.0))
    # they add stacks to the Tribute
    gain, lost, stacks = covenant.beidat_sacrifice(30.0, [], 24.0, 2.0, temporary=[("Raging Spirits", 6.0, 5.0, 0.0)])
    assert stacks == 6.0 and gain == pytest.approx(2.0 * (6 + 5 + 4 + 3 + 2 + 1) / 60.0)
