"""TREAD1 (part A-ascendancy): the 1.0 preview tree's (1_0, GGG 73854d1) ascendancy lines PoB can't read, translated by
ledger/entries/tree10-a.yaml, and the two readers that had to learn the 1.0 wording. Real PoB proof: probes POE2T19800 /
POE2T19801 (scratch/tread_a/probe/probe_tread1.py: 47 corrections applied on the 1_0 tree, none failed)."""

from builder import ledger
from builder.search import models


def _t(line):
    found = ledger.translate(line)
    assert found, line
    return found[0].id, found[1]


def test_titan_aftershock_1_0_wording():
    assert _t("35% Surpassing chance for Slam Skills you use yourself to cause an Aftershock") == (
        "tree10a-aftershock-surpassing", ["Slam Skills have 35% more DPS"])
    # the 0.5 wording still goes to its own entry
    assert _t("25% chance for Slam Skills you use yourself to cause an additional Aftershock")[0] == "aftershock-chance"


def test_aftershock_model_reads_1_0_wording():
    total, why = models.aftershock_chance(
        ["35% Surpassing chance for Slam Skills you use yourself to cause an Aftershock",
         "5% Surpassing chance for Slam Skills you use yourself to cause an Aftershock"], [], True, False, False)
    assert total == 40.0 and len(why) == 2
    # not for a slam the player doesn't use themselves
    assert models.aftershock_chance(
        ["35% Surpassing chance for Slam Skills you use yourself to cause an Aftershock"], [], False, False, False)[0] == 0
    damage, dps = models.ledger_slam_mores(
        ["35% Surpassing chance for Slam Skills you use yourself to cause an Aftershock"], set(), False, False,
        ledger.translate)
    assert (damage, round(dps, 4)) == (1.0, 1.35)


def test_impale_magnitude():
    assert _t("12% increased Impale Magnitude") == ("tree10a-impale-magnitude", ["12% increased Impale Effect"])


def test_now_and_again_repeat_1_0_wording():
    assert _t("Repeatable Spells have 20% chance to Repeat an additional time") == (
        "tree10a-repeat-additional-spells", ["if:RepeatableSpell 19% more Spell Damage"])
    assert models.REPEAT_LINE.search("Repeatable Spells have 20% chance to Repeat an additional time").group(1) == "20"
    assert models.REPEAT_LINE.search("Repeatable Spells have 20% chance to Repeat").group(1) == "20"
    assert "tree10a-repeat-additional-spells" in models.REPEAT_ECHO_ENTRIES


def test_martial_weapon_requirements_raw_mod():
    assert _t("Martial Weapons have 30% reduced Attribute Requirements") == (
        "tree10a-martial-weapon-attribute-requirements", ["mod:GlobalWeaponAttributeRequirements INC -30"])
    assert ledger.RAW_MOD.match("mod:GlobalWeaponAttributeRequirements INC -30")


def test_weaving_fire_and_crusades():
    assert _t("Chaos Damage from Hits also Contributes to Flammability and Ignite Magnitudes")[1] == [
        "Your Chaos Damage can Ignite"]
    assert _t("15% more Damage while a single Rare or Unique enemy is in your Presence")[1] == [
        "15% more Damage while a Rare or Unique Enemy is in your Presence"]
    assert _t("15% less Damage taken while a single Rare or Unique Target is in your Presence")[1] == [
        "15% less Damage taken while a Rare or Unique Enemy is in your Presence"]


def test_choice_headers_add_nothing():
    for line in ("Select a Warband to reveal new Passive Skills", "Select a clever trick learned in your youth",
                 "Choose a culture from which to learn and unlock passive benefits",
                 "Select a Skill learned from your time with a Warband",
                 "Enables a set of passives associated with the selected Skill"):
        assert _t(line) == ("tree10a-choice-headers", [])


class _Build:
    """A stand-in build on the 1_0 tree: no virtual ascendancy, facts list the allocated Infiltrator nodes."""

    def call(self, method, **kwargs):
        assert method == "facts"
        return {"passives": [{"name": "Target: Maligaro's Workshop", "ascendancy": "Infiltrator"},
                             {"name": "Leave No Trace", "ascendancy": "Infiltrator"},
                             {"name": "Earthbreaker", "ascendancy": "Titan"}]}


def test_infiltrator_reads_1_0_target_names():
    from builder.preview import infiltrator

    assert infiltrator.allocated(_Build()) == frozenset({infiltrator.MALIGAROS_WORKSHOP, infiltrator.LEAVE_NO_TRACE})


def test_bullet_lines_go_to_pobs_own_forms():
    assert _t("•Red: Hits against you have no Critical Damage Bonus")[1] == [
        "Red: Hits against you have no Critical Damage Bonus"]
    assert _t("•Blue: Skills have 30% less cost")[1] == ["Blue: Skills have 30% less cost"]
    assert _t("• 2 Body Armour sockets") == ("tree10a-runic-meridians-socket-list", [])


