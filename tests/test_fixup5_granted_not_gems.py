"""(FIXUP5, the manager's decision 16 Dec 16:34; an OVERCOUNT) An overlay stub whose only live.json sources are ascendancy
nodes or uniques is a real skill but no cut gem: never offered as a gem (data10.stub_gems_not_live), still selectable
as a main through its source (Context.granted_by / enumerate_skeletons) and in the form (app.granted_skill_names)."""

from __future__ import annotations

import pytest

from builder.pob import data10

# live.json entries as liveness writes them (the 17 of scratch/fixup5/live.json.proposed are the first kind)
PASSIVE_ONLY = {"status": "live", "sources": ["passive: Blackguard Training (AscendancyDuelist1StyleSelection1Choice1)"]}
UNIQUE_ONLY = {"status": "live", "sources": ["unique: Sands of Silk (mod UniqueGrantsBlinkSand1)"]}
DROPS_TOO = {"status": "live", "sources": ["drops (uncut gem tier 8)", "passive: Called Shots (AscendancyRanger1Notable7)"]}
SUPPORT = {"status": "live (inferred)", "sources": ["support the game offers (weight 50)"]}
RECIPE = {"status": "live", "sources": ["crafted from Expedition Remnants (Runeshape recipe 3SlotAnimusSplinters1)"]}
ROLLABLE = {"status": "live", "sources": ["rollable mod ConquerorsGrantsTriggerMoonbeamOnHit1"]}
BASIC = {"status": "live", "sources": ["weapon basic skill"]}
BASE = {"status": "live", "sources": ["base item: Dark Staff"]}


def test_only_a_gem_source_makes_a_gem():
    assert not data10.is_cut_gem(PASSIVE_ONLY) and not data10.is_cut_gem(UNIQUE_ONLY)
    assert not data10.is_cut_gem({"status": "live", "sources": PASSIVE_ONLY["sources"] + UNIQUE_ONLY["sources"]})
    for gem in (DROPS_TOO, SUPPORT, RECIPE):  # a gem source wins
        assert data10.is_cut_gem(gem)
    # (MISSING13, U270) no gem source at all: a base item's, a weapon's or a suffix's own skill is no gem either
    for item in (ROLLABLE, BASIC, BASE):
        assert not data10.is_cut_gem(item)
    for kept in (None, {}, {"status": "live"}):
        assert data10.is_cut_gem(kept)


def test_the_stub_sweep_lists_a_granted_only_live_stub(tmp_path, monkeypatch):
    (tmp_path / data10.STUBS_FILE).write_text(
        "template\teffect\tname\tkind\n"
        "other\tWeaponmasterTriggeredBladePillarPlayer\tBlades of the Blackguard\tgem\n"
        "act_int\tSandBlinkPlayer\tSand Blink\tgem\n"
        "sup_int\tSupportX\tSome Support Support\tgem\n", encoding="utf-8")
    entries = {"Blades of the Blackguard": PASSIVE_ONLY, "Sand Blink": UNIQUE_ONLY, "Some Support": SUPPORT}
    monkeypatch.setattr(data10, "_vendor_gem_names", lambda *a: set())
    monkeypatch.setattr(data10, "live_status", lambda name, folder=None: entries[name]["status"])
    monkeypatch.setattr(data10, "live_entry", lambda name, folder=None: entries.get(name))
    gone = data10.stub_gems_not_live(tmp_path)
    assert set(gone) == {"Blades of the Blackguard", "Sand Blink"}
    assert all("no cut gem: offered through its source" in why for why in gone.values())


def test_an_ascendancy_granted_skill_is_no_gem_but_still_a_main(monkeypatch):
    """Kelari's Judgement (live.json: passive Kelari's Judgement only) was offered as a cut gem before. On the 1.0 tree
    (POE2_TREE=1.0) its node grants it, so it stays a main; on PoB's 0.5 tree the node doesn't exist (nothing to take)."""
    from builder import rules10
    from tests.test_search import context

    monkeypatch.setenv("POE2_TREE", "1.0")
    if not rules10.on():
        pytest.skip("the 1.0 rules only")
    from builder.search.skeletons import enumerate_skeletons

    entry = data10.live_entry("Kelari's Judgement")
    if entry is None or data10.is_cut_gem(entry):
        pytest.skip("no live.json verdict here, or it gained a gem source")
    ctx = context(main_skill="Kelari's Judgement")
    assert "Kelari's Judgement" not in ctx.gems
    assert ctx.granted_by.get("Kelari's Judgement")
    skeletons, _ = enumerate_skeletons(ctx, ["Kelari's Judgement"])
    assert skeletons and all(s.granted_by for s in skeletons)
