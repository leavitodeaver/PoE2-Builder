"""COVP1: the coverage lane's passive-line models and ledger entries (engine-free)."""

from builder.ledger import coverage, model_entry, play_row_entry, translate
from builder.search import models
from builder.search.models import Skill

PIN = "Attacks gain increased Accuracy Rating equal to their Critical Hit Chance"
MHACHA = "Dodging can expend up to 2 Owl Feathers, granting Primal Bounty 100% more"
MHACHA_TAIL = "Empowerment effect per additional Feather expended"
FEATHER = "Gain a Primal Owl Feather every 4 seconds, up to a maximum of 3"
CULL = "Culling Strike against Beasts while your Companion is in your Presence"


def test_pinpoint_adds_the_attack_crit_chance_as_increased_accuracy():
    bow = Skill("Lightning Arrow", group=1, attack=True)
    mods, notes = models.pinpoint_accuracy_model([PIN], bow, 37.5, 88.0)
    assert mods == [models.raw_mod("Accuracy", "INC", 37.5, tag=models.PINPOINT_ENTRY)]
    assert notes[0]["entry"] == models.PINPOINT_ENTRY
    # capped at 100% crit chance; a spell main skill gets nothing (spells always hit); no line, nothing
    assert models.pinpoint_accuracy_model([PIN], bow, 140.0, 50.0)[0][0]["value"] == 100.0
    assert models.pinpoint_accuracy_model([PIN], Skill("Spark", spell=True), 50.0, 100.0)[0] == []
    assert models.pinpoint_accuracy_model(["10% increased Accuracy Rating"], bow, 50.0, 80.0) == ([], [])
    assert models.pinpoint_accuracy_model([PIN], bow, 50.0, 80.0, {models.PINPOINT_ENTRY}) == ([], [])


def test_mhacha_pairs_are_a_row_only_and_add_nothing_when_feathers_come_slower_than_uses():
    gun = Skill("Galvanic Shards", group=1, attack=True)
    mods, notes = models.mhacha_pairs_model([FEATHER, MHACHA, MHACHA_TAIL], gun, {"Projectile"}, 2.0, 8.0)
    assert mods == [] and "pairs add nothing" in notes[0]["basis"]
    # feathers faster than uses (a slow skill): the pairs row shows a gain, the headline stays x1.000
    _, notes = models.mhacha_pairs_model([FEATHER, MHACHA, MHACHA_TAIL], gun, {"Projectile"}, 0.1, 8.0)
    assert "Row, pairs" in notes[0]["basis"] and notes[0]["value"].startswith("x1.000")
    # the whole line in one piece matches too; no Primal Bounty: 0
    assert models.MHACHA_LINE.match(MHACHA + " " + MHACHA_TAIL)
    assert "no Primal Bounty" in models.mhacha_pairs_model([MHACHA], gun, {"Projectile"}, 2.0, 8.0)[1][0]["basis"]


def test_beast_cull_only_on_a_whole_fight_beast_with_a_companion():
    mods, notes = models.beast_cull_model([CULL], "Arbiter of Ash", True)
    assert mods == [] and "not a Beast" in notes[0]["basis"]
    from builder.search import passive_models

    real = passive_models.boss_categories
    try:
        passive_models.boss_categories = lambda name: ({"Beast": 1.0}, "test")
        assert models.beast_cull_model([CULL], "X", True)[0] == [models.raw_mod("CanCull", "FLAG", 1,
                                                                                tag=models.BEAST_CULL_ENTRY)]
        assert models.beast_cull_model([CULL], "X", False)[0] == []
        passive_models.boss_categories = lambda name: ({"Beast": 0.5, "Demon": 0.5}, "test")
        assert models.beast_cull_model([CULL], "X", True)[0] == []
    finally:
        passive_models.boss_categories = real


