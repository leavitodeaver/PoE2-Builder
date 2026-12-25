"""AUDIT112's A67-638 to A67-643 on searchb-s51: a group that leads the main support steps is counted and ranked as the side group it is, the
request's supports stay on the main skill, points a guard left open are weighed, and a run's starting build stays the build that was pasted.
Pure: stand-ins, no PoB."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from builder import clock
from builder.search import gems as gems_mod
from builder.search import inner, last_look, missing6
from builder.search.gems import Gems

ASKED = "Feeding Frenzy I"


class Two:
    """Two groups: Skeletal Cleric (the main one, no damage) and one that deals it all. A support's worth is in `real`; the what-ifs say
    `screen`; a group's own damage (what only a model counts) is 1000 x (1 + `own`) of its supports."""

    def __init__(self, cleric=(), other=("Ice Shot",), supports=(), real=None, screen=None, own=None, lead=True):
        self.names = {1: ["Skeletal Cleric", *cleric], 2: [*other, *supports]}
        self.actives = {1: 1, 2: len(other)}
        self.real, self.screen, self.own, self.lead = real or {}, screen or {}, own or {}, lead
        self.base, self.reverts, self.stats_read, self.ticked = 1.0, {}, 0, False
        self.objective = SimpleNamespace(full=True, entry_scales={}, press_scales={}, on_death=set(), added_owners={}, added_report=dict, busy=None,
                                         dps=lambda stats: 100.0 * self.score)
        self._gem_trial = False
        self.score = self.read()

    @property
    def stats(self):
        return {"SkillDPS": [{"name": self.names[2 if self.lead else 1][0], "dps": 1000.0, "count": 1}]}

    def read(self):
        held = [n for i in (1, 2) for n in self.names[i][self.actives[i]:]]
        return self.base + sum(self.real.get(n, 0.0) for n in held) - (0.5 if ASKED in held and "Clash" in held else 0.0)

    def groups(self):
        return [{"index": i, "main": i == 1, "enabled": True, "label": "", "fromItem": False, "fullDPS": True,
                 "skills": [{"name": n} for n in self.names[i][:self.actives[i]]],
                 "gems": [{"name": n, "support": at >= self.actives[i], "enabled": True, "level": 1, "quality": 0}
                          for at, n in enumerate(self.names[i])]} for i in (1, 2)]

    def gem_deltas(self, cases, skip_ehp=True):
        return [(self.score + self.screen.get(c.get("gem"), 0.0), {}) for c in cases]

    def call(self, what, **kw):
        if what == "setGroup":
            return {}
        if what == "supportCandidates":
            return {"names": list(self.real)}
        assert what == "gemDeltas" and kw["fullDPS"], what
        out = []
        for case in kw["cases"]:
            names = list(self.names[case["group"]])
            names[case["slot"] - 1:case["slot"]] = [case["gem"]]
            whole = 1000.0 * (1 + sum(self.own.get(n, 0.0) for n in names))
            out.append({"SkillDPS": [{"name": names[0], "dps": whole, "count": 1}]})
        return {"results": out}

    def snapshot(self):
        return {"names": {i: list(n) for i, n in self.names.items()}, "score": self.score}

    def restore(self, snap):
        self.names, self.score = {i: list(n) for i, n in snap["names"].items()}, snap["score"]

    def worse(self, before):
        return self.score < before - 1e-9


@pytest.fixture(autouse=True)
def plain(monkeypatch):
    from builder.search import objective, pins

    monkeypatch.setattr(objective, "busy_back", lambda objective, entry: 0.0)
    monkeypatch.setattr(objective, "pooled_dot_change", lambda objective, stats, entry: 0.0)
    monkeypatch.setattr(pins, "pinned_in", lambda ctx, group: set())
    monkeypatch.setattr(gems_mod, "PAIR_SEED", False)
    for name in ("POE2_SEARCH_SUPPORT_LEAD", "POE2_SEARCH_NO_REPEAT", gems_mod.SCOUT_REAL_SWITCH, gems_mod.SUPPORT_STRICT_SWITCH):
        monkeypatch.delenv(name, raising=False)


def the_gems(monkeypatch, build, options):
    g = object.__new__(Gems)
    g.build, g.ctx = build, SimpleNamespace(gems={}, all_gems={}, level=90, allowed_gem=lambda name: True)
    g.required_supports, g.shortlist, g.meta_shortlist, g.granted_shortlists = {ASKED}, None, None, {}
    g.census, g.failed, g.sweeps, g.swept_cases, g.conditions, g.swept_ranking, g.rebuilt = {}, {}, 0, 0, None, [], False
    g.fill_log, g.checkpoint, g.resolve = {}, None, None
    for name, fn in {"candidates": lambda index, groups: [n for n in options if n not in build.names[index]], "usable": lambda name, stats=None: True,
                     "usage_stats": lambda: None, "budget_left": lambda: 0.0, "affordable": lambda name, freed, left: True,
                     "gem_cost": lambda name: 0.0, "families": lambda name: {name}, "_spirit_short": lambda: False, "_shorts": dict,
                     "_role_gems": dict, "_reservation_adders": lambda group, names: set(), "discover": lambda *a, **k: [],
                     "energy_trials": lambda *a, **k: [], "settable_group": lambda group: True}.items():
        monkeypatch.setattr(g, name, fn, raising=False)
    monkeypatch.setattr(g, "_fill_options", lambda index, names, first, groups: [n for n in options if n not in names], raising=False)

    def commit(index, names, group=None, resolve=True):
        build.names[index] = list(names)
        build.score = build.read()

    monkeypatch.setattr(g, "commit", commit, raising=False)
    monkeypatch.setattr(g, "take_back", lambda index, names, group, before, snap: build.restore(snap), raising=False)
    return g


