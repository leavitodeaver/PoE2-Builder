"""(MISSING11) Gloomform's explosions while you Sprint: only the Minion deaths that go on without your button set it off (A67-622), the
side skills you press stop too (A67-623), and each explosion Extracts an Impale (A67-624)."""

import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, missing6, models, packs

QP = models.QUEENS_PROCESSION
ROW = {"name": QP, "TotalDPS": 200.0, "speed": 2.0, "cooldown": 0.3}  # 100 a hit, 1 / 0.3 hits a second


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setattr(missing6.rules10, "on", lambda value=None: True)
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: False)


def _bar(ticks):
    """A Stun Threshold whose bar `ticks` self-hits don't fill, the next one does (level 20)."""
    from builder.search import live_stats, recovery

    more = 1 + live_stats.value("QueensProcessionReservationPlayer", "locust_dash_self_hit_stun_multiplier_+%_final", 100) / 100
    hit = sum(models.queens_procession_row_10(20)[:2]) / 2
    return {"StunThreshold": recovery.HEAVY_STUN_SCALE_PLAYER * hit * models.QP_PLAYER_PHYSICAL_STUN * more * (ticks + 0.5)}


def _swarm(blast=(24_000.0, ()), ticks=10, main=17_000.0, texts=(), **more):
    return models.queens_procession_model(90, _bar(ticks), main, list(texts), pob_row=ROW, blast=blast, **more)[0]


SKELETONS = models.Skill("Skeletal Warrior", group=2, summon={"limit": 6, "persistent": True, "duration": 0, "undead": True})
BOSS_KILLS = {models.MINION_BOSS_KILLS_STAT: {"Skeletal Warrior": (0.05, "boss")}}


# --- A67-622: which deaths go on ---------------------------------------------------------------------------------------------

def test_a_death_that_needs_your_button_does_not_go_on_while_you_sprint():
    offering = models.Skill("Pain Offering", group=3)
    pact = models.Skill("Bone Cage", group=1, support_stats={models.MINION_PACT_STAT: 100.0})
    for skills, main, stats in (([SKELETONS, offering], None, {}), ([SKELETONS, pact], pact, {"Speed": 2.0, "Life": 5000.0})):
        stats = {**stats, "_minion_life": 100.0}
        assert models.minion_died_rate(skills, main, stats)[0] > 0 or main is not None  # (the Offering uses them up)
        assert models.minion_died_alone(skills, main, stats) == ()
    # the boss's hits go on, at their own share of the deaths
    alone = models.minion_died_alone([SKELETONS, offering], None, BOSS_KILLS)
    whole = models.minion_died_rate([SKELETONS, offering], None, BOSS_KILLS)[0]
    assert len(alone) == 1 and 0 < alone[0][0] < whole and alone[0][1] == math.inf and "boss" in alone[0][2]
    assert alone[0][0] == pytest.approx(models.minion_deaths([SKELETONS], None, BOSS_KILLS)[0])


def test_a_triggered_summon_goes_on_only_where_its_gem_feeds_itself():
    ward = models.Skill("Wardbound Minions", group=4, triggered=True, minion={"duration": 5.0})
    rates = {"Wardbound Minions": 0.4}

    def alone(gem, stats=()):
        return models.minion_died_alone([ward, models.Skill(gem, group=4, energy=True), SKELETONS], None, dict(stats), (), rates)

    assert alone("Cast on Critical") == () and alone("Reaper's Invocation") == () and alone("Cast on Dodge") == ()
    for gem in models.FEEDS_ITSELF:
        assert alone(gem) == ((pytest.approx(0.4), math.inf, "Wardbound Minions's temporary minions"),)
    assert alone("Cast on Minion Death") == ()  # (nothing kills them)
    assert [round(p[0], 4) for p in alone("Cast on Minion Death", BOSS_KILLS.items())][-1] == 0.4  # (the boss alone does)