def test_preview_model_lines_are_model_read():
    for line, entry in (("Regenerate 3 Darkness per second", "tree10a-model-assassin-lines"),
                        ("Grants Skill: Into The Shadows", "tree10a-model-assassin-lines"),
                        ("• Impales inflicted are Spectral", "tree10a-model-infiltrator-lines"),
                        ("Non-Instant Skills with Cooldowns have +1 Cooldown Use", "tree10a-model-infiltrator-lines"),
                        ("Grants Skill: Pyromantic Pact", "tree10a-model-pyromantic-pact-grant")):
        assert ledger.model_entry(line).id == entry, line
    # the unscored ones are NOT claimed as read
    assert ledger.model_entry("Grants Skill: Cadigan's Masterwork") is None
    assert ledger.model_entry("You have Stolen Sight while a Blinded enemy is in your Presence") is None


# --- pass 2: the Infernal Covenant (builder/preview/covenant.py) and Kelari's Judgement's 1.0 spelling ---------------

def test_covenant_held_and_uptime():
    from builder.preview import covenant

    assert covenant.held(["3% increased maximum Life", "Grants Skill: Covenant of Ghorr"]).name == "Covenant of Ghorr"
    assert covenant.held(["Grants Skill: Covenant of K'Tash"]).drain == "EnergyShield"
    assert covenant.held(["Grants Skill: Demon Magus"]) is None
    assert covenant.uptime(30.0) == (10 / 30, 1 / 30)  # Beidat: 10 s of every 30
    assert covenant.uptime(15.0, 1.5) == (1.0, 1 / 10)  # 15 s / 1.5 = 10 s: always up, a recast as it ends
    assert covenant.uptime(15.0, 3.0) == (1.0, 1 / 10)  # faster than its duration: recast only when it ends


class _Skill:
    def __init__(self, spell=False, summon=None):
        self.name, self.spell, self.summon = "Main", spell, summon


def test_covenant_reaches_only_the_damage_it_buffs():
    from builder.preview import covenant

    beidat, ghorr, ktash = (covenant.COVENANTS[n] for n in covenant.COVENANTS)
    assert covenant.reaches(beidat, _Skill(spell=True), {}, None)[0]
    assert not covenant.reaches(beidat, _Skill(), {}, None)[0]
    assert covenant.reaches(ghorr, _Skill(), {"IgniteDPS": 100.0}, None)[0]
    assert not covenant.reaches(ghorr, _Skill(spell=True), {"TotalDPS": 100.0}, None)[0]
    assert covenant.reaches(ktash, _Skill(summon={"limit": 3}), {}, 2.0)[0]
    assert not covenant.reaches(ktash, _Skill(summon={"limit": 3}), {}, 6.0)[0]  # the boss outside the 4 m


class _CovBuild:
    def __init__(self, grant):
        self.grant = grant

    def call(self, method, **kwargs):
        if method == "sourceLines":
            return {"lines": [{"text": self.grant}]}
        if method == "groups":
            return {"groups": []}
        if method == "getConfig":
            return {"input": {"enemyDistance": 20}}
        raise AssertionError(method)


def test_covenant_model_mods():
    from builder import rules10
    from builder.preview import covenant

    if not rules10.on():
        return
    mods, notes = covenant.covenant_model(_CovBuild("Grants Skill: Covenant of Beidat"), _Skill(spell=True), {})
    line, press, drain = mods
    from builder.search import bosses, models

    stand, _ = covenant.circle_share(models.dodge_roll(["Grants Skill: Covenant of Beidat"], {}),
                                     bosses.moving_ceiling({}))
    assert 0 < stand < 1  # (AUDIT77 A67-131: only while within the 4 m, never the whole fight)
    assert line["line"] == "1% more Spell Damage" and abs(line["scale"] - 15 / 3 * stand) < 0.01  # (MISSING4: 15% at level 20)
    assert "4 m" in notes[0]["basis"] and "A67-131" in notes[0]["basis"]
    assert abs(press["value"] + 100 * 0.6 / 30) < 1e-6
    assert drain["name"] == "ManaDegenPercent" and abs(drain["value"] - (5 / 3 + 25 / 30)) < 1e-6
    assert "1.0 PREVIEW" in notes[0]["basis"]
    mods, notes = covenant.covenant_model(_CovBuild("Grants Skill: Covenant of Beidat"), _Skill(), {})
    assert mods == [] and notes[0]["value"] == 0  # not a Spell: not pressed, said


