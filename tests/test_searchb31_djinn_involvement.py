"""(SEARCHB31; BUILDTEST9 bt42 F16, the manager 12 Dec 10:28 / 10:43) A Disciple of Varashta with Ruzhan as the NAMED main:
the involvement check counted Ruzhan's own djinn Commands (62,752 DPS, models' "Djinn Commands", computed outside PoB)
as someone else's ("deals its damage on its own"), and PoB's "Full Culling DPS" (a share of every PoB skill's damage)
against the main too, so it read 50.0% where the main is involved in most of the damage. A Command is the djinn's own
minion skill: its damage is the djinn's."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import involvement, models

RUZHAN = models.DJINNS["Ruzhan"]
KELARI = models.DJINNS["Kelari"]
LABEL = " (a djinn Command, added to the boss DPS)*"


def test_djinn_owners_reads_the_commands_notes():
    notes = [{"label": "Ruzhan's Brand" + LABEL, "value": 47995.0},
             {"label": "Ruzhan's Zealotry" + LABEL, "value": 14757.0},
             {"label": "Kelari's Brutality" + LABEL, "value": 1000.0},
             {"label": "Ruzhan's Fury" + LABEL, "value": 0},
             {"label": "something else", "value": 5.0}]
    assert models.djinn_owners(notes) == {RUZHAN: pytest.approx(62752.0), KELARI: pytest.approx(1000.0)}


def bt42_rows(owners):
    obj = SimpleNamespace(full=True, entry_scales={}, press_scales={}, on_death=set())
    stats = {"FullDPS": 171834.0, "SkillDPS": [
        {"name": RUZHAN, "dps": 102389.0},
        {"name": "Best Ignite DPS", "dps": 15012.0, "source": RUZHAN},
        {"name": "Wardbound Minions", "dps": 46512.0},
        {"name": "Full Culling DPS", "dps": 7919.0}]}
    weights = {RUZHAN: (1.0, "the main skill's own damage"),
               "Wardbound Minions": (0.0, "triggered by Cast on Dodge: its impetus (dodge) isn't the main skill")}
    return involvement.entry_rows(obj, stats, {"Djinn Commands": 62752.0}, RUZHAN, weights, [RUZHAN], owners=owners)


def test_the_named_djinns_own_commands_are_its_damage_bt42():
    rows = bt42_rows({"Djinn Commands": {RUZHAN: 62752.0}})
    by = {r["name"]: r for r in rows}
    assert by["Djinn Commands" + involvement.ADDED_SUFFIX]["weight"] == pytest.approx(1.0)
    pob = (102389 + 15012) / (102389 + 15012 + 46512)
    assert by["Full Culling DPS"]["weight"] == pytest.approx(pob)
    total = 102389 + 15012 + 46512 + 7919 + 62752
    assert involvement.share(rows) == pytest.approx((102389 + 15012 + 62752 + 7919 * pob) / total)
    assert involvement.share(rows) > 0.78
    assert involvement.check_row(RUZHAN, involvement.report(rows))["ok"] is True


def test_before_the_fix_it_read_half():
    """With no owners (the old reading), the Commands count 0: the share sits at the edge (~50%)."""
    rows = bt42_rows({})
    assert {r["name"]: r for r in rows}["Djinn Commands" + involvement.ADDED_SUFFIX]["weight"] == 0.0
    assert involvement.share(rows) < 0.55


def test_another_djinns_commands_are_split_by_djinn():
    """Kelari's Commands beside a Ruzhan main stay not the main's; a player-skill main owns none of them."""
    rows = bt42_rows({"Djinn Commands": {RUZHAN: 30000.0, KELARI: 10000.0}})
    row = {r["name"]: r for r in rows}["Djinn Commands" + involvement.ADDED_SUFFIX]
    assert row["weight"] == pytest.approx(0.75) and "Kelari" in row["why"]
    w, why = involvement.owned_weight("Spark", {"Spark": (1.0, "")}, {RUZHAN: 1.0})
    assert w == 0.0 and "none of them" in why
    assert involvement.owned_weight("Spark", {}, {}) is None


def test_the_objective_passes_its_owners():
    from builder.search.objective import Objective

    obj = Objective.__new__(Objective)
    obj.base_full, obj.extra = True, False
    obj.entry_scales, obj.press_scales, obj.on_death = {}, {}, set()
    obj.added_parts, obj.added_dps, obj.added_named = {"Djinn Commands": 300.0}, 300.0, []
    obj.involvement = {"main": RUZHAN, "weights": {RUZHAN: (1.0, ""), "Comet": (0.0, "")}, "main_gems": [RUZHAN]}
    stats = {"FullDPS": 400.0, "SkillDPS": [{"name": RUZHAN, "dps": 100.0}, {"name": "Comet", "dps": 300.0}]}
    assert involvement.share(obj.involved_rows(stats)) == pytest.approx(100 / 700)
    obj.added_owners = {"Djinn Commands": {RUZHAN: 300.0}}
    assert involvement.share(obj.involved_rows(stats)) == pytest.approx(400 / 700)
    from builder.search.inner import Search
    assert "added_owners" in Search.SCORING_FIELDS