def test_witchtoads_go_on_while_their_curse_lasts():
    toads = ((1.2, 8.0, "Despair"), (0.5, math.inf, "Enfeeble"))
    parts = models.minion_died_alone([], None, {}, toads)
    assert models.deaths_in_bout(parts, 3.0)[0] == pytest.approx(1.7)
    assert models.deaths_in_bout(parts, 16.0)[0] == pytest.approx(0.6 + 0.5)
    rate, how = models.deaths_in_bout(parts, math.inf)
    assert rate == pytest.approx(0.5) and how == "Enfeeble's Witchtoads"
    assert models.deaths_in_bout((), 3.0) == (0, "")


@pytest.mark.parametrize("deaths", [0.5, 1.0, 1.5])
def test_the_auditors_cases_with_heartbound_loop(monkeypatch, deaths):
    """An explosion of 24,000 beside a main skill of 17,000, Minions that die by your own casts `deaths` times a second: those add nothing
    (+17% to +53% with Queen's Procession and x1.4 to x2.8 of the whole build without it, before)."""
    build = SimpleNamespace(sprint_blast=(24_000.0, 3.0), self_damage=300.0, minion_died=(deaths, "Sacrifice"), minion_died_alone=())
    assert missing6.sprint_blast(build) == (24_000.0, ())
    assert _swarm(missing6.sprint_blast(build))["added"] == pytest.approx(_swarm()["added"])
    before = _swarm((24_000.0, ((deaths, math.inf, "all of them"),)))["added"] / _swarm()["added"]
    assert before == pytest.approx(1 + deaths * 24_000 / (24_000 / 0.3 + 100 * 1.09 / 0.3 - 17_000), rel=1e-6)
    # without it, for a build that can't be stunned while Sprinting, at 0.5 landed boss hits a second
    from builder.search import boss_hits
    monkeypatch.setattr(boss_hits, "landing_hits", lambda stats: 0.5)
    monkeypatch.setattr(assumptions, "roll_stats", lambda b: {})
    build.call, build.stats, build.objective = (lambda what, **kw: {}), {"CombinedDPS": 17_000.0}, None
    added, rows = missing6.sprint_alone(build, ["Cannot be Heavy Stunned while Sprinting"])
    assert added == 0.0 and rows[0]["value"] == "0.0 DPS"
    build.minion_died_alone = ((deaths, math.inf, "the boss's hits on your Minions"),)
    added, rows = missing6.sprint_alone(build, ["Cannot be Heavy Stunned while Sprinting"])
    assert added == pytest.approx((0.5 + deaths) * 24_000 - 17_000) and "deaths that need a button stop" in rows[0]["basis"]
    build.self_damage = 0.0  # (no Heartbound Loop: a death is no Hit on you)
    assert missing6.sprint_blast(build) == (24_000.0, ()) and missing6.sprint_blast(SimpleNamespace()) == (0.0, ())


# --- A67-623: the side skills you press ----------------------------------------------------------------------------------------

def test_a_side_skill_you_press_stops_while_you_sprint():
    bout, cycle = 3.0, 9.0
    assert models.sprint_loss(((10_000.0, 0.0, "Fireball"),), bout, cycle)[0] == pytest.approx(10_000 / 3)
    assert models.sprint_loss(((10_000.0, 1.0, "Fireball"),), bout, cycle)[0] == pytest.approx(20_000 / 9)
    assert models.sprint_loss(((10_000.0, 8.0, "Comet"),), bout, cycle) == (0, "")  # (its cooldown outlasts the bout: cast in the pause)
    assert models.sprint_loss(((10_000.0, 8.0, "Comet"),), math.inf, math.inf)[0] == 10_000
    plain, less = _swarm(), _swarm(sides=((10_000.0, 0.0, "Fireball"),))
    assert less["added"] == pytest.approx(plain["added"] - 10_000 / 3) and "Fireball: -3,333" in less["basis"]
    # a side skill worth more than the Sprint gains keeps you from sprinting at all
    assert _swarm(sides=((10 * plain["added"], 0.0, "Fireball"),))["bout"][1] is False


