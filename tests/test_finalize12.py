"""FINALIZE12 (THE USER 14 Dec: "it's still using white items as legitimate options"; the manager's FINALIZE12 brief (1)):
(a) a white / empty gear slot the budget left no money for is funded by trading a dear rare down (Gear.trade_down), kept
only when the whole build scores higher; (b) a white item in the seed, or an item kept from the tool's own earlier result,
is not the user's own: labelled by its real origin, priced as that result priced it, and a white one filled like an empty
slot."""
import copy
import inspect
from types import SimpleNamespace

import pytest

from builder.search import gear as gear_module, unfinished


def _item(name, price, rare=True, base=None, raw=None, confidence="estimate (uncalibrated)"):
    return SimpleNamespace(name=name, base=base or name, price=price, rare=rare, unique=False, confidence=confidence,
                           raw=raw or name, affixes=("a", "b") if rare else ())


class _Objective:
    def deficits(self, stats):
        return stats.get("deficits", [])


class _Build:
    def __init__(self, equipped, budget_spent_fn=None):
        self.equipped, self.locked_slots = equipped, set()
        self.objective, self.stats = _Objective(), {}
        self.score = 0.0
        self.rescore()

    def rescore(self):
        # (each rare slot adds its own value; a white adds nothing; the donor's value follows its price)
        value = 0.0
        for slot, o in self.equipped.items():
            if o is None or not o.rare:
                continue
            value += getattr(o, "value", 1.0)
        self.score = value

    def spent(self):
        return sum((o.price or 0.0) for o in self.equipped.values() if o is not None)

    def snapshot(self):
        return {"equipped": dict(self.equipped), "score": self.score}

    def restore(self, snap):
        self.equipped = dict(snap["equipped"])
        self.score = snap["score"]


def _gear(equipped, budget, rares, monkeypatch, shortfall=lambda b: 0.0):
    """A Gear double: build_rare gives `rares[slot](left)` (an item or None) within the money left_for allows."""

    class FakeGear(gear_module.Gear):
        def __init__(self):
            self.build, self.ctx = _Build(equipped), SimpleNamespace(budget=budget, ssf=False)
            self.calls = []

        def late_slots(self, flasks=False):
            return [s for s, o in self.build.equipped.items() if o is None or not o.rare]

        def restriction(self, slot):
            return None

        def build_rare(self, slot, deadline, required=None, base_name=None, variant=None):
            left = self.left_for(slot)
            self.calls.append((slot, round(left, 4), base_name))
            return rares.get(slot, lambda _: None)(left)

        def deltas(self, slot, raws):
            was = self.build.equipped.get(slot)
            option = next(o for o in made if o.raw == raws[0])
            self.build.equipped[slot] = option
            self.build.rescore()
            score = self.build.score
            self.build.equipped[slot] = was
            self.build.rescore()
            return [(score, {})]

        def adjusted(self, score, option):
            return score

        def put(self, slot, option):
            self.build.equipped[slot] = option
            self.build.rescore()

        def settle(self):
            return False

    made: list = []
    wrapped = {}
    for slot, fn in rares.items():
        def make(left, fn=fn):
            o = fn(left)
            if o is not None:
                made.append(o)
            return o
        wrapped[slot] = make
    rares = wrapped
    monkeypatch.setattr(gear_module, "shortfall_of", shortfall)
    monkeypatch.setattr(gear_module.clock, "now", lambda: 100.0)
    return FakeGear()


def _shield(left):
    # (run1's shield: 4.15 div at value 3.0; rebuilt within `left` on its own base: value 2.6 at about half the price)
    if left >= 4.15:
        return None
    o = _item("Rare Shield", round(min(left, 2.0), 4), base="Tawhoan Tower Shield")
    o.value = 2.6
    return o


def _jewel(name, value=1.0, price=0.3):
    def make(left):
        if left < price:
            return None
        o = _item(f"Rare {name}", price, raw=f"{name}-rare")
        o.value = value
        return o
    return make


def _run1_like():
    shield = _item("Rare Shield", 4.15, base="Tawhoan Tower Shield")
    shield.value = 3.0
    helmet = _item("Rare Helmet", 0.6)
    return {"Weapon 2": shield, "Helmet": helmet, "Amulet": _item("Penumbra Amulet", 0.0, rare=False),
            "Ring 1": _item("Amethyst Ring", 0.0, rare=False), "Ring 2": _item("Amethyst Ring", 0.0, rare=False),
            "Boots": _item("Tasalian Greaves", 0.0, rare=False)}


def test_a_white_slot_with_no_money_left_is_funded_by_trading_the_dearest_rare_down(monkeypatch):
    rares = {"Weapon 2": _shield, "Amulet": _jewel("Amulet"), "Ring 1": _jewel("Ring"), "Ring 2": _jewel("Ring"),
             "Boots": _jewel("Boots")}
    g = _gear(_run1_like(), 5.0, rares, monkeypatch)
    before = g.build.score  # (3.0 + 1.0: the shield and the helmet)
    weighs = []
    rows = g.trade_down(lambda: weighs.append(1))
    assert rows[0]["donor"] == "Weapon 2" and rows[0]["kept"]
    assert rows[0]["filled"] == ["Amulet", "Ring 1", "Ring 2", "Boots"]
    eq = g.build.equipped
    assert all(eq[s].rare for s in ("Amulet", "Ring 1", "Ring 2", "Boots"))
    assert eq["Weapon 2"].price < 4.15 and g.build.spent() <= 5.0 + 1e-9
    assert g.build.score > before and weighs == [1, 1]  # (A67-313: one before, one after)
    # (the donor rebuilt on its own base, at most half its price; each white slot an even share of the money left)
    assert g.calls[0] == ("Weapon 2", pytest.approx(4.15 * 0.5), "Tawhoan Tower Shield")
    left_after_donor = 5.0 - 0.6 - 2.0
    assert g.calls[1][1] == pytest.approx(left_after_donor / 4)
    notes = {r["part"]: r["detail"] for r in unfinished.rows(g) if r["step"] == "gear"}
    assert "Weapon 2's rare was rebuilt cheaper" in notes["Ring 1"] and "rebuilt cheaper" in notes["Weapon 2"]


