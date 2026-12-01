"""MECHC75: Endurance Charges consumed Recently (models.ENDURANCE_RECENT_ENTRY's note)."""
import math

from builder.search import models

ARMOUR = "20% increased Armour if you've consumed an Endurance Charge Recently"
IGNITE = "25% increased Magnitude of Ignite if you've consumed an Endurance Charge Recently"
THORNS = "100% increased Thorns damage if you've consumed an Endurance Charge Recently"
FIRE = "3% increased Fire Damage per Endurance Charge consumed Recently"
FLARE = "Gain 2% of Damage as Extra Fire Damage per Endurance Charge consumed Recently"


def scales(mods):
    return {m["line"]: m["scale"] for m in mods}


def test_no_line_no_mod():
    assert models.endurance_recent_model(["10% increased Armour"], 1.0, "x", 3.0) == ([], [])


def test_held_but_never_consumed_takes_pob_s_bonus_off():
    """PoB turns the "if consumed" lines on while a charge is held: with no consumer that's an overcount."""
    mods, notes = models.endurance_recent_model([IGNITE, THORNS, ARMOUR], 0.0, "", 3.0)
    got = scales(mods)
    assert got["1% increased Magnitude of Ignite"] == -25
    assert got["1% increased Thorns damage"] == -100
    assert got["1% increased Armour"] == -20
    assert all(n["entry"] == models.ENDURANCE_RECENT_ENTRY for n in notes)


def test_consumed_but_none_held_adds_the_share():
    """Consumers keep the count under 1 (PoB off): the share of the fight a charge was consumed in the past 4 s."""
    mods, _ = models.endurance_recent_model([IGNITE], 0.5, "Boneshatter", 0.1)
    share = 1 - math.exp(-0.5 * 4)
    assert abs(scales(mods)["1% increased Magnitude of Ignite"] - round(25 * share, 5 - 2)) < 0.01


def test_held_and_consumed_takes_off_only_the_gap():
    mods, _ = models.endurance_recent_model([IGNITE], 0.25, "x", 2.0)
    share = 1 - math.exp(-1.0)
    assert abs(scales(mods)["1% increased Magnitude of Ignite"] - 25 * (share - 1)) < 0.01


def test_per_charge_lines_at_the_mean_count():
    mods, notes = models.endurance_recent_model([FIRE, FLARE], 0.5, "x", 0.0)
    got = scales(mods)
    assert got["1% increased Fire Damage"] == 6.0  # 3% x 2 charges in 4 s
    assert got["Gain 1% of Damage as Extra Fire Damage"] == 4.0  # 2% x 2
    assert len(notes) == 2


def test_per_charge_lines_without_a_consumer_are_zero():
    mods, notes = models.endurance_recent_model([FLARE], 0.0, "", 3.0)
    assert mods == [] and "+0" in notes[0]["value"]


def test_consume_all_counts_one_event_a_press():
    """Three charges at once are one consumption for the "if" share, three for the per-charge count."""
    mods, _ = models.endurance_recent_model([IGNITE, FIRE], 0.6, "x", 0.0,
                                            consume_all={"Skill": (0.6, 0.2, "")}, wanted=0.6)
    got = scales(mods)
    # (RAMP1, A45-2: the consume-all presses, 0.2/s, are evenly spaced and each finds the charges: 4 x 0.2 = 80% of the
    # fight; the random reading was 1 - e^(-0.8))
    assert abs(got["1% increased Magnitude of Ignite"] - 25 * 0.8) < 0.01
    assert abs(got["1% increased Fire Damage"] - 3 * 2.4) < 1e-6


def test_the_ban_turns_it_off():
    assert models.endurance_recent_model([FLARE, IGNITE], 1.0, "x", 0.0,
                                         forbidden={models.ENDURANCE_RECENT_ENTRY}) == ([], [])


# Sudden Infuriation (conditions.RAGE_FILL_ON_HIT's note) ------------------------------------------------------------
from builder.search import conditions  # noqa: E402

