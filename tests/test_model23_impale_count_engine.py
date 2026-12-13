"""R10 MODEL23 (PARSE1's Impale count, the manager 12 Dec 22:18), through a real PoB engine: the 1.0 Impale-count lines
PoB can't read reach the bridge's LedgerImpaleCount / LedgerImpaleExtractEach (setImpale and its parse hook), and a 1.0
gem's inflict_impale_X_times_on_hit is its count. Boots one PoB engine for the module. PROOF PENDING (THE USER's game,
12 Dec): run on the probe server after it."""
from __future__ import annotations

import pytest

from tests.test_r10_models10_engine import _build, engine  # noqa: F401  (the module fixture)

FIELDS = ["LedgerImpaleChance", "LedgerImpaleCount", "LedgerImpaleExtractEach"]


AMULET = "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0"])


def _with_line(build, slot, line):
    worn = (getattr(build, "equipped", None) or {}).get(slot)  # (R10 MODEL24: a slot the build leaves empty gets a bare item)
    raw = (worn.raw if worn is not None and getattr(worn, "raw", None) else AMULET).rstrip() + "\n" + line
    build.call("equip", slot=slot, raw=raw, fields=[])
    return build.call("stats", fields=FIELDS)


def test_a_weapon_that_impales_5_times_sets_the_count_and_the_chance(engine):
    build = _build(engine, "Boneshatter")
    before = build.call("stats", fields=FIELDS)
    after = _with_line(build, "Weapon 1", "Hits with this Weapon Impale 5 times")
    print("PROBE MODEL23 weapon", before, after, flush=True)
    assert float(after["LedgerImpaleChance"]) == 100 and float(after["LedgerImpaleCount"]) == pytest.approx(5)


def test_extracts_an_additional_impale_is_one_more_an_extracting_hit(engine):
    # (R10 MODEL24, A67-255) "Extracts ..." is the weapon's LOCAL line: +1 on that weapon's hits
    build = _build(engine, "Boneshatter")
    before = float(build.call("stats", fields=FIELDS)["LedgerImpaleExtractEach"])
    after = _with_line(build, "Weapon 1", "Extracts an additional Impale on Hit")
    print("PROBE MODEL23 extract", before, after, flush=True)
    assert float(after["LedgerImpaleExtractEach"]) == pytest.approx(before + 1)


def test_a_local_extract_line_off_the_weapon_adds_nothing_the_global_one_does(engine):
    # (R10 MODEL24, AUDIT92 A67-255) the local line counts for its own weapon's hits only; the global "Extract ..."
    # form (a gem's text) counts from any item
    build = _build(engine, "Boneshatter")
    before = float(build.call("stats", fields=FIELDS)["LedgerImpaleExtractEach"])
    local = float(_with_line(build, "Amulet", "Extracts an additional Impale on Hit")["LedgerImpaleExtractEach"])
    build2 = _build(engine, "Boneshatter")
    glob = float(_with_line(build2, "Amulet", "Extract an additional Impale on Hit")["LedgerImpaleExtractEach"])
    print("PROBE MODEL24 extract local / global", before, local, glob, flush=True)
    assert local == pytest.approx(before) and glob == pytest.approx(before + 1)


@pytest.mark.parametrize("level, files, notes", [(19, 2, 1), (20, 3, 2), (25, 4, 3)])
def test_his_vile_intrusion_counts_its_own_impales_under_1_0(engine, level, files, notes):
    # (R10 MODEL24, AUDIT92 A67-256's ruling) the game files' count is the headline: VileDisruptionPlayer's constant 1
    # + its per-level 1 / 2 / 3, summed by PoB (2 / 3 / 4); the 1.0.0 notes' 1 / 2 / 3 is the row's. HVI is granted by
    # The Unborn Lich's variant, so the skeleton for it may hold another skill (MODEL23's first form built Feast of
    # Flesh, POE2T26052): the gem is set here on a bare build, as its own group
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "His Vile Intrusion", "level": level}], main=True, fields=[])
    stats = engine.call("stats", fields=FIELDS + ["LedgerImpaleCountNotes"])
    print("PROBE MODEL24 HVI", level, stats, flush=True)
    assert float(stats["LedgerImpaleChance"]) == 100
    assert float(stats["LedgerImpaleCount"]) == pytest.approx(files)
    assert float(stats["LedgerImpaleCountNotes"]) == pytest.approx(notes)
