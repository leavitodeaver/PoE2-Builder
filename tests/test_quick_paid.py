"""(U330 B) A main skill that can't pay for its uses: its supports looked at again for what they cost (quick_turn.paid_supports; OFF by
default). No engine: a skill whose supports bring damage and cost Mana, or turn the whole cost into Life."""

from __future__ import annotations

import math
import types

import pytest

from builder.pob.engine import PobError
from builder.search import coarse_fill, fine_turns, pins, quick_turn, turn_notes
from tests.test_jewel_turns import Time

COST, INCOME = 100.0, {"Mana": 170.0, "Life": 60.0}
# {support: (more damage, how much dearer a use is, whether Life pays)}
WORTH = {"Bloodletting": (1.3, 1.0, True), "Area": (1.25, 1.2, False), "Focus": (1.25, 1.3, False), "Zenith": (1.2, 1.0, False),
         "Echo": (1.1, 1.0, False), "Chill": (1.0, 1.0, False)}
HELD = ["Comet", "Bloodletting", "Area", "Focus"]


class Paying:
    """A stand-in for the build and its gems. The settled build casts as often as it can pay for; a what-if reads each at the
    pace it would pay once the build is short (state.cap_factor), and at the full one before."""

    def __init__(self, time: Time, names: list, worth: dict = WORTH, sockets: int = 3) -> None:
        self.time, self.names, self.worth, self.sockets = time, list(names), worth, sockets
        self.required_supports, self.ctx, self.score, self.stats = set(), None, 0.0, {}
        self.objective = types.SimpleNamespace(score=lambda stats: self.score)
        self.asked: list = []
        self.settled = 0
        self.settle()

    def reads(self, names: list) -> tuple[float, dict, float]:
        """(its damage at the full pace, its costs, the share of its uses it pays for)."""
        held = [self.worth[n] for n in names[1:]]
        cost = COST * math.prod(c for _, c, _ in held)
        pool = "Life" if any(life for *_, life in held) else "Mana"
        costs = {f"{p}PerSecondCost": cost if p == pool else 0.0 for p in INCOME}
        return 1000.0 * math.prod(d for d, *_ in held), costs, min(1.0, INCOME[pool] / cost)

    def settle(self) -> None:
        self.settled += 1
        self.time.at += 1.0
        damage, self.stats, self.mana_cap_scale = self.reads(self.names)
        self.score = math.log(damage * self.mana_cap_scale)

    def gem_deltas(self, rows: list) -> list:
        self.asked.append(rows)
        out = []
        for row in rows:
            names = [n for i, n in enumerate(self.names, 1) if i != row["slot"]] if row.get("remove") else [*self.names, row["gem"]]
            damage, costs, share = self.reads(names)
            out.append((math.log(damage * (share if self.mana_cap_scale < 1.0 else 1.0)), costs))
        return out

    def groups(self) -> list:
        return [{"index": 1, "main": True, "gems": [{"name": n, "support": n in self.worth} for n in self.names]}]

    def snapshot(self) -> tuple:
        return list(self.names), self.score, self.mana_cap_scale, self.stats

    def restore(self, snap: tuple) -> None:
        self.names, self.score, self.mana_cap_scale, self.stats = list(snap[0]), *snap[1:]

    def socket_use(self, group: dict, meta: bool) -> tuple:
        return list(self.names), 1, self.sockets + 1 - len(self.names)

    def _fill_options(self, index: int, names: list, first: int, groups: list) -> list:
        return [c for c in self.worth if c not in names]

    def families(self, name: str) -> set:
        return {name}

    def commit(self, index: int, names: list, group: dict, resolve: bool = True) -> None:
        self.names = list(names)

    def _shorts(self) -> dict:
        return {}


@pytest.fixture
def comet(monkeypatch):
    """A function: the main skill's supports (and what they are worth) -> a search that holds them."""
    time = Time()
    monkeypatch.setattr(quick_turn.clock, "now", time.now)
    monkeypatch.setattr(coarse_fill, "open_sockets", lambda search: [{"index": 1, "kind": "main"}])
    monkeypatch.setattr(coarse_fill, "_role_gems", lambda search: {})
    monkeypatch.setattr(coarse_fill, "_budget", lambda search: (None, 0.0))
    monkeypatch.setattr(coarse_fill, "_price", lambda search, name: 0.0)
    monkeypatch.setattr(coarse_fill, "quick_prior", lambda group, data, name: (0, 0))
    monkeypatch.setattr(coarse_fill, "_blocking", lambda search, shorts: [])
    monkeypatch.setattr(pins, "pinned_in", lambda ctx, group: set())

    def go(names: list, worth: dict = WORTH):
        build = Paying(time, names, worth)
        build.settled = 0
        return types.SimpleNamespace(build=build, gems=build, settle=build.settle,
                                     step=lambda phase, fn, *args: bool(fn(*args)))

    return go


