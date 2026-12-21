"""MECHR54 row 1 (real PoB): the bridge's reads of a skill's flags take current PoB's stat-set flags
(activeEffect.statSet.skillFlags, CalcActiveSkill 170-177). v0.23's activeSkill.skillFlags is nil there (probe POE2T36080:
every skill of THE USER's build, a Shockwave Totem and a Sacrifice skeleton), so before:
- setImpale's bothWeaponAttack read nil: a dual wielder's weapon-local Impale line counted on BOTH hands' hits when the
  main hand held it (an OVERCOUNT) and on neither when only the off hand did (an UNDERCOUNT);
- activeSkills' byTotem never read PoB's totem flag; it now does, less the totem-placing skills (totem baseFlags,
  SummonsTotem / SummonsAttackTotem: the player casts them), so it reads as before today;
- gemCounts' minion missed Sacrifice / Corpse Beetle's minion flag (probe POE2T36080: SacrificePlayer's stat-set flag
  minion, no minion object; gemCounts lists only gems with a count > 1, so no test here);
- setRates' DotCanStack never read PoB's flag. No source of the flag was found (checked 21 Dec: grep DotCanStack over
  vendor PoB src, engine/*.lua and data/: only CalcOffence / Calcs, from the skill's own DotCanStack /
  DotCanStackAsTotems Flag; no second source checked: UNVERIFIED), so this is a guard that moves no build found today.
  Not tested: a DotCanStack FLAG forced through setAssumptions makes PoB's recalc fail (POE2T36082 / 36084, Sandblast and
  Essence Drain), so the read can't be driven end to end without a real source."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.models import raw_mod

FIELDS = ["LedgerImpaleExtractEach", "LedgerImpaleElectrified"]


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _search(engine, main, dual=False, **kw):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=main, **kw))
    found = [s for row in enumerate_skeletons(Context(payload), [main]) for s in row]
    skeleton = next((s for s in found if s.offhand == "One Hand Sword"), found[0]) if dual else found[0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def _impale(search, lines):
    build = search.build
    assert build.equipped["Weapon 2"].type == "One Hand Sword"
    for slot, line in lines.items():
        build.call("equip", slot=slot, raw=build.equipped[slot].raw.rstrip() + "\n" + line, fields=[])
    build.call("setAssumptions", mods=list(search.assumptions.mods) + [raw_mod("ImpaleChance", "BASE", 100)], fields=[])
    return build.call("stats", fields=FIELDS)


@pytest.mark.parametrize("slot, extract, electrified", [("Weapon 1", 1.5, 0.5), ("Weapon 2", 1.5, 0.5)])
def test_a_one_hand_impale_line_counts_for_half_a_dual_wielders_hits(engine, slot, extract, electrified):
    search = _search(engine, "Sandblast", dual=True, weapon_type="One Hand Sword", offhand="weapon")
    got = _impale(search, {slot: "Extracts an additional Impale on Hit\nImpales inflicted with this Weapon are Electrified"})
    print("MECHR54 impale", slot, got, flush=True)
    assert float(got["LedgerImpaleExtractEach"]) == pytest.approx(extract)  # (before: MH 2.0, OH 1.0)
    assert float(got["LedgerImpaleElectrified"]) == pytest.approx(electrified)  # (before: MH 1, OH 0)


def test_the_totem_placing_skill_is_cast_by_the_player_and_its_quake_by_the_totem(engine):
    rows = _search(engine, "Shockwave Totem").build.call("activeSkills")["skills"]
    by = {r.get("name"): r.get("byTotem") for r in rows}
    print("MECHR54 totem", by, flush=True)
    assert by["Shockwave Totem"] is False  # (PoB's totem flag, but SummonsTotem: the player places it)
    assert by["Shockwave Slam"] is True