def test_kelaris_judgement_1_0_spelling():
    from builder.search import models

    assert ledger.model_entry("Grants Skill: Kelari's Judgement").id == "tree10a-model-kelaris-judgement"
    assert ledger.model_entry("Grants Skill: Covenant of K'Tash").id == "tree10a-model-infernal-covenant"
    found = models.djinn_commands_available({models.DJINNS["Kelari"]}, ["Grants Skill: Kelari's Judgement"])
    assert "Kelari's Judgment" in {c.name for c in found}


def test_price_of_power_from_the_builds_power_charges():
    from builder.search import tread_a
    from builder.search.models import Skill

    line = "Spells which do not already consume Power Charges consume a Power Charge if able to deal 40% more Damage"
    assert ledger.model_entry(line).id == "tree10a-model-price-of-power"
    spell = Skill("Spark", 1, True)
    mods, notes = tread_a.price_of_power_model([line], spell, {"Spell"}, {"Speed": 4.0}, 1.0, "test")
    assert mods[0]["name"] == "Damage" and mods[0]["type"] == "MORE" and abs(mods[0]["value"] - 10.0) < 1e-6
    # no Power Charge source: 0, said
    mods, notes = tread_a.price_of_power_model([line], spell, {"Spell"}, {"Speed": 4.0}, 0.0, "")
    assert mods == [] and notes[0]["value"] == 0
    # a Spell that already consumes Power Charges: no change
    mods, notes = tread_a.price_of_power_model([line], spell, {"Spell", "SkillConsumesPowerChargesOnUse"},
                                               {"Speed": 4.0}, 1.0, "")
    assert mods == []
    # more charges than casts: every cast, 40%
    mods, _ = tread_a.price_of_power_model([line], spell, {"Spell"}, {"Speed": 1.0}, 3.0, "")
    assert abs(mods[0]["value"] - 40.0) < 1e-6


def test_warcaller_glory_store_and_totem_cost():
    assert _t("Warcries do not expend their Cooldown when used") == (
        "tree10a-warcries-do-not-expend-cooldown", ["Ignore Warcry Cooldowns"])
    assert ledger.model_entry("Skills can store up to double their maximum Glory").id == "tree10a-model-glory-store"
    from builder.search import r10_mechc2
    assert r10_mechc2.GLORY_STORE_LINE.search("Skills can store up to double their maximum Glory")
    assert _t("50% increased Cost Efficiency of Skills used by Totems")[1] == [
        "Skills used by Totems have 50% increased Cost Efficiency"]


def test_covenant_circle_share_audit77():
    """AUDIT77 A67-131: the Covenant's buff only while within its 4 m, the Orb of Storms circle share."""
    from builder.preview import covenant
    from builder.search import models

    short, _ = covenant.circle_share({"metres": 3.0, "seconds": 0.75}, (0.2, "moves"))
    assert abs(short - 0.8) < 1e-9  # a roll inside the 8 m circle: out only while the boss moves
    long_, how = covenant.circle_share({"metres": 10.0, "seconds": 0.75}, (0.2, "moves"))
    assert abs(long_ - (1 - 2 * 0.75 / models.DODGE_EVERY) * 0.8) < 1e-9 and "leaves" in how
    still, _ = covenant.circle_share({"metres": 3.0, "seconds": 0.75}, (0.0, "still"))
    assert still == 1.0


def test_price_of_power_shares_the_apparitions_power_charges_audit77():
    """AUDIT77 A67-132: Price of Power and Steward of Kulemak's Apparition draw on one supply of Power Charges."""
    from builder.search import tread_a
    from builder.search.models import Skill

    line = "Spells which do not already consume Power Charges consume a Power Charge if able to deal 40% more Damage"
    spell = Skill("Spark", 1, True)
    assert tread_a.price_of_power_applies([line], spell, {"Spell"})
    assert not tread_a.price_of_power_applies([line], spell, {"Spell", "SkillConsumesPowerChargesOnUse"})
    assert not tread_a.price_of_power_applies([line], Skill("Strike", 1, False), {"Attack"})
    assert not tread_a.price_of_power_applies([line], spell, {"Spell"}, {tread_a.PRICE_OF_POWER_ENTRY})
    assert tread_a.shared_gains(1.0, 2) == 0.5 and tread_a.shared_gains(1.0, 1) == 1.0
    # 1 charge a second, 4 casts a second: alone 25% of casts (10% more); shared, 12.5% (5% more), the other half the
    # Apparition's
    mods, notes = tread_a.price_of_power_model([line], spell, {"Spell"}, {"Speed": 4.0},
                                               tread_a.shared_gains(1.0, 2), "test", steward=True)
    assert abs(mods[0]["value"] - 5.0) < 1e-6 and "one shared supply" in notes[0]["basis"]
    # the hook in assumptions.py halves both models' gains
    import inspect
    from builder.search import assumptions

    src = inspect.getsource(assumptions)
    assert src.count("tread_a.shared_gains(") == 2 and "steward=app_fired" in src
