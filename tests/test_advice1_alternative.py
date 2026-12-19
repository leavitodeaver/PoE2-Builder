"""(ADVICE1; THE USER's card 12 Dec 2026: "keep the main skill above half the damage, and provide some alternative advice
when delivering the results if it finds a way to do significantly more damage using a different setup"). Pure tests of
builder/search/advice.py and its hooks: the watch never changes a score; it keeps rule-breaking readings by their other
misses; the result advises only for a reading on the delivered build's requirement basis (the manager 13 Dec 14:57) and
past the margin."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.request.schema import Objective as Goal
from builder.search import advice, involvement
from builder.search.objective import Objective

INV = (involvement.LABEL, 0.8, False)
LIFE = "Life"
RES = "Cold resistance"


def stand_in(full=True, cls=Objective):
    """A real Objective's score / deficits with the heavy parts replaced (value, _deficits, involved_rows)."""
    o = object.__new__(cls)
    o.base_full, o.extra = full, False  # (Objective.full: base_full or extra)
    o.points_slack = 0.0
    o.goal = Goal.BOSS
    o.involvement = {"main": "Spark", "weights": {}, "main_gems": ()}
    o.floor_deltas = []
    o.multipliers = {}
    o.value = lambda s: s["v"]
    o.dps = lambda s: s["v"]
    o._deficits = lambda s: list(s["found"])
    o.involved_rows = lambda s: s["rows"]
    o.penalty = lambda s: o._weight(o.deficits(s))
    return o


def reading(v, found, spark=0.1):
    return {"v": v, "found": found,
            "rows": [{"name": "Spark", "dps": v * spark, "weight": 1.0, "why": "the main"},
                     {"name": "Comet", "dps": v * (1 - spark), "weight": 0.0, "why": "deals its damage on its own"}]}


def kept(o, mode="full"):
    return [e for f in o.alt_recorder.fronts[mode].values() for e in f]


def final(dps=1000.0, deficits=(), share=None):
    return {"dps": dps, "deficits": [{"label": l, "amount": a, "hard": h} for l, a, h in deficits],
            "involvement": {"share": share} if share is not None else None,
            "groups": [{"gems": [{"name": "Spark", "support": False}, {"name": "Arcane Tempo", "support": True}]}],
            "gear": {"Weapon 1": {"name": "Wand", "base": "Wand"}}}


def test_other_misses():
    assert advice.other_misses([INV]) == {}
    assert advice.other_misses([INV, ("Survive", 0.3, None)]) == {}  # (a soft floor: not counted)
    assert advice.other_misses([INV, (RES, 0.1, False), ("Spirit", 0.2, True)]) == {RES: 0.1, "Spirit": 0.2}
    assert advice.other_misses([(RES, 0.1, False)]) is None  # (not a rule-breaker)
    assert advice.breaks_only_named_main([INV]) and not advice.breaks_only_named_main([INV, (RES, 0.1, False)])


def test_score_is_unchanged_and_readings_kept_by_pattern():
    o = stand_in()
    rs = [reading(1000.0, []), reading(1500.0, [INV]), reading(3000.0, [INV]),
          reading(9000.0, [INV, (RES, 0.2, False)]), reading(2000.0, [INV])]
    scores = [o.score(s) for s in rs]
    o2 = stand_in()
    o2.involvement = None  # (no main named: no watch)
    assert scores == [o2.score(s) for s in rs]  # (the watch changes no score)
    assert getattr(o2, "alt_recorder", None) is None
    rec = o.alt_recorder
    assert rec.seen == 4
    clean = rec.fronts["full"][""]
    assert [e["dps"] for e in clean] == [3000.0]  # (1500 beaten by 3000; 2000 beaten on arrival)
    assert clean[0]["share"] == pytest.approx(0.1) and [x["name"] for x in clean[0]["sources"]] == ["Comet", "Spark"]
    assert [e["dps"] for e in rec.fronts["full"][RES]] == [9000.0]


def test_a_front_keeps_lower_dps_with_smaller_misses():
    o = stand_in()
    o.score(reading(9000.0, [INV, (RES, 0.5, False)]))
    o.score(reading(6000.0, [INV, (RES, 0.1, False)]))  # (less DPS but a smaller miss: kept)
    o.score(reading(5000.0, [INV, (RES, 0.3, False)]))  # (beaten by 6000 on both)
    assert sorted(e["dps"] for e in o.alt_recorder.fronts["full"][RES]) == [6000.0, 9000.0]