def test_a_trade_down_that_lowers_the_whole_build_is_put_back(monkeypatch):
    def weak_shield(left):  # (a cheaper shield that loses more than the four rares add)
        o = _item("Rare Shield", 1.0, base="Tawhoan Tower Shield")
        o.value = -2.0
        return o
    rares = {"Weapon 2": weak_shield, "Amulet": _jewel("Amulet", 0.1), "Ring 1": _jewel("Ring", 0.1),
             "Ring 2": _jewel("Ring", 0.1), "Boots": _jewel("Boots", 0.1)}
    start = _run1_like()
    g = _gear(dict(start), 5.0, rares, monkeypatch)
    before = g.build.score
    rows = g.trade_down(None)
    assert rows and not any(r["kept"] for r in rows)
    assert g.build.equipped == start and g.build.score == before  # (every try put back whole)


def test_a_trade_down_never_goes_further_from_the_floors(monkeypatch):
    rares = {"Weapon 2": _shield, "Amulet": _jewel("Amulet"), "Ring 1": _jewel("Ring"), "Ring 2": _jewel("Ring"),
             "Boots": _jewel("Boots")}
    g = _gear(_run1_like(), 5.0, rares, monkeypatch)
    # (the shield carried the floors: rebuilt cheaper, the build is short)
    monkeypatch.setattr(gear_module, "shortfall_of",
                        lambda b: 0.0 if b.equipped["Weapon 2"].price >= 4.15 else 0.3)
    rows = g.trade_down(None)
    assert rows and not any(r["kept"] for r in rows) and g.build.equipped["Weapon 2"].price == 4.15


def test_trade_down_leaves_owned_locked_and_unique_items_and_ssf_alone(monkeypatch):
    rares = {"Weapon 2": _shield, "Amulet": _jewel("Amulet"), "Ring 1": _jewel("Ring"), "Ring 2": _jewel("Ring"),
             "Boots": _jewel("Boots")}
    g = _gear(_run1_like(), 5.0, rares, monkeypatch)
    g.build.equipped["Weapon 2"].confidence = gear_module.OWNED
    g.build.equipped["Helmet"].unique = True
    assert g.trade_donors(g.white_slots()) == []
    g = _gear(_run1_like(), 5.0, rares, monkeypatch)
    g.build.locked_slots = {"Weapon 2"}
    assert g.trade_donors(g.white_slots()) == ["Helmet"]
    g = _gear(_run1_like(), 5.0, rares, monkeypatch)
    g.ctx.ssf = True
    assert g.trade_down(None) == []
    monkeypatch.setattr(gear_module, "TRADE_DOWN", False)  # (POE2_SEARCH_TRADE_DOWN=0: as before)
    g = _gear(_run1_like(), 5.0, rares, monkeypatch)
    assert g.trade_down(None) == []


def test_trade_down_runs_in_the_fill_after_the_light_form_and_before_the_trials():
    src = inspect.getsource(gear_module.Gear.fill_empty)
    assert src.index("self.light_gear(reweigh, skip=tried)") < src.index("self.trade_down(reweigh)") \
        < src.index("bare_fill(")
    assert gear_module.TRADE_DOWN  # (on by default)
    assert 'left_caps' in inspect.getsource(gear_module.Gear.left_for)


# --- (1b) a seed item by its real origin; a white one is filled like an empty slot --------------------------------------

def _origin(items):
    from builder.request.schema import Origin

    return Origin(kind="focus", result="20261214-143729-run1.json", items=items)


def test_a_seed_items_label_and_price_follow_its_real_origin():
    from builder.request import schema
    from builder.search.gear import KEPT_PREFIX, OWNED, SEED_WHITE, SEED_YOURS, seed_item_label

    # (run1's own result as the origin: its gear block, as continued_request now passes it)
    run1 = {"gear": {"Helmet": {"name": "Rare Helmet", "base": "Runeforged Imperial Greathelm", "price": 0.59535,
                                "confidence": "estimate (uncalibrated)", "rare": True, "unique": False},
                     "Charm 1": {"name": "Botanic Amethyst Charm", "base": "Amethyst Charm", "price": 0.0,
                                 "confidence": "owned", "rare": True, "owned": True},
                     "Ring 1": {"name": "Amethyst Ring", "base": "Amethyst Ring", "price": 0.0, "confidence": "found",
                                "rare": False}}}
    items = schema.origin_items(run1)
    assert items["Helmet"]["price"] == 0.59535 and set(items["Helmet"]) == set(schema.ORIGIN_ITEM_FIELDS)
    origin = _origin(items)
    price, label = seed_item_label("Helmet", "Runeforged Imperial Greathelm", "RARE", origin)
    assert price == 0.59535 and label == f"{KEPT_PREFIX} 20261214-143729-run1.json (estimate (uncalibrated))"
    # (run2 / run3 called run1's white Rings "yours (from your PoB code)")
    assert seed_item_label("Ring 1", "Amethyst Ring", "NORMAL", origin) == (0.0, SEED_WHITE)
    assert seed_item_label("Ring 1", "Amethyst Ring", "NORMAL", None) == (0.0, SEED_WHITE)  # (a pasted code's white too)
    assert seed_item_label("Flask 2", "Transcendent Mana Flask", "NORMAL", None) == (0.0, SEED_WHITE)  # (ruling (2): white too)
    assert seed_item_label("Charm 1", "Amethyst Charm", "MAGIC", origin) == (0.0, OWNED)
    assert seed_item_label("Helmet", "Runeforged Imperial Greathelm", "RARE", None) == (0.0, SEED_YOURS)
    price, label = seed_item_label("Boots", "Some Boots", "RARE", _origin(None))  # (a request made before origin.items)
    assert price == 0.0 and label.startswith(KEPT_PREFIX) and "isn't known" in label
    price, label = seed_item_label("Helmet", "Another Helmet", "RARE", origin)  # (a different base there: not that item)
    assert price == 0.0 and "isn't known" in label


