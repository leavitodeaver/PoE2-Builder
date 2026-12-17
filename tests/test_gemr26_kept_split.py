"""GEMR26 (A67-425): under CONSUME_FIRST, charges_reaching splits what's left over the one-a-use consumers' REMOVALS
(asks x (1 - kept)), as consume_all_split charges them; the kept chance is on build state (build.charges_kept). Pure."""
from types import SimpleNamespace

import pytest

from builder.search import conditions
from builder.search.models import CONSUME_FIRST, PRESS_CHOICES


def _build(kept=None):
    b = SimpleNamespace(objective=SimpleNamespace(**{PRESS_CHOICES: {CONSUME_FIRST: 1.0}}),
                        charge_wanted={"Frenzy": {"Echoing Strikes": 2.0, "Bloodied Blade": 2.0}},
                        charge_flow={"Frenzy": (3.0, "3.00/s made")},
                        consume_all={"Frenzy": {"Echoing Strikes": (2.0, 0.5, "")}})
    if kept is not None:
        b.charges_kept = kept
    return b


@pytest.mark.parametrize("kept, want", [(None, 1.0), (0.0, 1.0), (0.25, 1.0 / 0.75), (0.5, 2.0), (0.9, 2.0)])
def test_kept_chance_stretches_the_left_over(kept, want):
    # (3 made, Echoing Strikes pressed first takes 2, 1 left for Bloodied Blade's 2 asks a second)
    rate, _ = conditions.charges_reaching(_build(kept), "Frenzy", "Bloodied Blade")
    assert rate == pytest.approx(want)


def test_charges_kept_chance_reads_the_lines():
    line = "Skills have 20% chance to not remove Charges but still count as consuming them"
    assert conditions.charges_kept_chance([line, "unrelated"]) == pytest.approx(0.2)
