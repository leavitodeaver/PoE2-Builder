"""ROLES18, REFBUILD1's ask (an OVERCOUNT): Immaculate Adherence's Divinity paid the MAIN skill's costs alone, every other
skill's were free. Now they come out of the same regeneration, in press_charge.pay_order's order."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions as A, models, press_charge, recovery
from builder.search.assumptions import Assumptions

LINES = ["Cannot have Energy Shield", "Convert 100% of maximum Energy Shield to maximum Divinity",
         "Skills Cost Divinity instead of Mana or Life"]


def dps_line(mods):
    return next((m["value"] for m in mods if m["name"] == "DPS"), 0.0)


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (25% of maximum Divinity a second: round numbers)


def test_the_other_skills_costs_come_off_the_divinity_before_the_main_skill():
    """400 Divinity: 100 a second. The main asks 80: all paid alone; with 60 taken first it gets 40 of its 80."""
    alone, rows, _ = recovery.divinity(LINES, 400.0, 0, 80.0, 0.0, "Spark")
    assert dps_line(alone) == 0.0 and "none counted" in rows[0]["basis"]
    held, rows, _ = recovery.divinity(LINES, 400.0, 0, 80.0, 0.0, "Spark", sides=lambda regen, cost: (60.0, 0.0, "words"))
    assert dps_line(held) == pytest.approx(-50.0)
    assert "words" in rows[0]["basis"] and "take 60.0 a second" in rows[0]["value"]
    # a required skill at the main's pace shares its cut: 100 for 80 + 120
    held, _, _ = recovery.divinity(LINES, 400.0, 0, 80.0, 0.0, "Spark", sides=lambda regen, cost: (0.0, 120.0, ""))
    assert dps_line(held) == pytest.approx(-50.0)


def build_of(rows, monkeypatch, main_dps, life=(), whole=None, required=()):
    """An Assumptions stand-in whose side groups cost `rows` [(name, Mana a second, uses a second, damage a use)]."""
    infos = [{"index": i + 2, "name": n} for i, (n, *_rest) in enumerate(rows)]
    build = SimpleNamespace(objective=SimpleNamespace(press_scales={}), press_mana_rows="mine", press_mana_uses=None,
                            press_mana_infos=None,
                            ctx=SimpleNamespace(request=SimpleNamespace(main_skill="Spark", require=SimpleNamespace(skills=list(required)))),
                            player_time_shares={"worth": {models.press_uses_key(i["index"], n): d
                                                          for i, (n, _s, _u, d) in zip(infos, rows)}},
                            call=lambda method, **k: {"rates": [{"index": 9, "name": "Armour Breaker", "manaCost": 38}]})
    if whole:
        setattr(build, A.COMBO_WHOLE, whole)

    def press_mana(self, main, found, skip=None):
        build.press_mana_rows = [(n, s) for n, s, _u, _d in rows]
        build.press_mana_uses, build.press_mana_infos = [u for _n, _s, u, _d in rows], infos
        return sum(r[1] for r in rows), "mana words" if rows else ""

    def press_life(self, skip, into, uses, got):
        for name, spend, each in life:
            into.append((name, spend)), uses.append(each)
            got.append(next((i for i in infos if i["name"] == name), {"index": 20, "name": name}))
        return sum(x[1] for x in life), ""

    monkeypatch.setattr(Assumptions, "press_mana", press_mana)
    monkeypatch.setattr(Assumptions, "press_life", press_life)
    monkeypatch.setattr(Assumptions, "cap_stats", staticmethod(lambda b: {}))
    monkeypatch.setattr(Assumptions, "main_full_dps", lambda self, main, stats, cut, uncut=None: main_dps)
    monkeypatch.setattr(A, "named_mains", lambda request: tuple(required), raising=False)
    return SimpleNamespace(build=build, press_fit_now=None)


MAIN = SimpleNamespace(name="Spark", group=1)


def test_a_side_skill_worth_less_a_divinity_waits_for_the_main_and_one_worth_more_is_paid_first(monkeypatch):
    poor = build_of([("Comet", 50.0, 1.0, 10.0)], monkeypatch, main_dps=800.0)  # (0.2 a Divinity against the main's 10)
    taken, beside, how = Assumptions.divinity_presses(poor, MAIN, [])(100.0, 80.0)
    assert taken == pytest.approx(20.0) and beside == 0.0 and "same Divinity" in how  # (what the main leaves)
    assert poor.build.press_mana_held["Comet"] == pytest.approx(0.4)
    assert poor.build.press_mana_rows == "mine"  # (mana_cap's own rows untouched)
    rich = build_of([("Comet", 50.0, 1.0, 5000.0)], monkeypatch, main_dps=800.0)
    taken, _, _ = Assumptions.divinity_presses(rich, MAIN, [])(100.0, 80.0)
    assert taken == pytest.approx(50.0) and not getattr(rich.build, "press_mana_held", None)


def test_enough_divinity_holds_nothing_and_no_cost_asks_nothing(monkeypatch):
    plenty = build_of([("Comet", 50.0, 1.0, 10.0)], monkeypatch, main_dps=800.0)
    assert Assumptions.divinity_presses(plenty, MAIN, [])(1000.0, 80.0)[0] == pytest.approx(50.0)
    assert not getattr(plenty.build, "press_mana_held", None)
    assert Assumptions.divinity_presses(build_of([], monkeypatch, 800.0), MAIN, []) is None
    monkeypatch.setattr(A, "DIVINITY_SIDES", False)
    assert Assumptions.divinity_presses(plenty, MAIN, []) is None


def test_a_skill_paying_mana_and_life_is_one_claim(monkeypatch):
    both = build_of([("Comet", 30.0, 1.0, 5000.0)], monkeypatch, main_dps=800.0, life=[("Comet", 20.0, 1.0), ("Dark Pact", 5.0, 1.0)])
    taken, _, _ = Assumptions.divinity_presses(both, MAIN, [])(1000.0, 80.0)
    assert taken == pytest.approx(55.0)


def test_a_combo_builders_strikes_share_the_mains_pace(monkeypatch):
    rig = build_of([], monkeypatch, main_dps=800.0, whole=(1, "Armour Breaker", {"index": 9, "name": "Armour Breaker", "speed": 1.0}, 0.5))
    taken, beside, how = Assumptions.divinity_presses(rig, MAIN, [])(100.0, 80.0)
    assert taken == 0.0 and beside == pytest.approx(19.0) and "Strikes for your Combo" in how


def test_a_required_press_left_beside_the_main_gets_the_mains_share(monkeypatch):
    rig = build_of([("Comet", 120.0, 1.0, 10.0)], monkeypatch, main_dps=800.0, required=("Comet",))
    sides = Assumptions.divinity_presses(rig, MAIN, [])
    mods, _, _ = recovery.divinity(LINES, 400.0, 0, 80.0, 0.0, "Spark", sides=sides)
    assert dps_line(mods) == pytest.approx(-50.0)
    Assumptions.divinity_beside(rig, mods, "Spark")
    assert rig.build.press_mana_held["Comet"] == pytest.approx(0.5) and rig.divinity_pace == []
    assert rig.build.divinity_paid == pytest.approx(0.5)


def test_the_mains_casts_divinity_does_not_pay_feed_nothing_beside_it():
    me = SimpleNamespace(build=SimpleNamespace(objective=SimpleNamespace(entry_scales={}), main_cost_cut=None, divinity_paid=0.4),
                         pool_held={}, pool_entries={})
    rows = [{"index": 1, "name": "Spark"}]
    Assumptions.hold_pressed_rows(me, rows, 1, {1})
    assert rows[0][press_charge.POOL_FIT] == 0.4
    me.build.divinity_paid = None  # (the amulet comes off)
    Assumptions.hold_pressed_rows(me, rows, 1, {1})
    assert press_charge.POOL_FIT not in rows[0]


def test_a_pool_nothing_asks_of_now_lets_its_hold_go_and_divinitys_stays():
    """POE2T37107: the Mana hold from before the amulet came back with every Divinity reading."""
    me = SimpleNamespace(build=SimpleNamespace())
    Assumptions.hold_presses(me, "Mana", [("Frost Bomb", None, 0.083), ("Orb of Storms", None, 0.083)])
    Assumptions.hold_presses(me, "Divinity", [("Frost Bomb", None, 0.5)])
    assert me.build.press_mana_held["Frost Bomb"] == pytest.approx(0.083)
    me.build.press_mana_held = {}  # (mana_cap's reset at its start)
    Assumptions.drop_stale_holds(me, {})
    assert me.build.press_mana_held == {"Frost Bomb": 0.5}
    Assumptions.hold_presses(me, "Mana", [("Orb of Storms", None, 0.2)])
    me.build.press_mana_held = {}
    Assumptions.drop_stale_holds(me, {"Mana": ()})  # (the Mana still pays for presses: pay_presses rewrites it)
    assert me.build.press_mana_held == {"Frost Bomb": 0.5, "Orb of Storms": 0.2}
