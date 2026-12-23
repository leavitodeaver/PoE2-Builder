"""ROLES18: the damage by source and the main skill's share take a held side skill's plain damage over time off PoB's pooled
"Full DoT DPS" entry, as the headline does. Numbers from real PoB POE2T37501: Fireball beside a Flame Wall whose Mana pays for
1 of 1,000 of its presses. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import involvement, models
from builder.search.inner import dps_sources
from builder.search.objective import Objective, pooled_dot_change

STATS = {"FullDPS": 120.8, "SkillDPS": [{"name": "Fireball", "dps": 88.0, "count": 1}, {"name": "Full DoT DPS", "dps": 32.77}]}


def objective_of(cut):
    presses = {"Fireball": 0.3977, "Flame Wall": 0.00024, **({models.SIDE_DOT + "Flame Wall": cut} if cut else {})}
    return SimpleNamespace(full=True, main_entry="Fireball", busy=lambda: 0.0, entry_scales={}, on_death=set(),
                           press_scales=presses, moving_scales=None, cull_scale=1.0)


def test_an_unpaid_walls_damage_over_time_is_in_no_source_and_no_share():
    held = objective_of(-32.738)
    shown = {r["name"]: r for r in dps_sources(held, STATS, {})}
    assert shown["Fireball"]["share"] > 0.99 and shown.get("Full DoT DPS", {"dps": 0.0})["dps"] <= 0.1  # (32.8 before)
    rows = {r["name"]: r["dps"] for r in involvement.entry_rows(held, STATS, {}, "Fireball", {})}
    assert rows["Full DoT DPS"] == pytest.approx(0.032, abs=1e-6)
    # the sources add up to the headline's own reading
    assert sum(rows.values()) == pytest.approx(STATS["FullDPS"] - 0.03 + Objective.rescaled(held, STATS), abs=1e-6)


def test_a_paid_wall_keeps_its_row_and_no_cut_passes_the_entry():
    assert {r["name"]: r["dps"] for r in dps_sources(objective_of(0), STATS, {})}["Full DoT DPS"] == pytest.approx(32.8)
    assert pooled_dot_change(objective_of(-50.0), STATS, STATS["SkillDPS"][1]) == pytest.approx(-32.77)
    assert pooled_dot_change(objective_of(-50.0), STATS, STATS["SkillDPS"][0]) == 0.0