def test_the_delivered_basis_bt8_case():
    """POE2T24600 (bt8): the delivered build missed Life and the resistances itself; a rule-breaker missing the same,
    by no more, qualifies; one missing a requirement the delivered build meets, or missing more, doesn't."""
    o = stand_in()
    o.score(reading(9000.0, [INV, (LIFE, 0.6, False)]))  # (misses Life by MORE than the delivered build)
    o.score(reading(4000.0, [INV, (LIFE, 0.4, False), (RES, 0.9, False)]))  # (no worse on both)
    o.score(reading(8000.0, [INV, ("Spirit", 0.1, True)]))  # (a game limit the delivered build meets)
    pooled = advice.better(None, advice.task_field(o))
    fin = final(1000.0, [(LIFE, 0.5, False), (RES, 0.9, False), (involvement.LABEL, 0.3, False)], share=0.37)
    out = advice.advise("Spark", pooled, fin)
    assert out is not None and out["dps"] == 4000.0 and out["also_misses"] == [RES, LIFE]
    assert out["delivered_meets_rule"] is False
    assert "doesn't meet that rule either" in out["text"] and "also misses Cold resistance, Life" in out["text"]
    # the old 'misses nothing else' test would have let none through
    assert not any(advice.breaks_only_named_main([INV, (LIFE, 0.4, False)]) for _ in [0])
    # a delivered build meeting everything: only clean readings qualify
    assert advice.advise("Spark", pooled, final(1000.0)) is None
    o.score(reading(2000.0, [INV]))
    assert advice.advise("Spark", advice.better(None, advice.task_field(o)), final(1000.0))["dps"] == 2000.0


def test_switch_off(monkeypatch):
    monkeypatch.setattr(advice, "ON", False)
    o = stand_in()
    o.score(reading(3000.0, [INV]))
    assert getattr(o, "alt_recorder", None) is None
    assert advice.task_field(o) is None


def test_commit_reads_the_held_setup_once():
    o = stand_in()
    s = reading(3000.0, [INV])
    o.score(s)
    groups = [{"gems": [{"name": "Spark", "support": False}, {"name": "Arcane Tempo", "support": True}]},
              {"gems": [{"name": "Cast on Critical", "support": False}, {"name": "Comet", "support": False}]}]
    calls = []
    build = SimpleNamespace(objective=o, stats=s, equipped={"Weapon 1": SimpleNamespace(name="Storm Spire", base="Staff")},
                            groups=lambda: calls.append(1) or groups)
    advice.on_commit(build)
    advice.on_commit(build)  # (pending cleared: one read)
    assert calls == [1]
    setup = kept(o)[0]["setup"]
    assert setup["groups"][1] == {"skill": "Cast on Critical", "also": ["Comet"], "supports": [], "enabled": True}
    assert setup["gear"] == {"Weapon 1": "Storm Spire (Staff)"}
    o.score(reading(4000.0, [INV]))  # (a what-if reading: the build holds other stats, no read)
    advice.on_commit(SimpleNamespace(objective=o, stats={}, groups=lambda: calls.append(2) or groups))
    assert calls == [1] and kept(o)[0]["dps"] == 4000.0 and kept(o)[0]["setup"] is None


def test_a_press_past_the_fight_is_forgotten():
    o = stand_in()
    o.score(reading(3000.0, [INV]))
    marked = advice.mark(o)
    o.score(reading(8000.0, [INV]))
    o.score(reading(9000.0, [INV, (RES, 0.1, False)]))
    assert max(e["dps"] for e in kept(o)) == 9000.0
    advice.forget_since(o, marked)
    assert [e["dps"] for e in kept(o)] == [3000.0] and o.alt_recorder.dropped == 1
    marked = advice.mark(o)
    advice.forget_since(o, marked)  # (nothing new: nothing undone)
    assert o.alt_recorder.dropped == 1


def test_pooling_over_tasks():
    a, b = stand_in(), stand_in()
    a.score(reading(100.0, [INV]))
    b.score(reading(300.0, [INV]))
    b.score(reading(500.0, [INV, (RES, 0.1, False)]))
    pooled = advice.better(advice.better(None, advice.task_field(a)), advice.task_field(b))
    assert [e["dps"] for e in pooled["fronts"]["full"][""]] == [300.0]
    assert [e["dps"] for e in pooled["fronts"]["full"][RES]] == [500.0]
    assert pooled["seen"] == 3 and advice.watch(pooled)["kept"] == 3
    assert advice.better(pooled, None) is pooled