def test_seed_origin_off_restores_the_old_label(monkeypatch):
    from builder.search.gear import SEED_YOURS, seed_item_label

    monkeypatch.setattr(gear_module, "SEED_ORIGIN", False)
    assert seed_item_label("Ring 1", "Amethyst Ring", "NORMAL", _origin({})) == (0.0, SEED_YOURS)


def test_setup_seed_and_the_result_use_the_origin_label():
    from builder.search import inner, run
    from builder.web import app

    assert "gear_module.seed_item_label(slot, item[\"base\"], item[\"rarity\"]" in inspect.getsource(
        inner.Search.setup_seed)
    assert "startswith(SEED_LABELS)" in inspect.getsource(run.Run.result)  # (no price-model relabel of a kept item)
    assert "schema.origin_items(result)" in inspect.getsource(app.continued_request)


def test_a_focus_run_leaves_white_gear_slots_unlocked_for_the_fill():
    from builder.search import focus

    def opt(raw, rare=False, unique=False):
        return SimpleNamespace(raw=raw, rare=rare, unique=unique)

    equipped = {"Ring 1": opt("Rarity: NORMAL\nAmethyst Ring"), "Helmet": opt("Rarity: RARE\nX", rare=True),
                "Flask 2": opt("Rarity: NORMAL\nTranscendent Mana Flask"), "Amulet": None}
    search = SimpleNamespace(gear=SimpleNamespace(slots={"Ring 1": 1, "Helmet": 1, "Flask 2": 1, "Amulet": 1}),
                             build=SimpleNamespace(equipped=equipped))
    state = focus.lock_all({"locked": []}, search)
    # (FINALIZE12 (c), the manager's ruling (2): a white flask is white too, so it stays unlocked as a white ring does;
    # ruling (3): the Helmet, a rare outside the part, stays locked)
    assert {"Ring 1", "Flask 2"}.isdisjoint(state["locked"]) and {"Helmet", "Amulet"} <= set(state["locked"])
    assert "Ring 1" in focus.lock_all({"locked": ["Ring 1"]}, search)["locked"]  # (a slot the state locked stays)
    from builder.search import gear as gear_module

    gear_module_flasks = gear_module.LIGHT_FLASKS
    try:
        gear_module.LIGHT_FLASKS = False  # (the switch off: the flask locked, as before)
        assert "Flask 2" in focus.lock_all({"locked": []}, search)["locked"]
    finally:
        gear_module.LIGHT_FLASKS = gear_module_flasks


# --- (2) the light support fill: every socket the full fill's time didn't reach gets one cheap pick ----------------------

def _light_gems(monkeypatch, values, groups_spec, log=None, kinds=("main", "side", "meta", "granted")):
    """A Gems double: groups {index: (kind, [gem names])}; a support's value adds to the score when committed (negative:
    it lowers it); gem_deltas reads 0 for every side support (as PoB's what-ifs do) and the value for the main group."""
    import copy as copy_module

    from builder.search import gems as gems_module

    monkeypatch.setattr(gems_module, "fill_kinds", lambda: kinds)
    g = gems_module.Gems.__new__(gems_module.Gems)
    state = {"groups": {i: {"index": i, "enabled": True, "main": kind == "main",
                            "gems": [{"name": n, "support": j > 0} for j, n in enumerate(names)]}
                        for i, (kind, names) in groups_spec.items()}}

    def score():
        return 1.0 + sum(values.get(x["name"], 0.0) for grp in state["groups"].values() for x in grp["gems"][1:])

    build = SimpleNamespace(score=score(), stats={}, equipped={}, model_gem=None,
                            objective=SimpleNamespace(dps=lambda stats: 100.0 * build.score, deficits=lambda s: []))
    build.groups = lambda: list(state["groups"].values())
    build.snapshot = lambda: {"groups": copy_module.deepcopy(state["groups"]), "score": build.score}

    def restore(snap):
        state["groups"] = copy_module.deepcopy(snap["groups"])
        build.score = snap["score"]

    build.restore = restore
    deltas = []

    def gem_deltas(rows):
        deltas.append(len(rows))
        return [(build.score + values.get(r["gem"], 0.0), {}) for r in rows]

    build.gem_deltas = gem_deltas
    g.build, g.fill_log, g.checkpoint = build, dict(log or {}), None
    g.fill_targets = lambda side=None: [(kind != "main", i, kind) for i, (kind, _) in groups_spec.items()]
    g.supports_group = lambda groups, meta, index=None: state["groups"].get(index)
    g.socket_use = lambda grp, meta: ([x["name"] for x in grp["gems"]], 1,
                                      gems_module.SUPPORT_SLOTS - (len(grp["gems"]) - 1))
    g._fill_options = lambda index, names, first, groups: [c for c in values if c not in names]

    def commit(index, names, group=None, resolve=True):
        state["groups"][index]["gems"] = [{"name": n, "support": j > 0} for j, n in enumerate(names)]
        build.score = score()

    g.commit = commit
    g.fill_stamp = lambda: 0
    g.count_rule = lambda n: None
    g.gem_cost = lambda n: 0.0
    return g, build, state, deltas


def test_every_open_socket_the_fill_did_not_reach_gets_a_light_pick(monkeypatch):
    # (run1: Sandblast's side group "the fill's time ran out: not tried 5 socket(s) at all")
    log = {(1, ("Sandblast",)): {"kind": "side", "tried": {}, "spirit": [], "dropped": {}, "cut": True,
                                 "untried_sockets": 5}}
    values = {"Arms Length": 0.05, "Bludgeon": 0.0, "Clash": 0.0, "Deft": 0.0, "Echo": 0.0, "Fizzle": -0.2}
    g, build, state, deltas = _light_gems(monkeypatch, values, {1: ("side", ["Sandblast"])}, log)
    done = g.light_fill()
    assert done == {1: ["Arms Length", "Bludgeon", "Clash", "Deft", "Echo"]}  # (PoB's order: none lowers the score)
    assert len(state["groups"][1]["gems"]) == 6 and build.score == pytest.approx(1.05)
    assert deltas == []  # (a side group's what-ifs read 0: no batch spent on them)
    rows = [r for r in unfinished.rows(g) if r["step"] == "supports"]
    assert rows and "Sandblast's group" == rows[0]["part"] and "+5.0% DPS" in rows[0]["detail"]
    assert g.open_sockets() == []  # (no socket left open)


