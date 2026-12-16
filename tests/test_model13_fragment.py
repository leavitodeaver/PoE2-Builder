"""R10 MODEL13: the 1.0 Fragment Skills lines (r10_models10.fragment_mods / fragment_sums; ledger tree10-models-fragment-*).
Pure: no PoB."""
from __future__ import annotations

import pytest

from builder.search import r10_models10 as r

LINES = ["Fragment Skills deal 12% increased Damage", "Fragment Skills deal 50% increased Damage",
         "Fragment Skills have 8% increased Area of Effect", "Fragment Skills have 15% increased Freeze Buildup",
         "Fragment Skills have 30% increased Detonation Time", "Fragment Skills have 10% reduced Detonation Time",
         "Fragment Skills have 10% increased Area of Effect per second of Detonation Time",
         "Fragments have a 20% chance to Detonate a second time", "Fragment Skills fire 1 additional Projectiles",
         "Fragment Skills fire 3 additional Projectiles if no Fragments have been triggered Recently"]


def _mods(mods, skill):
    return {(m["name"], m["type"]): m["value"] for m in mods if m.get("skill") == skill}


def test_sums_sign_reduced_lines_and_count_projectiles_apart():
    s = r.fragment_sums(LINES)
    assert s["damage"] == 62 and s["area"] == 8 and s["freeze"] == 15 and s["fuse"] == 20
    assert s["area_per_s"] == 10 and s["twice"] == 20 and s["projectiles"] == 4


def test_each_fragment_skill_gets_the_lines_and_its_own_fuse_for_the_per_second_area():
    mods, notes = r.fragment_mods(LINES, ["Ice Fragments", "Escape Shot"])
    ice, haemo = _mods(mods, "Ice Fragments"), _mods(mods, "Haemocrystals")
    assert ice[("Damage", "INC")] == 62 and haemo[("Damage", "INC")] == 62
    assert ice[("EnemyFreezeBuildup", "INC")] == 15 and ice[("DetonationTime", "INC")] == 20
    assert ice[("AreaOfEffect", "INC")] == pytest.approx(8 + 10 * 2.5 * 1.2)  # (2.5 s fuse x 1.2)
    assert haemo[("AreaOfEffect", "INC")] == pytest.approx(8 + 10 * 1.5 * 1.2)
    assert ice[("Damage", "MORE")] == 20 and ("Damage", "MORE") not in haemo  # (Shattering Claws: ice_fragment_ stat)
    assert not any(m["name"] in ("ProjectileCount",) for m in mods)  # (extra Fragments: +0 on one boss)
    assert "This build's Fragment rows: Ice Fragments" in notes[0]["basis"]
    assert "+0 on a single boss" in notes[0]["value"]


def test_no_fragment_line_no_mods_and_whole_seconds_row():
    assert r.fragment_mods(["10% increased Damage"], []) == ([], [])
    assert r.fragment_area_inc("Ice Fragments", {"area_per_s": 10, "fuse": 0}, whole=True) == 20  # (2.5 s -> 2)
    # (PARSE8: the 1.0 base_skill_detonation_time 1500 of Bloodmoon Crystals and Flesh Chunks)
    assert r.fragment_area_inc("Bloodmoon Crystals", {"area_per_s": 10, "fuse": 0}) == 15
    assert r.fragment_area_inc("Flesh Chunks", {"area_per_s": 10, "fuse": 0}) == 15
    assert r.fragment_area_inc("Nothing", {"area_per_s": 10, "fuse": 0}) == 0  # (no fuse known: 0)


def test_the_ledger_hands_every_1_0_fragment_line_to_the_model():
    from builder.ledger import model_entry

    for text in LINES:
        entry = model_entry(text)
        assert entry is not None and entry.id.startswith("tree10-models-fragment"), text


def test_flesh_chunks_gets_the_lines_bloodmoon_crystals_reads_them_itself():
    # (PARSE8: PoB 1.0 scores Gouge's / Dismember's Flesh Chunks: real PoB POE2T29771, +50% Damage 14.47 -> 21.70 DPS;
    # Bloodmoon Crystals has no PoB damage: parse7_lines.blood_moon_model reads the lines, not tagged twice)
    mods, notes = r.fragment_mods(["Fragment Skills deal 50% increased Damage"], ["Flesh Chunks"])
    assert _mods(mods, "Flesh Chunks")[("Damage", "INC")] == 50
    assert not _mods(mods, "Bloodmoon Crystals")
    assert "This build's Fragment rows: Flesh Chunks" in notes[0]["basis"]
