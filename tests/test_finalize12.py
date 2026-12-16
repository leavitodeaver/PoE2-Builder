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
    assert g.build.score > before and weighs == [1]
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
    assert seed_item_label("Flask 2", "Transcendent Mana Flask", "NORMAL", None) == (0.0, SEED_YOURS)  # (a flask: kept)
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
    assert "Ring 1" not in state["locked"] and {"Helmet", "Flask 2", "Amulet"} <= set(state["locked"])
    assert "Ring 1" in focus.lock_all({"locked": ["Ring 1"]}, search)["locked"]  # (a slot the state locked stays)