def test_a_light_pick_that_lowers_the_score_is_not_kept_and_the_reason_says_so(monkeypatch):
    log = {(1, ("Raise Shield",)): {"kind": "side", "tried": {}, "spirit": [], "dropped": {}, "cut": True,
                                    "untried_sockets": 5}}
    values = {"Fizzle": -0.2, "Arms Length": 0.05}  # (PoB's order puts Fizzle first: it lowers the score)
    from builder.search import gems as gems_module

    # (THE USER, 15 Dec 23:25, LIGHT_FULL_SET: "it still needs a full set of supports": Fizzle fits (it grows no
    # shortfall), so it goes in though it scores lower, and the row says so with its number)
    g, build, state, _ = _light_gems(monkeypatch, values, {1: ("side", ["Raise Shield"])}, log)
    assert g.light_fill() == {1: ["Arms Length", "Fizzle"]}
    assert g.fill_log[(1, ("Raise Shield", "Arms Length", "Fizzle"))]["light_forced"] == {"Fizzle": pytest.approx(-0.2)}
    assert any("it put in Fizzle though the score fell 0.2" in r for r in g.open_sockets()[0]["reasons"])
    monkeypatch.setattr(gems_module, "LIGHT_FULL_SET", False)  # (the score rule alone, as before)
    g, build, state, _ = _light_gems(monkeypatch, values, {1: ("side", ["Raise Shield"])}, log)
    # (FINALIZE12, the manager's ruling (1): up to 3 trials a socket: Fizzle loses, Arms Length is kept; the next
    # socket's only option, Fizzle, loses: the group stops there)
    assert g.light_fill() == {1: ["Arms Length"]}
    assert len(state["groups"][1]["gems"]) == 2 and build.score == pytest.approx(1.05)
    reasons = g.open_sockets()[0]["reasons"]
    assert any("light fill" in r and "no further support that scores no lower" in r
               and "Fizzle -19.1% DPS (score -0.2000)" in r for r in reasons)
    assert not any(r.startswith("the fill's time ran out: not tried") for r in reasons)


def test_the_light_fill_leaves_a_group_the_full_fill_judged_alone(monkeypatch):
    log = {(1, ("Arc",)): {"kind": "main", "tried": {"X": -0.1}, "spirit": [], "dropped": {}, "cut": False,
                           }}
    g, build, state, deltas = _light_gems(monkeypatch, {"Arms Length": 0.05}, {1: ("main", ["Arc"])}, log)
    assert g.light_fill() == {} and len(state["groups"][1]["gems"]) == 1 and deltas == []


def test_a_main_group_the_fill_never_reached_is_ranked_by_one_what_if_batch(monkeypatch):
    values = {"Bludgeon": 0.01, "Arms Length": 0.10}
    g, build, state, deltas = _light_gems(monkeypatch, values, {1: ("main", ["Arc"])})  # (no log entry at all)
    done = g.light_fill()
    assert done[1][0] == "Arms Length" and deltas[0] == 2  # (the what-if's best first)
    monkeypatch.setattr("builder.search.gems.LIGHT_SUPPORTS", False)  # (POE2_SEARCH_LIGHT_SUPPORTS=0: off)
    g, build, state, _ = _light_gems(monkeypatch, values, {1: ("main", ["Arc"])})
    assert g.light_fill() == {}


def test_finalize_runs_the_light_fill_after_each_fill_and_the_reserve_holds_it():
    from builder.search import inner, tail_costs

    src = inspect.getsource(inner.finalize_task)
    at = src.index("light_supports(search, trace,")  # (PERF186 row 3: its hard end and owed seconds follow)
    assert src.index('"open sockets", search.gems.fill_open') < at < src.index("search.choose_play")  # (PERF187 own_clock passes the method: either spelling)
    assert src.index('"late fill"') < src.index("light_supports(search, trace, late=True,")  # (PERF186 row 3)
    assert "light supports" in tail_costs.STEPS and "light supports" in tail_costs.ONE_FORM
    assert inner.TAIL_ORDER.index("light supports") == inner.TAIL_ORDER.index("open sockets") + 1
    trace = [["start", 0, 0, 0.0], ["open sockets", 1.0, 10.0, 10.0], ["light supports (7 group(s), 30 socket(s) filled)",
             1.1, 52.0, 52.0], ["late fill", 1.1, 60.0, 60.0], ["light supports (late) (1 group(s), 2 socket(s) filled)",
                                                          1.1, 64.0, 64.0]]
    assert inner.tail_costs(trace, 0)["light supports"] == pytest.approx(46.0)


def test_light_supports_runs_with_the_stop_disarmed_and_puts_the_build_back_on_a_pob_refusal():
    from builder.pob.engine import PobError
    from builder.search import inner

    seen = {}
    build = SimpleNamespace(score=1.0, stop_at=5.0, stopped=True, snapshot=lambda: "snap",
                            restore=lambda s: seen.setdefault("restored", s))

    def light_fill(deadline=None):
        seen["deadline"] = deadline
        seen["stop"] = (build.stop_at, build.stopped)
        return {3: ["Arms Length"]}

    search = SimpleNamespace(build=build, gems=SimpleNamespace(light_fill=light_fill))
    trace = []
    assert inner.light_supports(search, trace) == {3: ["Arms Length"]}
    assert seen["stop"] == (None, False) and (build.stop_at, build.stopped) == (5.0, True)
    assert trace[0][0] == "light supports (1 group(s), 1 socket(s) filled)"

    def refused(deadline=None):
        raise PobError("bridge: boom")

    search.gems.light_fill = refused
    assert inner.light_supports(search, trace, late=True) == {} and seen["restored"] == "snap"
    assert trace[-1][0].startswith("light supports (late) (stopped: PobError")


