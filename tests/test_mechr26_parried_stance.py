"""MECHR26 row 3: the Parried route into Blood Stance (Bloodied Blade "if it Consumed Parried or expended a Frenzy
Charge"; Gladiator's Prowess "Gain Blood Stance if you caused a blood explosion", one on a Parried hit)."""
import pytest

from builder.search import mechr1, r10_models10


def test_parried_uses_without_a_charge_enter_blood_stance():
    sand, blood, how = r10_models10.stance_entries({"Gladiator's Prowess": (1.0, 0.25, "x")})
    assert (sand, blood) == (pytest.approx(0.25), pytest.approx(0.25))  # (as before: the Frenzy route only)
    sand, blood, how = r10_models10.stance_entries({"Gladiator's Prowess": (1.0, 0.25, "x", None, 0.2)})
    # (the 0.75 uses with no charge x 20% of uses on a Parried boss: 0.15 more Blood, no more Sand)
    assert sand == pytest.approx(0.25) and blood == pytest.approx(0.25 + 0.15) and "Consuming Parried" in how
    _, blood, _ = r10_models10.stance_entries({"Bloodied Blade": (0.5, 0.0, "x", None, 2.0)})  # (capped at its uses)
    assert blood == pytest.approx(0.5)
    sand, blood, _ = r10_models10.stance_entries({"Sand Scour": (1.0, 0.0, "x", None, 1.0)})  # (no Parried route)
    assert sand == blood == 0.0


def test_with_parried_consumes_reads_the_main_consume_gains():
    class Ctx:
        all_gems = {"Gladiator's Prowess": {"description": "GP TEXT"}, "Sand Scour": {"description": "SS TEXT"}}

    class B:
        ctx = Ctx()
        consume_gains = {"GP TEXT": (0.3, "how")}

    got = mechr1.with_parried_consumes(B(), {"Gladiator's Prowess": (1.0, 0.0, "x"), "Sand Scour": (1.0, 0.1, "y")})
    assert got["Gladiator's Prowess"] == (1.0, 0.0, "x", None, 0.3) and got["Sand Scour"] == (1.0, 0.1, "y")
    assert mechr1.both_entries(got) == pytest.approx(0.0)  # (a 5-tuple still reads; GP's Frenzy share 0 here)


def test_side_blood_stance_consumers_join_the_split_and_read_as_no_charge_gain():
    import re

    from builder.search.conditions import CHARGE_SOURCE

    assert {"Bloodied Blade", "Gladiator's Prowess"} <= set(mechr1.PARRIED_SIDE_CONSUMERS)
    assert set(mechr1.PARRIED_CHARGE_SKILLS) <= set(mechr1.PARRIED_SIDE_CONSUMERS)
    # (their 1.0 texts: a consume / a spend, never a charge GAIN, so keying consume_gains by them adds no charge)
    for text in ("Whirl forward and perform two slashing Strikes. Hitting a Parried target Consumes the Debuff to cause "
                 "an explosion of gore that inflicts Bleeding, and expending a Frenzy Charge to use this Skill causes "
                 "the explosion from every target Hit. Holding down the Skill places you in Ready Stance, or Blood "
                 "Stance if it Consumed Parried or expended a Frenzy Charge.",
                 "Gain Blood Stance if you caused a blood explosion and Sand Stance if you Heavy Stunned an enemy with "
                 "this Skill. Consumes a Frenzy Charge if possible to cause Blood explosions on Hit, send out Sand "
                 "Disks on use, and automatically enter Blood and Sand Stance."):
        assert not any(re.search(CHARGE_SOURCE.format(kind=k), text, re.I) for k in ("Frenzy", "Power", "Endurance"))
    # (a side Gladiator's Prowess after a side Engage: one consumer a Parried)
    got, _ = mechr1.side_parried_consumes(0.3, 0.0, [("Engage (group 3)", "E", 0.2), ("Gladiator's Prowess (group 4)", "GP", 1.0)])
    assert got["E"][0] == pytest.approx(0.2) and got["GP"][0] == pytest.approx(0.1)
