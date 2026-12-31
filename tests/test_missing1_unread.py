"""(MISSING1, 24 Dec 2026) The mechanics of MISSING_LIST.md nothing read: builder/search/missing1.py. No PoB."""
import pytest

from builder import rules10
from builder.search import mechr1, missing1, models


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


CRIT = [{"text": "Critical Hits with this weapon inflicts Corrupted Blood on", "source": "item:Weapon 1"},
        {"text": "Hit equal to 25% of Damage Dealt", "source": "item:Weapon 1"}]


def stats(**more):
    return {"TotalDPS": 1_000_000.0, "CombinedDPS": 1_000_000.0, "FullDPS": 1_000_000.0, "CritChance": 50.0,
            "CritMultiplier": 2.5, "MainHand.PhysicalHitAverage": 300.0, "MainHand.FireHitAverage": 700.0, **more}


def run(entries, spell=False, share=1.0, empowered=(0.0, "no Empowering skill"), other=0.0, other_hits=0.0, **more):
    hands = {"MainHandHitChance": 100.0}
    return missing1.hit_corrupted_blood(missing1.hit_blood_parts(entries, hands), "Skill", spell, stats(**more), share,
                                        empowered, other, other_hits)


def test_the_four_texts_are_read():
    lines = CRIT + [{"text": t, "source": "tree:1"} for t in (
        "Empowered Spells are Corrupting", "Hits Inflict Corrupted Blood equal to 15% of Damage",
        "Inflicts Corrupted Blood equal to 30% of Physical Hit Damage", "Ambushing Hits are Corrupting")]
    assert [(k, p) for k, p, _, _ in missing1.hit_blood_parts(lines)] == [
        ("crit", 25.0), ("empowered", 100.0), ("hit", 15.0), ("physical", 30.0)]  # (the Ambushing one is mechr1's)


def test_a_line_on_the_hand_that_doesnt_hit_is_nothing():
    off = [{**e, "source": "item:Weapon 2"} for e in CRIT]
    mods, notes = run(off)
    assert mods == [] and notes[0]["value"] == 0


def test_crits_inflict_and_plain_hits_drain():
    share = missing1.crit_damage_share(0.5, 2.5)
    assert share == pytest.approx(0.5 * 2.5 / 1.75)
    mods, notes = run(CRIT)
    assert notes[0]["cb_inflict"] == pytest.approx(0.25 * share * 1_000_000)
    assert notes[0]["cb_hit_dps"] == pytest.approx(share * 1_000_000)
    assert 0 < models.added_total(mods) < 0.25 * 1_000_000


def test_every_hit_a_crit_and_nothing_else_gives_nothing():
    mods, notes = run(CRIT, CritChance=100.0)
    assert models.added_total(mods) == 0
    assert "none removes it" in notes[0]["play"]


def test_a_second_skill_drains_what_the_crits_inflict():
    alone = models.added_total(run(CRIT, CritChance=100.0)[0])
    beside = models.added_total(run(CRIT, CritChance=100.0, FullDPS=1_500_000.0)[0])
    assert alone == 0 < beside


def test_it_can_cost_the_builds_other_corrupted_blood():
    # (all hits inflict it, so nothing drains the other source's pool any more)
    mods, _ = run([{"text": "Hits Inflict Corrupted Blood equal to 10% of Damage", "source": "item:Amulet"}],
                  other=200_000.0)
    assert models.added_total(mods) < 0


def test_empowered_spells_by_their_share():
    line = [{"text": "Empowered Spells inflict Corrupted Blood on Hit equal to 30% of Damage Dealt", "source": "item:Weapon 1"}]
    none, half = run(line, spell=True), run(line, spell=True, empowered=(0.5, "Mana Tempest"))
    assert none[0] == [] and none[1][0]["value"] == 0
    assert half[1][0]["cb_inflict"] == pytest.approx(0.3 * 0.5 * 1_000_000)
    assert run(line, spell=False, empowered=(0.5, ""))[0] == []


