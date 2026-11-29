"""JEWEL9: "one more jewel round" as a part the user chooses to optimize (SEARCHD1's Optimize-one-part path, focus kind
"jewels"), not a default (the manager, 29 Nov 07:10: the finishing round lifted a finished build x1.534, POE2T8719, but lost
x0.530 as a default on the 2b75b 3-seed gates). What it may change: every jewel, the tree, and the items the full round's
own trials change (jewel-socket uniques, Cadigan's Epiphany, Zarokh's Gift); everything else is held."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import ROOT
from builder.request.schema import BuildRequest, FocusKind
from builder.search import focus as focus_mod
from builder.search.jewels import ZAROKH, focus_view, jewel_slot, round_change

CODE = ROOT / "benchmarks" / "reference" / "2b75c.txt"
JEWELS = {"kind": "jewels"}
GLOVES = "Item Class: Gloves\nRarity: RARE\nDoom Grip\nVaal Gloves\nSockets: S S\n+50 to maximum Life"
CADIGAN_GLOVES = "Item Class: Gloves\nRarity: RARE\nDoom Grip\nVaal Gloves\nSockets: J\n+50 to maximum Life"
AMULET = "Item Class: Amulets\nRarity: RARE\nGale Beads\nGold Amulet\n+30 to Intelligence"


def request(**extra) -> BuildRequest:
    return BuildRequest(class_name="Huntress", ascendancies=["Ritualist"], level=90, seed_code=CODE.read_text().strip(),
                        budget={"gear_tier": "endgame"}, objective="boss", **extra)


def test_the_request_takes_a_jewels_focus_and_needs_a_build():
    assert request(focus=JEWELS).focus.kind == FocusKind.JEWELS
    with pytest.raises(ValueError, match="needs a build to start from"):
        BuildRequest(class_name="Huntress", focus=JEWELS)


def test_its_step_is_one_full_jewel_round():
    calls = []
    search = SimpleNamespace(jewels=SimpleNamespace(jewel_round=lambda deadline, full: calls.append((deadline, full))))
    steps = focus_mod.focus_steps(search, JEWELS, None)
    assert [s[0] for s in steps] == ["jewels"]
    focus_mod._call(steps[0][1], steps[0][2], 123.0)
    assert calls == [(123.0, True)]
    assert "jewel" in focus_mod.part_label(JEWELS)


def test_what_it_may_change_and_what_it_holds():
    before = {"items": {"Jewel 26725": "a", "Gloves": GLOVES, "Amulet": AMULET, "Boots": "boots"},
              "groups": {1: ((("Spark", 20, 0),), True)}, "tree": frozenset({1, 2})}
    # every jewel, a new item socket's jewel, Cadigan's gloves, Zarokh's Gift anointed, a new tree socket: all its own
    after = {"items": {"Jewel 26725": "b", "Jewel 61419": "c", "Gloves Jewel Socket 1": "d", "Gloves": CADIGAN_GLOVES,
                       "Amulet": AMULET + f"\nAllocates {ZAROKH}", "Boots": "boots"},
             "groups": dict(before["groups"]), "tree": frozenset({1, 2, 3})}
    assert focus_mod.held_changes(before, after, JEWELS) == []
    # any other item, or a skill group, is a held part
    other = {**after, "items": {**after["items"], "Boots": "other boots"}}
    assert focus_mod.held_changes(before, other, JEWELS) == ["item in Boots"]
    regemmed = {**after, "groups": {1: ((("Spark", 21, 0),), True)}}
    assert focus_mod.held_changes(before, regemmed, JEWELS) == ["skill groups"]
    # (the other kinds unchanged: a slot focus still holds the tree and the jewels)
    assert "passive tree" in focus_mod.held_changes(before, after, {"kind": "slot", "slot": "Gloves"})


def test_round_change_is_only_the_rounds_own_moves():
    assert jewel_slot("Jewel 26725") and jewel_slot("Ring 1 Jewel Socket 1") and not jewel_slot("Ring 1")
    assert round_change(GLOVES, CADIGAN_GLOVES)
    assert round_change(AMULET, AMULET + f"\nAllocates {ZAROKH}")
    assert not round_change(AMULET, AMULET.replace("+30", "+40"))
    assert not round_change(AMULET + f"\nAllocates {ZAROKH}", AMULET + f"\nAllocates {ZAROKH}\n+5 to Strength")
    assert not round_change(GLOVES, None)


def test_the_result_says_what_changed():
    gem = lambda name: {"index": 1, "gems": [{"name": name}]}
    before = {"gear": {"Jewel 1": {"name": "Rune Eye", "base": "Emerald"}, "Gloves": {"name": "Doom Grip", "base": "Vaal"}},
              "groups": [gem("Spark")]}
    final = {"gear": {"Jewel 1": {"name": "Rune Eye", "base": "Emerald"}, "Jewel 2": {"name": "Gale Eye", "base": "Ruby"},
                      "Gloves": {"name": "Doom Grip", "base": "Vaal", "runes": ["Cadigan's Epiphany"]}},
             "groups": [gem("Spark")]}
    out = focus_view({"held_changed": []}, before, final, {1, 2}, {1, 2, 3}, None, False)
    assert out["before"] == {"jewels": 1, "passives": 2} and out["after"] == {"jewels": 2, "passives": 3}
    assert out["changed"] == ["Gloves: Doom Grip -> Doom Grip", "Jewel 2: empty -> Gale Eye"]
    assert out["added"] == ["3"] and out["removed"] == [] and out["held_changed"] == []
    assert focus_view({"held_changed": []}, before, final, set(), set(), None, True)["held_changed"] == ["skill groups"]
    # (a jewel read back from the code as "Optimizer Jewel" and put back as "Rare Jewel", same base and lines: not a change)
    same = {"base": "Emerald", "affixes": ["+10 to Strength"]}
    out = focus_view({"held_changed": []}, {"gear": {"Jewel 1": {"name": "Optimizer Jewel", **same}}},
                     {"gear": {"Jewel 1": {"name": "Rare Jewel", **same}}}, set(), set(), None, False)
    assert out["changed"] == []


def test_the_page_offers_it():
    script = (ROOT / "builder" / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'focus: { kind: "jewels" }' in script and "jewels: 6" in script


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


@pytest.mark.own_pob_engine  # (a search's calls differ run to run)
def test_a_jewels_focus_holds_the_rest_and_never_ends_below_the_seed(engine):
    from builder.search.context import make_payload
    from builder.search.focus import focus_task
    from builder.search.inner import seed_task

    payload = make_payload(request(focus=JEWELS))
    skeleton = seed_task(engine, None, payload)["skeleton"]
    result = focus_task(engine, None, payload, skeleton, 40.0, JEWELS)
    report = result["focus"]
    print("jewels focus:", {k: report.get(k) for k in ("passes", "converged", "undone", "kept_start")},
          "score", result["seed_start"]["score"], "->", result["score"], "dps", result["seed_start"]["dps"], "->",
          result["dps"])
    assert not report.get("problem"), report
    assert report["passes"] >= 1 and report["steps"] == ["jewels"]
    assert result["score"] >= result["seed_start"]["score"] - 1e-6, (result["score"], result["seed_start"])
    seed, after = result["seed_state"], result["state"]
    a = {s: o.raw for s, o in seed["equipped"].items() if o is not None}
    b = {s: o.raw for s, o in after["equipped"].items() if o is not None}
    held = [s for s in sorted(set(a) | set(b)) if a.get(s) != b.get(s) and not jewel_slot(s)
            and not round_change(a.get(s), b.get(s))]
    assert held == [], held


def test_the_continue_round_switch(monkeypatch):
    """(JEWEL9; the manager's 13:10 order) POE2_SEARCH_CONTINUE_JEWEL_ROUND=1 turns the finishing full jewel round on for a
    "Continue the whole build" run only (OFF by default); POE2_SEARCH_FINAL_JEWEL_ROUND=1 still turns it on for every run."""
    from builder.search.jewels import final_round_on

    monkeypatch.delenv("POE2_SEARCH_FINAL_JEWEL_ROUND", raising=False)
    monkeypatch.delenv("POE2_SEARCH_CONTINUE_JEWEL_ROUND", raising=False)
    cont = request(origin={"kind": "continue"})
    assert final_round_on(cont) is False  # (default OFF)
    monkeypatch.setenv("POE2_SEARCH_CONTINUE_JEWEL_ROUND", "1")
    assert final_round_on(cont) is True
    assert final_round_on(request()) is False  # (a fresh run from a code: no origin)
    assert final_round_on(request(origin={"kind": "focus"}, focus={"kind": "slot", "slot": "Gloves"})) is False
    assert final_round_on(None) is False
    monkeypatch.setenv("POE2_SEARCH_CONTINUE_JEWEL_ROUND", "0")
    monkeypatch.setenv("POE2_SEARCH_FINAL_JEWEL_ROUND", "1")
    assert final_round_on(request()) is True and final_round_on() is True