def test_many_patterns_are_bounded():
    o = stand_in()
    for i in range(advice.MAX_KEYS + 5):
        o.score(reading(1000.0 + i, [INV, (f"floor {i}", 0.1, False)]))
    fronts = o.alt_recorder.fronts["full"]
    assert len(fronts) == advice.MAX_KEYS and "floor 0" not in fronts  # (the lowest-DPS patterns dropped)


def test_advice_fires_only_past_the_margin():
    assert advice.MARGIN == 0.25
    o = stand_in()
    o.score(reading(1240.0, [INV]))
    assert advice.advise("Spark", advice.better(None, advice.task_field(o)), final()) is None  # (24%)
    o2 = stand_in()
    s = reading(1250.0, [INV], spark=0.08)
    o2.score(s)
    groups = [{"gems": [{"name": "Spark", "support": False}, {"name": "Controlled Destruction", "support": True}]},
              {"gems": [{"name": "Cast on Critical", "support": False}, {"name": "Comet", "support": False}]}]
    advice.on_commit(SimpleNamespace(objective=o2, stats=s, equipped={"Weapon 1": SimpleNamespace(name="Storm Spire",
                                                                                                  base="Staff")},
                                     groups=lambda: groups))
    pooled = advice.better(None, advice.task_field(o2))
    assert advice.advise(None, pooled, final()) is None  # (no main named)
    out = advice.advise("Spark", pooled, final())
    assert out["gain"] == pytest.approx(0.25) and out["confidence"] == "LOW" and out["also_misses"] == []
    assert out["takes_over"] == ["Comet"] and "8%" in out["breaks"]
    ch = out["changes"]
    assert ch["skills_added"] == [{"skill": "Cast on Critical", "supports": []}]
    assert ch["supports"] == [{"skill": "Spark", "add": ["Controlled Destruction"], "remove": ["Arcane Tempo"]}]
    assert ch["gear"] == [{"slot": "Weapon 1", "alternative": "Storm Spire (Staff)", "delivered": "Wand"}]
    text = out["text"]
    assert "1,250 boss DPS" in text and "25% more" in text and "breaks your named-main rule" in text
    assert "Comet (92%)" in text and "Cast on Critical" in text and "name Comet as the main skill" in text


def test_points_slack_screen_is_not_watched_a67_245():
    o = stand_in()
    o.points_slack = float("inf")
    o.score(reading(9000.0, [INV]))
    assert getattr(o, "alt_recorder", None) is None
    o.points_slack = 0.0
    o.score(reading(3000.0, [INV]))
    assert kept(o)[0]["dps"] == 3000.0


def test_modes_kept_apart_a67_244():
    m, f = stand_in(full=False), stand_in(full=True)
    m.score(reading(9000.0, [INV]))
    f.score(reading(2000.0, [INV]))
    assert kept(m, "main")[0]["mode"] == "main" and not kept(m, "full")
    pooled = advice.better(advice.task_field(m), advice.task_field(f))
    out = advice.advise("Spark", pooled, final())
    assert out["dps"] == 2000.0 and out["mode"] == "full" and "main group's DPS only" not in out["text"]
    out = advice.advise("Spark", advice.better(None, advice.task_field(m)), final())
    assert out["mode"] == "main" and "main group's DPS only" in out["text"]


def test_wording_nits():
    o = stand_in()
    o.score({"v": 5000.0, "found": [INV], "rows": [
        {"name": "Spark", "dps": 2750.0, "weight": 0.8, "why": ""}, {"name": "Comet", "dps": 2250.0, "weight": 0.0, "why": ""}]})
    out = advice.advise("Spark", advice.better(None, advice.task_field(o)), final(share=0.7))
    assert "Its damage outside the main comes from Comet (45%)" in out["text"]
    assert "Most of its damage" not in out["text"] and out["delivered_meets_rule"] is True


