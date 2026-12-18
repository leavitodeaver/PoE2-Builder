"""ITEMS16 (real PoB, the 1.0 overlay game-27353744): Sable Edge's Feasting Blade (r10_models10.FEASTING_BLADE's note).
- The bridge's setLeechWindow: under LedgerLifeLeechWindow, PoB's LifeLeechRate is LedgerLifeLeechWindowShare / 100 of
  the rate before it (LedgerLifeLeechRateRaw); without the flag, the rate is PoB's own.
- AUDIT94 A67-302 / 303 / 304 in a real search pass (Eviscerate, a Strike): Blood Tithe fills from the Leech the tool keeps
  against the boss (its Leech resistance at PoB's enemy level), so the Harvest share is far under PoB's raw reading; the
  ON pass's Leech is read one instance at a time on the raw rate, not as "isn't its stacked sum", and PoB's per-hit cap
  stays lifted (probe POE2T26031: h 0.13%, against 1.8% on PoB's raw rate).
Skipped without the overlay folder."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27353744"
SABLE = ("Rarity: Unique\nSable Edge\nCovetous Blade\nLeeches 18% of Physical Damage as Life\n"
         "Grants Skill: Level 19 Feasting Blade\n300% increased Physical Damage\n+3 to Level of all Melee Skills\n"
         "+25 to Strength and Dexterity\n")
SETTINGS = ("POE2_RULES", "POE2_TREE", "POE2_POB_DATA", "POE2_POB_DATA_DIR")


@pytest.fixture(scope="module")
def engine10():
    if not (OVERLAY / "Data" / "Skills" / "other.lua").exists():
        pytest.skip("no 1.0 PoB data overlay (game-27353744)")
    keep = {k: os.environ.get(k) for k in SETTINGS}
    os.environ.update(POE2_RULES="1.0", POE2_TREE="1.0", POE2_POB_DATA="1.0", POE2_POB_DATA_DIR=str(OVERLAY))
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:  # (TRAIN176E / the POE2_TREE leak: the settings restored however the engine's start ends)
        engine = PobEngine()
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_feasting_blade_on_real_pob(engine10, monkeypatch):
    from builder.request.schema import BuildRequest
    from builder.search import models, recovery, r10_gemr1, r10_models10 as r
    # (GEMR32, TRAIN185 push blocker, a STALE test setup, not a code fault) This test pins the bridge's Leech window
    # and the Tithe readers on a Strike main. Since gem-10 931daf160 (GEMR7) Eviscerate needs a Frenzy Charge a use:
    # with none reaching it (this bare skeleton has no Frenzy source) it can't be used and r10_gemr1.eviscerate_for
    # puts a -100% Damage MORE on it (no flat rate), so the build dealt 0 and its LifeLeechRate read 0 (POE2T32567).
    # That is right for such a build; it isn't what this test is about, so the Frenzy model is left out here.
    monkeypatch.setattr(r10_gemr1, "eviscerate_for", lambda *a, **k: ([], []))
    from builder.search.assumptions import enemy_level
    from builder.search.context import Context, ItemOption, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Eviscerate", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Eviscerate"])[0][0]
    search = Search(engine10, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Weapon 1", raw=SABLE, fields=[])
    build.equipped["Weapon 1"] = ItemOption("Sable Edge", "Covetous Blade", "Two Hand Sword", None, SABLE, True, None,
                                            "found", 0)
    build.refresh()
    for _ in range(3):  # (a round behind: the trial reads last pass's mods)
        search.settle()
        search.resolve()

    # the bridge: the window share on PoB's own rate, and back without the flag
    mods = list(search.assumptions.mods or [])
    plain = [m for m in mods if m.get("tag") != r.FEASTING_ENTRY]
    fields = ["LifeLeechRate", "LedgerLifeLeechRateRaw", "LedgerLifeLeechWindow"]
    off = build.call("setAssumptions", mods=plain, fields=fields)["stats"]
    assert off["LifeLeechRate"] > 0 and off["LifeLeechRate"] == pytest.approx(off["LedgerLifeLeechRateRaw"])
    window = plain + [models.raw_mod("LedgerLifeLeechWindow", "FLAG", 1, tag=r.FEASTING_ENTRY),
                      models.raw_mod("LedgerLifeLeechWindowShare", "BASE", 25, tag=r.FEASTING_ENTRY)]
    got = build.call("setAssumptions", mods=window, fields=fields)["stats"]
    assert got["LedgerLifeLeechRateRaw"] == pytest.approx(off["LifeLeechRate"], rel=1e-6)
    assert got["LifeLeechRate"] == pytest.approx(0.25 * got["LedgerLifeLeechRateRaw"], rel=1e-6)
    assert got["LedgerLifeLeechWindow"] == pytest.approx(0.25)

    # A67-302: the Tithe after the boss's resistance (PoB's enemy level), far under PoB's raw rate
    build.call("setAssumptions", mods=plain, fields=[])
    resist = recovery.leech_resistance(enemy_level(build))
    assert resist > 0.9  # (enemy level 82 on the default boss: 93.16%)
    off_stats = build.call("stats", fields=list(recovery.LEECH_FIELDS))
    tithe = recovery.leech_kept(off_stats, resist)[0]
    assert 0 < tithe < 0.2 * off_stats["LifeLeechRate"]
    note = next(n for n in search.assumptions.active if str(n.get("label", "")).startswith(r.FEASTING_BLADE))
    print("NOTE", note)
    assert "boss's Leech resistance" in note["basis"] and "before the one-instance rule" in note["basis"]
    h_raw = r.blood_harvest_share(off_stats["LifeLeechRate"], 19)[0]
    if note["value"].startswith("ON"):
        assert build.blood_harvest == pytest.approx(r.blood_harvest_share(tithe, 19)[0], rel=0.2)
        assert build.blood_harvest < 0.25 * h_raw

    # A67-303: under the window, the Leech readings run on the raw rate and the per-hit cap stays lifted
    build.call("setAssumptions", mods=window, fields=[])
    on_stats = build.call("stats", fields=list(recovery.LEECH_FIELDS))
    rows = recovery.leech_rows(on_stats, resist)
    assert "Life" in rows and "isn't its stacked sum" not in rows["Life"][2]
    assert "only in Blood Harvest" in rows["Life"][2]
    assert recovery.leech_lift_mods(on_stats) != []
    assert recovery.leech_kept(on_stats, resist)[0] == pytest.approx(
        0.25 * recovery.leech_kept(dict(on_stats, LedgerLifeLeechWindow=0, LifeLeechRate=on_stats["LedgerLifeLeechRateRaw"]),
                                   resist)[0], rel=1e-6)
    build.call("setAssumptions", mods=mods, fields=[])
