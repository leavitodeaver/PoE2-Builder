"""MECHB111: RESEARCH92 R92-7 (the manager's ruling 5 Dec 16:47): one hit that Shocks AND Ignites gives Cast on Elemental
Ailment two Energy gains. HEADLINE: checked for a fill one after the other (each gain its own event, held to one fill);
ROW: summed into one check a hit (the overshoot lost). Elemental Invocation's 200 ms cooldown holds its presses
(invocation_release, already modelled)."""
import pytest

from builder.search import models
from builder.search.models import Inputs, Skill


@pytest.fixture(autouse=True)
def _old_energy_reading(monkeypatch):
    """(as tests/test_mechb103.py) the k factor, base threshold and pre-mitigation reading at the old stand-ins."""
    monkeypatch.setattr(models, "META_ENERGY_K", "1")
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", False)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", False)


STATS = {"EnemyAilmentThreshold": 1000.0, "_boss_power": (20.0, ""), "Speed": 2.0, "HitChance": 100.0,
         "CritChance": 0.0}


def test_either_ailment_share_is_the_union_of_two_independent_chances():
    assert models.ailment_any(1.0, 1.0) == pytest.approx(1.0)
    assert models.ailment_any(0.5, 0.5) == pytest.approx(0.75)
    assert models.ailment_any(0.3, 0.0) == pytest.approx(0.3)
    assert models.ailment_any(2.0, -1.0) == pytest.approx(1.0)  # (chances held to 0-1)


def test_the_summed_reading_counts_a_hit_once_where_the_headline_counts_each_ailment():
    stats = {**STATS, "ShockChanceOnHit": 100.0, "IgniteChanceOnHit": 100.0}
    hits = models.hits_per_second(stats)
    assert hits > 0
    assert models.hit_events("ailment", stats) == pytest.approx(2 * hits)
    assert models.hit_events("ailment", stats, summed=True) == pytest.approx(hits)
    # other kinds ignore the switch
    assert models.hit_events("melee hit", stats, summed=True) == models.hit_events("melee hit", stats)
    feeder = {"row": {"HitChance": 100.0, "ShockChancePerHit": 50.0, "IgniteChancePerHit": 50.0}}
    assert models.feed_events("ailment", feeder) == pytest.approx(1.0)
    assert models.feed_events("ailment", feeder, True) == pytest.approx(0.75)


def test_summed_gains_hold_more_energy_back_than_two_checks():
    # 2 hits a second, each Shock and Ignite worth 30 Energy, a gem holding 40: two checks keep 30 + 30 a hit (each
    # under the maximum); summed, one check a hit keeps at most 40
    seq, _, raw = models.energy_hit_limit([(120.0, 4.0)], 40.0)
    summed, _, _ = models.energy_hit_limit([(120.0, 2.0)], 40.0)
    assert raw == 120.0 and seq == pytest.approx(120.0) and summed == pytest.approx(80.0)


def test_the_row_text_says_both_readings_only_when_they_differ():
    assert models.ailment_summed_row(1.0, 1.0) == ""
    text = models.ailment_summed_row(1.0, 0.8)
    assert "R92-7" in text and "0.800" in text and "x0.800" in text and "one after the other" in text


def _ailment_build(fire_average):
    main = Skill("Spark", group=2, spell=True, cast_time=0.7)
    meta = Skill("Cast on Elemental Ailment", group=13, energy=True, level=20)
    sky = Skill("Fireball", group=13, spell=True, triggered=True, cast_time=1.0)
    stats = {**STATS, "ShockChanceOnHit": 100.0, "IgniteChanceOnHit": 100.0, "ShockChanceOnCrit": 100.0,
             "IgniteChanceOnCrit": 100.0, "LightningHitAverage": fire_average, "FireHitAverage": fire_average,
             "IgniteDPS": fire_average, "IgniteDuration": 4.0}
    return main, [main, meta, sky], stats


@pytest.mark.parametrize("average", [500.0, 3000.0, 50000.0])
def test_the_meta_note_carries_the_summed_row_and_it_never_reads_higher(average):
    main, skills, stats = _ailment_build(average)
    mods, notes, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    note = next(n for n in notes if n["label"].startswith("Cast on Elemental Ailment triggers per second"))
    rate = note["value"]
    if "R92-7" in note["basis"]:
        row = float(note["basis"].split("triggers a second (x")[0].rsplit(": ", 1)[1]) if rate > 0 else 0.0
        assert row <= rate + 1e-6
    print(average, rate, note["basis"][-400:])


