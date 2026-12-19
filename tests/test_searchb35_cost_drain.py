"""SEARCHB35 (BUILDTEST12's F43): 'Skill costs sustained' and the search's sustain floor (objective.sustain) read the drain
the Mana cost cap reads on the pool that pays the costs (objective.COST_CAP_DRAIN: Mind over Matter's hits on Mana, a
Life-cost main's Life), published by Build.added_stats and carried with the search state. Pure."""
from __future__ import annotations

import inspect

from builder.search import inner, objective, state


def test_sustain_reads_the_drain_the_cost_cap_reads():
    """F43: bt23 (POE2T33821) read 52.1 regen / 91.7 cost = 57% while the cap took Mind over Matter's 38.3/s first."""
    stats = {"ManaPerSecondCost": 91.7, "ManaRegenRecovery": 52.1}
    assert abs(objective.sustain(stats)[0] - 52.1 / 91.7) < 1e-9
    drained = {**stats, f"{objective.COST_CAP_DRAIN}:Mana": 38.3}
    share, pool = objective.sustain(drained)
    assert pool == "Mana" and abs(share - (52.1 - 38.3) / 91.7) < 1e-9
    assert objective.sustain({**stats, f"{objective.COST_CAP_DRAIN}:Mana": 500.0})[0] == 0.0
    life = {"LifePerSecondCost": 40.0, "LifeRegenRecovery": 30.0, f"{objective.COST_CAP_DRAIN}:Life": 20.0}
    assert objective.sustain(life) == (0.25, "Life")


def test_the_drain_is_published_and_carried():
    src = inspect.getsource(state.Build.added_stats)
    assert "COST_CAP_DRAIN" in src and "cost_cap_drain" in src
    assert "cost_cap_drain" in inner.Search.BUILD_FIELDS
