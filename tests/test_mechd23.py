"""MECHD23: pure tests (no PoB) and one real-PoB test (skipped without the engine)."""
from __future__ import annotations

import pytest

from builder.search import models, recovery


def test_totem_recoup_line_is_a_hit_line_alone_or_joined():
    assert recovery.TOTEM_RECOUP in recovery.HIT_LINES
    for text in ("Recoup 5% of damage taken by your Totems as Life",
                 "Recoup 5% of damage taken by your Totems as Life Each Totem applies 2% increased Damage taken to "
                 "Enemies in their Presence"):
        assert recovery._sum(recovery.TOTEM_RECOUP, [text]) == 5.0, text


def test_boss_damage_taken_lands_the_boss_hits_on_a_totem_capped_at_its_pool():
    place = {"melee": True, "range": models.TOTEM_MELEE_REACH}
    kw = dict(catch=None, split=0.5, minion=False)
    big, how = models.boss_damage_taken({}, 3000.0, place, "Shockwave Totem", "Arbiter of Ash", **kw)
    assert big > 0 and "Arbiter of Ash" in how
    small, _ = models.boss_damage_taken({}, 30.0, place, "Shockwave Totem", "Arbiter of Ash", **kw)
    assert 0 < small < big  # (a killing hit deals no more than the pool)
    # (the same landing the death walk reads: on_rows' chances x capped hits over the seconds between uses)
    seen = []
    models.minion_boss_kills({}, 3000.0, 0.0, place, "Shockwave Totem", "Arbiter of Ash",
                             on_rows=lambda p, every, landed: seen.append((every, landed)), **kw)
    every, landed = seen[0]
    assert big == pytest.approx(sum(c * min(h, 3000.0) for c, h in landed if c > 0 and h > 0) / every)
    assert models.boss_damage_taken({}, 0.0, place, "Shockwave Totem", "Arbiter of Ash", **kw)[0] == 0.0


def test_hit_income_recoups_the_totem_damage_as_life():
    text = ["Recoup 5% of damage taken by your Totems as Life"]
    income = recovery.Income()
    recovery.hit_income(income, {"Life": 1000}, text, totem_taken=400.0, totem_how="x")
    assert income.rates["LifeOnEventRecovery"] == pytest.approx(20.0)
    income = recovery.Income()
    recovery.hit_income(income, {"Life": 1000}, text, totem_taken=0.0, totem_how="no totem skill")
    assert income.rates["LifeOnEventRecovery"] == 0 and "no totem skill" in income.parts[-1]
    income = recovery.Income()  # (no line: nothing, whatever the totems take)
    recovery.hit_income(income, {"Life": 1000}, [], totem_taken=400.0)
    assert income.rates["LifeOnEventRecovery"] == 0


@pytest.fixture(scope="module")
def engine():
    pytest.importorskip("builder.pob.engine")
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    yield PobEngine()


def test_real_pob_totem_recoup_reads_the_boss_damage_on_a_totem_build(engine):
    from builder.request.schema import BuildRequest
    from builder.search import assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Shockwave Totem", level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Shockwave Totem"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    build = search.build
    stats = build.call("stats", fields=["Life"])
    line = "Recoup 5% of damage taken by your Totems as Life"
    rates = assumptions.Assumptions(build).hit_rates("Shockwave Totem", stats, texts=[line])
    assert rates["totem_taken"] > 0, rates.get("totem_how")
    assert "Shockwave Totem" in rates["totem_how"]
    income = recovery.Income()
    recovery.hit_income(income, {"Life": stats.get("Life") or 1000}, [line], totem_taken=rates["totem_taken"],
                        totem_how=rates["totem_how"])
    assert income.rates["LifeOnEventRecovery"] == pytest.approx(0.05 * rates["totem_taken"])
    assert "totem_taken" not in assumptions.Assumptions(build).hit_rates("Shockwave Totem", stats, texts=[])
    print(f"MECHD23 Shockwave Totem: {rates['totem_taken']:,.1f} totem damage/s; {rates['totem_how']}")


