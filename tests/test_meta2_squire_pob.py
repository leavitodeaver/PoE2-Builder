"""META2 on real PoB (1.0 overlay): Summon Squire (the Knight). engine/bridge.lua installSocketCompanions adds its
monster (PoB alone had no minion for it: 0) wielding a copy of your weapon where it may (ASSUMED), one level lower than
you, 20% more damage per different socketed skill. Skipped without the 1.0 overlay folder with the Squire."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27335028"
FIELDS = ["Minion.TotalDPS", "Minion.AverageDamage", "Minion.HitChance", "Minion.Life", "AverageDamage", "HitChance",
          "FullDPS"]
MACE = "Rarity: Rare\nProbe Mace\nSlim Mace\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"
BOW = "Rarity: Rare\nProbe Bow\nShortbow\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"


@pytest.fixture(scope="module")
def engine10():
    stubs = OVERLAY / "stubs.tsv"
    if not stubs.exists() or "SquireCompanionPlayer" not in stubs.read_text(encoding="utf-8"):
        pytest.skip("no 1.0 PoB data overlay with Summon Squire")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_TREE")}
    os.environ.pop("POE2_RULES", None)
    os.environ["POE2_TREE"] = "1.0"  # (Esteemed Mentor is 1.0's)
    os.environ["POE2_POB_DATA"] = "1.0"
    os.environ["POE2_POB_DATA_DIR"] = str(OVERLAY)
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def score(engine, weapon, *gems, level=90):
    engine.call("newBuild")
    engine.call("setLevel", level=level)
    engine.call("equip", slot="Weapon 1", raw=weapon)
    engine.call("addSkillGroup", text="\n".join(gems), main=True)
    return engine.call("stats", fields=FIELDS), {s["name"]: s["disabled"] for s in engine.call("activeSkills")["skills"]}


def his_skills(engine):
    """companionSkills of his own group (a Spear's or a Sword's granted skill sits in group 1 before it)."""
    index = next(g["index"] for g in engine.call("groups")["groups"] if g["gems"] and g["gems"][0]["name"] == "Summon Squire")
    return engine.call("companionSkills", index=index)["skills"]


def test_the_squire_uses_the_socketed_attack_with_a_copy_of_your_mace(engine10):
    """Probe POE2T24429-31: the Squire's hit over yours (the gem at its minion level's cap, 19 at minion level 89) is
    the 20% more x its hit chance (PoB's minions hit always; you 80% here) x a little crit (5% against 4%).
    (FIX1, U328: 20% for the socketed skill and 20% for his weapon's own attack, seen in game: x1.4 with one)"""
    mine, _ = score(engine10, MACE, "Boneshatter 19/0 1")
    empty, _ = score(engine10, MACE, "Summon Squire 20/0 1")
    assert not empty.get("Minion.TotalDPS")  # nothing socketed: it does nothing
    one, skills = score(engine10, MACE, "Summon Squire 20/0 1", "Boneshatter 20/0 1")
    # you can't use it yourself; the mace's own attack is there on live data too (TRAIN195, U231)
    assert skills == {"Mace Strike": False, "Summon Squire": False, "Boneshatter": True}
    assert one["Minion.TotalDPS"] > 0
    ratio = (one["Minion.AverageDamage"] / one["Minion.HitChance"]) / (mine["AverageDamage"] / mine["HitChance"])
    assert 1.4 <= ratio <= 1.4 * 1.06  # the 20% more twice, and the crit's few per cent
    two, _ = score(engine10, MACE, "Summon Squire 20/0 1", "Boneshatter 20/0 1", "Armour Breaker 20/0 1")
    assert two["Minion.AverageDamage"] / one["Minion.AverageDamage"] >= 1.60 / 1.40 * 0.999  # 20% more a skill


@pytest.mark.parametrize("base, swing", [("Slim Mace", "Mace Strike"), ("Shortsword", "Sword Slash"), ("Long Quarterstaff", "Quarterstaff Strike"),
                                         ("Hardwood Spear", "Spear Stab")])
def test_his_weapons_own_attack_stands_beside_his_socketed_skill(engine10, base, swing):
    """(FIX1, U328) Seen in game, 30 Dec 2026: he uses his plain attack beside the socketed one, and it counts as a skill."""
    from builder.search import squire

    weapon = f"Rarity: Rare\nProbe Weapon\n{base}\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"
    skill = {"Slim Mace": "Boneshatter", "Shortsword": "Perforate", "Long Quarterstaff": "Ice Strike", "Hardwood Spear": "Rapid Assault"}[base]
    score(engine10, weapon, "Summon Squire 20/0 1", f"{skill} 20/0 1")
    index = next(g["index"] for g in engine10.call("groups")["groups"] if g["gems"] and g["gems"][0]["name"] == "Summon Squire")
    rows = engine10.call("companionSkills", index=index)["skills"]
    if skill not in [r["name"] for r in rows]:
        pytest.skip(f"this data has no {skill} for a {base}")
    assert [(r["name"], bool(r.get("swing"))) for r in rows] == [(skill, False), (swing, True)]
    hit = rows[1]["sets"][0]
    assert hit["AverageDamage"] > 0 and hit["Speed"] > 0, hit
    # a second weapon's worth of nothing: his gem alone still does nothing
    score(engine10, weapon, "Summon Squire 20/0 1")
    assert not engine10.call("companionSkills", index=index)["skills"]
    assert squire.SWING


@pytest.mark.parametrize("base, skill, part, count", [
    ("Slim Mace", "Rolling Slam", "lands", 2), ("Hardwood Spear", "Rapid Assault", "lands", 6),
    ("Long Quarterstaff", "Ice Strike", "steps", 3), ("Long Quarterstaff", "Tempest Flurry", "steps", 4),
    ("Glass Shank", "Shadow Extraction", "hits", 2), ("Shortsword", "Bloodied Blade", "hits", 2),
    ("Shortsword", "Perforate", "steps", 3), ("Shortsword", "Haemorrhage", "steps", 3)])
def test_every_hit_of_his_skills_is_read_from_its_stat_sets(engine10, base, skill, part, count):
    """(SQUIRE2, U145) squire.parts_of finds each skill's sets by the names Path of Building gives them."""
    from builder.search import squire

    weapon = f"Rarity: Rare\nProbe Weapon\n{base}\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"
    score(engine10, weapon, "Summon Squire 20/0 1", f"{skill} 20/0 1")
    row = his_skills(engine10)[0]  # (the second: his weapon's own attack, FIX1 U328)
    if not any((s.get("AverageDamage") or 0) > 0 for s in row["sets"]):
        pytest.skip(f"this data has no {skill} for a {base}")
    got = squire.parts_of(row["name"], row["sets"])
    assert row["name"] == skill and len(got.get(part) or ()) == count, (row["sets"], got)


def test_his_items_lines_come_without_tags_with_ranges_rolled_and_runes_read(engine10):
    """(A67-631) An augment's line, a range, and a rune known by its name alone."""
    from builder.search import rares

    score(engine10, MACE, "Summon Squire 20/0 1", "Boneshatter 20/0 1")
    gloves = ("Rarity: Rare\nProbe Gloves\nStocky Mitts\nSockets: S\nImplicits: 1\n{enchant}{rune}Gain 1 Rage on Melee Hit\n"
              "{range:0.5}+(10-20) to Strength\n")
    engine10.call("setSquireGear", slot="Gloves", raw=gloves, fields=[])
    assert engine10.call("squireLines")["lines"] == ["Gain 1 Rage on Melee Hit", "+15 to Strength"]
    helmet = rares.with_runes("Rarity: Rare\nProbe Helmet\nRusted Greathelm\nImplicits: 0\n+10 to Strength", ["Iron Rune"])
    engine10.call("setSquireGear", slot="Gloves", raw=None, fields=[])
    engine10.call("setSquireGear", slot="Helmet", raw=helmet, fields=[])
    lines = engine10.call("squireLines")["lines"]
    assert "+10 to Strength" in lines and len(lines) == 2 and not any("{" in line or "Rune" in line for line in lines), lines
    engine10.call("setSquireGear", slot="Helmet", raw=None, fields=[])
    assert not engine10.call("squireLines")["lines"]


def test_a_mark_in_his_gem_comes_with_its_cooldown_and_duration(engine10):
    """(A67-635: whether Path of Building hands over the 0.5 s and the 8 s was open)"""
    from builder.search import squire

    score(engine10, MACE, "Summon Squire 20/0 1", "Boneshatter 20/0 1", "Freezing Mark 20/0 1")
    row = next(s for s in his_skills(engine10) if s["name"] == "Freezing Mark")
    first = row["sets"][0]
    assert squire.every_of(set(row["types"]), first.get("Cooldown") or 0, first.get("Duration") or 0) >= 4, (row["types"], first)


def test_ancestral_call_is_offered_for_his_gem_and_changes_nothing_path_of_building_counts(engine10):
    """(AUDIT112) The search can choose it for him, and squire.rotation's spirits aren't counted by Path of Building already."""
    plain, _ = score(engine10, MACE, "Summon Squire 20/0 1", "Boneshatter 20/0 1")
    assert {"Ancestral Call I", "Ancestral Call II"} <= set(engine10.call("supportCandidates", group=1)["names"])
    called, _ = score(engine10, MACE, "Summon Squire 20/0 1", "Boneshatter 20/0 1", "Ancestral Call II 1/0 1")
    assert called["Minion.TotalDPS"] == pytest.approx(plain["Minion.TotalDPS"])


def test_the_supports_in_his_gem_reach_his_skill_by_its_own_types(engine10):
    """(FIX1, U327 / U316) PoB asked the SUMMONING gem's types: Rage, Elemental Armament and every other support for Attacks
    changed nothing of his. Seen in game, 30 Dec 2026: Rage III's Rage goes to him, and Frozen Spite works on him."""
    from builder.search import models

    fire = MACE + "Adds 100 to 200 Fire Damage\n"
    plain, _ = score(engine10, fire, "Summon Squire 20/0 1", "Boneshatter 20/0 1")
    armed, _ = score(engine10, fire, "Summon Squire 20/0 1", "Boneshatter 20/0 1", "Elemental Armament II 1/0 1")
    assert 1.05 < armed["Minion.AverageDamage"] / plain["Minion.AverageDamage"] < 1.26  # (25% more, on the Fire part alone)
    # a support for the summoning gem still counts once, not again on the copy
    frenzy, _ = score(engine10, fire, "Summon Squire 20/0 1", "Boneshatter 20/0 1", "Feeding Frenzy II 1/0 1")
    assert 1.2 < frenzy["Minion.AverageDamage"] / plain["Minion.AverageDamage"] < 1.4
    quick, _ = score(engine10, fire, "Summon Squire 20/0 1", "Boneshatter 20/0 1", "Rage III 1/0 1")
    assert 1.05 < quick["Minion.TotalDPS"] / plain["Minion.TotalDPS"] < 1.2  # (its Attack speed; the Rage itself is the model's)
    asked = [models.RAGE_SUPPORT_STAT, models.RAGE_SUPPORT_SPEED, "trigger_ballistic_ice_chunks_on_killing_frozen_enemy"]
    row = next(s for s in engine10.call("activeSkills", supportStats=asked)["skills"] if s["name"] == "Summon Squire")
    assert row["copySupportStats"][asked[0]] == 5 and row["copySupportStats"][asked[1]] >= 10
    assert not (row.get("supportStats") or {}).get(asked[0])  # (never on the summoning gem)
    score(engine10, fire, "Summon Squire 20/0 1", "Boneshatter 20/0 1", "Frozen Spite 1/0 1")
    row = next(s for s in engine10.call("activeSkills", supportStats=asked)["skills"] if s["name"] == "Summon Squire")
    assert row["copySupportStats"][asked[2]] == 1


def test_with_a_bow_the_squire_is_unarmed_and_a_mace_skill_does_nothing(engine10):
    stats, _ = score(engine10, BOW, "Summon Squire 20/0 1", "Boneshatter 20/0 1")
    assert not stats.get("Minion.TotalDPS")


def test_the_squire_is_one_level_lower_than_you(engine10):
    """mercenary_companion_level_equals_player_level_minus_1: at your levels 1 and 2 it is level 1; at 3 it is 2."""
    life = [score(engine10, MACE, "Summon Squire 20/0 1", "Boneshatter 1/0 1", level=n)[0]["Minion.Life"]
            for n in (1, 2, 3)]
    assert life[0] == life[1] < life[2]


def test_esteemed_mentor_grants_the_squire_group_and_it_counts_in_full_dps(engine10):
    engine10.call("newBuild")
    engine10.call("setLevel", level=90)
    engine10.call("setClass", className="Duelist", ascendancy="Knight")
    engine10.call("allocate", add=[15395, 52006], fields=[])  # Companion Damage, Esteemed Mentor (1.0 tree)
    engine10.call("equip", slot="Weapon 1", raw=MACE)
    group = next(g for g in engine10.call("groups")["groups"] if g["gems"] and g["gems"][0]["name"] == "Summon Squire")
    assert group["fromItem"]  # a granted group the companion round fills
    gems = [{"name": "Summon Squire", "level": 20, "quality": 0}, {"name": "Boneshatter", "level": 20, "quality": 0}]
    engine10.call("setGroup", index=group["index"], gems=gems, main=True, fullDPS=True, fields=[])
    stats = engine10.call("stats", fields=FIELDS)
    assert stats["FullDPS"] > 0 and stats["FullDPS"] == pytest.approx(stats["Minion.TotalDPS"], rel=0.05)