def test_the_ledger_closes_each_line_as_its_entry_says():
    assert model_entry(PIN).id == "model-covp1-pinpoint-shot-accuracy"
    assert model_entry(CULL).id == "model-covp1-hunting-companion-cull"
    assert model_entry("Used when you become Cursed").id == "model-read-covp1-charm-become-cursed"
    assert play_row_entry(MHACHA).id == play_row_entry(MHACHA_TAIL).id == "model-covp1-mhacha-feather-pairs"
    # (TRAIN 170 merge: the two "Remove a Curse ..." lines are RAMP17's model-ramp17-self-curse-removal now, test_ramp17_*)
    for text, entry in (("You cannot be Electrocuted", "no-effect-covp1-cannot-be-electrocuted"),
                        ("Shocking Hits have a 50% chance to also Shock enemies in a 1.5 metre radius",
                         "no-effect-covp1-spreading-shocks"),
                        ("Chance is doubled against Undead and Demons", "no-effect-covp1-zealous-inquisition-doubled"),
                        ("Walk the Paths Not Taken", "no-effect-covp1-walk-the-paths-not-taken"),
                        ("Life Flask Effects do not Queue", "no-effect-covp1-life-flask-no-queue"),
                        ("Vivid Stags leap towards enemies", "no-effect-covp1-vivid-stags-home-in"),
                        ("Projectiles have 10% chance for an additional Projectile when Forking per 10 Tribute",
                         "no-effect-covp1-fork-extra-projectile")):
        found = translate(text)
        assert found is not None and found[0].id == entry and found[1] == [], text
        assert coverage.ignored_line_status(text, True)[0] == "ledger", text
    assert coverage.ignored_line_status(PIN, True)[:2] == ("model", "model-covp1-pinpoint-shot-accuracy")
    assert model_entry("Pinned enemies cannot perform actions").id == "model-read-covp1-pin-stops-actions"
    assert model_entry("Sacrificing Energy Shield does not interrupt Recharge").id == "model-read-covp1-eldritch-no-interrupt"
    # the readers those links name really read the lines
    from builder.search import bosses

    assert bosses.pin_stops_actions({"_texts": ["Pinned enemies cannot perform actions"]})
    assert models.EMPOWERMENT_LINE.search("Sacrifice 5% of maximum Energy Shield when you Cast a Spell")


def test_batch2_links_and_no_damage_skills():
    assert model_entry("Life Recovery from your Flasks also applies to your Companions").id == \
        "model-read-covp1-flask-to-companions"
    assert models.FLASK_TO_COMPANIONS.match("Life Recovery from your Flasks also applies to your Companions")
    for text in ("Enemies you Fully Armour Break cannot Regenerate Life", "Enemies you inflict Bleeding on cannot Regenerate Life"):
        found = translate(text)
        assert found and found[0].id == "no-effect-covp1-boss-cannot-regenerate" and found[1] == [], text
    for name in ("Consecrate", "Wither"):
        assert "no damage" in coverage.NO_OWN_DAMAGE_SKILLS[name] or "Consecrated Ground" in coverage.NO_OWN_DAMAGE_SKILLS[name]


def test_offering_and_totem_life_lines_are_recorded_with_their_gap():
    """(COV78 since 9 Dec: MECHB112 / MECHB109 read these; the Recoup line a named recovery GAP)"""
    for text, entry in (("Offerings cannot be damaged if they have been created Recently", "model-covp1-offering-survival"),
                        ("Offerings have 30% reduced Maximum Life", "model-covp1-offering-survival"),
                        ("Offerings have 30% increased Maximum Life", "model-offering-life"),
                        ("Totems Regenerate 3% of maximum Life per second", "model-cov78-totem-regeneration")):
        assert model_entry(text).id == entry, text
    found = translate("Recoup 5% of damage taken by your Totems as Life")
    assert found and found[0].id == "gap-cov78-totem-recoup" and found[1] == [] and "UNDERCOUNT" in found[0].notes


def test_embrace_of_the_wild_needs_the_bear_and_gives_regen_and_hits_to_it():
    line = "Bear Spirit gains Embrace of the Wild"
    mods, notes = models.embrace_model([line], True)
    assert [m["line"] for m in mods] == ["Regenerate 1% of maximum Life per second",
                                         "1% of Damage from Hits is taken from your Damageable Companion's Life before you"]
    assert [m["scale"] for m in mods] == [2.0, 8.0]
    assert models.embrace_model([line], False)[0] == [] and "Wild Protector" in models.embrace_model([line], False)[1][0]["basis"]
    assert models.embrace_model(["Wild Protector"], True) == ([], [])
    assert model_entry(line).id == models.EMBRACE_ENTRY


def test_skill_zero_rows_closed_by_their_models():
    for name, entry in (("Summon Spectre", "model-mechb50-monster-choice"), ("Tamed Companion", "model-mechb50-monster-choice"),
                        ("Bitter Dead", "model:corpse"), ("Volatile Dead", "model:corpse")):
        assert coverage.MODELED_SKILLS[name] == entry
    # (COV47 left them open on purpose; TRAIN 170: COVU3's 4312d531 links both to MECHB46's models since)
    assert coverage.MODELED_SKILLS["Infernal Cry"] == "model-mechb46-warcry-side-triggers"
    assert coverage.MODELED_SKILLS["Fortifying Cry"] == "model-mechb46-fortifying-cry-shield-wave"


