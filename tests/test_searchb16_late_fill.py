"""SEARCHB16 (the manager, 1 Dec 17:08: a white item in a delivered build is an empty slot in disguise): Gear.late_fill gives
each gear slot the finished build leaves empty or white a full gear round's work before the filler pass, which put the
cheapest plain base there without building one rare (2b75b POE2T0242 Ring 2 and Belt; 8469 / 8494 / 8495 / 8514 Boots)."""
from __future__ import annotations

import faulthandler
import types

import pytest

from builder import clock
from builder.request.schema import BuildRequest
from builder.search import gear as gear_module
from builder.search import unfinished
from builder.search.context import Context, ItemOption, make_payload
from builder.search.gear import SWITCH_LATE_FILL, Gear, is_normal
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def item(name, rarity="Normal", unique=False, rare=False, price=0.0):
    return ItemOption(name, name, "Ring", None, f"Rarity: {rarity}\n{name}", unique, price, "found", 1, rare=rare)


class FakeBuild:
    locked_slots = {"Helmet"}

    def __init__(self, equipped):
        self.equipped, self.score, self.stats, self.short, self.unfinished = dict(equipped), 5.0, {}, 0.0, []
        self.restored = 0
        self.objective = types.SimpleNamespace(deficits=lambda stats: [])

    def spent(self):
        return sum(o.price or 0.0 for o in self.equipped.values())

    def snapshot(self):
        return {"equipped": dict(self.equipped), "score": self.score, "short": self.short}

    def restore(self, snap):
        self.equipped, self.score, self.short = dict(snap["equipped"]), snap["score"], snap["short"]
        self.restored += 1


def fake_gear(monkeypatch, equipped, finds, budget=float("inf")):
    """`finds`: slot -> (item, score after, shortfall after) a narrow gear round puts in."""
    gear = Gear.__new__(Gear)
    gear.build, gear.ctx, gear.lam = FakeBuild(equipped), types.SimpleNamespace(budget=budget), 0.0
    gear.slots = {s: None for s in ("Helmet", "Gloves", "Ring 1", "Ring 2", "Belt", "Boots", "Flask 1", "Flask 2",
                                    "Charm 1", "Charm 2")}
    gear.charges = types.SimpleNamespace(charm_limit=1)
    gear.restriction = lambda slot: "normal" if slot == "Gloves" else None
    monkeypatch.setattr(gear_module, "shortfall_of", lambda build: build.short)
    gear.asked = []

    def gear_round(deadline, full=True, only=None):
        gear.asked.append((tuple(only), full))
        if only[0] in finds:
            option, gear.build.score, gear.build.short = finds[only[0]]
            gear.build.equipped[only[0]] = option
        return only[0] in finds

    def put(slot, option):
        if option is None:
            gear.build.equipped.pop(slot, None)
            gear.build.score -= 0.25  # (a white's own worth: the round's pick must beat the white, not the empty slot)
        else:
            gear.build.equipped[slot] = option

    gear.gear_round, gear.put, gear.settle = gear_round, put, lambda: None
    gear.late_order = lambda slots, until=None: list(slots)  # (the order's own test below)
    return gear


def test_a_pasted_white_reads_normal_and_a_rare_or_magic_item_does_not():
    assert is_normal(item("Vitalic Ring")) and is_normal(item("Vitalic Ring", "NORMAL"))
    assert not is_normal(item("Doom Turn", "RARE", rare=True)) and not is_normal(item("Kulemak's", "UNIQUE", unique=True))


def test_late_slots_are_the_empty_and_white_ones_no_rule_or_lock_holds(monkeypatch):
    worn = {"Helmet": item("Hat"), "Gloves": item("Plain Gloves"), "Ring 1": item("Doom Turn", "RARE", rare=True),
            "Ring 2": item("Vitalic Ring")}
    gear = fake_gear(monkeypatch, worn, {})
    assert gear.late_slots() == ["Ring 2", "Belt", "Boots"]  # (locked Helmet, Normal-only Gloves, flask and charm left out)


def test_each_late_slot_is_tried_alone_and_kept_only_when_the_exact_score_rises(monkeypatch):
    ring, belt, boots = item("Rare Ring", "RARE", rare=True), item("Rare Belt", "RARE", rare=True), item("Rare Boots", "RARE", rare=True)
    gear = fake_gear(monkeypatch, {"Ring 2": item("Vitalic Ring")}, {
        "Ring 1": (ring, 4.9, 0.0),  # the score falls
        "Ring 2": (ring, 5.5, 0.0),  # gains: kept
        "Belt": (belt, 6.0, 0.2),    # gains, but further from the request
        "Boots": (boots, 5.9, 0.0)})  # gains: kept
    gear.late_fill(clock.now() + 60.0)
    rows = {r["slot"]: r["kept"] for r in gear.late_rows}
    assert rows == {"Ring 1": False, "Ring 2": True, "Belt": False, "Boots": True}
    assert gear.asked == [((s,), True) for s in ("Ring 1", "Ring 2", "Belt", "Boots")]
    assert gear.build.equipped == {"Ring 2": ring, "Boots": boots} and gear.build.score == 5.9 and gear.build.restored == 2


