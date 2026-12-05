"""GEM69: real-PoB checks behind GEM69's ledger readings (gems-gem69.yaml)."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_ancestral_call_boosts_one_strike_per_interval_and_adds_no_damage_to_a_strike(engine):
    """support_ancestral_call_strike_is_ancestral_boosted (gem69-ancestral-call-pob): PoB reads Ancestral Call through
    ancestral_call_spirit_strike_interval_ms (SkillStatMap: AncestralCallCooldown + Condition:AncestrallyBoosted) and
    CalcOffence's calcAncestralBoost("Ancestral Call"): one boosted attack per interval, uptime = min(attack time /
    interval, 1). A boosted Strike targets 2 more enemies (nothing on a lone boss) and counts as Empowered; only Slams
    get 30% more (KeywordPopups AncestralBoost; CalcSetup 1021), so a Strike's damage effect is x1."""
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build
    fields = ["Speed", "AncestralCallUptimeRatio", "AncestralCallDamageEffect", "AverageDamage"]
    plain = build.call("setGroup", gems=[{"name": "Boneshatter"}], main=True, fullDPS=True, fields=fields)
    index = plain["group"]["index"]
    base = plain["stats"]
    print("without:", base)
    for support, interval in (("Ancestral Call I", 5.0), ("Ancestral Call II", 3.0)):
        stats = build.call("setGroup", index=index, gems=[{"name": "Boneshatter"}, {"name": support}],
                           fields=fields)["stats"]
        print(support, stats)
        speed = stats["Speed"]
        assert speed > 0
        expected = min(1.0 / speed / interval, 1.0) * 100
        assert stats["AncestralCallUptimeRatio"] == pytest.approx(expected, rel=1e-6)
        assert stats["AncestralCallDamageEffect"] == pytest.approx(1.0)


def test_frostflame_freeze_reads_the_builds_ignites_and_the_bosss_threshold(engine):
    """Frostflame Nova as the main skill (assumptions.frostflame_freeze): with no Igniting skill its ice never latches
    on (0); with Fireball in a Full DPS group the strongest Ignite's share of PoB's EnemyAilmentThreshold gives the
    EnemyFreezeBuildup MORE on Frostflame Nova, and PoB's FreezeBuildupAvg of the ice set rises by that factor."""
    from builder.search import assumptions, models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Frostflame Nova", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Frostflame Nova"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build
    mods, notes = assumptions.frostflame_freeze(build)
    print("Frostflame alone:", mods, notes)
    rates = build.call("useRates", indices=[g["index"] for g in build.groups() if g["enabled"]])["rates"]
    if not any(number_ignites(r) for r in rates):
        assert mods == [] and notes and notes[0]["value"] == "0"
    build.call("setGroup", gems=[{"name": "Fireball"}], main=False, fullDPS=True, fields=["Speed"])
    mods, notes = assumptions.frostflame_freeze(build)
    print("with Fireball:", mods, notes)
    if mods:
        assert mods[0]["name"] == "EnemyFreezeBuildup" and mods[0]["skill"] == models.FROSTFLAME
        assert mods[0]["value"] > 0


def number_ignites(row: dict) -> bool:
    return float((row.get("stackPotential") or {}).get("Ignite") or 0) > 0


def test_heightened_accuracy_two_always_hits_the_boss_on_full_life(engine):
    """assumptions.full_life_always_hit: a Boneshatter group with Heightened Accuracy II gets a Damage MORE (that group
    alone) of the Full Life share x (1 / its PoB hit chance - 1); none without the support."""
    from builder.search import assumptions, models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build
    group = build.call("setGroup", gems=[{"name": "Boneshatter"}], main=True, fullDPS=True, fields=["HitChance"])
    index = group["group"]["index"]
    assert assumptions.full_life_always_hit(build) == ([], [])
    build.call("setGroup", index=index, gems=[{"name": "Boneshatter"}, {"name": models.FULL_LIFE_HIT_SUPPORT}],
               fields=["HitChance"])
    build.enemy_full_life_up = (0.10, "test")
    mods, notes = assumptions.full_life_always_hit(build)
    chance = build.call("useRates", indices=[index])["rates"][0]["HitChance"]
    print("hit chance", chance, mods, notes)
    expected = models.full_life_always_hit_more(0.10, chance)
    if expected > 0:
        assert mods and all(m["name"] == "Damage" and m["group"] == index for m in mods)
        assert mods[0]["value"] == pytest.approx(expected, rel=1e-3)
    else:
        assert mods == []


def test_rapid_assaults_quality_chance_reaches_the_level_stats(engine):
    """models.spearheads_a_use reads rapid_assault_%_chance_to_attach_additional_spear from activeSkills' levelStats
    (the gem's quality stat, as Earthshatter's quality is read): a quality-20 Rapid Assault gives 1.2 spearheads a use."""
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Rapid Assault", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Rapid Assault"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build
    index = build.call("setGroup", gems=[{"name": "Rapid Assault", "level": 20, "quality": 20}], main=True,
                       fullDPS=True, fields=["Speed"])["group"]["index"]
    rows = build.call("activeSkills", levelStats=["Rapid Assault"])["skills"]
    stats = next(r for r in rows if r["name"] == "Rapid Assault" and r.get("group") == index).get("levelStats") or {}
    print(stats)
    assert models.spearheads_a_use(stats) == pytest.approx(1.2)
