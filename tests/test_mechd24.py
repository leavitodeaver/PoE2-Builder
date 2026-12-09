"""MECHD24's checks (MECH-D): verification of UNVERIFIED code readings (pure)."""
import pytest

from builder.search import models

SPARK = models.Skill("Spark", group=1, spell=True)


def test_explosive_demise_charges_your_main_skill_the_commands_own_cast():
    """The player's Command (CommandSkeletalArsonistPlayer, CastTime 600) costs your main skill 0.6 s a press; the
    Arsonists keep the skill's own 1 s."""
    assert models.EXPLOSIVE_DEMISE_COMMAND_CAST == 0.6 and models.EXPLOSIVE_DEMISE_CAST == 1.0
    _, mods, notes = models.explosive_demise_model(0.5, 1.0, 100.0, 5000.0, "test", 50.0, SPARK,
                                                   {0.0: 100.0, 0.5: 120.0, 1.0: 50.0})
    by = {m.get("line") or m.get("name"): m.get("scale", m.get("value")) for m in mods}
    assert by["DPS"] == pytest.approx(-30.0) and by["Minions deal 1% more Damage"] == pytest.approx(-50.0)
    assert "your Command's 0.6 s, 30% of Spark's time" in notes[0]["basis"]


def test_ruzhan_recent_keeps_its_headline_and_names_the_naming_evidence():
    head, uses, how = models.ruzhan_recent(2.0)
    assert head == 1.0 and uses == 8.0 and "naming leans to it" in how


def test_ancestral_bond_still_consumes_the_charges_the_build_makes():
    """RESEARCH101 R101-91: the keystone removes the requirement, not the consumption: each placement consumes up to 3
    of the charges made since the last (0.5 Power/s x 8 s / 3 totems = 1.33), 10% more damage each; none made, none."""
    main = models.Skill("Fireball", group=1, spell=True, cast_time=0.75)
    totem = models.Skill("Spell Totem", group=1)
    bond = ["Your Totem Limit is doubled", "No Charge requirement for placing Totems"]
    stats = {"SpiritUnreserved": 160, "PowerChargesMax": 3, "EnduranceChargesMax": 3}
    mods, notes = models.totem_model([main, totem], stats, bond + ["Gain a Power Charge every 2 seconds"],
                                     {"Spell Totem": 20}, main)
    by = {m["line"]: m["scale"] for m in mods}
    assert notes[0]["value"] == 3 and by["1% more Damage"] == pytest.approx(10 * 0.5 * 8 / 3, rel=1e-3)
    assert "still consumed (RESEARCH101 R101-91" in notes[0]["basis"]
    mods, _ = models.totem_model([main, totem], stats, bond, {"Spell Totem": 20}, main)
    assert "1% more Damage" not in {m["line"] for m in mods}


def test_the_in_demon_form_box_follows_the_builds_own_state():
    """(the manager 05:03, MECHBB4's flip) the box is the build's real state: on for a Demon Form build kept in the form
    past SWITCH_ON, off when it can't stay in it, left alone (PoB's default ON, read by nothing without the skill: the
    'true' MECHBB4's p14323 printed before the resolve) for a build without Demon Form."""
    from builder.search import conditions

    on = conditions.demon_form_uptime([], {"_demon_form": (0.8, "stints")})
    assert on[0] is True and on[2] == 0.8
    assert conditions.demon_form_uptime([], {"_demon_form": (0.05, "reverted")})[0] is False
    assert conditions.demon_form_uptime([], {"_demon_form": None})[0] == 0.0
