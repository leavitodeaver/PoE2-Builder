"""The Knight (the Duelist's 1.0 ascendancy) as 1.0 preview content (R10 NEWD2; RESEARCH103 R103-3: GGG's official
screenshots, research/ascendancies-1-0-official-r103.md). A Duelist is a Mercenary in PoB (the same start, 1.0.0 line
827) with the Knight's nodes applied by builder/preview/knight.py."""

from __future__ import annotations

import faulthandler
import json
import math
from types import SimpleNamespace

import pytest

from builder import preview
from builder.data import GameData
from builder.preview import knight
from builder.preview import master_at_arms as maa
from builder.request.schema import BuildRequest


def test_honourbound_gives_4_valour_not_5_and_oathsworn_is_an_event():
    """R103-3 (1) / (2): GGG's card says 4 (poe2db's 5 was an OVERCOUNT); Oathsworn fires on becoming Honourbound."""
    lines = [t for t, _ in knight.NODES["Honourbound"][1]]
    assert "Gain 4 Valour every 2 seconds while a Rare or Unique monster is in your Presence" in lines
    assert "Gain 4 Valour per 10 Glory consumed" in lines and not any("5 Valour" in t for t in lines)
    assert knight.NODES["Oathsworn"][1][0][0].startswith("When you become Honourbound")
    held = json.loads((preview.HERE / "knight.json").read_text(encoding="utf-8"))
    by = {n["name"]: n for n in held["nodes"]}
    assert not any("5 Valour" in t for t in by["Honourbound"]["lines"])
    assert "While under the Valour" not in by["Oathsworn"]["lines"][0]
    assert any("3 Glory every 2 seconds" in t for t in by["Lead the Crusade"]["lines"])


def test_lead_the_crusade_has_its_glory_line_and_a_choice():
    lines = [t for t, _ in knight.NODES["Lead the Crusade"][1]]
    assert lines == ["Skills which require Glory generate 3 Glory every 2 seconds"]
    from builder.search import models

    alloc = knight.default_allocation()
    texts = [t for _n, t, parsed in knight.lines_of(alloc) if not parsed]
    assert models.glory_lines(texts)["flat"] == pytest.approx(0.5 + 0.5 + 1.5)  # (two minors + the notable, per s)
    assert knight.SINGLE_MORE in [t for _n, t, _p in knight.lines_of(alloc)]
    two = [t for _n, t, _p in knight.lines_of({**alloc, "crusade": 2})]
    assert "15% more Damage while Surrounded" in two and knight.SINGLE_MORE not in two


def test_the_layout_and_the_eight_points():
    alloc = knight.default_allocation()
    assert knight.legal(alloc) and knight.points(alloc) == knight.POINTS
    assert not knight.legal({**alloc, "nodes": ["Oathsworn"]})  # (needs Honourbound's branch)
    assert knight.legal({**alloc, "nodes": ["Banner Duration", "Bannerlord", "Glory Generation (second)",
                                            "Lead the Crusade"]})  # (Lead the Crusade through Bannerlord too)
    for option in knight.options(alloc):
        assert knight.legal(option) and knight.points(option) <= knight.POINTS
    assert any(o["crusade"] == 2 for o in knight.options(alloc))
    swaps = [o for o in knight.options(alloc) if knight.points(o) == knight.POINTS]
    assert any("Righteous Bastion" not in o["nodes"] and "Block" in o["nodes"] for o in swaps)  # (a swap: leaf out, Block in)


def test_the_chariot_and_the_honourbound_cycle_from_the_builds_own_rates():
    # 2 Attack hits a second on a Unique (20 Power): 2 x 10 Glory + 1.5 a second from the lines: 21.5 Glory/s
    uses, glory = knight.chariot_rate(2.0, 1.5, 0.0, 0.6, 20.0)
    assert glory == pytest.approx(21.5) and uses == pytest.approx(21.5 / (100 + 21.5 * 0.6))
    assert knight.chariot_rate(0.0, 0.0, 0.0, 0.6, 20.0) == (0.0, 0.0)  # (no source: 0)
    # Valour: 2 a second in Presence + 0.4 per Glory consumed; 40 maximum; 8 Strikes spend it
    fill, held, waves, _ = knight.honourbound_cycle(True, 10.0, 2.0, 40.0)
    assert fill == pytest.approx(40 / 6.0) and held == pytest.approx(4.0) and waves == 2.0
    assert knight.honourbound_cycle(False, 0.0, 2.0, 40.0)[0] == math.inf
    assert knight.honourbound_cycle(True, 0.0, 0.0, 40.0)[1] == math.inf  # (no Strike: Honourbound to the end)


def _build(tags=("attack", "melee", "strike")):
    gems = {"Boneshatter": {"tags": list(tags)}}
    build = SimpleNamespace(ctx=SimpleNamespace(gems=gems), equipped={})
    maa.before_call(build, "setClass", {"className": "Duelist", "ascendancy": "Knight"})
    return build