def test_what_it_cannot_pay_for_comes_out_and_the_best_of_the_others_goes_in(comet):
    """Comet for 300 s, POE2T39939: 36% of its casts paid, and nothing looked at its supports again."""
    search, rows = comet(HELD), []
    build = search.build
    before = build.score
    assert build.mana_cap_scale == pytest.approx(60.0 / 156.0)
    assert quick_turn.paid_supports(search, build.time.at + 60.0, rows) == ["Bloodletting"]
    assert build.names == ["Comet", "Area", "Focus", "Zenith"] and build.mana_cap_scale == 1.0
    assert build.score - before == pytest.approx(math.log(1.2 / 1.3 * 156.0 / 60.0))
    assert rows[0][0] == "paid supports: the main skill could pay for 38% of its uses, now 100%: Bloodletting out, Zenith in"
    assert build.settled == 2  # (without it, and with the other in its place)


def test_a_skill_that_pays_for_its_uses_is_asked_nothing(comet):
    search = comet(["Comet", "Area", "Focus", "Zenith"])
    assert quick_turn.unpaid(search) is None and not quick_turn._open(search, "paid supports")
    assert quick_turn.paid_supports(search, search.build.time.at + 60.0, []) == [] and not search.build.asked
    assert quick_turn.unpaid(types.SimpleNamespace(build=object())) is None  # (a build that says nothing of it)


def test_where_every_other_way_is_worse_it_stays_and_is_not_tried_again(comet):
    search = comet(HELD, {**WORTH, "Bloodletting": (9.0, 1.0, True), "Area": (1.25, 1.0, False), "Focus": (1.25, 1.0, False)})
    build = search.build
    before = build.score
    assert quick_turn.paid_supports(search, build.time.at + 60.0, []) == []
    assert build.names == HELD and build.score == before
    asked, settled = len(build.asked), build.settled
    assert quick_turn.unpaid(search) is None
    assert quick_turn.paid_supports(search, build.time.at + 60.0, []) == [] and (len(build.asked), build.settled) == (asked, settled)


def test_the_dear_one_goes_not_the_one_that_lets_it_pay(comet):
    """A Life cost that is worth it stays, and what makes each use dearer than it is worth goes, one after the other."""
    search = comet(HELD, {**WORTH, "Bloodletting": (9.0, 1.0, True)})
    assert quick_turn.paid_supports(search, search.build.time.at + 60.0, []) == ["Focus", "Area"]
    assert set(search.build.names) == {"Comet", "Bloodletting", "Zenith", "Echo"}


def test_a_support_that_was_asked_for_stays(comet, monkeypatch):
    search = comet(HELD)
    search.gems.required_supports = {"Bloodletting"}
    quick_turn.paid_supports(search, search.build.time.at + 60.0, [])
    assert "Bloodletting" in search.build.names
    search = comet(HELD)
    monkeypatch.setattr(pins, "pinned_in", lambda ctx, group: {"Bloodletting"})
    quick_turn.paid_supports(search, search.build.time.at + 60.0, [])
    assert "Bloodletting" in search.build.names


def test_a_skill_that_pays_for_nothing_loses_what_costs_it_most_first(comet, monkeypatch):
    """Held at x0 every what-if reads the same: the costs say which."""
    search = comet(HELD)
    build = search.build
    build.mana_cap_scale, build.score = 0.0, -5.0
    monkeypatch.setattr(build, "gem_deltas", lambda rows: [
        (-5.0, build.reads([n for i, n in enumerate(build.names, 1) if i != r["slot"]] if r.get("remove") else [*build.names, r["gem"]])[1])
        for r in rows])
    tried, commit = [], build.commit
    monkeypatch.setattr(build, "commit", lambda index, names, group, resolve=True: tried.append(set(HELD) - set(names)) or commit(index, names, group))
    quick_turn.paid_supports(search, build.time.at + 60.0, [])
    assert tried[0] == {"Focus"}


def test_it_begins_nothing_after_its_time_and_an_engine_error_costs_nothing(comet, monkeypatch):
    search = comet(HELD)
    assert quick_turn.paid_supports(search, search.build.time.at, []) == [] and not search.build.asked

    def refuses(*args, **kwargs) -> None:
        search.build.names = ["Comet"]
        raise PobError("no such gem")

    monkeypatch.setattr(search.build, "commit", refuses)
    assert quick_turn.paid_supports(search, search.build.time.at + 60.0, []) == [] and search.build.names == HELD


@pytest.mark.parametrize("whole, out", [(0.0, ["Bloodletting"]), (-3.0, [])])
def test_the_finish_does_it_too_and_judges_it_once_all_is_read(comet, monkeypatch, whole, out):
    from builder.search import inner

    monkeypatch.setattr(inner, "kept_stop", lambda search, end, phase, fn, *args: (fn(*args), False))
    search, trace = comet(HELD), []
    build = search.build
    assert quick_turn.last_paid(search, trace) == [] and build.names == HELD  # (the switch is off)
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    follow, trials = object(), object()
    search.follow_uptimes, build.reassume, settle = follow, trials, build.settle

    def settled() -> None:
        settle()
        build.score += whole if search.follow_uptimes is follow else 0.0

    search.settle = settled
    assert quick_turn.last_paid(search, trace) == out
    assert ("Bloodletting" in build.names) is (not out)
    assert (search.follow_uptimes, build.reassume) == (follow, trials)


def test_its_steps_have_a_part_and_words():
    assert fine_turns.part_of("paid supports") == "supports" == turn_notes.QUICK["quick paid supports"]
    assert "paid supports" in quick_turn.AGAIN and "paid supports" in quick_turn.FILL