def test_result_page_never_prints_null_a67_243():
    js = (Path(__file__).resolve().parents[1] / "builder" / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "...(result.alternative_advice ? [alternativeAdvice(result.alternative_advice)] : [])," in js
    assert "\n  alternativeAdvice(result.alternative_advice)," not in js


def test_same_gear_played_differently_bt8_poe2t24601():
    """POE2T24601 (bt8): the alternative held the delivered build's gems and items; its play differed (press rates, the
    main's time share): the advice says so instead of an empty change list."""
    from builder.search import models

    o = stand_in()
    o.press_scales = {models.MAIN_TIME: 0.12}
    s = reading(2000.0, [INV])
    o.score(s)
    setattr(o, models.PRESS_CHOICES, {"Bow Shot": 2.5})
    groups = [{"gems": [{"name": "Spark", "support": False}, {"name": "Arcane Tempo", "support": True}]}]
    advice.on_commit(SimpleNamespace(objective=o, stats=s, equipped={"Weapon 1": {"name": "Wand", "base": "Wand"}},
                                     groups=lambda: groups))
    out = advice.advise("Spark", advice.better(None, advice.task_field(o)), final())
    ch = out["changes"]
    assert ch["read"] and not ch["skills_added"] and not ch["supports"] and not ch["gear"]
    assert ch["press"] == [{"skill": "Bow Shot", "alternative": 2.5, "delivered": 0.0}] and ch["main_time"] == 0.12
    assert "uses Bow Shot 2.5 times a second (this build: 0)" in out["text"]
    assert "Spark gets 12% of your time in it" in out["text"]
    setattr(o, models.PRESS_CHOICES, {})
    o2 = stand_in()
    s2 = reading(2000.0, [INV])
    o2.score(s2)
    advice.on_commit(SimpleNamespace(objective=o2, stats=s2, equipped={"Weapon 1": {"name": "Wand", "base": "Wand"}},
                                     groups=lambda: groups))
    out = advice.advise("Spark", advice.better(None, advice.task_field(o2)), final())
    assert "this build's gems and items: the difference is in how it's played" in out["text"]


def test_a_source_under_one_percent_takes_nothing_over():
    o = stand_in()
    o.score({"v": 1000.0, "found": [INV], "rows": [
        {"name": "Spark", "dps": 100.0, "weight": 1.0, "why": ""}, {"name": "Comet", "dps": 895.0, "weight": 0.0, "why": ""},
        {"name": "computed outside PoB", "dps": 5.0, "weight": 0.0, "why": ""}]})
    out = advice.advise("Spark", advice.better(None, advice.task_field(o)), final(100.0))
    assert out["takes_over"] == ["Comet"] and "computed outside PoB" not in out["text"]


def test_gemr35_the_watch_says_why_the_advice_did_or_didnt_fire():
    """(GEMR35, POE2T34618: bt8 saw 93 rule-breakers and gave no advice, and the result couldn't say why) the watch
    carries the best kept reading's DPS, the best qualifying one's and the DPS it needed; without the delivered build,
    as before."""
    pooled = {"seen": 2, "kept": 2, "snapshots": 0, "snapshot_seconds": 0.0, "dropped": 0,
              "fronts": {"full": {"a": [{"dps": 300.0, "misses": {LIFE: 5.0}}],
                                  "b": [{"dps": 140.0, "misses": {}}]}, "main": {}}}
    final = {"dps": 125.0, "deficits": []}
    w = advice.watch(pooled, final)
    assert w["best_kept_dps"] == 300.0 and w["best_qualifying_dps"] == 140.0 and w["needed_dps"] == 156.2
    assert w["best_qualifying_mode"] == "full" and w["best_kept_blocked_by"] == {LIFE: [5.0, 0.0]}
    assert advice.advise("Toxic Growth", pooled, final) is None  # (140 < 156.25: under the margin)
    assert set(advice.watch(pooled)) == set(advice.WATCH_KEYS) | {"batch_best_dps"}


def test_gemr35_a_request_floor_may_be_worse_within_the_tolerance_and_the_text_says_so():
    """(GEMR35; the manager 19 Dec 08:47, option (a)) POE2T34620's bt8: a 4,332.7 DPS reading short of the Life floor by
    41.8% against the delivered 40.7% now qualifies (within 5 points) and the text names the extra Life; 6 points worse
    doesn't; a game limit stays strict."""
    final = {"dps": 124.9, "deficits": [{"label": LIFE, "amount": 0.4071, "hard": False}]}
    near = {"dps": 4332.7, "misses": {LIFE: 0.4182}, "share": 0.045, "sources": [], "setup": None, "mode": "full"}
    pooled = {"seen": 1, "kept": 1, "snapshots": 0, "snapshot_seconds": 0.0, "dropped": 0,
              "fronts": {"full": {LIFE: [near]}, "main": {}}}
    got = advice.advise("Toxic Growth", pooled, final)
    assert got is not None and got["dps"] == 4332.7
    assert got["worse_misses"] == [{"requirement": LIFE, "short": 0.4182, "delivered_short": 0.4071}]
    assert "needs about 1% more of your Life requirement" in got["text"] and "42% short" in got["text"]
    assert advice.watch(pooled, final)["best_kept_blocked_by"] == {}
    far = dict(near, misses={LIFE: 0.4071 + 0.06})
    assert not advice.qualifies(far, advice.delivered_misses(final))
    # a request floor the delivered build meets: up to 5 points short qualifies, said as such
    meets = {"dps": 125.0, "deficits": []}
    small = dict(near, misses={RES: 0.03})
    assert advice.qualifies(small, {})
    assert "falls 3% short of your Cold resistance requirement, which this build meets" in advice.advise(
        "Toxic Growth", {**pooled, "fronts": {"full": {RES: [small]}, "main": {}}}, meets)["text"]
    # a game limit: no tolerance, worse or new
    limit = dict(near, misses={LIFE: 0.4182}, limits=[LIFE])
    assert not advice.qualifies(limit, advice.delivered_misses(final))
    assert not advice.qualifies(dict(near, misses={"Strength requirement": 0.01}, limits=["Strength requirement"]), {})


def test_gemr35_a_whatif_reading_records_its_setup_and_the_change_tried(monkeypatch):
    """(GEMR35; the manager 19 Dec 08:59) a rule-breaking reading scored as a WHAT-IF (a batch case the build doesn't
    hold) gets the build's setup at that moment and the case's change in plain words, when it is its pattern's top; the
    advice row and text show them. Only a pattern's top reading is read (bounded)."""
    groups = [{"index": 1, "gems": [{"name": "Toxic Growth"}, {"name": "Pierce", "support": True}]},
              {"index": 2, "gems": [{"name": "Concussive Runes"}, {"name": "Scattershot", "support": True}]}]
    rec = advice.Recorder()
    entry = {"dps": 3412.9, "misses": {LIFE: 0.4182}, "share": 0.04, "mode": "full", "setup": None,
             "sources": [{"name": "Concussive Runes", "share": 0.86, "involved": 0.0}]}
    rec.fronts["full"][LIFE] = [entry]
    stats = {}
    rec.pending = (stats, entry)
    build = SimpleNamespace(objective=SimpleNamespace(alt_recorder=rec, press_scales={}), groups=lambda: groups,
                            equipped={"Weapon 1": {"name": "Dueling Bow"}},
                            ctx=SimpleNamespace(nodes={}, gems={"Fork": {"support": True}}))
    monkeypatch.setattr("builder.search.models.press_choices", lambda b: {})
    advice.on_whatif(build, "gemDeltas", {"group": 2, "slot": 3, "gem": "Fork"}, stats)
    assert entry["whatif"] == ["puts Fork into Concussive Runes's group"] and rec.snapshots == 1
    assert [g["skill"] for g in entry["setup"]["groups"]] == ["Toxic Growth", "Concussive Runes"]
    assert entry["setup"]["groups"][1]["supports"] == ["Scattershot", "Fork"]  # (the case applied: as it was scored)
    final = {"dps": 148.9, "deficits": [{"label": LIFE, "amount": 0.4071, "hard": False}], "groups": [groups[0]],
             "gear": {"Weapon 1": {"name": "Dueling Bow"}}}
    pooled = {**advice.task_field(build.objective)}
    got = advice.advise("Toxic Growth", pooled, final)
    assert got["whatif"] == ["puts Fork into Concussive Runes's group"] and got["setup"]["groups"][1]["supports"] == ["Scattershot", "Fork"]
    assert "it adds Concussive Runes with Scattershot, Fork" in got["text"]
    assert "on that build the search tried: puts Fork into Concussive Runes's group" in got["text"]
    assert "its skills: Concussive Runes with Scattershot, Fork" in got["text"] and "weren't recorded" not in got["text"]
    # a reading that isn't its pattern's top: no snapshot
    other = dict(entry, dps=10.0, setup=None)
    rec.fronts["full"][LIFE].append(other)
    rec.pending = (stats, other)
    advice.on_whatif(build, "gemDeltas", {"group": 2, "slot": 3, "gem": "Fork"}, stats)
    assert other["setup"] is None and rec.snapshots == 1


def test_gemr35_describe_case_kinds():
    nodes = {7: {"name": "Heavy Draw"}}
    raw = "Item Class: Bows\nRarity: Unique\nDeath's Harp\nRecurve Bow\n--------\n+1 to Level"
    assert advice.item_label(raw) == "Death's Harp (Recurve Bow)"
    assert advice.describe_case("itemDeltas", {"slot": "Weapon 1", "raw": raw}) == ["wears Death's Harp (Recurve Bow) in Weapon 1"]
    assert advice.describe_case("nodeDeltas", {"add": [7, 8]}, nodes=nodes) == ["allocates Heavy Draw, node 8"]
    assert advice.describe_case("gemDeltas", {"newGroup": ["Concussive Runes", "Fork"]}) == ["adds the skill group Concussive Runes + Fork"]
    assert advice.describe_case("characterRuneDeltas", {"slot": "Helmet", "rune": "Iron Rune"}) == ["socket Iron Rune in Helmet"]
    assert advice.describe_case("other", {"x": 1}) == [] and advice.describe_case("gemDeltas", None) == []


def test_gemr35_apply_case_puts_the_tried_gem_or_item_in_the_setup():
    setup = {"groups": [{"skill": "Toxic Growth", "also": [], "supports": ["Pierce"], "enabled": True}],
             "gear": {"Weapon 1": "Dueling Bow"}, "press": {}, "main_time": None}
    groups = [{"index": 1, "gems": [{"name": "Toxic Growth"}, {"name": "Pierce", "support": True}]}]
    got = advice.apply_case(setup, "gemDeltas", {"group": 1, "slot": 3, "gem": "Concussive Runes"}, groups)
    assert got["groups"][0]["also"] == ["Concussive Runes"] and setup["groups"][0]["also"] == []  # (a copy)
    swap = advice.apply_case(setup, "gemDeltas", {"group": 1, "slot": 2, "gem": "Fork"}, groups, lambda n: n == "Fork")
    assert swap["groups"][0]["supports"] == ["Fork"]
    new = advice.apply_case(setup, "gemDeltas", {"newGroup": ["Concussive Runes", "Fork"]}, groups, lambda n: n == "Fork")
    assert new["groups"][-1] == {"skill": "Concussive Runes", "also": [], "enabled": True, "supports": ["Fork"]}
    raw = "\n".join(["Rarity: Unique", "Lioneye's Glare", "Heavy Bow"])
    assert advice.apply_case(setup, "itemDeltas", {"slot": "Weapon 1", "raw": raw})["gear"]["Weapon 1"] == (
        "Lioneye's Glare (Heavy Bow)")
    assert advice.apply_case(setup, "nodeDeltas", {"add": [1]}) == {**setup, "groups": setup["groups"], "gear": setup["gear"]}


def test_gemr35_a_batch_whatif_is_not_watched():
    """(GEMR35, POE2T34624: bt8's 3,412.9 DPS "alternative" was a gemDeltas batch case, Concussive Runes read at PoB's
    nonstop shockwave because the case's models never ran) a rule-breaker scored while Build._deltas flags a batch isn't
    kept, only counted; the same reading scored outside a batch (a held build or a settled trial) is."""
    o = stand_in()
    setattr(o, advice.BATCH_FLAG, True)
    o.score(reading(9000.0, [INV]))
    assert kept(o) == [] and o.alt_recorder.batch_skipped == 1
    setattr(o, advice.BATCH_FLAG, False)
    o.score(reading(9000.0, [INV]))
    assert [e["dps"] for e in kept(o)] == [9000.0]
    assert advice.task_field(o)["batch_skipped"] == 1


def test_gemr36_the_best_batch_rule_breaker_per_pattern_is_a_trial_candidate():
    """(GEMR36; the MANAGER DECISION 19 Dec) a batch rule-breaker is still not kept, but the best one per (mode, pattern)
    the front doesn't beat is remembered; batch_picks gives those past MARGIN over the build's DPS, best first; a
    pattern already tried at a higher batch DPS gets no second trial."""
    o = stand_in()
    setattr(o, advice.BATCH_FLAG, True)
    advice.batch_begin(o)
    low, high, other = reading(400.0, [INV, (LIFE, 0.4, False)]), reading(900.0, [INV, (LIFE, 0.4, False)]), reading(
        500.0, [INV, (RES, 0.2, False)])
    for i, r in enumerate((low, high, other, reading(100.0, [INV, (RES, 0.1, False)]))):
        o.alt_case = i  # (Build._scored's case index, advice.CASE_FIELD)
        o.score(r)
    assert kept(o) == [] and o.alt_recorder.batch_skipped == 4
    picks = advice.batch_picks(o, 360.0)  # (x1.25 = 450: the 100 reading can't be advised)
    assert [(p[0], p[1]) for p in picks] == [(1, 900.0), (2, 500.0)] and o.alt_recorder.batch_under_margin == 0
    assert advice.batch_picks(o, 0.0) == []  # (taken: cleared)
    o.alt_case = None
    o.score(reading(5000.0, [INV, (RES, 0.3, False)]))  # (scored outside Build._scored's cases: no index, no trial)
    assert advice.batch_picks(o, 0.0) == []
    o.alt_case = 7
    advice.batch_tried(o, ("full", LIFE), 900.0, 1.5)
    advice.batch_begin(o)
    o.score(reading(800.0, [INV, (LIFE, 0.4, False)]))  # (lower than the one tried for its pattern)
    o.score(reading(950.0, [INV, (RES, 0.1, False)]))
    assert [p[1] for p in advice.batch_picks(o, 0.0)] == [950.0]
    f = advice.task_field(o)
    assert (f["batch_trials"], f["batch_trial_seconds"]) == (1, 1.5)
    # a kept reading that beats the case on its pattern: not a candidate
    setattr(o, advice.BATCH_FLAG, False)
    o.score(reading(2000.0, [INV, (LIFE, 0.3, False)]))
    setattr(o, advice.BATCH_FLAG, True)
    advice.batch_begin(o)
    o.score(reading(1500.0, [INV, (LIFE, 0.4, False)]))
    assert advice.batch_picks(o, 0.0) == []


def test_gemr36_switch_off_keeps_gemr35s_skip(monkeypatch):
    monkeypatch.setattr(advice, "TRIALS", False)
    o = stand_in()
    setattr(o, advice.BATCH_FLAG, True)
    advice.batch_begin(o)
    o.alt_case = 0
    o.score(reading(900.0, [INV]))
    assert advice.batch_picks(o, 0.0) == [] and o.alt_recorder.batch_skipped == 1


def _trial_build(real_v, base_v=100.0):
    """A Build with a stand-in engine: gemDeltas reads every case at 9,000 DPS (the batch over-read); the settled trial
    of the case reads `real_v` (its models run); the base build `base_v`."""
    from builder.search.state import Build

    class Plain(Objective):
        fields = []  # (no engine fields: the stand-in engine reads none)

    b = object.__new__(Build)
    o = stand_in(cls=Plain)
    o.prepare = lambda s: s
    b.objective = o
    groups = [{"index": 1, "enabled": True, "gems": [
        {"name": "Toxic Growth", "level": 20, "quality": 0, "enabled": True, "support": False},
        {"name": "Pierce", "level": 20, "quality": 0, "enabled": True, "support": True}]}]
    log = []
    state = {"group": None}
    base = reading(base_v, [], spark=1.0)

    def call(method, **kw):
        log.append((method, kw))
        if method == "gemDeltas":
            return {"results": [reading(9000.0, [INV]) for _ in kw["cases"]]}
        if method == "setGroup":
            state["group"] = kw.get("gems")
            return {"group": {"index": kw.get("index") or 2}}
        if method == "stats":
            names = [g["name"] for g in state["group"] or []]
            return dict(reading(real_v, [INV]) if "Concussive Runes" in names else base)
        return {}

    b.call, b.stats, b.score, b.evals = call, base, 0.0, 0
    b.started, b.stop_at, b.stopped = -1000.0, None, False
    b._gem_trial, b._uptime_reweigh, b.model_gem = False, False, None
    b.groups = lambda: groups
    b.added_stats = lambda: {}
    b.tick = lambda: None
    b.gem_settle = lambda: None
    b.refresh = lambda: None
    b.snapshot = lambda: {"snap": True}
    b.restore = lambda s: log.append(("restore", s))
    b.equipped = {}
    b.ctx = SimpleNamespace(nodes={}, gems={"Concussive Runes": {"support": True}, "Fork": {"support": True}})
    return b, log, state


def test_gemr36_a_batch_rule_breaker_gets_one_settled_trial_and_only_the_settled_reading_is_kept(monkeypatch):
    """(GEMR36) gem_deltas: the batch reads the case at 9,000 DPS (not kept); its trial (the group set, settled, scored)
    reads it at its real 2,000, which the watch keeps with the setup holding the tried gem; the group is put back. A
    second batch of the same pattern reading no higher gets no second trial."""
    from builder import clock

    monkeypatch.setattr("builder.search.models.press_choices", lambda b: {})
    monkeypatch.setattr("builder.search.state.judge_enabled", lambda: False)
    t = iter(range(10 ** 6))
    monkeypatch.setattr(clock, "now", lambda: float(next(t)) * 0.001)
    b, log, state = _trial_build(2000.0)
    case = {"group": 1, "slot": 3, "gem": "Concussive Runes"}
    scored = b.gem_deltas([case])
    assert scored[0][0] == stand_in().score(reading(9000.0, [INV]))  # (the search's own reading: unchanged)
    assert [e["dps"] for e in kept(b.objective)] == [2000.0]  # (the settled reading, not the batch's 9,000)
    sets = [kw["gems"] for m, kw in log if m == "setGroup"]
    assert [g["name"] for g in sets[0]] == ["Toxic Growth", "Pierce", "Concussive Runes"]
    assert [g["name"] for g in sets[-1]] == ["Toxic Growth", "Pierce"] and state["group"] == sets[-1]  # (put back)
    entry = kept(b.objective)[0]
    assert entry["setup"]["groups"][0]["supports"] == ["Pierce", "Concussive Runes"]
    assert entry["whatif"] == ["puts Concussive Runes into Toxic Growth's group"]
    rec = b.objective.alt_recorder
    assert (rec.batch_trials, rec.batch_skipped) == (1, 1)
    b.gem_deltas([case])
    assert rec.batch_trials == 1  # (the same pattern at the same batch DPS: no second trial)


def test_gemr36_a_phantom_batch_reading_leaves_nothing_to_advise(monkeypatch):
    """(GEMR36, bt8's phantom) the trial reads the case's real DPS at the build's own level: past no margin, the watch
    keeps it but advise() doesn't fire; a case under MARGIN over the build isn't tried at all."""
    from builder import clock

    monkeypatch.setattr("builder.search.models.press_choices", lambda b: {})
    monkeypatch.setattr("builder.search.state.judge_enabled", lambda: False)
    t = iter(range(10 ** 6))
    monkeypatch.setattr(clock, "now", lambda: float(next(t)) * 0.001)
    b, log, _ = _trial_build(90.0)
    b.gem_deltas([{"group": 1, "slot": 3, "gem": "Concussive Runes"}])
    assert b.objective.alt_recorder.batch_trials == 1
    assert advice.advise("Spark", advice.task_field(b.objective), final(dps=100.0)) is None
    b2, log2, _ = _trial_build(2000.0, base_v=8000.0)  # (9,000 < 8,000 x 1.25: no trial)
    b2.gem_deltas([{"group": 1, "slot": 3, "gem": "Concussive Runes"}])
    assert b2.objective.alt_recorder.batch_trials == 0 and not [m for m, _ in log2 if m == "setGroup"]


def test_gemr36_a_case_the_builds_own_trials_settled_is_counted_not_tried_again(monkeypatch):
    """(GEMR36, POE2T34804: bt8's top batch cases were SEARCHB6 hooked supports, already settled by the hooked trial,
    whose settled reading broke no rule) such a case isn't tried twice: batch_rescored counts it."""
    from builder import clock

    t = iter(range(10 ** 6))
    monkeypatch.setattr(clock, "now", lambda: float(next(t)) * 0.001)
    b, log, _ = _trial_build(2000.0)
    advice.recorder(b.objective)
    held = (1.0, {})
    scored = [held]
    b._alt_picks = ("gemDeltas", [(0, held, 9000.0, ("full", ""))])
    scored[0] = (0.5, {})  # (the hooked trial's settled reading replaced the batch one)
    b._alt_trials([{"group": 1, "slot": 3, "gem": "Concussive Runes"}], scored)
    rec = b.objective.alt_recorder
    assert (rec.batch_rescored, rec.batch_trials) == (1, 0) and not [m for m, _ in log if m == "setGroup"]