def test_a_light_pick_that_does_not_take_a_socket_is_undone_and_the_group_stops(monkeypatch):
    # (FINALIZE12, A/B POE2T28103: the ON arm's finalize ran 50+ min on one core: a pick the group didn't take left the
    # open count as it was, and the same pick was "kept" again without end)
    log = {(1, ("Tamed Companion",)): {"kind": "side", "tried": {}, "spirit": [], "dropped": {}, "cut": True,
                                       "untried_sockets": 5}}
    values = {"Ghost": 0.0, "Arms Length": 0.05}
    g, build, state, _ = _light_gems(monkeypatch, values, {1: ("side", ["Tamed Companion"])}, log)
    kept_commit = g.commit

    def dropping_commit(index, names, group=None, resolve=True):  # (set_group drops "Ghost": the group as it was)
        kept_commit(index, [n for n in names if n != "Ghost"], group, resolve)

    g.commit = dropping_commit
    assert g.light_fill() == {1: []}  # (ends at once, no endless loop)
    assert len(state["groups"][1]["gems"]) == 1
    entry = g.fill_log[(1, ("Tamed Companion",))]
    assert entry["light_stuck"] == "Ghost"
    assert any("Ghost didn't take a socket" in r for r in g.open_sockets()[0]["reasons"])


def test_the_light_fill_stops_at_its_cap_and_says_so(monkeypatch):
    from builder.search import gems as gems_module

    log = {(1, ("Sandblast",)): {"kind": "side", "tried": {}, "spirit": [], "dropped": {}, "cut": True,
                                 "untried_sockets": 5}}
    g, build, state, _ = _light_gems(monkeypatch, {"Arms Length": 0.05}, {1: ("side", ["Sandblast"])}, log)
    monkeypatch.setattr(gems_module.clock, "now", lambda: 100.0)
    assert g.light_fill(deadline=50.0) == {1: []}
    assert g.fill_log[(1, ("Sandblast",))]["light_cut"] is True
    assert any("time window ran out" in r for r in g.open_sockets()[0]["reasons"])


def test_light_supports_gives_the_fill_its_cap():
    from builder.search import gems as gems_module
    from builder.search import inner

    seen = {}
    build = SimpleNamespace(score=1.0, stop_at=None, stopped=False, snapshot=lambda: "s", restore=lambda s: None)
    search = SimpleNamespace(build=build, gems=SimpleNamespace(light_fill=lambda deadline=None: seen.setdefault(
        "deadline", deadline) and {}))
    before = inner.clock.now()
    inner.light_supports(search, [])
    assert before + gems_module.LIGHT_SUPPORT_MAX_SECONDS - 1 <= seen["deadline"] <= inner.clock.now() + \
        gems_module.LIGHT_SUPPORT_MAX_SECONDS


def test_a_group_the_light_fill_reached_has_its_not_finished_row_say_what_it_found():
    # (POE2T28104: Sandblast's row said "the fill's time ran out before it tried everything" while its open_sockets reason
    # said the light fill tried Amanamu's Tithe and it scored lower)
    from builder.search.run import Run

    run = Run.__new__(Run)
    run.unfinished, run.should_cancel, run.request = [], (lambda: False), SimpleNamespace(focus=None)
    run.best = {"gear": {"empty": [], "resume": None}}
    light = ("the full fill's time ran out; the light fill (one ranking and up to 1 real trials a socket) found no "
             "further support that scores no lower than empty: tried Amanamu's Tithe -0.0% DPS")
    final = {"flasks": [], "open_sockets": [
        {"skill": "Sandblast", "open": 5, "reasons": [light]},
        {"skill": "Sword Slash", "open": 5, "reasons": ["the fill's time ran out: not tried 5 socket(s) at all"]}]}
    rows = {r["part"]: r["detail"] for r in run.unfinished_rows(final) if r["step"] == "supports"}
    assert rows["Sandblast's group"] == "5 support sockets left open: " + light
    assert rows["Sword Slash's group"].endswith("the fill's time ran out before it tried everything")


# --- (a) the overcount check: the headline is the lower reading (Q5); the reload compares after the dropped config ---------

def test_a_lower_resettle_or_fresh_reading_past_5_percent_is_the_headline():
    from builder.search import run as run_module

    final = {"dps": 138408.6, "reapply_drift": {"after": [138358.8, 138358.9], "fresh": None}}
    assert run_module.unsettled_headline(final) == (138408.6, None)  # (0.04%: settled, delivered stays)
    final = {"dps": 182309.0, "reapply_drift": {"after": [182000.0], "fresh": 101444.0}}  # (bt21's numbers)
    assert run_module.unsettled_headline(final) == (101444.0, 182309.0)
    final = {"dps": 13830.0, "reapply_drift": {"after": [19985.0, 20282.0], "fresh": 24608.0}}  # (bt23: higher readings)
    assert run_module.unsettled_headline(final) == (13830.0, None)
    final = {"dps": 100.0, "reapply_drift": {"after": [96.0], "fresh": None}}  # (4%: within the 5%)
    assert run_module.unsettled_headline(final) == (100.0, None)
    assert run_module.unsettled_headline({"dps": 100.0}) == (100.0, None)


def test_the_result_headlines_the_lower_reading_and_keeps_the_delivered_one():
    import inspect

    from builder.search import run as run_module

    src = inspect.getsource(run_module.Run.result)
    assert "unsettled_headline(final)" in src and '"delivered": h[1], "unsettled": True' in src
    assert '"verify_before_restore": final.get("verify_before_restore")' in src