def test_elemental_invocation_presses_are_held_to_its_cooldown():
    meta = Skill("Elemental Invocation", group=5, energy=True, level=20, cooldown=0.2)
    x = {k: 0.0 for k in ("MetaEnergy", "MetaEnergyCrit", "MetaEnergyMore", "EnergyRefund", "InvocationLess", "InvocationHalfCost")}
    most, presses, how = models.invocation_release(meta, x, 100.0, 300.0)
    assert presses == pytest.approx(5.0) and most == pytest.approx(15.0) and "0.20 s cooldown" in how


# --- (MECHB111) your Guard on your minions: Arbiter's Reach and Hollow Shell (models.MINION_GUARD_ENTRY) ---

def test_guard_segments_keep_the_larger_guard_while_both_are_up_and_cap_at_twice_the_minions_life():
    segs = models.minion_guard_segments((300.0, 4 / 6), (500.0, 1.0))
    assert segs == [(500.0, pytest.approx(4 / 6)), (500.0, pytest.approx(1 / 3))]
    assert models.minion_guard_segments((300.0, 4 / 6), None) == [(300.0, pytest.approx(4 / 6))]
    assert models.minion_guard_segments((3000.0, 1.0), None, life=1000.0) == [(2000.0, 1.0)]  # (200% of its Life)
    assert models.minion_guard_segments(None, None) == []


def test_guarded_rate_weights_the_guarded_walks_by_their_share():
    rate = models.guarded_rate(1.0, [(100.0, 0.5)], lambda amount: 0.2)
    assert rate == pytest.approx(0.6)
    assert models.guarded_rate(1.0, [], lambda amount: 0.0) == 1.0
    assert models.with_guard({"EnergyShield": 50.0, "Armour": 3}, 100.0) == {"EnergyShield": 150.0, "Armour": 3}


def test_presence_holds_melee_minions_at_the_boss_and_ranged_ones_by_their_pack():
    melee = {"melee": True, "range": 12.0}
    assert models.minion_in_presence(melee, "Skeletal Warrior Minion", 3.0, 4.0)  # (1.8 m from you)
    assert not models.minion_in_presence(melee, "Skeletal Warrior Minion", 8.0, 4.0)  # (6.8 m: outside 4 m)
    assert not models.minion_in_presence(melee, "x", 3.0, 0.0)


class _GuardBuild:
    """a fake bridge: one melee Reviving minion copy beside you, an Arbiter's Reach on a Persistent Buff."""
    ROW = {"minionLife": 2000.0, "minionLifeRegen": 0.0, "minionDefence": {}, "minionMelee": True, "minionRange": 12.0}

    TOTEM = {"index": 5, "name": "Ancestral Warrior Totem", "speed": 2.0, "HitChance": 100.0, "CritChance": 0.0,
             "PhysicalHitAverage": 5000.0}

    def __init__(self, arbiter=True, font=False):
        self.arbiter, self.font = arbiter, font

    def groups(self):
        return [{"index": 1, "enabled": True, "gems": [{"name": "Skeletal Warrior", "level": 20, "quality": 0}],
                 "skills": [{"name": "Skeletal Warrior Minion"}]}]

    def call(self, method, **kw):
        if method == "sourceLines":
            return {"lines": []}
        if method == "getConfig":
            return {"input": {"enemyDistance": 30}}
        if method == "summary":
            return {"level": 90}
        if method == "stats":
            return {"Life": 5000.0, "enemySkillTime": 0.0, "Ward": 0.0, "PresenceRadius": 40.0}
        if method == "activeSkills":
            skills = [{"name": "Skeletal Warrior Minion", "group": 1}]
            if self.arbiter:
                skills.append({"name": "Herald of Ash", "group": 2,
                               "supportStats": {models.ARBITERS_REACH_STAT: 4000}})
            if self.font:
                skills.append({"name": "Ancestral Warrior Totem", "group": 5,
                               "supportStats": {models.FONT_OF_BLOOD_STAT: 12, models.FONT_OF_BLOOD_RADIUS_STAT: 40}})
            return {"skills": skills}
        assert method == "useRates", method
        if "actives" not in kw:
            return {"rates": [self.TOTEM for i in kw["indices"] if i == 5]}
        return {"rates": [{"index": i, "active": a, **self.ROW} for i, a in zip(kw["indices"], kw["actives"])]}