def test_real_pob_romiras_requital_opens_the_hit_income_gate(engine):
    """Romira's Requital is a support gem with no text line: hit_income (which pays its recoup) ran only when another
    HIT_LINES text was there (an UNDERCOUNT): its gem now opens the gate."""
    from test_engine_models import spark_with  # (tests/ is on sys.path under pytest)

    from builder.search.assumptions import Assumptions

    build = spark_with(engine, []).build
    build.call("addSkillGroup", text="Wolf Pack 20/0 1")
    Assumptions(build).life_mana_income(build.call("activeSkills")["skills"], "Spark")
    without = build.recovery_sources.get("LifeOnEventRecovery") or 0.0
    build.call("addSkillGroup", text="Wolf Pack 20/0 1\nRomira's Requital 1/0 1")
    Assumptions(build).life_mana_income(build.call("activeSkills")["skills"], "Spark")
    with_it = build.recovery_sources.get("LifeOnEventRecovery") or 0.0
    assert with_it > without, (without, with_it)
    print(f"MECHD23 Romira's Requital: LifeOnEventRecovery {without:,.2f} -> {with_it:,.2f}")


def test_every_recoup_reader_takes_pobs_recovery_rate_mod():
    """(RECOUP_RATE) PoB multiplies Recoup by {pool}RecoveryRateMod (CalcDefence 775): so do recovery.py's readers."""
    mods = {"Life": 1.5, "Mana": 0.5}
    texts = ["Recoup 5% of damage taken by your Totems as Life", "20% of Physical damage prevented Recouped as Life",
             "Damage Blocked is Recouped as Mana"]
    loyal = [(10.0, 200.0, "Wolf Pack")]
    flask = [(10.0, 1.0, "the flask")]
    kw = dict(totem_taken=400.0, prevented=100.0, blocked=0.5, blocked_hit=200.0, taken=500.0,
              companion_recoup=loyal, flask_recoup=flask)
    plain, rated = recovery.Income(), recovery.Income()
    recovery.hit_income(plain, {"Life": 1000}, texts, **kw)
    recovery.hit_income(rated, {"Life": 1000}, texts, recoup_mods=mods, **kw)
    for field in ("LifeOnEventRecovery", "LifePreventedRecoup"):
        assert plain.rates[field] > 0 and rated.rates[field] == pytest.approx(1.5 * plain.rates[field]), field
    assert plain.rates["ManaOnEventRecovery"] > 0
    assert rated.rates["ManaOnEventRecovery"] == pytest.approx(0.5 * plain.rates["ManaOnEventRecovery"])


def test_essence_harvest_recoup_takes_the_mana_recovery_rate():
    plain, _ = models.essence_harvest_income(8.0, 1000.0, 0.5, "x", 1.0, "y")
    rated, how = models.essence_harvest_income(8.0, 1000.0, 0.5, "x", 1.0, "y", 0.5)
    assert rated["per_second"] == pytest.approx(0.5 * plain["per_second"]) and "Mana Recovery rate" in how


def test_plants_made_counts_every_toxic_growth_pustule(monkeypatch):
    """Nature's Archon is gained "when your Plants Overgrow", wherever they land: a Toxic Growth use makes its 5
    Pustules, 1.0's 4 (MECHR65) (the explosions REACHING the boss stay pustules_reaching's)."""
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.plants_made(models.TOXIC_GROWTH) == models.TOXIC_PUSTULES == 5.0
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert models.plants_made(models.TOXIC_GROWTH) == models.TOXIC_PUSTULES_1_0 == 4.0
    five = models.toxic_impacts_model(models.TOXIC_GROWTH, models.TOXIC_IMPACT_SET, 0.8, 0.5, n=5.0)[0]
    assert models.toxic_impacts_model(models.TOXIC_GROWTH, models.TOXIC_IMPACT_SET, 0.8, 0.5)[0] == pytest.approx(0.8 * five)
    assert models.plants_made("Vine Arrow") == 1.0 and models.plants_made("Thrashing Vines") == 2.0
    assert models.plants_made("an untabled plant") == 1.0
    assert models.PLANTS_A_USE["Toxic Growth"][0] == 1.0  # (the fallback on-boss count is unchanged)


def test_siphoning_strike_is_a_hits_a_use_main():
    from builder.search import conditions

    assert "Siphoning Strike" in conditions.HITS_A_USE


def test_real_pob_siphoning_strike_hits_a_use_take_its_shocked_share(engine):
    """Its shockwave, released around a Shocked target, is a second hit: 1 + the Shocked share a use (1 with nothing
    Shocking the boss: the skill never Shocks itself)."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Siphoning Strike", level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Siphoning Strike"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.conditions.evidence()
    hits, how = search.conditions._hits_per_use()
    print(f"MECHD23 Siphoning Strike: {hits:.3f} hits a use; {how}")
    assert 1.0 <= hits <= 2.0 and "Siphoning Strike" in how