def test_physical_only_by_its_share_of_the_hit():
    line = [{"text": "Inflicts Corrupted Blood equal to 30% of Physical Hit Damage", "source": "item:Weapon 1"}]
    _, notes = run(line, FullDPS=1_600_000.0)
    assert notes[0]["cb_inflict"] == pytest.approx(0.3 * 0.3 * 1_000_000)


def test_the_main_skills_time_share_scales_it():
    assert run(CRIT, share=0.5)[1][0]["cb_inflict"] == pytest.approx(run(CRIT)[1][0]["cb_inflict"] / 2)


def test_switched_off(monkeypatch):
    monkeypatch.setattr(missing1, "HIT_BLOOD", False)
    assert run(CRIT) == ([], [])


def test_joined_entries_still_join():
    assert mechr1.joined_entries(CRIT)[0]["text"].endswith("on Hit equal to 25% of Damage Dealt")


# --- U39 Holyflame Boost, U28 Rime -----------------------------------------------------------------------------------------

LUMEN = ["Your Strikes are Holyflame Boosted once every 8 seconds"]


def boosted(chance=100.0, uses=2.0, strike=True, fire=200.0, physical=800.0, seconds=4.0):
    return missing1.holyflame_boost(LUMEN, "Boneshatter", strike, uses, {
        "HitChance": 100.0, "IgniteChancePerHit": chance, "IgniteDuration": seconds,
        "MainHand.FireHitAverage": fire, "MainHand.PhysicalHitAverage": physical})


def test_a_boosted_strike_that_ignites_is_up_half_the_time():
    mods, _, rate = boosted()
    taken = next(m for m in mods if m["name"] == "DamageTaken")
    assert taken["enemy"] and taken["value"] == pytest.approx(20 * 0.5) and rate == pytest.approx(1 / 8)
    convert = next(m for m in mods if m["name"] == "PhysicalDamageConvertToFire")
    assert convert["value"] == pytest.approx(100 / 16) and convert["skill"] == "Boneshatter"  # (one use in sixteen)


def test_its_chance_to_ignite_goes_with_all_its_damage_as_fire():
    mods, _, _ = boosted(chance=5.0)  # (5% at 200 Fire of 1,000: 25% with all of it Fire)
    assert next(m for m in mods if m["name"] == "DamageTaken")["value"] == pytest.approx(20 * 0.5 * 0.25)


def test_no_strike_no_boost_and_no_fire_no_debuff():
    assert boosted(strike=False)[0] == [] and boosted(strike=False)[2] == 0
    assert [m["name"] for m in boosted(fire=0.0)[0]] == ["PhysicalDamageConvertToFire"]


def test_periodic_up():
    assert missing1.periodic_up(1 / 8, 1.0, 4.0) == pytest.approx(0.5)
    assert missing1.periodic_up(1 / 8, 1.0, 16.0) == 1.0
    assert missing1.periodic_up(1.0, 0.5, 2.0) == pytest.approx(0.75)


def test_rime_pays_on_its_own_chilled_ground_only():
    mods, _ = missing1.rime([["Ice Nova", "Rime", "Frost Nexus"]], (0.5, "Frost Nexus"))
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("EnemyFreezeBuildup", "MORE", 10)]
    assert missing1.rime([["Ice Nova", "Rime"], ["Comet", "Frost Nexus"]], (0.5, "Frost Nexus"))[0] == []
    assert missing1.rime([["Ice Nova", "Frost Nexus"]], (0.5, "Frost Nexus")) == ([], [])


# --- FIX3, U371: a skill's own share (Exsanguinate, 200% of Damage Dealt) ------------------------------------------------
def blood(parts, **more):
    return missing1.hit_corrupted_blood(parts, "Skill", True, stats(**more), 1.0, (0.0, ""))