def test_the_pressed_sides_are_the_press_models_entries():
    objective = SimpleNamespace(full=True, main_entry="Twister", entry_scales={"Comet": 0.5}, press_scales={
        "Twister": 0.8, "Comet": 0.4, "Best Ignite DPS from Comet": 0.9, "Best Ignite DPS from Twister": 0.7})
    build = SimpleNamespace(objective=objective, linger_presses={"Comet": 0.25}, stats={"SkillDPS": [
        {"name": "Twister", "dps": 1000.0, "count": 1}, {"name": "Comet", "dps": 500.0, "count": 2},
        {"name": "Best Ignite DPS", "source": "Comet", "dps": 100.0, "count": 1},
        {"name": "Best Ignite DPS", "source": "Twister", "dps": 100.0, "count": 1},
        {"name": "Skeletal Warrior", "dps": 900.0, "count": 6}]})  # (your Minions fight on)
    assert missing6.pressed_sides(build) == ((pytest.approx(200.0), 4.0, "Comet"), (pytest.approx(90.0), 4.0, "Best Ignite DPS"))
    objective.full = False
    assert missing6.pressed_sides(build) == () and missing6.pressed_sides(SimpleNamespace()) == ()


# --- A67-624: the explosion Extracts -------------------------------------------------------------------------------------------

def test_the_explosion_extracts_one_of_the_swarms_impales(monkeypatch):
    main_row = {"TotalDPS": 100.0, "AverageHit": 200.0, "HitChance": 100.0, "LedgerImpaleExtract": 1.0, "LedgerImpaleCount": 1.0,
                "LedgerImpaleEffect": 1.0}  # half a hit a second, Extracting one Impale each
    swarm = {"name": QP, "TotalDPS": 100.0, "AverageHit": 50.0, "speed": 2.0, "HitChance": 100.0, "PhysicalHitAverage": 100.0,
             "LedgerImpaleChance": 100.0, "LedgerImpaleChanceCrit": 100.0, "LedgerImpaleCount": 2.0, "LedgerImpaleEffect": 3.0}
    shade = {"name": models.SHADOW_ILLUSION, "TotalDPS": 100.0, "AverageHit": 100.0, "speed": 1.0, "HitChance": 100.0,
             "LedgerImpaleExtract": 1.0}
    groups = [{"index": i, "enabled": True, "skills": [{"name": n}], "gems": []}
              for i, n in ((1, "Whirling Slash"), (4, QP), (5, models.SHADOW_ILLUSION))]

    def call(what, **kw):
        if what == "useRates":
            return {"rates": [dict(r, index=i) for i, r in ((4, swarm), (5, shade)) if i in kw["indices"]]}
        return dict(main_row) if what == "stats" else {"groups": groups, "disabled": []}
    monkeypatch.setattr(models, "press_choices", lambda build: None)
    for name, answer in (("minion_impale_sources", []), ("crystal_impale_sources", []), ("pob_disabled", set()),
                         ("impale_poisoned_share", (0.0, ""))):
        monkeypatch.setattr(assumptions, name, lambda *a, _answer=answer, **k: _answer)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda rate, choices, *a, **k: (0.0, "rolls only"))

    def worth(**more):
        build = SimpleNamespace(call=call, groups=lambda: groups, main_group=lambda: groups[0], stats={"TotalDPS": 100.0},
                                ctx=SimpleNamespace(level=90), objective=None, queens_procession_bout=(1.0, True, True), **more)
        return assumptions.impale(build, models.Skill("Whirling Slash", 1), [])[1]
    assert worth() == pytest.approx(0.5 * 90)  # (two Impales of 90 a second, your half a hit takes a quarter of them)
    assert worth(sprint_blast=(5000.0, 3.0)) == pytest.approx(1.5 * 90)  # (and one more at each of the swarm's hits on you)
    shade["LedgerImpaleChance"] = shade["LedgerImpaleChanceCrit"] = 100.0  # (a hit that can Impale Extracts none)
    shade["LedgerImpaleCount"] = 0.0
    assert worth(sprint_blast=(5000.0, 3.0)) == pytest.approx(0.5 * 90)
