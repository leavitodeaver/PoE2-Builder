"""MECHB95: Grim Pillars' eruptions of one cast each hit the boss (RESEARCH84 R84-4)."""
import pytest

from builder.search import models

GP = models.Skill(models.GRIM_PILLARS, 1)
SETS = [{"label": "Pillars", "AverageDamage": 100.0, "Speed": 1.0}, {"label": "Explosion", "AverageDamage": 200.0,
                                                                     "Speed": 1.0}]
ASH = "Arbiter of Ash"


@pytest.mark.parametrize("radius,apart,table", [
    (0.5, 0.0, 1.35), (1.0, 0.0, 2.05), (1.0, 2.0, 1.99), (1.0, 3.0, 1.34), (1.5, 2.0, 2.43), (1.5, 4.0, 1.11),
    (2.0, 0.0, 4.13), (2.0, 4.0, 1.38)])
def test_the_closed_form_matches_research84s_monte_carlo_table(radius, apart, table):
    # (R84-4's table, scratch/research84/gp_mc.py: 8 spears uniform in a 4 m disc, re-placed if inside the body)
    got = 8 * models.pillar_eruption_share(4.0, 1.2, radius, apart)
    assert got == pytest.approx(table, abs=0.06)


def test_the_eruption_headline_counts_every_spear_that_reaches_with_rows_one_and_all():
    _, notes = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 2.0, 1.0, 1.0, 0.0, "none", 20.0, 10.0)
    value = float(notes[0]["value"][1:])
    assert value == pytest.approx(8 * models.pillar_eruption_share(4.0, 1.2, 1.0, 2.0), abs=1e-3)
    assert value > 1.0  # (more than the old one-a-cast reading at 2 m of a 1 m body)
    basis = notes[0]["basis"]
    assert "one hit a cast when any reaches it" in basis and "all 8 spears" in basis and "R84-4" in basis
    # farther away fewer; a bigger body more; a Spell Totem on the boss as standing at it
    far = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 4.0, 1.0, 1.0, 0.0, "none", 20.0, 10.0)[1]
    big = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 2.0, 2.0, 1.0, 0.0, "none", 20.0, 10.0)[1]
    totem = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 6.0, 1.0, 1.0, 0.0, "none", 20.0, 10.0,
                                      at_boss=True)[1]
    assert float(far[0]["value"][1:]) < value < float(big[0]["value"][1:])
    assert float(totem[0]["value"][1:]) == pytest.approx(8 * models.pillar_eruption_share(4.0, 1.2, 1.0, 0.0), abs=1e-3)
    # a larger area (PoB's AreaOfEffectMod) grows the field and the eruption alike
    wide = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 2.0, 1.0, 2.25, 0.0, "none", 20.0, 10.0)[1]
    assert float(wide[0]["value"][1:]) != value


def test_the_boss_share_reads_the_kills_back_from_the_revival_cap_and_own_kills_leave_it_out(monkeypatch):
    """(MECHB95; RAMP8's routing) the boss's share is of the KILLS (read back through the cap), and the own-Kill rate
    for kill_rate is the deaths less that share (a minion the boss kills is its Kill, not yours)."""
    name = "Skeletal Warrior"
    copies = [models.Skill(name, group=2, summon={"limit": 4, "duration": 0, "persistent": True, "reviveBase": 8.0})]
    n, t, own, boss = 4.0, models.revive_seconds(copies)[0], 0.3, 0.2

    def fake(skills, main, stats, sacrifice_only=False, out=None):  # (minion_deaths' field: own + the boss's kills)
        by_boss = sum(v[0] for v in (stats.get(models.MINION_BOSS_KILLS_STAT) or {}).values())
        rate, _, there = models.shared_field(n, by_boss, own, t)
        if out is not None:
            out["boss_share"] = 1 - own * there / rate
        return rate, "fake"
    deaths, _, there = models.shared_field(n, boss, own, t)
    share = 1 - own * there / deaths  # (MECHR60: your own kills take any living minion, the boss's hits each on its own)
    assert 0.1 < share < boss / (own + boss)
    monkeypatch.setattr(models, "minion_deaths", fake)
    stats = {models.MINION_BOSS_KILLS_STAT: {(name, 2): (boss, "the boss")}}
    assert models.minion_death_boss_share(copies, None, stats) == pytest.approx(share)
    rate, how = models.own_minion_kills(copies, None, stats)
    assert rate == pytest.approx(own * there) and "not yours" in how
    assert models.own_minion_kills(copies, None, {})[0] == pytest.approx(fake(copies, None, {})[0])  # (no boss kills)
    # kill_rate counts only your own as your Kills
    enemies, total, _ = models.kill_rate({}, rate, how)
    assert enemies == 0.0 and total == pytest.approx(rate)
