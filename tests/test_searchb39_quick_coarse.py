"""SEARCHB39: the QUICK coarse pass (THE USER, 19 Dec: "the fine pass is what really matters, so figure out a way to
shorten the coarse pass to just slot something beneficial in. use the skill tags to filter what supports might net high
damage, fill equipment slots with rares that aren't likely to be expensive"). Pure: stand-ins, no PoB."""
from __future__ import annotations

import types

import pytest

from builder.search import coarse_fill, inner

DATA = {
    "Main": {"skillTypes": ["Attack", "Melee"], "description": "A melee attack."},
    "Side": {"skillTypes": ["Spell"], "description": "A curse spell."},
    "Big": {"description": "Supports attacks, causing them to deal much more damage."},
    "Crit": {"description": "Supports any skill that hits, granting critical hit chance."},
    "Flask": {"description": "Supports any skill, causing kills to grant flask charges."},
    "Plain": {"description": "Supports any skill."},
    "Curse": {"description": "Supports curse skills, making the curse stronger."},
    "Twin": {"description": "Supports attacks to deal more damage."},
}


class Build:
    def __init__(self):
        self.score = 1.0
        self.gems = {1: ["Main"], 2: ["Side"]}
        self.equipped = {"Helmet": None, "Gloves": types.SimpleNamespace(name="Kept", raw="kept", price=0.0)}
        self.locked_slots = set()
        self.stats = {}
        self.limit = 0.0  # (a game-limit shortfall the test sets)
        self.values = {"Big": 0.5, "Crit": 0.3, "Twin": 0.4, "Flask": -0.2, "Plain": 0.0}
        self.deltas_asked: list[list[str]] = []
        self.objective = types.SimpleNamespace(score=lambda stats: self.score,
                                               deficits=lambda stats: [("Mana", self.limit, None)] if self.limit else [])

    def groups(self):
        return [{"index": i, "enabled": True, "main": i == 1, "fullDPS": True,
                 "gems": [{"name": n, "support": k > 0} for k, n in enumerate(names)]} for i, names in self.gems.items()]

    def snapshot(self):
        return {"gems": {k: list(v) for k, v in self.gems.items()}, "score": self.score, "equipped": dict(self.equipped)}

    def restore(self, snap):
        self.gems = {k: list(v) for k, v in snap["gems"].items()}
        self.score, self.equipped = snap["score"], dict(snap["equipped"])

    def gem_deltas(self, cases):
        self.deltas_asked.append([c["gem"] for c in cases])
        return [(self.score + self.values.get(c["gem"], 0.0), {}) for c in cases]

    def spent(self):
        return sum(float(getattr(i, "price", 0.0) or 0.0) for i in self.equipped.values() if i is not None)


class Gems:
    def __init__(self, build, search):
        self.build, self.search = build, search
        self.ctx = types.SimpleNamespace(budget=10.0, gem_price=lambda name: (0.0,), all_gems=DATA, gems={})
        self.commits: list[tuple] = []

    def fill_targets(self, side=None):
        return [(False, None, "main"), (True, 2, "side")]

    def supports_group(self, groups, meta, index):
        want = 1 if index is None else index
        return next((g for g in groups if g["index"] == want), None)

    def socket_use(self, group, meta):
        names = [g["name"] for g in group["gems"]]
        return names, 1, max(0, 3 - (len(names) - 1))

    def _fill_options(self, index, names, first, groups):
        return [c for c in ("Plain", "Flask", "Crit", "Big", "Twin", "Curse") if c not in names]

    def families(self, name):
        return {"more"} if name in ("Big", "Twin") else {name}

    def _role_gems(self):
        return DATA

    def light_role(self, group):
        return "buff"

    def _shorts(self):
        return {"Mana": self.build.limit} if self.build.limit else {}

    def commit(self, index, names, group=None, resolve=True):
        self.commits.append((index, tuple(names), resolve))
        self.build.gems[index] = list(names)
        hook = getattr(self.search, "on_commit", None)
        if hook:
            hook(index, names)


class Gear:
    def __init__(self, build):
        self.build = build
        self.left_caps = None
        self.caps_seen: list[dict] = []
        self.rares: dict = {}
        self.slots = ["Helmet", "Gloves"]
        self.bare = 0
        self.lam = 0.0

    def white_slots(self):
        return []

    def build_rare(self, slot, deadline):
        self.caps_seen.append(dict(self.left_caps or {}))
        return types.SimpleNamespace(name=f"Rare {slot}", raw=f"rare {slot}", price=1.0)

    def deltas(self, slot, raws):
        return [(self.build.score + 0.2, {})]

    def adjusted(self, score, option):
        return score

    def put(self, slot, option):
        self.build.equipped[slot] = option
        return self.build.score

    def bare_fill(self, reweigh=None, short=False):
        self.bare += 1


