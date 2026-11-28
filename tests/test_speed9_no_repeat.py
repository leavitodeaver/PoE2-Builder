"""SPEED9: the no-repeat rule for a supports round's real trials (gems.NO_REPEAT_SWITCH, OFF by default). Pure: no PoB.

After a trial "A -> B" turns out worse, the other moves adding B's family go to the end of the trial order (never
dropped). The recorded cases are SPEED8's current-code screen probes (tests/fixtures/speed9_support_trials.json);
the trial numbers are those of scratch/speed8/rel_rerank.py (research/adaptive-search-data.md, "Offline")."""
import json
from pathlib import Path

import pytest

from builder.search import gems as gems_mod
from builder.search.gems import Gems, defer_lost, no_repeat_on, support_family

_FILE = json.loads((Path(__file__).parent / "fixtures" / "speed9_support_trials.json").read_text(encoding="utf-8"))
TRIALS = {build: rows for build, rows in _FILE.items() if not build.startswith("_")}


def test_the_family_is_the_name_without_its_tier():
    assert support_family("Biting Frost II") == "Biting Frost"
    assert support_family("Biting Frost I") == "Biting Frost"
    assert support_family("Rapid Casting III") == "Rapid Casting"
    assert support_family("Execute IV") == "Execute"
    assert support_family("Spell Cascade") == "Spell Cascade"
    assert support_family("Mana Flare") == "Mana Flare"
    assert support_family("Hit and Run") == "Hit and Run"  # (no tier, an "I" inside a word left alone)


def test_the_switch_is_off_unless_set():
    assert not no_repeat_on({})
    assert not no_repeat_on({"POE2_SEARCH_NO_REPEAT": "0"})
    assert no_repeat_on({"POE2_SEARCH_NO_REPEAT": "1"})


def test_deferring_moves_a_lost_family_last_and_drops_nothing():
    moves = [(2, "Biting Frost II"), (3, "Biting Frost I"), (4, "Mana Flare"), (2, "Biting Frost I"), (3, "Zenith II")]
    out = defer_lost(moves, {"Biting Frost"})
    assert out == [(4, "Mana Flare"), (3, "Zenith II"), (2, "Biting Frost II"), (3, "Biting Frost I"), (2, "Biting Frost I")]
    assert sorted(out) == sorted(moves)
    assert defer_lost(moves, set()) == moves
    assert defer_lost(moves, {"Biting Frost", "Mana Flare", "Zenith"}) == moves  # (all lost: the screen's order)


def walk(rows, rule):
    """The trials in the order the support step would take them: the screen's, or with the rule (defer_lost before
    each trial, a loss on ours adding its family). Returns the rows in trial order."""
    order = [(rank, (a, b), ours) for rank, a, b, ours in sorted(rows)]
    done, lost = [], set()
    while order:
        if rule:
            keyed = defer_lost([(r, b) for r, (_, b), _ in order], lost)
            order = sorted(order, key=lambda x: keyed.index((x[0], x[1][1])))
        row = order.pop(0)
        done.append(row)
        if row[2] < 0:
            lost.add(support_family(row[1][1]))
    return done


@pytest.mark.parametrize("build,screen,rule", [
    ("2b75c", 1, 1), ("2b75d", 3, 3), ("2b75e", 5, 5), ("spark", 7, 2), ("2b75b", 16, 12), ("iceshot", 5, 2)])
def test_the_rule_reproduces_the_offline_trial_numbers(build, screen, rule):
    rows = TRIALS[build]
    best = max(sorted(rows), key=lambda r: r[3])  # (our best; the first by the screen's rank on a tie)
    for use, expected in ((False, screen), (True, rule)):
        order = walk(rows, use)
        assert [r[0] for r in order].index(best[0]) + 1 == expected, (build, use)
        assert sorted(r[0] for r in order) == sorted(r[0] for r in rows)  # (nothing dropped)


def test_the_rule_never_puts_our_best_later_on_these_probes():
    for build, rows in TRIALS.items():
        best = max(sorted(rows), key=lambda r: r[3])
        plain = [r[0] for r in walk(rows, False)].index(best[0])
        ruled = [r[0] for r in walk(rows, True)].index(best[0])
        assert ruled <= plain, build


# ---- the rule inside Gems.supports_round, on a fake build (Spark's shape: the screen's top three add Biting Frost
# from three slots and all lose on our score; Mana Flare, fourth by the screen, gains)

SCREEN = {(2, "Biting Frost II"): 0.48, (3, "Biting Frost II"): 0.47, (4, "Biting Frost II"): 0.46,
          (2, "Biting Frost I"): 0.45, (3, "Mana Flare"): 0.39, (4, "Zenith II"): 0.10}
OURS = {"Biting Frost II": -0.14, "Biting Frost I": -0.20, "Mana Flare": 0.21, "Zenith II": -0.01}
SUPPORTS = ["Rakiata's Flow", "Vilenta's Propulsion", "Zenith I", "Efficiency II", "Execute III"]


