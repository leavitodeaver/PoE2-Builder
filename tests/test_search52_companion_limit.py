"""SEARCH52 (MECH125's find via the manager 1 Dec 08:05, an UNDERCOUNT): the Companion limit's "deal nothing" line for a
dropped Companion group is scoped to that GROUP (models.in_group), not to every copy of the skill's name. NINJA1's
353b3e9825 holds three groups PoB names Companion: Quadrilla (two Diretusk Boars and a Quadrilla); the main is kept, and by
name the dropped copies' lines zeroed it too (67,392 DPS / 29,658 a hit before the first settle, 0 after: POE2T0002 / 0003).
Real PoB, on gate4.fair_reference's path with its finished-state scoring cut to one settle."""
from __future__ import annotations

import faulthandler
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CODES = Path(__file__).parent / "fixtures" / "codes"


@pytest.fixture(scope="module")
def engines():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    pair = (PobEngine(), PobEngine())
    yield pair
    for engine in pair:
        engine.close()
    if enabled:
        faulthandler.enable()


def test_a_dropped_companion_copy_leaves_the_kept_one_its_damage(engines, monkeypatch):
    from builder.data import GameData
    from builder.pob import codes
    from builder.request.constraints import FACT_FIELDS

    spec = importlib.util.spec_from_file_location("gate4", ROOT / "benchmarks" / "gate4.py")
    gate4 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate4)
    engine, fair_engine = engines
    xml = codes.decode((CODES / "ninja_353b3e9825_three_quadrillas.txt").read_text().strip())
    engine.call("loadXml", xml=xml)
    facts = engine.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
    tree = set(GameData().keystones)
    keystones = sorted(p["name"] for p in facts["passives"] if p["type"] == "Keystone" and p["name"] in tree)
    request = gate4.reference_request("353b3e9825", facts, keystones)
    seen = {}

    def one_settle(search):
        seen["search"] = search
        search.settle()

    monkeypatch.setattr(gate4, "_score_finished", one_settle)
    # (BEAST13, TRAIN 172: since choose_monsters shortlists within the Spirit room (beast-r10 8cd46f70e), BEAST6's re-pick of
    # the second Diretusk Boar (two of one species: illegal, R84-7) finds an affordable species, so no same-type copy is
    # left to drop (POE2T17218 fails / 17219 passes with only that change undone). This test is about the drop's scope:
    # no candidate is offered, so the import's duplicate stays and is dropped, as before)
    from builder.search import models as search_models
    monkeypatch.setattr(search_models, "monster_candidates", lambda kind, natural_order=False, catalog=None: [])
    gate4.fair_reference(fair_engine, xml, request)
    search = seen["search"]
    zeroing = [m for m in search.assumptions.mods
               if m.get("line") == "Minions deal 1% more Damage" and m.get("scale") == -100
               and m.get("skill") == "Companion: Quadrilla"]
    main = search.build.main_group()["index"]
    # (SEARCH57: since BEAST4's e7e2c605 a tamed beast's type is its monster: the active set holds two Diretusk Boars
    # (GoreCharger) and one Quadrilla under Sylvan's Effigy's "any number of Companions of different types", so only the
    # Boar that copies the main's type drops (POE2T10271: main group 6, dropped 3, Quadrilla 7 kept). Before, all three
    # read one type and two dropped)
    monster = {g["index"]: next((k.get("minion") for k in g.get("skills") or [] if k.get("minion")), None)
               for g in search.build.groups() if g["enabled"]}
    copies = {i for i, mid in monster.items() if mid and i != main and mid == monster.get(main)}
    assert copies and {m.get("group") for m in zeroing} == copies  # (each same-type copy, scoped to its own group)
    assert len(zeroing) == len(copies)
    out = fair_engine.call("outputAll")
    assert out.get("Minion.TotalDPS", 0) > 10_000  # (the kept Quadrilla, the main skill: ~67,000 before the settle)
