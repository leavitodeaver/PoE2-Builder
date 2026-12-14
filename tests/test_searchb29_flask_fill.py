"""(SEARCHB29, gear.FLASK_FILL's note) finalize's filler pass fills each empty flask slot and each empty charm slot the
belt allows with the best-scoring flask / charm that keeps the score, the floors and the budget. Pure."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gear as gear_mod
from builder.search.gear import Gear


class FakeObjective:
    def deficits(self, stats):
        out = [("Str requirement", 0.5, True)] if stats.get("short_str") else []
        return out + ([("Life", stats["life_short"], False)] if stats.get("life_short") else [])

    def _weight(self, deficits):
        return sum(a for _, a, _ in deficits)

    def dps(self, stats):
        return stats.get("dps", 100.0)


def make(options, monkeypatch, charm_limit=1, slots=("Helmet", "Flask 1", "Flask 2", "Charm 1", "Charm 2"),
         equipped=None, spent=1.0):
    monkeypatch.setattr(gear_mod.wildwood10, "charm_slots", lambda build, limit: limit)
    build = SimpleNamespace(equipped=dict(equipped or {"Helmet": "worn"}), locked_slots=set(), score=1.0,
                            stats={"dps": 100.0}, spent=lambda: spent, objective=FakeObjective())
    puts = []

    def put(slot, option):  # (each slot's item adds its own (real - 1) to the score; stats are the last item's)
        puts.append((slot, option and option.name))
        if option is None:
            build.equipped.pop(slot, None)
            build.stats = {"dps": 100.0}
        else:
            build.equipped[slot] = option
            build.stats = dict(option.stats)
        build.score = 1.0 + sum(o.real - 1.0 for o in build.equipped.values() if hasattr(o, "real"))

    g = SimpleNamespace(build=build, slots=list(slots), ctx=SimpleNamespace(budget=10.0),
                        charges=SimpleNamespace(charm_limit=charm_limit), candidates=lambda slot: list(options),
                        allowed=lambda slot, o: True, left_for=lambda slot: 0.0,
                        deltas=lambda slot, raws: [(o.score, o.stats) for r in raws for o in options if o.raw == r],
                        adjusted=lambda score, o: score, put=put, settle=lambda: None)
    return g, puts


def opt(name, score, real=None, price=0.0, **stats):
    return SimpleNamespace(name=name, score=score, real=score if real is None else real, price=price, raw=name,
                           stats={"dps": 100.0, **stats})


def test_each_empty_flask_and_allowed_charm_slot_gets_the_best_flask(monkeypatch):
    g, puts = make([opt("Lesser Mana Flask", 1.01), opt("Ultimate Mana Flask", 1.02), opt("Topaz Charm", 1.005)],
                   monkeypatch)
    rows = Gear.flask_fill(g)
    assert [(r["slot"], r["name"]) for r in rows] == [("Flask 1", "Ultimate Mana Flask"), ("Flask 2", "Lesser Mana Flask"),
                                                     ("Charm 1", "Topaz Charm")]  # (Charm 2: past the belt's 1 charm)
    assert all(r["flask"] for r in rows) and "Charm 2" not in g.build.equipped and g.flask_left == {}


def test_a_flask_that_lowers_the_score_or_a_floor_is_taken_off_and_the_next_tried(monkeypatch):
    worse = opt("Ultimate Life Flask", 1.05, real=0.98)  # (the what-if read high; the weighed score fell)
    floor = opt("Gold Flask", 1.04, life_short=0.2)
    fine = opt("Lesser Life Flask", 1.01)
    g, _ = make([worse, floor, fine], monkeypatch, slots=("Flask 1",), equipped={})
    rows = Gear.flask_fill(g)
    assert rows == [] and "Flask 1" not in g.build.equipped  # (only FLASK_FILL_TRIES = 2 tried: both refused)
    assert "none of the 2 best" in g.flask_left["Flask 1"]
    monkeypatch.setattr(gear_mod, "FLASK_FILL_TRIES", 3)
    g, _ = make([worse, floor, fine], monkeypatch, slots=("Flask 1",), equipped={})
    assert [r["name"] for r in Gear.flask_fill(g)] == ["Lesser Life Flask"]


def test_a_game_limit_flask_is_never_put_and_a_filled_or_locked_slot_is_left(monkeypatch):
    g, puts = make([opt("Heavy Flask", 1.2, short_str=True)], monkeypatch, slots=("Flask 1",), equipped={})
    assert Gear.flask_fill(g) == [] and puts == [] and "game-limit" in g.flask_left["Flask 1"]
    g, puts = make([opt("Lesser Mana Flask", 1.01)], monkeypatch, slots=("Flask 1", "Flask 2"),
                   equipped={"Flask 1": "worn"})
    g.build.locked_slots = {"Flask 2"}
    assert Gear.flask_fill(g) == [] and puts == []


def test_the_filler_row_says_flask(monkeypatch):
    g, _ = make([opt("Lesser Mana Flask", 1.01)], monkeypatch, slots=("Flask 2",), equipped={})
    g.fillers, g.late_rows = Gear.flask_fill(g), []
    rows = Gear.filler_rows(g)
    assert len(rows) == 1 and "flask or charm" in rows[0]["play"] and "No rare" not in rows[0]["play"]


def test_a_base_another_flask_slot_holds_is_not_offered_again(monkeypatch):
    mana = opt("Ultimate Mana Flask", 1.02)
    g, _ = make([mana, opt("Ultimate Life Flask", 1.001)], monkeypatch, slots=("Flask 1", "Flask 2"), equipped={})
    rows = Gear.flask_fill(g)
    assert [(r["slot"], r["name"]) for r in rows] == [("Flask 1", "Ultimate Mana Flask"), ("Flask 2", "Ultimate Life Flask")]


def test_the_switch_default():
    assert gear_mod.FLASK_FILL is True


def test_the_result_says_why_a_flask_slot_is_left_empty():
    """SEARCHB30 (POE2T21031: Flask 2 empty, no reason in the result): empty_slots carries flask_fill's reasons too."""
    from types import SimpleNamespace

    from builder.search.inner import empty_slot_reasons

    gear = SimpleNamespace(empty_left={"Gloves": "no item"}, flask_left={"Flask 2": "none kept the score"})
    assert empty_slot_reasons(gear) == {"Gloves": "no item", "Flask 2": "none kept the score"}
    assert empty_slot_reasons(SimpleNamespace()) == {}


def test_past_the_fillers_window_each_slot_gets_one_try_not_none(monkeypatch):
    """SEARCHB30 (AUDIT89 A67-195): bounded past fill_empty's stop, never skipped."""
    worse = opt("Ultimate Life Flask", 1.05, real=0.98)
    fine = opt("Lesser Life Flask", 1.01)
    monkeypatch.setattr(gear_mod, "FLASK_LIGHT", False)  # (FINALIZE10: the per-slot form; its light form in test_finalize10b)
    g, puts = make([worse, fine], monkeypatch, slots=("Flask 1",), equipped={})
    monkeypatch.setattr(gear_mod.clock, "now", lambda: 100.0)
    assert Gear.flask_fill(g, stop=50.0) == [] and "none of the 1 best" in g.flask_left["Flask 1"]
    assert [p for p in puts if p[1]] == [("Flask 1", "Ultimate Life Flask")]
    g, _ = make([worse, fine], monkeypatch, slots=("Flask 1",), equipped={})
    assert [r["name"] for r in Gear.flask_fill(g, stop=500.0)] == ["Lesser Life Flask"]  # (inside it: both tries)