def test_the_reload_check_compares_after_the_dropped_config_inputs_come_back(monkeypatch):
    from builder.search import inner

    state = {"config": {"enemyDistance": 20}, "loaded": False}

    def call(name, **kw):
        if name == "loadXml":
            state["loaded"] = True
            state["config"] = {}  # (PoB's Placeholder: an input at its default loads as unset)
            return {}
        if name == "facts":
            # a model reading the boss distance falls back to 5 m when it is unset: less damage
            full = 175952.0 if state["config"].get("enemyDistance") == 20 else 152966.0
            return {"stats": {"FullDPS": full}, "warnings": []}
        if name == "getConfig":
            return {"input": dict(state["config"])}
        if name == "configPlaceholders":  # (A67-314: PoB's placeholder values, its defaults)
            return {"values": {k: 20 for k in state.get("placeholders", ["enemyDistance"])}}
        raise AssertionError(name)

    build = SimpleNamespace(call=call, set_config=lambda values: state["config"].update(values))
    search = SimpleNamespace(build=build, assumptions=SimpleNamespace(reinstall=lambda: None))
    monkeypatch.setattr(inner, "_virtual_state", lambda b: None)
    monkeypatch.setattr(inner, "_put_virtual_state", lambda b, v: None)
    monkeypatch.setattr(inner, "codes", SimpleNamespace(decode=lambda c: c))
    monkeypatch.setattr(inner, "replaced_cost_warnings", lambda facts, _pools: facts)
    monkeypatch.setattr(inner, "RESULT_FIELDS", ["FullDPS"])
    facts = {"stats": {"FullDPS": 175952.0}, "warnings": []}
    _, reloaded, mismatched = inner.reload_code(search, "xml", facts, {"enemyDistance": 20})
    assert mismatched == [] and reloaded["restored_config"] == ["enemyDistance"]
    assert reloaded["before_restore"] == {"FullDPS": [175952.0, 152966.0]}
    # (AUDIT96's NIT A67-314) an input the code lost that ISN'T a PoB placeholder is a real difference: named
    state["placeholders"] = []
    _, reloaded, mismatched = inner.reload_code(search, "xml", facts, {"enemyDistance": 20})
    assert mismatched == ["config input enemyDistance (the exported code doesn't carry it)"]
    state["placeholders"] = ["enemyDistance"]
    monkeypatch.setattr(inner, "RELOAD_RESTORE_FIRST", False)  # (the switch off: compared before the restore)
    _, reloaded, mismatched = inner.reload_code(search, "xml", facts, {"enemyDistance": 20})
    assert mismatched == ["FullDPS"]


def test_a_light_side_pick_that_costs_nothing_comes_before_a_priced_lineage_one(monkeypatch):
    # (POE2T28104: Sandblast's light trial was Amanamu's Tithe, a lineage support (priced), alphabetical first; -0.0% DPS
    # and a lower score, so the socket stayed empty)
    log = {(1, ("Sandblast",)): {"kind": "side", "tried": {}, "spirit": [], "dropped": {}, "cut": True,
                                 "untried_sockets": 5}}
    values = {"Amanamu's Tithe": -0.001, "Arbiter's Reach": -0.001, "Arms Length": 0.0, "Behead I": 0.0}
    g, build, state, _ = _light_gems(monkeypatch, values, {1: ("side", ["Sandblast"])}, log)
    g.gem_cost = lambda n: 2.5 if n in ("Amanamu's Tithe", "Arbiter's Reach") else 0.0
    done = g.light_fill()
    assert done[1][:2] == ["Arms Length", "Behead I"]  # (the free ones first, PoB's order within)
    # (LIGHT_FULL_SET: the two priced ones fit, so they go in after, though each scores lower; their numbers are kept)
    assert done[1][2:] == ["Amanamu's Tithe", "Arbiter's Reach"]
    assert g.fill_log[(1, ("Sandblast", *done[1]))]["light_scores"]["Amanamu's Tithe"] == pytest.approx(-0.001)
    from builder.search import gems as gems_module

    monkeypatch.setattr(gems_module, "LIGHT_FREE_FIRST", False)  # (the switch off: PoB's order)
    g, build, state, _ = _light_gems(monkeypatch, values, {1: ("side", ["Sandblast"])}, log)
    g.gem_cost = lambda n: 2.5 if n in ("Amanamu's Tithe", "Arbiter's Reach") else 0.0
    assert g.light_fill()[1][0] == "Arms Length"  # (found on the 3rd trial)


# --- (c) the manager's ruling (2): a white flask or charm is a white item too ------------------------------------------

def test_a_white_flask_gets_a_light_magic_one_where_it_scores_no_lower(monkeypatch):
    # (POE2T28104: Flask 1 a white Ultimate Life Flask, from the flask fill after light_gear and trade_down had run)
    white = _item("Ultimate Life Flask", 0.0, rare=False)

    def magic(left):
        o = _item("Bubbling Ultimate Life Flask of the Surgeon", 0.05, raw="Rarity: Magic\nBubbling Ultimate Life Flask")
        o.value = 0.4
        return o

    g = _gear({"Flask 1": white, "Charm 1": _item("Amethyst Charm", 0.0, rare=False), "Helmet": _item("Rare Helmet", 0.6)},
              5.0, {"Flask 1": magic}, monkeypatch)
    g.slots = ["Helmet", "Flask 1", "Charm 1"]
    assert g.white_flask_slots() == ["Flask 1", "Charm 1"]
    g.build.locked_slots = {"Charm 1"}
    assert g.white_flask_slots() == ["Flask 1"]  # (a locked slot stays as it is)
    rows = g.light_gear(None, slots=g.white_flask_slots())
    assert rows[0]["slot"] == "Flask 1" and rows[0]["kept"] and g.build.equipped["Flask 1"].name.startswith("Bubbling")
    row = next(r for r in unfinished.rows(g) if r["part"] == "Flask 1")
    assert "white base; it got a light magic one" in row["detail"] and "anoints" not in row["detail"]


def test_fill_empty_gives_the_white_flasks_their_light_pass_after_the_flask_fill():
    src = inspect.getsource(gear_module.Gear.fill_empty)
    assert src.index("self.flask_fill(reweigh, stop)") < src.index("self.light_gear(reweigh, slots=whites)")
    assert "self.light_rows = gear_rows" in src  # (the gear rows stay the gear pass's)


