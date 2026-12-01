"""MECHD12: the monsters' own attack crit (RESEARCH81 R81-4)."""
import pytest

from builder.search import boss_hits, bosses


def _every_boss():
    boss_hits.skill_hits()  # (loads the file)
    return list(boss_hits._SKILL_HITS)


def test_every_boss_attack_row_reads_its_monsters_own_crit():
    attacks = set()
    for name in _every_boss():
        for row in bosses.skill_defence_fields(name):
            assert row["crit"] is not None and row["crit"] > 0, (name, row)
            assert row["crit_bonus"] == 30
            if row["kind"] == "Attack" and "AttackCrit" in row["crit_how"]:
                attacks.add(row["id"])
    assert len(attacks) == 207  # (MECHD10's 208 less TrialmasterTetherSpike, whose kind the file doesn't hold)
    assert "MEDIUM-LOW" in bosses.skill_crit("TrialmasterTetherSpike")[1]


def test_every_monster_with_a_row_has_an_attack_crit():
    for name in _every_boss():
        for adds in (False, True):
            for row in boss_hits.skill_hits(name, adds):
                assert bosses.monster_attack_crit(row["monster"]) == 5, row


def test_a_stat_sets_own_crit_stands_and_a_spells_zero_is_labelled():
    assert bosses.skill_crit("GSCyclopsSpiderBeam")[0] == 3  # (its own, below the monster's 5%)
    crit, how = bosses.skill_crit("GSTangmazuPhaseChangeBlast")
    assert crit == 5 and "MEDIUM-LOW" in how and "0% if" in how
    crit, how = bosses.skill_crit("EAADemonClawBossChasmShenanigans")
    assert crit == 5 and "HIGH" in how and "MEDIUM" not in how


def test_a_skill_of_no_read_monster_gives_none():
    assert bosses.skill_crit("NoSuchSkill")[0] is None
    assert bosses.skill_crit("NoSuchSkill", "SomeOtherMonster", "Attack")[0] is None


def test_the_crit_is_the_rows_own_monsters(monkeypatch):
    monkeypatch.setattr(bosses, "MONSTER_ATTACK_CRIT", {25: frozenset(("Quadrilla",)), 5: frozenset(("DemonClawBoss",))})
    assert bosses.skill_crit("X", "Quadrilla", "Attack")[0] == 25
    assert bosses.skill_crit("X", "DemonClawBoss", "Attack")[0] == 5


def test_low_life_share_with_damage_that_bypasses_or_strips_the_shield_faster():
    name = bosses.WORST
    life = bosses.life_share_of_pool(name)
    es = 1 - life
    share = lambda **k: bosses.low_life_pool_share(name, **k)[0]
    assert share() == pytest.approx(0.35 * life)
    assert share(cull=0.05) == pytest.approx(0.30 * life / (1 - 0.05 * life))
    assert share(bypass=1.0) == pytest.approx(0.35)  # (all Poison: the shield never matters)
    assert share(chaos=1.0) == pytest.approx(0.35 * life / (life + es / 2))
    # half Bleed: the shield takes 2 x es damage to strip, and Life lost es meanwhile: the total is Life + es
    assert share(bypass=0.5) == pytest.approx(0.35 * life / (life + es))
    assert share(bypass=0.99) == pytest.approx(0.35)  # (the shield outlasts the fight: it never breaks)
    assert share() < share(chaos=0.5) < share(chaos=1.0) < 0.35
    assert share(bypass=1.0, cull=0.05) == pytest.approx(0.30 / 0.95)
    assert bosses.low_life_pool_share("Arbiter of Ash", 0.0, 1.0, 1.0)[0] == pytest.approx(0.35)  # (no Energy Shield)
