"""PARSE18 (17 Dec 2026): the 1.0 item lines lane's rows 2 / 3 / 5 (row 1's tests sit in test_parse17_lines.py)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from builder.search import models


# --- row 2: conditional chains on the map packs (Cobra Lash from Stealth, Shockchain Arrow on a Shocked target) -----
def test_ailing_share_reads_the_mains_own_hits_on_the_pack():
    # 6 members, 2 reached a use, 1 use/s: each member hit every 3 s; 4 s Shock at 50% a Hit -> afflicted 50%;
    # any of 3 living members 87.5%; 10 uses a pack, the first finds none -> x0.9
    share, how = models.ailing_share(0.5, 4.0, 1.0, 6.0, 2.0, 10.0)
    assert share == pytest.approx((1 - 0.5 ** 3) * 0.9)
    assert "every 3.00 s" in how
    # a 1 s ailment against a 3 s gap: afflicted a third of that
    assert models.ailing_share(0.5, 1.0, 1.0, 6.0, 2.0, 10.0)[0] == pytest.approx((1 - (1 - 0.5 / 3) ** 3) * 0.9)
    for args in ((0.0, 4.0, 1.0, 6.0, 2.0, 10.0), (0.5, 4.0, 0.0, 6.0, 2.0, 10.0), (0.5, 4.0, 1.0, 1.0, 1.0, 10.0)):
        assert models.ailing_share(*args)[0] == 0.0  # (no chance / no use / no pack: 0, no flat rate)


def test_cobra_lash_chains_on_its_ambushing_share_only():
    level = {models.AMBUSH_CHAINS_STAT: 6}
    extra, notes = models.conditional_chain_extra("Cobra Lash", level, 0.25, (0.0, "x"), (0.0, "x"), 6.0)
    assert extra == pytest.approx(1.5) and "+1.50 chains" in notes[0]["value"]
    assert "every use from Stealth +6" in notes[0]["basis"]
    # no Stealth source read: 0 (no flat rate)
    assert models.conditional_chain_extra("Cobra Lash", level, None, (0.0, "x"), (0.0, "x"), 6.0)[0] == 0.0
    # a boss fight: no chain target, 0 with a note
    extra, notes = models.conditional_chain_extra("Cobra Lash", level, 1.0, (0.0, "x"), (0.0, "x"), None)
    assert extra == 0.0 and "boss fight" in notes[0]["basis"]
    # held to the pack less the first target and its own chains
    assert models.conditional_chain_extra("Cobra Lash", level, 1.0, (0.0, "x"), (0.0, "x"), 6.0, chains=2.0)[0] == 3.0


def test_shockchain_and_the_poisoned_alt_quality_chains_on_their_shares():
    extra, notes = models.conditional_chain_extra(
        "Shockchain Arrow", {models.SHOCKED_CHAINS_STAT: 3}, None, (0.0, "x"), (0.4, "test"), 8.0)
    assert extra == pytest.approx(1.2) and "a Shocked target x 40%" in notes[0]["basis"]
    extra, _ = models.conditional_chain_extra(
        "Cobra Lash", {models.AMBUSH_CHAINS_STAT: 4, models.POISONED_CHAINS_STAT: 4}, 0.5, (0.5, "p"), (0.0, "x"), 8.0)
    assert extra == pytest.approx(4.0)
    # a skill with none of the stats: nothing, no note
    assert models.conditional_chain_extra("Spark", {}, 1.0, (1.0, "x"), (1.0, "x"), 8.0) == (0.0, [])
    assert models.conditional_chain_extra("Cobra Lash", {models.AMBUSH_CHAINS_STAT: 4}, 1.0, (0.0, "x"), (0.0, "x"), 8.0,
                                          forbidden={models.COND_CHAIN_ENTRY}) == (0.0, [])


def test_the_clear_estimate_reads_the_conditional_chains_for_a_player_main_only():
    from builder.search import objective

    base = {"Speed": 1.0, "ProjectileCount": 1, "ChainMax": 0}
    plain = objective.clear_estimate(base, 1000.0)["targets"]
    assert objective.clear_estimate({**base, models.COND_CHAIN_FIELD: 2.0}, 1000.0)["targets"] > plain
    minion = {"Minion.CombinedDPS": 500.0, "Minion.Speed": 2.0, "Minion.ProjectileCount": 1, models.COND_CHAIN_FIELD: 2.0}
    assert objective.clear_estimate(minion, 1000.0)["targets"] == objective.clear_estimate(
        {k: v for k, v in minion.items() if k != models.COND_CHAIN_FIELD}, 1000.0)["targets"]


def _overlay_skills() -> Path | None:
    root = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"
    current = root / "current.txt"
    if not current.is_file():
        return None
    skills = root / current.read_text().strip() / "Data" / "Skills"
    return skills if skills.is_dir() else None


def test_cond_chain_skills_are_every_overlay_skill_carrying_the_stats():
    skills = _overlay_skills()
    if skills is None:
        pytest.skip("no 1.0 overlay data here")
    found = set()
    for path in skills.glob("*.lua"):
        text = path.read_text(encoding="utf-8")
        for block in re.split(r'\nskills\["', text)[1:]:
            if any(s in block for s in (models.AMBUSH_CHAINS_STAT, models.POISONED_CHAINS_STAT,
                                        models.SHOCKED_CHAINS_STAT)):
                found.add(re.search(r'\n\tname = "([^"]+)"', block).group(1))
    assert found == set(models.COND_CHAIN_SKILLS)


def test_ailing_share_adds_the_other_skills_ailments():
    # Shockchain Arrow never Shocks itself (its own chance 0): another skill's 1 Shock-second a second over a 6-member
    # pack afflicts each member 1/6, any of 3 living 1 - (5/6)^3
    share, how = models.ailing_share(0.0, 4.0, 1.0, 6.0, 2.0, 10.0, others=1.0, others_how="Spark")
    assert share == pytest.approx(1 - (5 / 6) ** 3) and "Spark" in how
    assert models.ailing_share(0.0, 4.0, 1.0, 6.0, 2.0, 10.0)[0] == 0.0
    both = models.ailing_share(0.5, 4.0, 1.0, 6.0, 2.0, 10.0, others=1.0)[0]
    own = models.ailing_share(0.5, 4.0, 1.0, 6.0, 2.0, 10.0)[0]
    assert both == pytest.approx(1 - (1 - own) * (5 / 6) ** 3)


# --- row 3: Vaal Standard's Blood Fields for Rivers of Blood ----------------------------------------------------------
def _knight(monkeypatch, standard="Vaal Standard", sources=None, recovery=1.0):
    from builder.preview import knight

    monkeypatch.setattr(knight, "is_knight", lambda build: True)
    monkeypatch.setattr(knight, "allocation", lambda build: {"nodes": ["Bannerlord"], "standard": standard, "real": True})
    monkeypatch.setattr(knight, "chariot_spend", lambda *a, **k: {"uses": 0.0})
    monkeypatch.setattr(knight, "standard_sources", lambda *a, **k: (sources or [], ["test placements"]))
    monkeypatch.setattr(knight, "_recovery", lambda build: (recovery, f"x{recovery:g}"))


def test_vaal_field_seconds_last_while_the_banner_stands():
    # (RESEARCH126 C2) 10 s Banner: 2 fields 0-8 s, 3 from 8 s -> 2 x 8 + 3 x 2 = 22 field-seconds
    assert models.vaal_field_seconds(10.0) == pytest.approx(22.0)
    # 20 s: 2 x 8 + 3 x 12 (the limit 3 binds from 16 s) = 52
    assert models.vaal_field_seconds(20.0) == pytest.approx(52.0)
    # +100% cooldown recovery: one every 4 s -> 2 x 4 + 3 x 6 = 26 over 10 s
    assert models.vaal_field_seconds(10.0, 2.0) == pytest.approx(26.0)
    assert models.vaal_field_seconds(0.0) == 0.0


def test_vaal_field_seconds_with_a_lifetime_and_the_limit_3():
    # (GEMR43, RESEARCH132 Q2 (b)) 4 s fields in a 10 s Banner: 2 x 4 at placing + the 8 s one held to the window (2)
    assert models.vaal_field_seconds(10.0, 1.0, 4.0) == pytest.approx(10.0)
    # +100% recovery, one every 4 s: 2 x 4 + 4 + 2 (none overlap)
    assert models.vaal_field_seconds(10.0, 2.0, 4.0) == pytest.approx(14.0)
    # +300% recovery, one every 2 s: 0 s 2 x 4, 2 s 4, 4 s 4, 6 s 4, 8 s 2 = 22 (3 at once at most)
    assert models.vaal_field_seconds(10.0, 4.0, 4.0) == pytest.approx(22.0)
    # a 10 s field with one due every 2 s: the limit 3 binds (2 at 0, 1 at 2 s, then none made): 2 x 10 + 8
    assert models.vaal_field_seconds(10.0, 4.0, 10.0) == pytest.approx(28.0)
    assert models.vaal_field_seconds(10.0, 1.0, 0.0) == 0.0


def test_vaal_fields_never_more_than_3_at_once():
    # (GEMR43 row 1) any recovery / lifetime: the field-seconds never pass 3 x the window
    for rec in (1.0, 2.0, 5.0, 20.0):
        for life in (1.0, 4.0, 6.0, 30.0):
            assert models.vaal_field_seconds(10.0, rec, life) <= 3 * 10.0 + 1e-9
            assert models.vaal_field_seconds(10.0, rec) <= 3 * 10.0 + 1e-9


def test_vaal_fields_from_the_knights_own_placements(monkeypatch):
    _knight(monkeypatch, sources=[{"name": "War Banner", "uses": 0.05, "stands": 10.0, "charging": 0.0}])
    got, how = models.vaal_blood_fields(object(), "Boneshatter", {}, None)
    # (GEMR43) the headline: 4 s fields (the stand-in build reads no Ground Surface duration): 10 field-seconds a placement
    assert got == pytest.approx(0.05 * 10.0) and "4 s (KeywordPopups BloodGround's default)" in how
    # the row: each field lasting while its Banner stands (RESEARCH126 C2, was the headline)
    assert "while its Banner stands" in how and f"{0.05 * 22.0:.3f}" in how
    # the Banner stands only through one pack's 4 s fight on a map: 2 fields x 4 s
    assert models.vaal_blood_fields(object(), "Boneshatter", {}, 4.0)[0] == pytest.approx(0.05 * 8.0)


def test_vaal_fields_while_the_chariot_charges_are_a_row(monkeypatch):
    # (GEMR44) 0.05 charges/s x 0.5 s x (1 + 1) / 8 s = 0.00625 fields/s x 4 s: a row, the headline unchanged
    _knight(monkeypatch, sources=[{"name": "Liberator's Chariot", "uses": 0.05, "stands": 10.0, "charging": 0.5}])
    got, how = models.vaal_blood_fields(object(), "Boneshatter", {}, None)
    assert got == pytest.approx(0.05 * 10.0) and "at most +0.025" in how
    assert models.vaal_charge_field_seconds([{"uses": 0.05, "charging": 0.5}], 1.0, 4.0, 2.0) == pytest.approx(0.0125)
    _knight(monkeypatch, sources=[{"name": "War Banner", "uses": 0.05, "stands": 10.0, "charging": 0.0}])
    assert "while it charges" not in models.vaal_blood_fields(object(), "Boneshatter", {}, None)[1]


def test_vaal_fields_zero_without_a_banner(monkeypatch):
    _knight(monkeypatch, sources=[])
    rate, how = models.vaal_blood_fields(object(), "x", {}, None)
    assert rate == 0.0 and "no Banner placed" in how  # (no flat rate)
    _knight(monkeypatch, standard="Karui Standard", sources=[{"name": "W", "uses": 1.0, "stands": 1.0}])
    assert models.vaal_blood_fields(object(), "x", {}, None) == (0.0, "")


def test_vaal_fields_cover_their_share_of_the_pack():
    share, how = models.blood_ground_share({"Vaal Standard's Blood Fields": (
        0.2, "test", models.VAAL_FIELD_SECONDS, models.VAAL_FIELD_RADIUS)})
    assert share == pytest.approx(0.2 * 4 * 0.25)


# --- RESEARCH126 C1: the Sand Disk Blood Pool matches each disk's size at expiry ---------------------------------------
def test_sand_disk_expiry_radii_follow_the_disks_growth():
    import math

    for name, base, grow in (("Sand Scour", 0.7, 150), ("Cyclone", 0.9, 150), ("Perforate", 0.5, 150),
                             ("Sword Slash", 1.4, 150), ("Blade Plunge", 1.8, 100), ("Sand of the Dunes", 1.5, 150),
                             ("Sandblast", 3.0, 0)):
        assert models.SAND_DISK_EXPIRY_RADIUS[name] == pytest.approx(base * math.sqrt(1 + grow / 100), abs=0.01)
    # Sand Scour's small disks cover less of the pack than the old 2 m (an OVERCOUNT closed); Sandblast's more
    assert models.ground_pack_cover(models.SAND_DISK_EXPIRY_RADIUS["Sand Scour"]) < models.ground_pack_cover(2.0)
    assert models.ground_pack_cover(models.SAND_DISK_EXPIRY_RADIUS["Sandblast"]) > models.ground_pack_cover(2.0)


# --- RESEARCH126 C5: Cyclone / Coagulation / Sanguine Rite / Sanguinic Corruption use Blood Ground, make none --------
def test_blood_ground_makers_exclude_the_skills_that_only_use_it():
    makers = set(models.BLOOD_GROUND_SKILLS) | set(models.BLOOD_STANCE_GROUND) | set(models.BLOOD_GROUND_IDS)
    for name in ("Cyclone", "Coagulation", "Sanguine Rite", "Sanguinic Corruption"):
        assert name not in makers
