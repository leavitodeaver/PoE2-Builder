"""SEARCH65 (SEARCHB22's find via the manager 6 Dec 03:26; POE2T12909 / 12910 rounds 3-4): after a settle, re-equipping
the item ALREADY in Flask 1 scored -0.02593 below the build's settled score, so the gear step couldn't see a change worth
under ~2.6%. An item what-if a model reads gets a real trial (Build._rescore_model_items / _rescore_close_calls); it
re-applied the assumptions only and then put the old score back by hand, leaving the engine and models in that state.
Now a trial settles as the build was settled and the build's snapshot comes back if the score moved. Pure: a stand-in
engine whose assumptions-only re-apply lands OFFSET under its full settle. No PoB."""
from types import SimpleNamespace

from builder.search import models, state

OFFSET = 0.02593
VALUE = {"Ultimate Life Flask": 1.0, "Blood of the Warrior": 0.99, "Opportunity": 1.01}


class _Engine:
    def __init__(self):
        self.item, self.m = "Ultimate Life Flask", 0.0

    def stats(self):
        return {"V": VALUE[self.item] + self.m}


def _build(monkeypatch, settle_on=True):
    monkeypatch.setattr(state, "ITEM_TRIAL_SETTLE", settle_on)
    monkeypatch.setattr(models, "item_read_by_models", lambda raw, texts: True)
    engine = _Engine()
    b = state.Build.__new__(state.Build)
    b.objective = SimpleNamespace(prepare=lambda s: s, score=lambda s: s["V"], fields=["V"])
    b.recovery_sources, b.extra_stats, b.boss_stats, b.equipped = {}, {}, {}, {}
    b.rescored, b.item_rescore_restores, b.commits = 0, 0, 0
    b.snapshot_state = (lambda: None, lambda saved: None)

    def call(method, **kw):
        if method == "equipped":
            return {"slots": {"Flask 1": engine.item}}
        if method == "equip":
            engine.item = kw["raw"]
            return {}
        if method == "stats":
            return engine.stats()
        raise AssertionError(method)

    def refresh():
        b.stats = engine.stats()
        b.score = b.objective.score(b.stats)
        return b.score

    def gem_settle():  # (Search.settle: conditions, assumptions, uptime weights: lands where the build was settled)
        engine.m = 0.0

    def reassume():  # (Assumptions.apply alone: without the conditions / weights it lands OFFSET under)
        engine.m = -OFFSET

    def snapshot():
        return {"item": engine.item, "m": engine.m, "score": b.score}

    def restore(snap):
        engine.item, engine.m = snap["item"], snap["m"]
        refresh()

    b.call, b.refresh, b.gem_settle, b.reassume, b.snapshot, b.restore = call, refresh, gem_settle, reassume, snapshot, restore
    b._build_texts = lambda: []
    refresh()  # (the settled build: Ultimate Life Flask, its full settle)
    return b, engine


def _whatif(engine, item):
    """A plain what-if: the engine's current state with `item` in the slot (PoB's itemDeltas), the build untouched."""
    kept = engine.item
    engine.item = item
    try:
        return engine.stats()["V"]
    finally:
        engine.item = kept


def test_re_equipping_the_current_item_scores_exactly_the_settled_score(monkeypatch):
    b, engine = _build(monkeypatch)
    settled = b.score
    cases = [{"slot": "Flask 1", "raw": "Ultimate Life Flask"}, {"slot": "Flask 1", "raw": "Blood of the Warrior"}]
    scored = b._rescore_model_items(cases, [(0.0, {}), (0.0, {})])
    assert scored[0][0] == settled  # (the real trial of the current item: exactly the settled score)
    assert scored[1][0] == settled - 0.01  # (another item: only its own difference)
    assert b.score == settled and engine.item == "Ultimate Life Flask"
    # every later plain what-if reads the settled state (rounds 3-4 of POE2T12909: -0.02593 before the fix)
    assert _whatif(engine, "Ultimate Life Flask") == settled
    assert _whatif(engine, "Opportunity") == settled + 0.01


def test_with_the_switch_off_the_state_still_comes_back_for_later_what_ifs(monkeypatch):
    b, engine = _build(monkeypatch, settle_on=False)
    settled = b.score
    scored = b._rescore_model_items([{"slot": "Flask 1", "raw": "Ultimate Life Flask"}], [(0.0, {})])
    assert abs(scored[0][0] - (settled - OFFSET)) < 1e-12  # (the old assumptions-only trial reading)
    assert b.item_rescore_restores == 1  # (its after-trial re-apply moved the score: the snapshot came back)
    assert _whatif(engine, "Ultimate Life Flask") == settled and b.score == settled


def test_a_real_trial_reads_the_tried_items_own_factor(monkeypatch):
    """(MISSING13, U232) The slot still holds the option it replaces during the trial: its factor is not the tried item's."""
    from builder.search.alloys import ALLOY_FIELD

    b, engine = _build(monkeypatch)
    added = type(b).added_stats
    monkeypatch.setattr(type(b), "added_stats", lambda self: {**added(self), ALLOY_FIELD: 1.25})
    read = []
    prepare = b.objective.prepare
    monkeypatch.setattr(b.objective, "prepare", lambda stats: read.append(stats.get(ALLOY_FIELD)) or prepare(stats), raising=False)
    b._rescore_model_items([{"slot": "Flask 1", "raw": "Opportunity", "extra": {ALLOY_FIELD: 1.0}},
                            {"slot": "Flask 1", "raw": "Opportunity"}], [(0.0, {}), (0.0, {})])
    assert read[0] == 1.0 and 1.25 in read[1:]  # (no factor on the case: the build's own stays)


def test_a_settle_that_lands_where_it_was_needs_no_restore(monkeypatch):
    b, engine = _build(monkeypatch)
    b._rescore_model_items([{"slot": "Flask 1", "raw": "Opportunity"}], [(0.0, {})])
    assert b.item_rescore_restores == 0 and engine.m == 0.0


def test_the_trials_put_the_old_item_back_even_when_a_settle_raises(monkeypatch):
    b, engine = _build(monkeypatch)

    def boom():
        raise RuntimeError("cut")

    calls = []
    b.gem_settle = lambda: calls.append(1) or (boom() if len(calls) == 1 else None)
    try:
        b._rescore_model_items([{"slot": "Flask 1", "raw": "Opportunity"}], [(0.0, {})])
    except RuntimeError:
        pass
    assert engine.item == "Ultimate Life Flask"