def test_a_seeds_white_flask_or_charm_is_white_too(monkeypatch):
    assert gear_module.seed_item_label("Flask 1", "Ultimate Life Flask", "NORMAL", None) == (0.0, gear_module.SEED_WHITE)
    assert gear_module.seed_item_label("Charm 2", "Amethyst Charm", "NORMAL", None) == (0.0, gear_module.SEED_WHITE)
    monkeypatch.setattr(gear_module, "LIGHT_FLASKS", False)  # (the switch off: as before, the user's own)
    assert gear_module.seed_item_label("Flask 1", "Ultimate Life Flask", "NORMAL", None)[1] == gear_module.SEED_YOURS


def test_the_same_rare_costs_nothing_from_the_users_own_code_and_its_price_from_the_tools_earlier_result():
    # (the manager's ruling (4), 15 Dec 21:40: "YES for items from the tool's own earlier result (THE USER hasn't bought
    # them). THE USER's own items from their PoB code stay owned (cost 0). Pin that distinction with a test")
    from builder.request import schema
    from builder.search.gear import KEPT_PREFIX, SEED_YOURS, seed_item_label

    result = {"gear": {"Gloves": {"name": "Rare Gloves", "base": "Runeforged Massive Mitts", "price": 0.32,
                                  "confidence": "estimate (uncalibrated)", "rare": True, "unique": False}}}
    yours = seed_item_label("Gloves", "Runeforged Massive Mitts", "RARE", None)
    kept = seed_item_label("Gloves", "Runeforged Massive Mitts", "RARE", _origin(schema.origin_items(result)))
    assert yours == (0.0, SEED_YOURS)
    assert kept[0] == 0.32 and kept[1].startswith(KEPT_PREFIX)


def test_a_white_slot_no_rare_fits_says_why_and_in_a_one_part_run_that_a_full_run_fills_it(monkeypatch):
    # (the manager's ruling (3): a one-part run keeps the items outside its part; a white slot gets leftover money only)
    g = _gear({"Ring 1": _item("Amethyst Ring", 0.0, rare=False), "Helmet": _item("Rare Helmet", 5.0)}, 5.0, {},
              monkeypatch)
    g.ctx.request = SimpleNamespace(focus=SimpleNamespace(kind="item", slot="Helmet"))
    g.light_gear(None)
    row = next(r for r in unfinished.rows(g) if r["part"] == "Ring 1")
    assert "within the 0.00 divine" in row["detail"] and "stays white" in row["detail"]
    assert "one-part run keeps the items outside its part" in row["detail"] and "a full run" in row["detail"]
    g = _gear({"Ring 1": _item("Amethyst Ring", 0.0, rare=False), "Helmet": _item("Rare Helmet", 5.0)}, 5.0, {},
              monkeypatch)
    g.ctx.request = SimpleNamespace(focus=None)
    g.light_gear(None)
    row = next(r for r in unfinished.rows(g) if r["part"] == "Ring 1")
    assert row["detail"].endswith("a bigger budget fills it") and "one-part" not in row["detail"]


def test_the_trade_down_reads_both_sides_on_the_same_weighing(monkeypatch):
    # (AUDIT96's NIT A67-313: `before` read at light_gear's weighing, `after` right after reweigh(): a weighing that adds
    # 0.5 kept a trade that really loses 0.2: the shield 3.0 -> 2.6, four whites +0.05 each)
    rares = {"Weapon 2": _shield, "Amulet": _jewel("Amulet", 0.05), "Ring 1": _jewel("Ring", 0.05),
             "Ring 2": _jewel("Ring", 0.05), "Boots": _jewel("Boots", 0.05)}
    g = _gear(_run1_like(), 5.0, rares, monkeypatch)

    def reweigh():
        g.build.rescore()
        g.build.score += 0.5

    rows = g.trade_down(reweigh)
    assert rows and not any(r["kept"] for r in rows)
    assert g.build.equipped["Weapon 2"].price == 4.15 and not g.build.equipped["Amulet"].rare


# --- (d) the manager's ruling (6): the money left upgrades the light items, the biggest gain per divine first -----------

def test_the_money_left_upgrades_the_light_items_best_gain_per_divine_first(monkeypatch):
    # (POE2T28104: 4.00 of 5 div spent; trade_down's light rares cost 1.36 of the 2.40 freed)
    def upgrade(name, price, value):
        def make(left):
            if left < price:
                return None
            o = _item(f"Better {name}", price, raw=f"{name}-better")
            o.value = value
            return o
        return make

    helmet, amulet, ring = _item("Rare Helmet", 3.7), _item("Rare Amulet", 0.32), _item("Rare Ring", 0.08)
    g = _gear({"Helmet": helmet, "Amulet": amulet, "Ring 1": ring}, 5.0,
              {"Amulet": upgrade("Amulet", 1.12, 1.5), "Ring 1": upgrade("Ring", 0.48, 1.4)}, monkeypatch)
    g.build.objective.deficits = lambda stats: []
    g.light_rows = [{"slot": "Amulet", "kept": True}, {"slot": "Ring 1", "kept": True}]
    unfinished.note(g, "gear", "Ring 1", detail="no money was left for this slot, so Weapon 2's rare was rebuilt cheaper")
    rows = g.spend_leftover(None)
    # the Ring (+0.4 for 0.40 more: 1.0 a divine) before the Amulet (+0.5 for 0.80: 0.625); then 0.52 left, short of 0.80
    assert [r["slot"] for r in rows] == ["Ring 1", "Amulet"] and [r["kept"] for r in rows] == [True, False]
    assert g.build.equipped["Ring 1"].name == "Better Ring" and g.build.equipped["Amulet"] is amulet
    assert g.build.spent() <= 5.0 + 1e-9
    detail = next(r["detail"] for r in unfinished.rows(g) if r["part"] == "Ring 1")
    assert detail.startswith("no money was left") and "then upgraded with the budget left over (0.08 -> 0.48" in detail
    monkeypatch.setattr(gear_module, "SPEND_LEFTOVER", False)  # (the switch off: nothing)
    assert g.spend_leftover(None) == []


def test_fill_empty_spends_the_leftover_last():
    src = inspect.getsource(gear_module.Gear.fill_empty)
    assert src.index("self.light_gear(reweigh, slots=whites)") < src.index("self.spend_leftover(reweigh)")