def test_a_white_comes_off_for_the_round_and_goes_back_when_nothing_beats_it(monkeypatch):
    white = item("Vitalic Ring")
    gear = fake_gear(monkeypatch, {"Ring 1": white, "Ring 2": white}, {"Ring 2": (item("Rare Ring", "RARE", rare=True), 4.9, 0.0)})
    gear.slots = {"Ring 1": None, "Ring 2": None}
    gear.late_fill(clock.now() + 60.0)
    assert gear.build.equipped == {"Ring 1": white, "Ring 2": white} and gear.build.score == 5.0
    assert [r["kept"] for r in gear.late_rows] == [False, False] and gear.build.restored == 2


def test_an_empty_slot_that_beats_the_white_stays_empty(monkeypatch):
    gear = fake_gear(monkeypatch, {"Boots": item("Grand Cuisses")}, {})
    gear.slots = {"Boots": None}
    weighed = []

    def reweigh():
        weighed.append(1)
        if "Boots" not in gear.build.equipped:
            gear.build.score = 5.2  # (off, the exact score is higher than with the white on: 8469's Boots)

    gear.late_fill(clock.now() + 60.0, reweigh)
    assert gear.build.equipped == {} and weighed and gear.late_rows[0]["kept"] and gear.late_rows[0]["tried"] is None


def test_a_change_the_exact_weighing_refuses_goes_back(monkeypatch):
    ring = item("Rare Ring", "RARE", rare=True)
    gear = fake_gear(monkeypatch, {}, {"Ring 1": (ring, 5.5, 0.0)})

    def reweigh():
        if "Ring 1" in gear.build.equipped:
            gear.build.score = 4.8

    gear.late_fill(clock.now() + 60.0, reweigh)
    assert gear.build.equipped == {} and gear.build.score == 5.0 and not gear.late_rows[0]["kept"]


def test_a_change_over_the_budget_goes_back(monkeypatch):
    gear = fake_gear(monkeypatch, {}, {"Ring 1": (item("Dear Ring", "RARE", rare=True, price=9.0), 5.5, 0.0)}, budget=3.0)
    gear.late_fill(clock.now() + 60.0)
    assert "Ring 1" not in gear.build.equipped


def test_slots_the_time_never_reached_are_said(monkeypatch):
    gear = fake_gear(monkeypatch, {"Ring 1": item("Vitalic Ring")}, {})
    assert gear.late_fill(clock.now() - 1.0) == [] and gear.asked == []
    assert [r["part"] for r in unfinished.rows(gear.build)] == ["Ring 1", "Ring 2", "Belt", "Boots"]


def test_the_guide_says_what_was_tried():
    gear = Gear.__new__(Gear)
    white = item("Vitalic Ring")
    gear.build = types.SimpleNamespace(objective=types.SimpleNamespace(dps=lambda stats: 100.0), stats={},
                                       equipped={"Ring 2": white})
    common = {"name": "Plain", "price": 0.5}
    gear.fillers = [
        {**common, "slot": "Boots", "tried": True, "raised": False, "dps_without": 100.0, "dps_with": 100.0},
        {**common, "slot": "Gloves", "tried": False, "raised": False, "dps_without": 100.0, "dps_with": 100.0},
        {**common, "slot": "Belt", "tried": False, "raised": True, "dps_without": 100.0, "dps_with": 110.0}]
    gear.late_rows = [{"slot": "Ring 2", "was": "Vitalic Ring", "kept": False}]
    rows = {r["var"]: r for r in gear.filler_rows()}
    assert "a rare was built, every base and unique scored" in rows["filler:Boots"]["play"]
    assert "No rare was tried here" in rows["filler:Gloves"]["play"] and "No rare was tried here" not in rows["filler:Boots"]["play"]
    assert "no item raised" not in rows["filler:Belt"]["play"] and rows["filler:Belt"]["change"] == pytest.approx(0.1)
    assert "plain white item" in rows["white:Ring 2"]["label"]


