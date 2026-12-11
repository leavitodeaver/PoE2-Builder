"""(SEARCH71; COV80 bt6 (aa)) An over-budget build gives back its priced supports first: Gems.budget_guard."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gems as gems_mod
from builder.search.gems import Gems

PRICES = {"Doedre's Undoing": 0.017, "Impending Doom": 0.5, "Concentrated Area": 0.0}
VALUE = {"Doedre's Undoing": 0.3, "Impending Doom": 0.1, "Concentrated Area": 0.2}


def make(gear=39.497, budget=40.0, required=()):
    groups = [{"index": 1, "main": True, "gems": [{"name": "Killing Palm", "support": False},
                                                   {"name": "Concentrated Area", "support": True}]},
              {"index": 2, "main": False, "gems": [{"name": "Elemental Weakness", "support": False},
                                                    {"name": "Doedre's Undoing", "support": True},
                                                    {"name": "Impending Doom", "support": True}]}]
    state = {"groups": groups}

    def score():
        return 10.0 + sum(VALUE.get(g["name"], 0) for grp in state["groups"] for g in grp["gems"] if g["support"])

    class FakeBuild:
        score = property(lambda self: score())

        def groups(self):
            return state["groups"]

        def spent(self):
            return gear + sum(PRICES.get(g["name"], 0) for grp in state["groups"] for g in grp["gems"] if g["support"])

        def snapshot(self):
            return [dict(g, gems=list(g["gems"])) for g in state["groups"]]

        def restore(self, snap):
            state.update(groups=snap)

    build = FakeBuild()

    def commit(index, names, group=None):
        state["groups"] = [dict(g, gems=[x for x in g["gems"] if x["name"] in names]) if g["index"] == index else g
                           for g in state["groups"]]

    g = SimpleNamespace(build=build, ctx=SimpleNamespace(budget=budget), required_supports=set(required),
                        gem_cost=lambda n: PRICES.get(n, 0.0), commit=commit)
    return g, state


def test_the_cheapest_loss_that_covers_the_overrun_goes():
    g, state = make()
    notes = Gems.budget_guard(g)
    held = {x["name"] for grp in state["groups"] for x in grp["gems"]}
    assert "Impending Doom" not in held and "Doedre's Undoing" in held  # (both cover 0.014; Impending Doom costs less)
    assert len(notes) == 1 and "Impending Doom" in notes[0]


def test_within_budget_nothing_moves_and_the_switch():
    g, state = make(gear=39.0)
    assert Gems.budget_guard(g) == []
    g, state = make()
    gems_mod.BUDGET_GUARD = False
    try:
        assert Gems.budget_guard(g) == []
    finally:
        gems_mod.BUDGET_GUARD = True


def test_a_gear_overrun_is_said():
    g, state = make(gear=41.0)
    notes = Gems.budget_guard(g)
    assert notes[-1].startswith("WARNING") and "gear" in notes[-1]


def test_a_dead_support_row_carries_the_checklists_fields():
    """(POE2T16947: report.checklist's KeyError 'dps_without' on SEARCH70's dead-support row ended a whole gate)"""
    from builder.report.checklist import checklist

    build = SimpleNamespace(groups=lambda: [{"index": 1, "gems": [{"name": "Ice Nova"}, {"name": "Living Lightning II"}]}],
                            stats={}, objective=SimpleNamespace(dps=lambda stats: 500.0))
    g = SimpleNamespace(build=build, fill_log={(1, ("Ice Nova", "Living Lightning II")): {
        "dead": {"Living Lightning II": {"replaced": [], "tried": {"Bleed I": -0.01}}}}})
    rows = Gems.dead_support_rows(g)
    assert rows and all(k in rows[0] for k in ("dps_with", "dps_without", "change", "confidence"))
    checklist({"play_guide": rows, "assumptions": [], "blind_spots": []})