class FakeBuild:
    def __init__(self):
        self.score = 1.0
        self.committed: list = []
        self.reverts: dict = {}

    def groups(self):
        gems = [{"name": "Spark", "support": False}] + [{"name": n, "support": True} for n in SUPPORTS]
        return [{"index": 1, "main": True, "label": "", "fromItem": False, "gems": gems}]

    def gem_deltas(self, cases):
        return [(1.0 + SCREEN.get((c["slot"], c["gem"]), -0.5), {}) for c in cases]

    def snapshot(self):
        return {"score": 1.0}

    def restore(self, snap):
        self.score = snap["score"]

    def worse(self, before):
        return self.score < before - 1e-9


class FakeCtx:
    gems: dict = {}


def fake_gems(monkeypatch):
    build = FakeBuild()
    g = object.__new__(Gems)
    g.build, g.ctx = build, FakeCtx()
    g.required_supports, g.shortlist, g.meta_shortlist, g.granted_shortlists = set(), None, None, {}
    g.census, g.failed, g.sweeps, g.swept_cases, g.conditions = {}, {}, 0, 0, None
    names = sorted({gem for _, gem in SCREEN})
    monkeypatch.setattr(g, "candidates", lambda index, groups: list(names), raising=False)
    monkeypatch.setattr(g, "usable", lambda name, stats=None: True, raising=False)
    monkeypatch.setattr(g, "usage_stats", lambda: None, raising=False)
    monkeypatch.setattr(g, "budget_left", lambda: 0.0, raising=False)
    monkeypatch.setattr(g, "affordable", lambda name, freed, left: True, raising=False)
    monkeypatch.setattr(g, "gem_cost", lambda name: 0.0, raising=False)
    monkeypatch.setattr(g, "families", lambda name: set(), raising=False)
    monkeypatch.setattr(g, "donors", lambda groups, index: {}, raising=False)

    def commit(index, names_, group=None, resolve=True):
        added = [n for n in names_ if n not in ["Spark", *SUPPORTS]]
        build.committed.append(tuple(added))
        build.score = 1.0 + (OURS[added[0]] if added else 0.0)

    def take_back(index, names_, group, before, snap):
        build.score = before

    monkeypatch.setattr(g, "commit", commit, raising=False)
    monkeypatch.setattr(g, "take_back", take_back, raising=False)
    return g, build


def test_off_the_round_spends_its_three_trials_on_one_family(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_NO_REPEAT", raising=False)
    g, build = fake_gems(monkeypatch)
    assert g.supports_round(full_sweep=True) is False
    assert build.committed == [("Biting Frost II",)] * 3
    # (the tally counts in both arms; nothing was deferred)
    assert g.census["no_repeat"] == {"trials": 3, "losses": 3, "gains": 0, "first_gain": None, "deferred": 0}


def test_on_the_round_reaches_mana_flare_after_one_biting_frost_loss(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_NO_REPEAT", "1")
    g, build = fake_gems(monkeypatch)
    assert g.supports_round(full_sweep=True) is True
    assert build.committed == [("Biting Frost II",), ("Mana Flare",)]
    assert g.no_repeat == {"trials": 2, "losses": 1, "gains": 1, "first_gain": 2, "deferred": 1}
    assert g.census["no_repeat"] is g.no_repeat


def test_on_a_lost_family_is_deferred_not_dropped_and_forgotten_once_the_score_moves(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_NO_REPEAT", "1")
    monkeypatch.setitem(OURS, "Mana Flare", -0.05)  # (now everything loses)
    g, build = fake_gems(monkeypatch)
    assert g.supports_round(full_sweep=True) is False
    # Biting Frost II loses, then Mana Flare and Zenith II (the other families) before Biting Frost comes back
    assert build.committed == [("Biting Frost II",), ("Mana Flare",), ("Zenith II",)]
    # the next round at the same state: the failed moves aren't retried; Biting Frost's other moves come now (deferred,
    # never dropped: nothing else is left)
    build.committed.clear()
    g.supports_round(full_sweep=True)
    assert build.committed == [("Biting Frost II",), ("Biting Frost II",), ("Biting Frost I",)]
    # once the score has moved past RETRY_MOVE the lost families are forgotten (and `failed` lets every move back)
    build.committed.clear()
    build.score = 1.0 + 2 * gems_mod.RETRY_MOVE
    monkeypatch.setattr(FakeBuild, "gem_deltas", lambda self, cases: [
        (build.score + SCREEN.get((c["slot"], c["gem"]), -0.5), {}) for c in cases])
    base = build.score

    def commit(index, names_, group=None, resolve=True):
        added = [n for n in names_ if n not in ["Spark", *SUPPORTS]]
        build.committed.append(tuple(added))
        build.score = base + OURS[added[0]]

    monkeypatch.setattr(g, "commit", commit, raising=False)
    g.supports_round(full_sweep=True)
    assert build.committed[0] == ("Biting Frost II",)  # (the screen's first again)
    assert g.lost[1][1] == {"Biting Frost": base, "Mana Flare": base, "Zenith": base}