def test_an_empty_ring_gets_a_real_item_not_the_cheapest_base(engine, monkeypatch):
    """Real PoB: a fresh Ice Nova build's empty Ring 2 ends with a rare or a unique and a higher score; with the switch at
    "0", or no time handed over, no real try runs."""
    payload = make_payload(BuildRequest(main_skill="Ice Nova"))
    skeleton = enumerate_skeletons(Context(payload), ["Ice Nova"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    gear = search.gear
    gear.slots = {"Ring 2": gear.slots["Ring 2"]}  # (one slot, for time)
    assert gear.build.equipped.get("Ring 2") is None
    snap, before = gear.build.snapshot(), gear.build.score
    monkeypatch.setenv(SWITCH_LATE_FILL, "0")
    gear.fill_empty(seconds=60.0)
    assert gear.late_rows == []
    gear.build.restore(snap)
    monkeypatch.delenv(SWITCH_LATE_FILL)
    gear.fill_empty()
    assert gear.late_rows == []
    gear.build.restore(snap)
    gear.fill_empty(seconds=60.0)
    assert [r["kept"] for r in gear.late_rows] == [True], gear.late_rows
    worn = gear.build.equipped["Ring 2"]
    assert not is_normal(worn) and gear.build.score > before


def test_the_slot_most_likely_to_pay_goes_first(monkeypatch):
    """(the manager 1 Dec 19:46) 0242: Ring 2's round overran its share and the Belt got none. The order goes by
    late_screen's expected gain, the biggest first, an empty slot ahead of a white on a tie, and every flask / charm slot
    after every gear slot."""
    gear = fake_gear(monkeypatch, {"Ring 2": item("Vitalic Ring")}, {})
    del gear.late_order  # (the real one)
    gains = {"Ring 1": 0.0, "Ring 2": 0.1, "Belt": 0.4, "Boots": 0.1, "Flask 2": 0.9}
    gear.late_screen = lambda slot: gear.build.score + gains[slot]
    assert gear.late_order(["Ring 1", "Ring 2", "Flask 2", "Belt", "Boots"]) == ["Belt", "Boots", "Ring 2", "Ring 1", "Flask 2"]
    assert gear.late_order(["Ring 2"]) == ["Ring 2"]
    gains.update({"Ring 2": 0.0, "Belt": 0.0, "Boots": 0.0})  # (a tie: empty slots first, then the slots' order)
    assert gear.late_order(["Ring 2", "Belt", "Boots"]) == ["Belt", "Boots", "Ring 2"]


def test_the_screen_sees_what_a_rare_can_bring(monkeypatch):
    """POE2T10106: a plain-base screen put 0242's empty Belt (any belt adds its implicit) ahead of the white Ring 2, whose
    gain lies in its affixes (+1 to Level of all Spell Skills). late_screen also scores each affix alone on the best base."""
    from builder.search.rares import Affix

    gear = fake_gear(monkeypatch, {"Ring 2": item("Vitalic Ring")}, {})
    gear.ctx.bases_by_name = {"Pearl Ring": {"name": "Pearl Ring", "type": "Ring"}}
    gear.candidates = lambda slot: [item("Pearl Ring")]
    gear.allowed = lambda slot, option: True
    spell = Affix("SpellLevels", "SpellLevels", "Prefix", 1, ("+1 to Level of all Spell Skills",))
    gear.pools = types.SimpleNamespace(item_level=82, pool=lambda name: [spell])
    gear.magic_pools = {}
    monkeypatch.setattr(gear_module, "rare_text", lambda slot, base, level, affixes: "rare " + affixes[0].id)
    gear.deltas = lambda slot, raws: [(gear.build.score + (0.7 if r.startswith("rare") else 0.01), {}) for r in raws]
    assert gear.late_screen("Ring 2") == pytest.approx(gear.build.score + 0.7)


def test_empty_flask_and_charm_slots_join_only_with_the_gates_rescore(monkeypatch):
    """(the manager 1 Dec 20:55) empty flask slots and the charm slots the belt allows join late_fill, and only when the
    keep test is the gate's finished scoring (`rescore`): the one-weigh reading after a commit read 2b75d's plain Mana
    flask x1.0399 where the gate reads x1.0000 (POE2T10103)."""
    gear = fake_gear(monkeypatch, {"Flask 1": item("Life Flask")}, {})
    assert "Flask 2" not in gear.late_slots() and gear.late_slots(flasks=True)[-2:] == ["Flask 2", "Charm 1"]
    gear.late_fill(clock.now() + 60.0, lambda: None)
    assert "Flask 2" not in {r["slot"] for r in gear.late_rows}
    gear.late_fill(clock.now() + 60.0, lambda: None, rescore=lambda: None)
    assert {"Flask 2", "Charm 1"} <= {r["slot"] for r in gear.late_rows} and "Charm 2" not in {r["slot"] for r in gear.late_rows}


def test_the_keep_test_uses_the_gates_rescore_not_the_one_weigh_reading(monkeypatch):
    """The narrow round's commit reads a gain (5.5), the one-weigh reweigh agrees (5.5), the gate's rescore says no gain:
    the item goes back. A rescore that agrees keeps it."""
    flask = item("Mana Flask")
    gear = fake_gear(monkeypatch, {}, {"Flask 2": (flask, 5.5, 0.0)})
    gear.slots = {"Flask 2": None}
    calls = []

    def rescore():
        calls.append(1)
        if "Flask 2" in gear.build.equipped:
            gear.build.score = 5.0

    gear.late_fill(clock.now() + 60.0, lambda: None, rescore=rescore)
    assert gear.build.equipped == {} and not gear.late_rows[0]["kept"] and len(calls) == 2  # (before, after)
    gear = fake_gear(monkeypatch, {}, {"Flask 2": (flask, 5.5, 0.0)})
    gear.slots = {"Flask 2": None}
    gear.late_fill(clock.now() + 60.0, lambda: None, rescore=lambda: None)
    assert gear.build.equipped == {"Flask 2": flask} and gear.late_rows[0]["kept"]