BESIDE = {"FullDPS": 1_300_000.0, "SkillDPS": [{"name": "Skill", "dps": 1_000_000.0}, {"name": "Exsanguinate", "dps": 300_000.0},
                                              {"name": "Exsanguinate", "dps": 50_000.0, "source": "an ailment"}]}


def test_exsanguinate_beside_the_main_skill_feeds_the_pool_that_the_main_skill_drains():
    mods, notes = blood([("side", 200.0, 1.0, "Exsanguinate")], **BESIDE)
    assert notes[0]["cb_inflict"] == pytest.approx(600_000)
    assert notes[0]["cb_hit_dps"] == pytest.approx(300_000)  # (its own hits can't remove it)
    assert 0 < models.added_total(mods) <= 600_000 * (1 + 1e-9)
    half = blood([("side", 200.0, 0.5, "Exsanguinate")], **BESIDE)  # (pressed half as often as Path of Building has it)
    assert half[1][0]["cb_inflict"] == pytest.approx(300_000)
    assert models.added_total(half[0]) < models.added_total(mods)


def test_exsanguinate_as_the_main_skill_pays_through_the_rest_of_the_build_alone():
    alone = blood([("own", 200.0, 1.0, "Skill")])
    assert models.added_total(alone[0]) == 0 and "none removes it" in alone[1][0]["play"]
    beside = blood([("own", 200.0, 1.0, "Skill")], FullDPS=1_500_000.0, SkillDPS=[{"name": "Skill", "dps": 1_000_000.0},
                                                                                {"name": "Other", "dps": 500_000.0}])
    assert beside[1][0]["cb_inflict"] == pytest.approx(2_000_000)
    assert 0 < models.added_total(beside[0]) <= 500_000 * (1 + 1e-9)  # (what the other skill deals, doubled)


def test_exsanguinate_outside_full_dps_gives_nothing():
    mods, notes = blood([("side", 200.0, 1.0, "Exsanguinate")])
    assert mods == [] and "not in Full DPS" in notes[0]["basis"]


def test_the_skills_own_share_is_asked_of_the_build():
    from types import SimpleNamespace

    class Build:
        objective = SimpleNamespace(press_scales={"Exsanguinate": 0.4}, entry_scales={"Exsanguinate": 0.5})

        def call(self, what, **args):
            assert what == "activeSkills" and args["levelStats"] == ["Exsanguinate"]
            return {"skills": [{"name": "Exsanguinate", "levelStats": {missing1.SKILL_BLOOD_STAT: 200}}]}

    found = [models.Skill(name="Spark", group=1), models.Skill(name="Exsanguinate", group=2)]
    assert missing1.skill_blood_parts(Build(), found, found[0]) == [("side", 200.0, pytest.approx(0.2), "Exsanguinate")]
    assert missing1.skill_blood_parts(Build(), found, found[1]) == [("own", 200.0, 1.0, "Exsanguinate")]
    assert missing1.skill_blood_parts(None, found[:1], found[0]) == []


def test_the_game_gives_no_other_skill_without_a_model_this_share():
    """Every skill and support of the 1.0 data with the stat: Exsanguinate here, the other two by their own models."""
    import re
    from pathlib import Path

    from builder import ROOT

    folders = sorted((ROOT / "data" / "pob-data-1_0").glob("game-*/Data/Skills")) or [
        p for p in (Path("C:/PROJECTS/PoE2 Builder/data/pob-data-1_0/game-27643583/Data/Skills"),) if p.exists()]
    if not folders:
        pytest.skip("no 1.0 data beside this copy")
    names = set()
    for file in folders[-1].glob("*.lua"):
        if not file.name.startswith(("act_", "sup_", "other")):
            continue
        for block in re.split(r'(?m)^(?=skills\[")', file.read_text(encoding="utf-8", errors="replace"))[1:]:
            if missing1.SKILL_BLOOD_STAT in block:
                names.add(re.search(r'name = "([^"]*)"', block).group(1))
    assert names == {*missing1.SKILL_BLOOD, "Bloodmoon Beam", "Blood Nova"}