def test_the_requests_support_stays_when_another_group_leads(monkeypatch):
    """(A67-638) The main group filled as a side one: a set without the support scores higher, and the support stays all the same."""
    build = Two(cleric=[ASKED], real={ASKED: 0.1, "Clash": 0.3, "Plain": 0.05}, screen={"Clash": 0.3, "Plain": 0.05})
    g = the_gems(monkeypatch, build, ["Clash", "Plain"])
    assert g.supports_group(build.groups(), False)["index"] == 2
    g._fill_without_each(1, True, {"dropped": {}}, float("inf"))
    assert ASKED in build.names[1]
    g.required_supports = set()  # (not asked for: the better set goes in, so the case above does bite)
    assert g._fill_without_each(1, True, {"dropped": {}}, float("inf")) and ASKED not in build.names[1]


def test_the_requests_support_is_no_donor(monkeypatch):
    """(A67-638) A support only one skill may hold doesn't move from the main skill to the one that leads when the request asks for it."""
    build = Two(cleric=[ASKED, "Dialla's Desire"], real={ASKED: 0.1, "Dialla's Desire": 0.1})
    g = the_gems(monkeypatch, build, [])
    monkeypatch.setattr(g, "used_supports", lambda groups, index: {ASKED, "Dialla's Desire"}, raising=False)
    assert set(g.donors(build.groups(), 2)) == {"Dialla's Desire"}
    g.required_supports = set()
    assert set(g.donors(build.groups(), 2)) == {ASKED, "Dialla's Desire"}


def test_a_trigger_group_that_leads_counts_its_spell_as_a_socket(monkeypatch):
    """(A67-640) Cast on Critical with Comet: four supports beside the spell, as when it is filled as a side group, not five."""
    names = ["A", "B", "C", "D", "E", "F"]
    build = Two(other=("Cast on Critical", "Comet"), real=dict.fromkeys(names, 0.1), screen=dict.fromkeys(names, 0.1))
    g = the_gems(monkeypatch, build, names)
    leader = g.supports_group(build.groups(), False)
    assert leader["index"] == 2 and g.socket_use(leader, False)[2] == g.socket_use(leader, True)[2] == 4
    assert g.first_fill(float("inf")) and len(build.names[2]) == 6
    assert g._fill_sockets(2, False, "main", {"tried": {}, "spirit": [], "cut": False, "untried": []}, float("inf")) is False
    for _ in range(4):
        g.supports_round(full_sweep=True)
    assert len(build.names[2]) == 6  # (the trigger, its spell and four supports)
    g.hold_main = True
    assert g.socket_use(g.supports_group(build.groups(), False), False)[2] == 5  # (the main group: as before)


@pytest.fixture
def counted(monkeypatch):
    """60 supports of a skill whose damage only a model counts: the what-ifs see nothing in any of them, two of them are good."""
    names = [f"Support {i:02}" for i in range(60)]
    good = {"Support 37": 0.4, "Support 52": 0.2}
    build = Two(real=good, own=good)
    monkeypatch.setattr(missing6, "own_damage", lambda b, group: {"skills": {"Ice Shot"}, "cooldown": False} if group["index"] == 2 else None)
    return the_gems(monkeypatch, build, names), build


def test_the_leader_is_ranked_by_the_damage_a_model_counts(counted):
    """(A67-641) As a side group it found both good ones; as the leader none: the same trials, ranked by nothing."""
    g, build = counted
    assert g.supports_group(build.groups(), False)["index"] == 2
    assert g.supports_round(full_sweep=True) and build.names[2] == ["Ice Shot", "Support 37"]
    assert g._fill_sockets(2, False, "main", {"tried": {}, "spirit": [], "cut": False, "untried": []}, float("inf"))
    assert build.names[2] == ["Ice Shot", "Support 37", "Support 52"]


