"""RAMP13 (real PoB; coverage, GEM66's behaviour slice shared): the bridge's useRates instanceLimit reads the Limit stats
named otherwise than "number_of_X_allowed" (Thunderstorm, Solar Orb, Profane Ritual, Flame Wall), so the press model's
cap (models.duration_press_rate) and the "+N to Limit" lines (Overabundance: AdditionalCooldownUses) reach them. Needs
the game-data dump."""
from __future__ import annotations

import faulthandler

import pytest


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _limit(engine, text: str, gem: str) -> float | None:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    engine.call("addSkillGroup", text=text)
    groups = engine.call("groups")["groups"]
    side = next(g for g in groups if any(n.get("name") == gem for n in g.get("gems") or []))
    rate = engine.call("useRates", indices=[side["index"]], actives=[1])["rates"][0]
    return rate.get("instanceLimit")


@pytest.mark.parametrize("gem, limit", [("Thunderstorm", 1), ("Solar Orb", 1), ("Profane Ritual", 5),
                                        ("Flame Wall", 3)])
def test_named_limit_stats_set_the_instance_limit(engine, gem, limit):
    assert _limit(engine, f"{gem} 20/0 1", gem) == pytest.approx(limit)


def test_overabundance_raises_a_named_limit(engine):
    """Before RAMP13 the bridge read no Limit for Thunderstorm, so Overabundance's +1 never reached the press model."""
    assert _limit(engine, "Thunderstorm 20/0 1\nOverabundance I 20/0 1", "Thunderstorm") == pytest.approx(2)


def test_hexblast_level_stats_carry_its_quality_bonus(engine):
    """models.hexblast_model reads Hexblast's levelStats (Assumptions.models): 1.0's "200% more once half the Curse has run"
    with its quality's 2.5 a quality, and the explosions a cast. (E0, 25 Dec: 0.5's per-second-left stat is gone from the
    live data, act_int.lua HexblastPlayer.)"""
    from builder.search import models

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Hexblast 20/20 1", main=True)
    rows = [x for x in engine.call("activeSkills", levelStats=[models.HEXBLAST])["skills"]
            if x.get("name") == models.HEXBLAST and x.get("levelStats")]
    stats = rows[0]["levelStats"]
    assert models.HEXBLAST_REMAINING_STAT not in stats
    assert stats.get(models.HEXBLAST_WAITED_STAT) == pytest.approx(250)
    assert models.hexblast_shares_10(stats) == (1.0, pytest.approx(3.5))  # (as it lands, half run)
    assert stats.get(models.HEXBLAST_MAX_STAT) == pytest.approx(10)


def test_dauntless_reaches_the_skills_support_stats(engine):
    from builder.search import models

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1\nDauntless 1/0 1", main=True)
    spark = next(models.Skill.of(s) for s in engine.call("activeSkills")["skills"] if s["name"] == "Spark")
    assert spark.support_stats.get(models.DAUNTLESS_WAIT_STAT) == pytest.approx(1500)
    assert spark.support_stats.get(models.DAUNTLESS_CAP_STAT) == pytest.approx(45)


def _searched(engine, main: str):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.assumptions.apply()
    return search


def test_assumptions_run_the_hexblast_quality_read(engine):
    """Assumptions.models end to end with Hexblast the main skill (RAMP13's levelStats read; no crash, a note)."""
    search = _searched(engine, "Hexblast")
    labels = [str(n.get("label")) for n in search.assumptions.active]
    assert any("Hexblast: detonations" in x for x in labels), labels


def test_usage_rules_mark_the_combo_weapon_only_skills(engine):
    got = engine.call("usageRules")
    rules = got["gems"]
    assert rules["Tempest Bell"].get("comboWeaponOnly") and rules["Mantra of Destruction"].get("comboWeaponOnly")
    assert not (rules.get("Combo Finisher II") or {}).get("comboWeaponOnly")