class Search:
    def __init__(self):
        self.build = Build()
        self.gems = Gems(self.build, self)
        self.gear = Gear(self.build)
        self.tree = types.SimpleNamespace(points_left=lambda: 7, grow=self._never)
        self.settles = 0
        self.never: list[str] = []
        self.ctx = types.SimpleNamespace()

    def _never(self, *a, **k):
        self.never.append("tree")

    def spend_ascendancy(self):
        self.never.append("ascendancy")

    def weigh_uptimes(self):
        self.never.append("weigh")

    def gear_census(self):
        return {"empty": [s for s in self.gear.slots if self.build.equipped.get(s) is None]}

    def settle(self):
        self.settles += 1
        if getattr(self, "drift", False):  # (the settle itself moves a floor reading: ROLES16's gap)
            self.build.limit = 3.0
        return False

    def step(self, phase, fn, *args):
        return fn(*args)


@pytest.fixture
def search(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_COARSE_FILL", "1")
    monkeypatch.delenv("POE2_COARSE_QUICK", raising=False)
    monkeypatch.setattr(inner, "empty_jewel_sockets", lambda search: ["Jewel 1"])
    monkeypatch.setattr(inner, "spend_jewels_round", lambda *a, **k: (_ for _ in ()).throw(AssertionError("jewels")))
    monkeypatch.setattr(inner, "spend_spirit_round", lambda *a, **k: (_ for _ in ()).throw(AssertionError("spirit")))
    monkeypatch.setattr(inner, "relevel_all", lambda *a, **k: (_ for _ in ()).throw(AssertionError("gem levels")))
    import builder.search.gear as gear_mod
    monkeypatch.setattr(gear_mod, "hard_count", lambda deficits: len(list(deficits)))
    return Search()


def test_quick_is_on_with_the_coarse_pass_and_switches_off(monkeypatch):
    monkeypatch.delenv("POE2_COARSE_QUICK", raising=False)
    assert coarse_fill.quick_on()
    monkeypatch.setenv("POE2_COARSE_QUICK", "0")
    assert not coarse_fill.quick_on()


def test_the_static_prior_reads_damage_words_and_the_skill_keywords():
    group = {"gems": [{"name": "Main", "support": False}]}
    big, plain, flask = (coarse_fill.quick_prior(group, DATA, n) for n in ("Big", "Plain", "Flask"))
    assert big[1] > plain[1] and big > flask  # ("much more damage" ranks before a support that names none)


def test_every_open_socket_is_filled_in_one_commit_per_group_with_no_resolve(search):
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert row["quick"]
    assert coarse_fill.open_sockets(search) == []  # (the 0-open-sockets check)
    commits = [c for c in search.gems.commits]
    assert len(commits) == 2 and all(resolve is False for _, _, resolve in commits)  # (one commit a group)
    main = search.build.gems[1]
    # the main group: one what-if batch; "Flask" read lower than the group as it stands, so it is not taken; the two
    # "more" supports share a family, so only the better one (Big) goes in
    assert main[0] == "Main" and main[1] == "Big" and "Flask" not in main and "Twin" not in main
    assert len(search.build.deltas_asked) == 1  # (ONE what-if read for the main group; the buff side group none)
    side = search.build.gems[2]
    assert len(side) == 4 and not ({"Big", "Twin"} <= set(side))  # (a buff group: the static order, no clash)


def test_the_slow_steps_never_run_and_one_settle_ends_each_step(search):
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert search.never == [] and search.settles == 2  # (supports, gear: no add-back when the build fits)


def test_gear_gets_a_cheap_rare_within_an_even_share_and_the_caps_come_back(search):
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert search.build.equipped["Helmet"].name == "Rare Helmet"
    assert search.gear.caps_seen[0]["Helmet"] == pytest.approx(10.0)  # (one open slot: all the money left)
    assert search.gear.left_caps is None and row["filled"]["gear"] == ["Helmet"]


def test_a_grown_game_limit_puts_the_fills_back_one_at_a_time(search):
    def on_commit(index, names):
        if index == 2 and len(names) > 1:
            search.build.limit = 5.0  # (the side group's set makes the main's Mana unpayable)
        elif index == 2:
            search.build.limit = 0.0
    search.on_commit = on_commit
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="Kept H", raw="kh", price=0.0)  # (no gear to fill)
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert search.build.gems[2] == ["Side"] and search.build.limit == 0.0
    assert len(search.build.gems[1]) == 4  # (the main group's fill stays: it is put back first, and fits)
    assert "2" not in row["filled"].get("supports", {}) and "1" in row["filled"]["supports"]
    # (each side pick grew the limit alone: barred; then the freed sockets tried SWEEP_TRIES more legal ones, all unfit)
    assert {"Big", "Crit", "Plain"} <= search.coarse_barred[2]
    assert len(search.coarse_barred[2]) == 3 + coarse_fill.SIDE_SPARE_TRIES  # (a side group: one spare try)
    assert any("left out (Mana)" in r[0] for r in row["rows"])


