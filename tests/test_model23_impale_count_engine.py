"""R10 MODEL23 (PARSE1's Impale count, the manager 12 Dec 22:18), through a real PoB engine: the 1.0 Impale-count lines
PoB can't read reach the bridge's LedgerImpaleCount / LedgerImpaleExtractEach (setImpale and its parse hook), and a 1.0
gem's inflict_impale_X_times_on_hit is its count. Boots one PoB engine for the module. PROOF PENDING (THE USER's game,
12 Dec): run on the probe server after it."""
from __future__ import annotations

import pytest

from tests.test_r10_models10_engine import _build, engine  # noqa: F401  (the module fixture)

FIELDS = ["LedgerImpaleChance", "LedgerImpaleCount", "LedgerImpaleExtractEach"]


def _with_line(build, slot, line):
    raw = build.equipped[slot].raw.rstrip() + "\n" + line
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


def test_his_vile_intrusion_counts_its_own_impales_under_1_0(engine):
    build = _build(engine, "His Vile Intrusion")
    stats = build.call("stats", fields=FIELDS)
    print("PROBE MODEL23 HVI", stats, flush=True)
    assert float(stats["LedgerImpaleCount"]) >= 2  # (1.0: inflict_impale_X_times_on_hit 2 from gem level 20)
