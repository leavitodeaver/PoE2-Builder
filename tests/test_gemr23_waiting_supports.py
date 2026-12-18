"""GEMR23 (GEMR22's FOR SYNERGY; THE USER's complements rule, memory skill-synergy-complements): a support that waits for
a feeder (Calculated Traps / Planned Fuse wait for a Detonator) scores x0 in the supports step, so a main the SEARCH
picked never got one. finalize now tries such a support TOGETHER with its best feeder (inner.Search.waiting_support_finish)
and keeps the pair only if the build scores above where it started. Pure: stand-ins, no PoB engine."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import complements, inner

KNOWN = {
    "Fire Trap": {"name": "Fire Trap", "support": False, "skillTypes": ["Trap", "Spell"], "description": ""},
    "Calculated Traps": {"name": "Calculated Traps", "support": True, "skillTypes": [],
                         "description": "Traps can only be detonated by detonators", "grantedEffectId": "ct"},
    "Fire Mastery": {"name": "Fire Mastery", "support": True, "skillTypes": [], "description": "more fire",
                     "grantedEffectId": "fm"},
    "Detonate": {"name": "Detonate", "support": False, "skillTypes": ["Detonator"], "description": ""},
}


class FakeBuild:
    def __init__(self, groups):
        self._groups = groups
        self.score, self.stats, self.charge_flow = 10.0, {}, {}
        self.objective = SimpleNamespace(dps=lambda stats: self.score)

    def groups(self):
        return [dict(g, gems=[dict(x) for x in g["gems"]]) for g in self._groups]

    def snapshot(self):
        return {"groups": self.groups(), "score": self.score}

    def restore(self, snap):
        self._groups, self.score = [dict(g) for g in snap["groups"]], snap["score"]


def _search(monkeypatch, *, held=("Fire Trap",), offered=("Calculated Traps", "Fire Mastery"), others=(),
            feeder_score=None):
    monkeypatch.setattr(complements, "effect_stat_ids", lambda e: frozenset(
        {"support_planned_trap_cannot_be_triggered_by_enemies"} if e == "ct" else ()))
    groups = [{"index": 1, "main": True, "label": "", "fromItem": False,
               "gems": [{"name": n, "support": KNOWN[n]["support"]} for n in held]}]
    groups += [{"index": 2 + i, "main": False, "label": "", "fromItem": False,
                "gems": [{"name": n, "support": False}]} for i, n in enumerate(others)]
    build = FakeBuild(groups)

    def commit(index, names, group=None):
        for g in build._groups:
            if g["index"] == index:
                g["gems"] = [{"name": n, "support": KNOWN[n]["support"]} for n in names]
        build.score = 0.0  # (the support alone: x0, no feeder yet)

    gems = SimpleNamespace(
        supports_group=lambda groups, meta: next(g for g in groups if g["main"]),
        candidates=lambda index, groups: list(offered), usage_stats=lambda: {}, usable=lambda n, s=None: True,
        required_supports=set(), weakest_slot=lambda index, slots: slots[-1], families=lambda n: {n},
        gem_cost=lambda n: 0.0, affordable=lambda n, freed, left: True, budget_left=lambda: 1.0,
        with_move=inner.Gems.with_move, commit=commit)
    ctx = SimpleNamespace(any_gems=KNOWN, gems=KNOWN, request=SimpleNamespace(main_skill=None))
    search = SimpleNamespace(build=build, gems=gems, ctx=ctx)

    def side(self, deadline):
        if feeder_score is not None:
            build._groups.append({"index": 9, "main": False, "label": inner.COMPLEMENT_LABEL, "fromItem": False,
                                  "gems": [{"name": "Detonate", "support": False}]})
            build.score = feeder_score
        self.complement_rows = [{"name": "Detonate", "ranked_dps": feeder_score}]
        return feeder_score is not None

    monkeypatch.setattr(inner.Search, "_side_press_trials", side)
    monkeypatch.setattr(inner.Search, "starved_persistent", lambda self, states, deadline: {})
    import builder.search.pins as pins
    monkeypatch.setattr(pins, "pinned_in", lambda ctx, group: set())
    return search, build


def test_a_waiting_support_is_found_with_no_main_named(monkeypatch):
    search, _ = _search(monkeypatch)
    found = inner.Search.waiting_supports(search)
    assert [n for n, _ in found] == ["Calculated Traps"] and "Detonation" in found[0][1]


def test_not_waiting_when_the_build_already_has_a_detonator(monkeypatch):
    search, _ = _search(monkeypatch, others=("Detonate",))
    assert inner.Search.waiting_supports(search) == []


def test_the_pair_is_kept_when_it_beats_the_build_as_it_was(monkeypatch):
    search, build = _search(monkeypatch, feeder_score=12.5)
    assert inner.Search.waiting_support_finish(search, inner.clock.now() + 60) is True
    names = [[x["name"] for x in g["gems"]] for g in build.groups()]
    assert names == [["Fire Trap", "Calculated Traps"], ["Detonate"]] and build.score == 12.5
    row = search.waiting_rows[0]
    assert row["feeders"] == ["Detonate"] and row["start_score"] == 10.0 and row["states"] == ["Detonation"]


@pytest.mark.parametrize("feeder_score", [None, 9.0, 10.0])
def test_everything_goes_back_when_no_feeder_or_the_pair_loses(monkeypatch, feeder_score):
    search, build = _search(monkeypatch, feeder_score=feeder_score)
    assert inner.Search.waiting_support_finish(search, inner.clock.now() + 60) is False
    assert [[x["name"] for x in g["gems"]] for g in build.groups()] == [["Fire Trap"]] and build.score == 10.0


def test_the_switch_turns_it_off(monkeypatch):
    search, build = _search(monkeypatch, feeder_score=12.5)
    monkeypatch.setattr(inner, "WAITING_SUPPORTS", False)
    assert inner.Search.waiting_support_finish(search, inner.clock.now() + 60) is False and build.score == 10.0


def test_a_full_main_group_puts_it_in_the_weakest_replaceable_slot(monkeypatch):
    full = ("Fire Trap", "Fire Mastery", "Fire Mastery", "Fire Mastery", "Fire Mastery", "Fire Mastery")
    monkeypatch.setattr(inner, "SUPPORT_SLOTS", 5)
    search, build = _search(monkeypatch, held=full, feeder_score=12.5)
    assert inner.Search.waiting_support_finish(search, inner.clock.now() + 60) is True
    assert search.waiting_rows[0]["slot"] == 6 and build.groups()[0]["gems"][5]["name"] == "Calculated Traps"


def test_a_cancel_mid_trial_puts_the_build_back_before_it_goes_up(monkeypatch):
    """(GEMR24, AUDIT104 A67-419) a Cancelled in the feeder trials leaves no starved support in the main group."""
    from builder.pob.pool import Cancelled
    search, build = _search(monkeypatch, feeder_score=12.5)

    def cancelled(self, deadline):
        raise Cancelled("stop")

    monkeypatch.setattr(inner.Search, "_side_press_trials", cancelled)
    with pytest.raises(Cancelled):
        inner.Search.waiting_support_finish(search, inner.clock.now() + 60)
    assert [[x["name"] for x in g["gems"]] for g in build.groups()] == [["Fire Trap"]] and build.score == 10.0