def test_dazing_blocks_daze_the_boss_at_the_raised_shield_blocks():
    from builder.search import conditions

    line = "100% chance to Daze Enemies whose Hits you Block with a raised Shield"
    stats = {"enemySkillTime": 2.0, "_raised_share": 1.0}
    found = conditions.dazing_blocks([line], stats)
    assert found and found[0][1][0] == 1.0 and found[0][1][1] > 0
    assert conditions.dazing_blocks([line], {"enemySkillTime": 2.0, "_raised_share": 0.0})[0][1][1] == 0.0
    assert conditions.dazing_blocks(["Dazes on Hit"], stats) == []
    assert model_entry(line).id == "model-covp1-dazing-blocks"


def test_per_tribute_lines_become_their_base_forms_per_whole_step():
    texts = ["Charms applied to you have 1% increased Effect per 10 Tribute",
             "Recover 1% of maximum Life on Kill per 50 Tribute",
             "Empowered Attacks deal 2% increased damage per 10 Tribute",
             "Remnants you create have 2% increased effect per 10 Tribute",
             "Gain Deflection Rating equal to 2% of Evasion Rating per 25 Tribute"]
    mods, notes = models.tribute_lines_model(texts, 57.0)
    got = {m["line"]: m["scale"] for m in mods}
    assert got == {"Charms applied to you have 1% increased Effect": 5.0, "Recover 1% of maximum Life on Kill": 1.0,
                   "Empowered Attacks deal 1% increased Damage": 10.0, "Remnants you create have 1% increased effect": 10.0,
                   "Gain Deflection Rating equal to 1% of Evasion Rating": 4.0}
    assert models.tribute_lines_model(texts, 0.0)[0] == []
    for t in texts:
        assert model_entry(t).id == models.TRIBUTE_ENTRY, t
    assert models.tribute_lines_model(["Inherent loss of Rage is 2% slower per 10 Tribute"], 50.0) == ([], [])


def test_navira_commands_are_pressed_on_cooldown_with_their_level_values():
    """(COV80: pressed on cooldown in the headline where they feed something; tests/test_cov80.py has the details)"""
    texts = ["Grants Skill: Navira's Well", "Grants Skill: Navira's Oasis"]
    mods, rows, presses = models.navira_model(texts, 100.0, (0.5, "Frost Wall"), es=1000.0)
    assert len(rows) == 2 and "54%" in rows[0]["value"]  # (109% x 6 s of 12 = 54.5, shown 54)
    assert "40% / 25%" in rows[1]["value"] and "15 Life and Mana Flask charges" in rows[1]["value"]
    assert set(presses) == set(models.NAVIRA_PRESSES)
    assert "0: not pressed" in models.navira_model(["Grants Skill: Navira's Oasis"], 1.0)[1][0]["value"]
    assert model_entry("Grants Skill: Navira's Well").id == model_entry("Grants Skill: Navira's Oasis").id \
        == models.NAVIRA_ENTRY


def test_towering_shield_holds_its_block_increase_at_the_raised_blocks_share():
    line = "25% increased Chance to Block if you've Blocked with a raised Shield Recently"
    mods, notes = models.towering_shield_model([line], 1.0, 2.0)
    import math
    assert mods[0]["line"] == "1% increased Chance to Block"
    assert abs(mods[0]["scale"] - 25 * (1 - math.exp(-2.0))) < 0.01
    assert models.towering_shield_model([line], 0.0, 2.0)[0] == []
    assert model_entry(line).id == models.TOWERING_ENTRY


def test_magnum_opus_counts_the_empty_charm_slots():
    line = "Charms applied to you have 100% increased Effect per empty Charm slot"
    mods, notes = models.magnum_opus_model([line], 3, 1)
    assert mods[0]["line"] == "Charms applied to you have 1% increased Effect" and mods[0]["scale"] == 200.0
    assert models.magnum_opus_model([line], 3, 0)[0] == [] and "no charm" in models.magnum_opus_model([line], 3, 0)[1][0]["basis"]
    assert models.magnum_opus_model([line], 1, 1)[0] == []
    assert model_entry(line).id == models.MAGNUM_ENTRY


def test_thirsting_ally_gives_companions_your_leech():
    line = "Leeching Life from your Hits causes your Companion to also Leech the same amount of Life"
    assert models.companion_leech_heal([line], 350.0)[0] == 350.0
    assert models.companion_leech_heal([line], 0.0)[0] == 0.0
    assert models.companion_leech_heal(["Leech 5% of Physical Attack Damage as Life"], 350.0) is None
    assert model_entry(line).id == models.THIRSTING_ENTRY