def test_a_lower_score_after_the_settle_takes_fills_off(search):
    def on_commit(index, names):
        search.build.score = 0.5 if len(search.build.gems[2]) > 1 else 1.0
    search.on_commit = on_commit
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="Kept H", raw="kh", price=0.0)
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert search.build.gems[2] == ["Side"] and search.build.score == 1.0


def test_a_repeat_pass_at_the_same_state_tries_nothing_again(search):
    search.gems._fill_options = lambda index, names, first, groups: []  # (nothing legal: the sockets stay open)
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="Kept H", raw="kh", price=0.0)
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    asked = []
    search.gems._fill_options = lambda index, names, first, groups: asked.append(index) or []
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert asked == []


def test_the_full_pass_comes_back_with_the_switch_off(search, monkeypatch):
    monkeypatch.setenv("POE2_COARSE_QUICK", "0")
    called = []
    monkeypatch.setattr(coarse_fill, "_coarse_pass", lambda *a, **k: called.append(1) or {"filled": {}})
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert called == [1]


def test_a_refill_after_a_fine_step_uses_the_quick_fill(search, monkeypatch):
    monkeypatch.setenv("POE2_COARSE_QUICK_REFILL", "1")  # (SEARCHB40: OFF by default in quick mode)
    monkeypatch.setattr(coarse_fill, "sweep", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sweep")))
    search.deadline = None
    got = coarse_fill.refill(search, "tree")
    assert set(got) == {1, 2} and search.settles == 1


def test_one_culprit_in_the_main_set_is_left_out_and_the_rest_kept(search):
    """POE2T35038 on run1fixed: the main's set with Atziri's Impatience made its Mana unpayable (~-1e6); the quick fill
    took every fill off. Now the set goes back a pick at a time and only the culprit stays out."""
    def on_commit(index, names):
        if index == 1:
            search.build.limit = 5.0 if "Crit" in names else 0.0
    search.on_commit = on_commit
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="Kept H", raw="kh", price=0.0)
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    # (the freed socket takes the next legal support of the group's order: Twin clashes with Big, so Curse)
    assert search.build.gems[1] == ["Main", "Big", "Plain", "Curse"] and search.build.limit == 0.0
    assert row["filled"]["supports"]["1"] == ["Big", "Plain", "Curse"] and "Crit" in search.coarse_barred[1]
    assert any("Curse took the freed socket" in r[0] for r in row["rows"])
    assert len(search.build.gems[2]) == 4  # (the side group's whole set fits: kept in one go)


def test_a_freed_socket_takes_no_support_that_another_skill_was_given(search):
    """Ice Shot, 30 Dec 2026: a Lineage support, allowed once, was one skill's pick and then took another's freed socket."""
    def on_commit(index, names):
        if index == 1:
            search.build.limit = 5.0 if "Crit" in names else 0.0
    search.on_commit = on_commit
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="Kept H", raw="kh", price=0.0)

    def used(groups, index):  # ("Curse" and "Twin": one copy each)
        held = {g["name"] for group in groups if group["index"] != index for g in group["gems"] if g["support"]}
        return held & {"Curse", "Twin"}

    search.gems.used_supports = used
    plain = search.gems._fill_options
    search.gems._fill_options = lambda index, names, first, groups: [
        c for c in plain(index, names, first, groups) if c not in used(groups, index) and (index == 1 or c in ("Curse", "Plain"))]
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert "Curse" in row["filled"]["supports"]["2"] and "Curse" not in search.build.gems[1]
    assert not any("Curse took the freed socket" in r[0] for r in row["rows"])
    # (with nobody else holding it, it does: test_one_culprit_in_the_main_set_is_left_out_and_the_rest_kept)