INFURIATION = "4% chance that if you would gain Rage on Hit, you instead gain up to your maximum Rage"


def rage_stats(**extra):
    return {"Speed": 1.0, "HitChance": 100, "MaximumRage": 30, "CritChance": 50, **extra}


def test_the_fill_line_is_recognised():
    assert conditions.RAGE_FILL_ON_HIT.match(INFURIATION).group(1) == "4"
    assert conditions.RAGE_FILL_ON_HIT.match(
        "16% chance that if you would gain Rage on Hit, you instead gain up to your maximum Rage")


def test_a_hit_gain_fills_to_the_maximum_on_the_chance():
    plain = conditions._rage_gain("Gain 1 Rage on Melee Hit", rage_stats(), True)
    filled = conditions._rage_gain("Gain 1 Rage on Melee Hit", rage_stats(**{conditions.RAGE_FILL_ON_HIT_KEY: 0.04}), True)
    assert plain[1] == filled[1]  # the same gains a second
    assert abs(filled[0] / filled[1] - (0.96 * 1 + 0.04 * 30)) < 1e-9
    assert "Sudden Infuriation" in filled[2]


def test_gains_when_you_are_hit_or_on_kill_are_not_filled():
    stats = rage_stats(**{conditions.RAGE_FILL_ON_HIT_KEY: 0.5})
    when_hit = conditions._rage_gain("Gain 5 Rage when Hit by an Enemy", stats, True)
    assert when_hit is None or "Sudden Infuriation" not in when_hit[2]


def test_rage_held_sums_the_chance_from_the_lines():
    stats = rage_stats()
    conditions._rage_held([INFURIATION, INFURIATION], stats)
    assert abs(stats[conditions.RAGE_FILL_ON_HIT_KEY] - 0.08) < 1e-9


# Archon Buffs lost (models.ARCHON_LOST's note) ----------------------------------------------------------------------
from builder.search import assumptions  # noqa: E402

LOST = ("Skills have 45% chance to not remove Elemental Infusions but still count as consuming them if you've lost an "
        "Archon Buff in the past 6 seconds")


def test_the_lost_line_is_recognised_and_not_a_plain_keep():
    m = models.ARCHON_LOST.match(LOST)
    assert m and m.group(1) == "45" and m.group(2) == "6"
    assert assumptions.infusion_keep([LOST])[0] == 0.0  # no Archon lost: off


def test_loss_share_is_window_times_losses_capped():
    share, how = models.archon_loss_share({"Elemental Archon": (1 / 30, "x")}, 6.0)
    assert abs(share - 0.2) < 1e-9 and "Elemental Archon" in how
    assert models.archon_loss_share({"A": (0.2, ""), "B": (0.1, "")}, 6.0)[0] == 1.0
    assert models.archon_loss_share({}, 6.0)[0] == 0.0


def test_keep_adds_the_chance_at_the_share():
    keep, how = assumptions.infusion_keep([LOST, "Skills have 10% chance to not remove Elemental Infusions but still "
                                                 "count as consuming them"], (1 / 30, "one per 30 s"))
    assert abs(keep - (0.10 + 0.45 * 0.2)) < 1e-9 and "45%" in how


def test_elemental_archon_losses_by_main_kind():
    src = models.ArchonSource("Archon of the Storm", "ArchonMana", 5.0, "test")
    rate, _ = models.elemental_archon_losses({}, src, False, 1.0, None)
    assert abs(rate - 1 / 35) < 1e-9  # 10 s up, 20 s recovery, 5 s wait: one a 35 s cycle
    never = models.ArchonSource("x", None, math.inf, "")
    assert models.elemental_archon_losses({}, never, False, 1.0, None)[0] == 0.0
    from types import SimpleNamespace
    attack = SimpleNamespace(attack=True, spell=False)
    assert abs(models.elemental_archon_losses({}, src, False, 1.0, attack)[0] - 1 / 25) < 1e-9  # lost at once: 20 + 5 s
