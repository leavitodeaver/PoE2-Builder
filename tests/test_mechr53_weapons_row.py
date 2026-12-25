"""MECHR53 row 2 (real PoB): the bridge's useRates `weapons` reads current PoB's stat-set skill flags. Before, it read
v0.23's activeSkill.skillFlags, nil in current PoB, so every attack's row read None (POE2T36031: THE USER's two-sword
Sandblast, both sets), and every reader of it (Brutus' copies per weapon, granted_main_feed's hand share, Extraction's
dual-wield wind-up, the Sand Disk's both hands) took a dual wielder as one weapon."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload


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


def _search(engine, dual=False, **kw):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Sandblast", weapon_type="One Hand Sword", **kw))
    found = [s for row in enumerate_skeletons(Context(payload), ["Sandblast"]) for s in row]
    skeleton = next((s for s in found if s.offhand == "One Hand Sword"), found[0]) if dual else found[0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def _rows(search):
    build = search.build
    group = build.main_group()
    labels = next(s.get("statSets") or [] for s in group.get("skills") or [] if s.get("name") == "Sandblast")
    disk = next(i for i, lab in enumerate(labels, 1) if lab == "Sand Disk")
    plain = build.call("useRates", indices=[group["index"]])["rates"][0]
    sand = build.call("useRates", indices=[group["index"]], statSets=[disk])["rates"][0]
    return build, plain, sand


def test_a_dual_sword_attack_row_reads_alternating_hands(engine):
    build, plain, sand = _rows(_search(engine, dual=True, offhand="weapon"))
    assert build.equipped["Weapon 2"].type == "One Hand Sword"
    slash = build.call("useRates", indices=[build.main_group()["index"]], statSets=[1])["rates"][0]
    assert slash["weapons"] == "alternate"  # (the Base set, Sandblast's own swing: the uses alternate hands)
    # (TRAIN193) 1.0.1 (27643583) gives the disk set display_skill_hits_with_both_weapons_when_dual_wielding, which the Base set
    # hasn't: each tick hits with both (mechr1.disk_hands reads it), and the plain row is the scored set's, the disk
    assert sand["weapons"] == plain["weapons"] == "both"


def test_one_sword_reads_the_main_hand(engine):
    build, plain, sand = _rows(_search(engine, offhand="none"))
    held = build.equipped.get("Weapon 2")
    assert held is None or held.type != "One Hand Sword"
    assert plain["weapons"] == "main" and sand["weapons"] == "main"
