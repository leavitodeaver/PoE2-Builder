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
    assert head == 1.0 and uses == 8.0 and "R101-97" in how  # (MECHD26: RESEARCH101 settled it per distinct skill)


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
    assert notes[0]["value"] == 3 and by["1% more Damage"] == pytest.approx(  # (TRAIN 172: 1.0's 20% a charge, 0.5's 10%)
        models.spell_totem_per_power() * 0.5 * 8 / 3, rel=1e-3)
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


def test_a_hand_cast_main_short_of_mana_scores_its_paid_share_not_all():
    """(the manager 05:18 / 05:30, COV76's bt2) A skill you use yourself that pays 18% of its Mana a second (over the
    10% sustain floor) used to score x1, the cap a row; now it scores x0.18 (the same cost_pace as a triggered main), and
    the floor stays a feasibility check. A totem main keeps the row (its spend read as placing nonstop)."""
    from types import SimpleNamespace

    from builder.search import objective
    from builder.search.assumptions import Assumptions

    stats = {"ManaPerSecondCost": 154.8, "ManaRegenRecovery": 28.5}
    build = SimpleNamespace(stats=stats, call=lambda method, **kw: {"lines": []})
    share, _ = objective.sustain(stats)
    assert share >= objective.SUSTAIN_FLOOR  # (the floor is met: it gave x1 before)
    hand = models.Skill("Spark", group=1, spell=True)
    mods, notes = Assumptions.mana_cap(SimpleNamespace(build=build), hand, {})
    assert mods and mods[0]["value"] == pytest.approx(100 * (28.5 / 154.8 - 1), rel=1e-3), mods
    assert "the headline (MECHD24" in notes[0]["basis"]
    totem = models.Skill("Fireball", group=1, spell=True, by_totem=True)
    mods, notes = Assumptions.mana_cap(SimpleNamespace(build=build), totem, {})
    assert mods == [] and notes[0]["value"].startswith("x1 (a totem main")
    paid = models.Skill("Spark", group=1, spell=True)
    rich = SimpleNamespace(build=SimpleNamespace(stats={"ManaPerSecondCost": 50.0, "ManaRegenRecovery": 60.0},
                                                 call=lambda method, **kw: {"lines": []}))
    assert Assumptions.mana_cap(rich, paid, {}) == ([], [])