# --- round 3 (3): trade_down keeps money back for the flasks / charms still to fill --------------------------------------

def test_the_trade_down_keeps_a_flask_reserve_back_from_the_even_shares(monkeypatch):
    # (POE2T28105: the even shares took all but 0.02 div, then the flask fill's white Mana flask had nothing left)
    rares = {"Weapon 2": _shield, "Amulet": _jewel("Amulet"), "Ring 1": _jewel("Ring"), "Ring 2": _jewel("Ring"),
             "Boots": _jewel("Boots")}
    g = _gear(_run1_like(), 5.0, rares, monkeypatch)
    g.flask_reserve = lambda: 0.1  # (two flask / charm slots still to fill, 0.05 each)
    g.trade_down(None)
    left_after_donor = 5.0 - 0.6 - 2.0
    assert g.calls[1][1] == pytest.approx((left_after_donor - 0.1) / 4)
    assert gear_module.FLASK_RESERVE_DIV == 0.05


def test_the_flask_reserve_counts_the_empty_and_white_flask_and_charm_slots(monkeypatch):
    g = gear_module.Gear.__new__(gear_module.Gear)
    g.late_slots = lambda flasks=False: ["Ring 1", "Flask 2", "Charm 1"] if flasks else ["Ring 1"]
    g.white_flask_slots = lambda: ["Flask 1", "Flask 2"]
    assert g.flask_reserve() == pytest.approx(0.05 * 3)  # (Flask 1, Flask 2, Charm 1)
    monkeypatch.setattr(gear_module, "FLASK_RESERVE_DIV", 0.0)
    assert g.flask_reserve() == 0.0


def test_a_side_groups_commit_keeps_its_held_skills_own_granted_effect():
    # (round 3 (1), POE2T28105: Sword Slash, Weapon 1's Default Attack, has four granted effects of that name; rebuilt by
    # name, a support put in "didn't take a socket")
    from builder.search import gems as gems_module

    seen = {}
    g = gems_module.Gems.__new__(gems_module.Gems)
    g.build = SimpleNamespace(set_group=lambda **kw: seen.update(kw))
    g.resolve, g.conditions = None, None
    group = {"main": False, "gems": [{"name": "Sword Slash", "level": 20, "quality": 0, "support": False,
                                      "skillId": "MeleeSwordSwordPlayer"}]}
    g.commit(8, ["Sword Slash", "Armour Explosion"], group, resolve=False)
    assert seen["gems"][0] == {"name": "Sword Slash", "level": 20, "quality": 0, "skillId": "MeleeSwordSwordPlayer"}
    assert seen["gems"][1] == {"name": "Armour Explosion"}


# --- round 3 (4): the light forms shrink with the run ----------------------------------------------------------------

def test_the_light_support_window_is_its_share_of_the_runs_reserve():
    from builder.search import gems as gems_module
    from builder.search import inner, tail_costs

    light = {s: 0.0 for s in tail_costs.STEPS}
    light.update({"light supports": 114.7, "fillers": 57.4, "finish pass": 77.4, "export": 17.2})
    total = sum(light[s] for s in tail_costs.STEPS)
    assert inner.light_support_window(light, 150.0) == pytest.approx(114.7 * 150.0 / total)  # (a 300 s run)
    assert inner.light_support_window(light, total) == pytest.approx(114.7)  # (the whole tail held)
    light["light supports"] = 900.0
    assert inner.light_support_window(light, 10_000.0) == gems_module.LIGHT_SUPPORT_MAX_SECONDS  # (the cap)
    assert inner.light_support_window({}, 150.0) is None  # (no reading: the fixed cap)
    src = inspect.getsource(inner.finalize_task)
    assert "search.light_support_seconds = light_support_window(light, tail)" in src


def test_the_leftover_upgrade_waits_for_a_run_with_time_left():
    src = inspect.getsource(gear_module.Gear.fill_empty)
    at = src.index("self.spend_leftover(reweigh)")
    assert src.index("clock.now() > stop and self.ctx.budget - self.build.spent() > 1e-6") < at


def test_a_spirit_reserving_side_group_tries_supports_that_add_no_reservation_first(monkeypatch):
    # (round 3 (2), POE2T28105: Cast on Charm Use's 3 trials all added reservation and scored -8.75)
    log = {(1, ("Cast on Charm Use",)): {"kind": "side", "tried": {}, "spirit": [], "dropped": {}, "cut": True,
                                         "untried_sockets": 5}}
    values = {"Boundless Energy I": -8.75, "Biting Frost II": -8.75, "Energy Retention": -8.75, "Bloodthirst": 0.0}
    g, build, state, _ = _light_gems(monkeypatch, values, {1: ("side", ["Cast on Charm Use"])}, log)
    state["groups"][1]["skills"] = [{"name": "Cast on Charm Use", "spiritReserved": 10}]
    # (POE2T28108's trace: the three are Int supports past the build's Int, the -8.75 an Int requirement shortfall)
    build.call = lambda name, **kw: ({"Str": 50, "Dex": 80, "Int": 40} if name == "stats" else
                                     {"supports": {n: {"multiplier": 15, "spiritFlat": 0,
                                                       "reqInt": 0 if n == "Bloodthirst" else 60}
                                                   for n in kw["names"]}})
    assert g.light_fill()[1][0] == "Bloodthirst"  # (the one the build's attributes allow, tried first)
    from builder.search import gems as gems_module

    monkeypatch.setattr(gems_module, "LIGHT_SPIRIT_AWARE", False)  # (off: PoB's order, the three walls first)
    g, build, state, _ = _light_gems(monkeypatch, values, {1: ("side", ["Cast on Charm Use"])}, log)
    state["groups"][1]["skills"] = [{"name": "Cast on Charm Use", "spiritReserved": 10}]
    build.call = lambda name, **kw: {"supports": {}}
    # (PoB's order: the first socket's 3 trials are the three walls, all scoring lower; this stand-in grows no
    # shortfall for them, so LIGHT_FULL_SET puts in the best of them (a tie: the first). Off, Bloodthirst isn't first)
    assert g.light_fill()[1][0] == "Boundless Energy I"