def test_arbiters_reach_lowers_a_minions_boss_deaths_with_a_row_without_it():
    from builder.search.assumptions import Assumptions, minion_boss_kill_rates
    name = "Skeletal Warrior Minion"
    found = [Skill(name, group=1, summon={"limit": 2, "duration": 0, "persistent": True, "melee": True})]
    out = {}
    for arbiter in (True, False):
        build = _GuardBuild(arbiter)
        rows = Assumptions(build).minion_rows(found)
        out[arbiter] = minion_boss_kill_rates(build, found, rows, None)
    with_rate, how, at = out[True][(name, 1)]
    without_rate = out[False][(name, 1)][0]
    assert 0 < with_rate < without_rate
    assert at[models.MINION_NO_GUARD] == pytest.approx(without_rate)
    assert "Arbiter's Reach: 500 Guard" in how and "4 s of every 6 s" in how
    assert models.MINION_NO_GUARD not in out[False][(name, 1)][2]


# --- (MECHB111) Font of Blood's Leech for your minions (models.FONT_ENTRY) ---

def test_font_leech_is_one_instance_a_second_with_a_stacked_row():
    row = {"speed": 2.0, "HitChance": 100.0, "CritChance": 0.0, "PhysicalHitAverage": 5000.0}
    one, how = models.font_leech(row, 12.0, 0.5)
    assert one == pytest.approx(300.0) and "one instance at a time" in how  # (5,000 x 12% x 50%, one a second)
    assert models.font_leech(row, 12.0, 0.5, stacked=True)[0] == pytest.approx(600.0)
    big = {**row, "PhysicalHitAverage": 100000.0, "speed": 0.5}
    assert models.font_leech(big, 10.0, 0.0)[0] == pytest.approx(2000.0)  # (40,000 cap x 10%, half a second)
    assert models.font_leech({}, 12.0, 0.0) == (0.0, "")


def test_a_minion_is_in_the_font_when_it_stands_within_its_radius_of_the_boss():
    assert models.in_font({"melee": True, "range": 12.0}, "x", 3.0, 4.0)
    assert not models.in_font({"melee": True, "range": 12.0}, "x", 3.0, 0.0)


def test_font_of_blood_lowers_a_minions_boss_deaths_with_rows():
    from builder.search.assumptions import Assumptions, minion_boss_kill_rates
    name = "Skeletal Warrior Minion"
    found = [Skill(name, group=1, summon={"limit": 2, "duration": 0, "persistent": True, "melee": True})]
    out = {}
    for font in (True, False):
        build = _GuardBuild(arbiter=False, font=font)
        out[font] = minion_boss_kill_rates(build, found, Assumptions(build).minion_rows(found), None)
    rate, how, at = out[True][(name, 1)]
    assert 0 < rate < out[False][(name, 1)][0] and "Font of Blood" in how
    assert at[models.MINION_NO_FONT] == pytest.approx(out[False][(name, 1)][0])
    assert at[models.FONT_STACKED] <= rate + 1e-12


def test_raised_zombies_get_your_guard_and_the_fonts_leech_too():
    from builder.search.assumptions import Assumptions
    zombie = Skill(models.RAISE_ZOMBIE, group=1, summon={"limit": 6, "duration": 16, "persistent": False})
    row = dict(_GuardBuild.ROW)
    level = {models.ZOMBIE_EMPOWERED_TAKEN: 30}
    got = {}
    for arbiter, font in ((False, False), (True, False), (False, True)):
        build = _GuardBuild(arbiter=arbiter, font=font)
        build.ctx = None
        got[(arbiter, font)] = Assumptions(build).zombie_boss_kills(zombie, row, level)
    (plain, emp), _ = got[(False, False)]
    assert 0 < emp < plain
    (g_plain, g_emp), g_how = got[(True, False)]
    assert g_plain < plain and g_emp < emp and "Arbiter's Reach" in g_how
    (f_plain, _), f_how = got[(False, True)]
    assert f_plain < plain and "Font of Blood" in f_how
