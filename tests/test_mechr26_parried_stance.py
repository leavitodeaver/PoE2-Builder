"""MECHR26 row 3: the Parried route into Blood Stance (Bloodied Blade "if it Consumed Parried or expended a Frenzy
Charge"; Gladiator's Prowess "Gain Blood Stance if you caused a blood explosion", one on a Parried hit)."""
import pytest

from builder.search import mechr1, r10_models10


def test_parried_uses_without_a_charge_enter_blood_stance():
    sand, blood, how = r10_models10.stance_entries({"Gladiator's Prowess": (1.0, 0.25, "x")})
    assert (sand, blood) == (pytest.approx(0.25), pytest.approx(0.25))  # (as before: the Frenzy route only)
    sand, blood, how = r10_models10.stance_entries({"Gladiator's Prowess": (1.0, 0.25, "x", 0.2)})
    # (the 0.75 uses with no charge x 20% of uses on a Parried boss: 0.15 more Blood, no more Sand)
    assert sand == pytest.approx(0.25) and blood == pytest.approx(0.25 + 0.15) and "Consuming Parried" in how
    _, blood, _ = r10_models10.stance_entries({"Bloodied Blade": (0.5, 0.0, "x", 2.0)})  # (capped at its uses)
    assert blood == pytest.approx(0.5)
    sand, blood, _ = r10_models10.stance_entries({"Sand Scour": (1.0, 0.0, "x", 1.0)})  # (no Parried route)
    assert sand == blood == 0.0


def test_with_parried_consumes_reads_the_main_consume_gains():
    class Ctx:
        all_gems = {"Gladiator's Prowess": {"description": "GP TEXT"}, "Sand Scour": {"description": "SS TEXT"}}

    class B:
        ctx = Ctx()
        consume_gains = {"GP TEXT": (0.3, "how")}

    got = mechr1.with_parried_consumes(B(), {"Gladiator's Prowess": (1.0, 0.0, "x"), "Sand Scour": (1.0, 0.1, "y")})
    assert got["Gladiator's Prowess"] == (1.0, 0.0, "x", 0.3) and got["Sand Scour"] == (1.0, 0.1, "y")
    assert mechr1.both_entries(got) == pytest.approx(0.0)  # (a 4-tuple still reads; GP's Frenzy share 0 here)