def test_the_first_fill_compares_its_batches_with_the_group_as_it_stands(monkeypatch):
    """(A67-642) Two batches, most of the first one's supports good: each used to be measured against its own middle support."""
    names = [f"Support {i:02}" for i in range(12)]
    worth = {n: 0.10 + 0.01 * i for i, n in enumerate(names[:6])} | {names[6]: 0.05}  # (the second batch: one that helps a little, five that don't)
    build = Two(real=worth, own=worth)
    monkeypatch.setattr(missing6, "own_damage", lambda b, group: {"skills": {"Ice Shot"}, "cooldown": False})
    monkeypatch.setattr(gems_mod, "FIRST_FILL_PIECE", 6)
    g = the_gems(monkeypatch, build, names)
    assert g.first_fill(float("inf")) and set(build.names[2][1:]) == set(names[1:6])  # (the best five, all of the first batch)
    cases = [{"group": 2, "slot": 7, "gem": n} for n in names[6:8]]
    whole = 1000.0 * (1 + sum(worth[n] for n in names[1:6]))
    assert g.own_rises(build.groups()[1], cases, standing=True) == pytest.approx([50.0 / whole, 0.0])


# Points left open on purpose (A67-639) ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("undone, spent", [(True, 0), (False, 10)])
def test_points_a_guard_left_open_are_only_spent_when_the_weighed_build_gains(monkeypatch, undone, spent):
    """(POE2T21029: a fill that read well and weighed as 0 DPS) After an undone tree pass the last look's fill is weighed too."""
    tree = SimpleNamespace(good=0, points_left=lambda: 10 - tree.good, quick_cut=False, quick_rate=None, weakest_branches=list)

    def fill(end, rank=40):
        tree.good = 10
        build.score += 1.0

    def weigh():
        weighed.append(tree.good)
        build.score = 5.0 - 100.0 * tree.good

    weighed = []
    tree.quick_fill = fill
    build = SimpleNamespace(score=5.0, stop_at=None, stopped=False, evals=0, phase="", snapshot=lambda: {"good": tree.good, "score": build.score},
                            objective=SimpleNamespace(deficits=lambda stats: []), stats={})
    build.restore = lambda snap: (setattr(tree, "good", snap["good"]), setattr(build, "score", snap["score"]))
    search = SimpleNamespace(build=build, tree=tree, tree_pass_undone=undone, weigh_uptimes=weigh, timing={}, overrun={}, deadline=None, task_steps=0)
    search.step = lambda phase, fn, *args: inner.Search.step(search, phase, fn, *args)
    monkeypatch.setattr(last_look, "dead_passives", lambda search, end: False)
    inner.last_look_step(search, "passives", SimpleNamespace(before=lambda owe: clock.now()), 0, [])
    assert tree.good == spent and bool(weighed) is undone


def test_a_round_after_an_undone_pass_is_judged_weighed():
    from tests.test_searchb50_last_look import a_search

    search = a_search()
    search.tree_pass_undone, marks = True, []
    search.weigh_uptimes = lambda: marks.append(search.build.score)
    assert last_look.dead_passives(search, clock.now() + 60) and len(marks) == 2  # (before the round, and before it is judged)


# A run's starting build (A67-643) ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("score_only", [True, False])
def test_a_starting_build_is_read_as_it_was_pasted(monkeypatch, score_only):
    class Reached(Exception):
        pass

    def rest(*a, **k):
        raise Reached()

    changed = []
    search = MagicMock()
    search.build = MagicMock(score=1.0, evals=0, stop_at=None, stats={}, **{"snapshot.return_value": {"score": 1.0}})
    search.build.objective.deficits.return_value = []
    search.ctx.request.focus = None
    search.set_rule_changes = []
    for name in ("step", "weapon_set_rules", "include_granted", "final_choices", "press_round", "spend_ascendancy", "feeder_round"):
        getattr(search, name).return_value = False
    search.gems.refresh_infused.return_value = False
    search.complement_finish_row = search.starved_row = None
    search.parry_gear_rows = search.waiting_rows = []
    monkeypatch.setattr(inner, "Search", lambda *a, **k: search)
    monkeypatch.setattr(inner, "use_cpu_clock", lambda *a: None)
    monkeypatch.setattr(inner, "tree_spend_first", lambda *a: False)
    monkeypatch.setattr(inner, "final_charges", lambda s: 0)
    monkeypatch.setattr(inner, "finish_to_rest", rest)
    for name in ("quick_fill_round", "polish_finished", "light_supports", "charm_feed_step", "charm_advice_step"):
        monkeypatch.setattr(inner, name, lambda *a, **k: None)
    new = {"bare_gear_round": 0.0, "bare_supports_round": False, "finish_relevel": None, "last_look_step": None}
    for name, answer in new.items():
        monkeypatch.setattr(inner, name, lambda *a, name=name, answer=answer, **k: changed.append(name) or answer)
    with pytest.raises(Reached):
        inner.finalize_task(None, None, {}, {}, {}, 0.0, **({"score_only": True} if score_only else {}))
    assert set(changed) == (set() if score_only else set(new)), "each would make it another build than the one that was pasted"
    for name in ("spend_ascendancy", "feeder_round"):  # (A67-655)
        assert getattr(search, name).called is not score_only, name
