"""ITEMS9 (12 Dec 2026; AUDIT90 on ITEMS8's 1b02e4191): A67-217, the Totem Limit is shared between totem types
(assumptions.shared_totems_up), and A67-218, Torchoak Step's and Infernal Legion's no-Hit Ignites share one 50%
Flammability gate (models.torchoak_model's `legion`)."""
import pytest

from builder.search import models
from builder.search.assumptions import shared_totems_up

IGNITE = ("Your Totems Ignite Enemies within a radius of 2 metres as though dealing Base Fire Damage equal to 180% of "
          "their maximum Life")
THORNS = "Totems gain Fire Thorns damage equal to 90% of their maximum Life"


def totem(**kw):
    return {"name": "Shockwave Totem", "life": 7000.0, "up": 1.0, "near": 1.0, "near_how": "", "hits": None,
            "hits_how": "", **kw}


def test_two_side_totem_skills_share_the_limit():
    # A67-217: two side totem skills at a shared limit of 2 stand at most 2 totems, not 4
    ups = shared_totems_up([("A Totem", False, 2), ("B Totem", False, 2)], 0)
    assert ups == {"A Totem": 1.0, "B Totem": 1.0} and sum(ups.values()) <= 2
    ups = shared_totems_up([("A Totem", False, 2), ("B Totem", False, 2), ("C Totem", False, 2)], 0)
    assert sum(ups.values()) == 2 and ups["C Totem"] == 0


def test_the_main_takes_its_totems_first():
    ups = shared_totems_up([("Side Totem", False, 3), ("Main Totem", True, 3)], 2)
    assert ups == {"Main Totem": 2.0, "Side Totem": 1.0}
    ups = shared_totems_up([("Side Totem", False, 2), ("Main Totem", True, 2)], 0)  # (unread: the main's limit)
    assert ups == {"Main Totem": 2.0, "Side Totem": 0.0}
    assert shared_totems_up([("Main Totem", True, 2)], 1.5) == {"Main Totem": 1.5}


def test_side_thorns_counts_the_shared_totems_only():
    # each side skill's Thorns at 1 totem up, not its full limit
    ups = shared_totems_up([("A Totem", False, 2), ("B Totem", False, 2)], 0)
    totems = [totem(name=n, up=u, hits=0.2) for n, u in ups.items()]
    _, th, _ = models.torchoak_model([THORNS], totems, 0, 0, None, (0.25, "test"))
    assert th == pytest.approx(2 * 0.2 * 1 * 0.25 * 6300.0)


def gate_of(share):
    return lambda every: (share, "test gate")


def test_legion_and_torchoak_are_gated_once():
    # A67-218, the audit's case: both Ignites 1,000 DPS, one shared gate 0.5, no Ignite of the build's own: Legion has
    # counted 500; the pair can't count more than 500, so Torchoak adds 0 (750 before)
    life = 1000.0 / (0.2 * 1.8)
    legion = {"ignite": 1000.0, "every": [(500.0, 1.0)], "added": 500.0}
    ig, _, notes = models.torchoak_model([IGNITE], [totem(life=life)], 0, 0, gate_of(0.5), legion=legion)
    assert ig == pytest.approx(0.0)
    assert "A67-218" in notes[0]["basis"]


def test_a_stronger_torchoak_adds_its_excess_over_legion_under_the_gate():
    life = 3000.0 / (0.2 * 1.8)
    legion = {"ignite": 1000.0, "every": [(500.0, 1.0)], "added": 500.0}
    ig, _, _ = models.torchoak_model([IGNITE], [totem(life=life)], 0, 0, gate_of(0.5), legion=legion)
    assert ig == pytest.approx(0.5 * 3000.0 - 500.0)  # the gated strongest (1,500) less Legion's counted 500
    # a totem by the boss half the time: 0.5 x (0.5 x 3,000 + 0.5 x 1,000) - 500
    ig, _, _ = models.torchoak_model([IGNITE], [totem(life=life, near=0.5)], 0, 0, gate_of(0.5), legion=legion)
    assert ig == pytest.approx(0.5 * (0.5 * 3000.0 + 0.5 * 1000.0) - 500.0)


def test_the_gate_reads_both_sources_together():
    seen = []

    def gate(every):
        seen.append(every)
        return 0.5, "g"
    life = 1000.0 / (0.2 * 1.8)
    models.torchoak_model([IGNITE], [totem(life=life)], 0, 0, gate,
                          legion={"ignite": 800.0, "every": [(400.0, 3.0)], "added": 300.0})
    assert seen == [[(400.0, 3.0), (1.8 * life, 1.0)]]


def test_without_legion_nothing_changes():
    ig, _, _ = models.torchoak_model([IGNITE], [totem(up=0.5, near=0.8)], 0, 1000, gate_of(0.25))
    assert ig == pytest.approx((2520.0 - 1000.0) * 0.5 * 0.8 * 0.25)
