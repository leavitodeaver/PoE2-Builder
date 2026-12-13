"""FINALIZE10 (finalize-2; the manager 13 Dec 08:13): the flask fill's light form past its window (gear.FLASK_LIGHT):
a short list per slot, the best of each put on together and ONE weigh for all; failing together, one try per slot as
before. And the reserve reads that light form once it has run. Pure."""
from __future__ import annotations

from builder.search import gear as gear_mod, inner, tail_costs
from builder.search.gear import Gear
from tests.test_searchb29_flask_fill import make, opt


def weighs(g):
    count = [0]

    def reweigh():
        count[0] += 1
    return count, reweigh


def test_light_form_puts_the_best_together_with_one_weigh(monkeypatch):
    g, puts = make([opt("Lesser Mana Flask", 1.01), opt("Ultimate Mana Flask", 1.02), opt("Topaz Charm", 1.005)],
                   monkeypatch)
    options = {o.raw: o for o in g.candidates("Flask 1")}
    # (FINALIZE11, AUDIT92 A67-273: an equip-dependent what-if, the current build's score plus the option's own gain)
    g.deltas = lambda slot, raws: [(g.build.score + options[r].score - 1.0, options[r].stats) for r in raws]
    monkeypatch.setattr(gear_mod.clock, "now", lambda: 100.0)
    count, reweigh = weighs(g)
    rows = Gear.flask_fill(g, reweigh, stop=50.0)
    assert g.flask_light is True and count[0] == 1  # (one weigh for the three slots)
    assert [(r["slot"], r["name"], r["together"]) for r in rows] == [
        ("Flask 1", "Ultimate Mana Flask", 3), ("Flask 2", "Lesser Mana Flask", 3), ("Charm 1", "Topaz Charm", 3)]
    assert g.flask_left == {}


def test_light_form_scores_only_the_short_list(monkeypatch):
    many = [opt(f"Flask {i}", 1.0 + i / 1000) for i in range(10)]
    for i, o in enumerate(many):
        o.level = i  # (the short list: the highest item levels)
    seen = []
    g, _ = make(many, monkeypatch, slots=("Flask 1",), equipped={})
    inner_deltas = g.deltas
    g.deltas = lambda slot, raws: (seen.append(list(raws)), inner_deltas(slot, raws))[1]
    monkeypatch.setattr(gear_mod.clock, "now", lambda: 100.0)
    rows = Gear.flask_fill(g, None, stop=50.0)
    assert len(seen[0]) == gear_mod.BARE_SHORT and "Flask 0" not in seen[0]
    assert [r["name"] for r in rows] == ["Flask 9"] and g.flask_short == ["Flask 1"]


def test_failing_together_falls_back_to_one_try_each(monkeypatch):
    worse = opt("Ultimate Life Flask", 1.05, real=0.98)  # (the what-if read high; the weighed score fell)
    fine = opt("Lesser Life Flask", 1.01)
    g, _ = make([worse, fine], monkeypatch, slots=("Flask 1",), equipped={})
    monkeypatch.setattr(gear_mod.clock, "now", lambda: 100.0)
    count, reweigh = weighs(g)
    assert Gear.flask_fill(g, reweigh, stop=50.0) == [] and "none of the 1 best" in g.flask_left["Flask 1"]
    assert g.flask_light == "fell back" and "Flask 1" not in g.build.equipped


def test_a_flask_whose_own_what_if_lowers_the_score_cant_ride_on_another(monkeypatch):
    up = opt("Ultimate Mana Flask", 1.10)
    down = opt("Topaz Charm", 0.99)  # (its own what-if is below the start: never kept on the group's gain)
    g, _ = make([up, down], monkeypatch, slots=("Flask 1", "Charm 1"), equipped={})
    g.candidates = lambda slot: [up] if slot == "Flask 1" else [down]
    monkeypatch.setattr(gear_mod.clock, "now", lambda: 100.0)
    rows = Gear.flask_fill(g, None, stop=50.0)
    assert [r["name"] for r in rows] == ["Ultimate Mana Flask"] and "Charm 1" in g.flask_left


def test_inside_the_window_and_switch_off_are_the_per_slot_form(monkeypatch):
    g, _ = make([opt("Lesser Mana Flask", 1.01)], monkeypatch, slots=("Flask 1",), equipped={})
    monkeypatch.setattr(gear_mod.clock, "now", lambda: 100.0)
    count, reweigh = weighs(g)
    assert [r["name"] for r in Gear.flask_fill(g, reweigh, stop=500.0)] == ["Lesser Mana Flask"]
    assert g.flask_light is False and count[0] == 1
    monkeypatch.setattr(gear_mod, "FLASK_LIGHT", False)
    g, _ = make([opt("Lesser Mana Flask", 1.01)], monkeypatch, slots=("Flask 1",), equipped={})
    Gear.flask_fill(g, None, stop=50.0)
    assert g.flask_light is False


def test_the_reserve_reads_the_light_form_once_it_has_run(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    trace = [["choices", 5.2, 10.0, 10.0, 0],
             ["fillers [late fill 0.0 s, trials 0.0 s, bare fill 5.0 s, flask fill (light) 12.5 s]", 5.3, 30.0, 30.0, 0]]
    out = inner.tail_costs(trace, 0)
    assert out["flask fill (light)"] == 12.5 and "flask fill" not in out
    tail_costs.record(1, {"bare fill": 5.0, "flask fill": 200.0})
    assert tail_costs.costs(1)["fillers"] == 205.0
    tail_costs.record(1, out)
    assert tail_costs.costs(1)["fillers"] == 5.0 + 12.5


def test_no_bare_reading_reads_its_default(tmp_path, monkeypatch):  # (AUDIT91 NIT A67-228)
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    tail_costs.record(1, {"fillers": 80.0, "flask fill": 70.0})
    assert tail_costs.costs(1)["fillers"] == tail_costs.DEFAULTS["bare fill"] + 70.0