def test_the_model_applies_the_allocation(monkeypatch):
    from builder.search import conditions

    monkeypatch.setattr(conditions, "boss_in_presence", lambda build, texts=None: {
        "_boss_in_presence": True, "_boss_presence_how": "test: inside"})
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 2.0}
    plain = SimpleNamespace(ctx=SimpleNamespace(gems={}), equipped={})
    assert knight.knight_model(plain, SimpleNamespace(name="Boneshatter"), stats) == ([], [], 0.0)
    build = _build()
    assert knight.is_knight(build) and not maa.is_master(build)
    mods, notes, added = knight.knight_model(build, SimpleNamespace(name="Boneshatter"), stats)
    assert any(m.get("name") == "Damage" and m.get("type") == "MORE" and m.get("value") == 15 for m in mods)
    assert any(m.get("line") == "Empowered Attacks deal 20% increased Damage" for m in mods)  # (PoB parses it)
    uses, _ = knight.chariot_rate(2.0, 2.5, 0.0, 0.5 + 0.1, 20.0)
    assert added == pytest.approx(uses * 1000 * 558 / 200)
    assert any(m.get("playerTime") for m in mods)  # (the charges' time taken from the main)
    labels = [n["label"] for n in notes]
    assert any(label.startswith("Honourbound's Waves of Justice") for label in labels)
    assert any(label.startswith("Oathsworn") for label in labels)
    # outside the Presence: no x1.15
    monkeypatch.setattr(conditions, "boss_in_presence", lambda build, texts=None: {"_boss_in_presence": False})
    mods, _, _ = knight.knight_model(build, SimpleNamespace(name="Boneshatter"), stats)
    assert not any(m.get("name") == "Damage" and m.get("type") == "MORE" for m in mods)
    # a spell main: no Chariot hit read
    spell = _build(("spell",))
    assert knight.knight_model(spell, SimpleNamespace(name="Boneshatter"), stats)[2] == 0


def test_a_knight_goes_to_pob_as_a_mercenary_and_reads_back_as_a_knight():
    build = _build()
    facts = maa.after_call(build, "facts", {"className": "Mercenary", "ascendClassName": "None"})
    assert facts["className"] == "Duelist" and facts["ascendClassName"] == "Knight"
    assert facts["ascendancyAllocated"] == knight.POINTS
    lines = maa.after_call(build, "sourceLines", {"lines": []})["lines"]
    texts = [e["text"] for e in lines]
    assert "Skills which require Glory generate 3 Glory every 2 seconds" in texts  # (unparsed: the Glory model reads it)
    assert "Empowered Attacks deal 20% increased Damage" not in texts  # (PoB parses it: an assumption line)
    assert not any("Valour of the Blackguard" in t or "Karui" in t for t in texts)  # (no Master at Arms line)


def test_the_knight_is_offered_under_the_1_0_rules(monkeypatch):
    from builder.search.context import Context, make_payload
    from builder.search.skeletons import usable_ascendancies

    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx = Context(make_payload(BuildRequest(main_skill="Boneshatter", class_name="Duelist")))
    assert ctx.class_of["Knight"] == "Duelist" and "Knight" in usable_ascendancies(ctx)


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_parsed_lines_are_parsed_by_pob(engine):
    """The lines marked parsed reach PoB whole (POE2T15033); the others are the tool's."""
    lines = sorted({t for _n, (_p, ls) in knight.NODES.items() for t, parsed in ls if parsed}
                   | {t for ls in knight.CRUSADE.values() for t, parsed in ls if parsed})
    results = engine.call("parseLines", lines=lines)["results"]
    assert all(r["supported"] for r in results), [r["line"] for r in results if not r["supported"]]


def test_a_knight_search_scores_its_nodes_on_real_pob(engine, monkeypatch):
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx = Context(make_payload(BuildRequest(main_skill="Boneshatter", class_name="Duelist", ascendancies=["Knight"])))
    skeleton = enumerate_skeletons(ctx, ["Boneshatter"])[0][0]
    assert skeleton.ascendancy == "Knight"
    assert skeleton.class_name == "Duelist"
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    facts = search.build.call("facts", fields=[])
    assert facts["className"] == "Duelist" and facts["ascendClassName"] == "Knight"
    search.build.knight_alloc = {**knight.default_allocation(), "nodes": ["Block"]}
    search.resolve()
    bare = search.build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    search.build.knight_alloc = knight.default_allocation()  # (Lead the Crusade 1 at a melee boss: x1.15)
    search.resolve()
    assert search.build.call("stats", fields=["TotalDPS"])["TotalDPS"] > bare
    assert any(n.get("label", "").startswith("Knight") for n in search.assumptions.active)
    search.tree.ascendancy_round()
    assert knight.legal(search.build.knight_alloc) and search.build.knight_chosen_for


def test_valour_from_every_source_blocks_rage_and_feeds_the_defence(monkeypatch):
    """(the manager's grant, 10 Dec 00:10) valour.blocks_rage reads Honourbound's Valour too (an OVERCOUNT for Rage
    Knights before), and the defence model gets Honourbound's Valour held."""
    from builder.search import valour

    monkeypatch.delenv("POE2_RULES", raising=False)
    honour = [t for t, _ in knight.NODES["Honourbound"][1]]
    assert valour.valour_per_metre(honour) == 0 and valour.has_valour(honour) and valour.blocks_rage(honour)
    assert not valour.has_valour(["Grants Skill: Liberator's Chariot"])
    assert valour.valour_timed(honour) == pytest.approx(2.0) and valour.valour_timed(honour, False) == 0
    assert valour.valour_per_glory(honour) == pytest.approx(0.4)
    # no Strike: Honourbound counts as maximum the rest of the fight
    assert valour.valour_held(honour, 0.0)[0] == valour.VALOUR_MAX_BASE
    # 2 Strikes a second: fill 40 in 20 s (20 on average), then 8 Strikes in 4 s at 40
    held, _ = valour.valour_held(honour, 0.0, strikes=2.0)
    assert held == pytest.approx((20 * 20 + 40 * 4) / 24)
    assert valour.valour_held(honour, 0.0, strikes=2.0, in_presence=False)[0] == 0
    mods, rows = valour.valour_model(honour, 0.0, strikes=2.0)
    assert any(m["name"] == "Armour" and m["value"] == pytest.approx(held, abs=1e-3) for m in mods) and rows
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not valour.blocks_rage(honour)
