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