def test_a_floor_the_settle_itself_moves_refuses_no_fill(search):
    """POE2T35043 on THE USER's build: every fill was left out for "Survives the boss's Fire hit", which the settle
    itself had moved (the start was read unsettled). The add-back's baseline is the settled build with every fill off."""
    search.drift = True
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="Kept H", raw="kh", price=0.0)
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert set(row["filled"]["supports"]) == {"1", "2"} and coarse_fill.open_sockets(search) == []
    assert search.settles == 3  # (all in, all off, all back in: one check, no fill-by-fill settles)


def test_a_known_spirit_or_attribute_wall_goes_last(search):
    """POE2T35044 on THE USER's build: most of 68 settles went on picks left out for Spirit / a Dex requirement, which
    Gems._reservation_adders reads with no settle: those go last in the quick order."""
    search.gems._reservation_adders = lambda group, options: {"Big", "Twin"}
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="Kept H", raw="kh", price=0.0)
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert "Big" not in search.build.gems[1] and "Big" not in search.build.gems[2]
    assert search.build.gems[1][1] == "Crit"  # (the best what-if that is no wall)


def test_the_quick_mode_refill_is_off_by_default(search, monkeypatch):
    """SEARCHB40 (POE2T35480-35497): the per-step refill pre-empted the fine supports step, broke the Spirit limit with no
    add-back and recorded no coarse_parts row. With the quick pass it stays out of the fine pass unless switched on."""
    monkeypatch.delenv("POE2_COARSE_QUICK_REFILL", raising=False)
    search.deadline = None
    before = {k: list(v) for k, v in search.build.gems.items()}
    assert coarse_fill.refill(search, "tree") == {}
    assert search.build.gems == before and search.settles == 0


def _spirit_build(search, unreserved, flat, mult=None, reserved=None, req_int=None, have_int=0):
    """build.call stand-in: SpiritUnreserved / Int, and bridge.supportReservation's flat / multiplier / reqInt."""
    mult, reserved, req_int = mult or {}, reserved or {}, req_int or {}

    def call(name, **kw):
        if name == "stats":
            return {"SpiritUnreserved": unreserved, "Int": have_int, "Str": 0, "Dex": 0}
        if name == "supportReservation":
            return {"supports": {c: {"spiritFlat": flat.get(c, 0), "reservation": mult.get(c, 0),
                                     "reqInt": req_int.get(c, 0)} for c in kw["names"]}}
        raise AssertionError(name)

    search.build.call = call
    groups = search.build.groups
    search.build.groups = lambda: [{**g, "skills": [{"spiritReserved": reserved.get(g["index"], 0)}]} for g in groups()]


def test_the_quick_fill_keeps_a_running_spirit_total_across_groups(search):
    """SEARCHB41 row 3, POE2T35499 on THE USER's build: flat-Spirit supports each within the Spirit left on its own,
    together past it, were found one settle at a time. The running total leaves a pick predicted past it out."""
    _spirit_build(search, 20, {"Big": 15, "Crit": 10})
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="Kept H", raw="kh", price=0.0)
    picks = coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert "Big" in picks[1] and "Crit" not in picks[1]  # 15 fits the 20; 15 + 10 doesn't
    assert "Big" not in picks.get(2, []) and "Crit" not in picks.get(2, [])  # 5 left: neither
    assert "Crit" in search.quick_spares[1][2]  # (the spare tries keep to it)


def test_a_reservation_multiplier_counts_its_share_of_the_group_reservation(search):
    """Only a Reservation Multiplier (or a flat cost) adds reservation (the 1.0 data; a Cost Multiplier doesn't): +40%
    of a group reserving 30 is 12, past 10 left."""
    _spirit_build(search, 10, {}, mult={"Big": 40}, reserved={1: 30})
    picks = coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert "Big" not in picks[1] and "Twin" in picks[1]  # (Twin, Big's family, takes the place)


def test_the_running_spirit_total_switch(search, monkeypatch):
    monkeypatch.setenv("POE2_COARSE_SPIRIT_RUNNING", "0")
    _spirit_build(search, 20, {"Big": 15, "Crit": 10})
    picks = coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert {"Big", "Crit"} <= set(picks[1])


def test_same_colour_picks_in_one_group_count_their_support_requirement_together(search):
    """POE2T35571: Clarity I, Harmonic Remnants I / II each within the build's Int alone (PoB: 5 per same-colour
    support, other groups' picks already counted by set_group), together past it. 10 for the first, 15 with a second."""
    _spirit_build(search, 100, {}, req_int={"Crit": 10, "Plain": 10, "Curse": 10}, have_int=12)
    picks = coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert "Crit" in picks[1] and "Plain" not in picks[1] and "Curse" not in picks[1]
