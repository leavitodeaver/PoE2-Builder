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

pytestmark = pytest.mark.usefixtures("old_tree_file")  # (the Knight as a preview: the old tree alone has them so)


@pytest.fixture(autouse=True)
def _card_level(request, monkeypatch):
    """(RECHECK5B, A80-19) the model tests below pin the level-15 numbers; the granted level itself is pinned by
    test_the_knights_skills_read_the_granted_level."""
    if "read_the_granted_level" not in request.node.name:
        monkeypatch.setattr(knight, "knight_level", lambda build: 15)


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
    # (R10 NEWD4, GGG tree 73854d1) Lead the Crusade through Bannerlord's Banner Area 30474, not the Glory small
    assert knight.legal({**alloc, "nodes": ["Banner Duration", "Bannerlord", "Banner Area", "Lead the Crusade"]})
    assert not knight.legal({**alloc, "nodes": ["Banner Duration", "Bannerlord", "Glory Generation (second)",
                                                "Lead the Crusade"]})
    assert "Empowered Attack Damage" not in knight.NODES  # (no such small in the file: the OVERCOUNT gone)
    assert knight.NODES["Oathsworn"][0] == ("Armour and Evasion (second)",)
    assert ("Banner Area", "Banner Skills have 15% increased Area of Effect", True) in knight.lines_of(
        {"nodes": ["Banner Duration", "Bannerlord", "Banner Area"]})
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
    # Valour (valour.honourbound_cycle, the one reading: A67-68 (a)): 2 a second in Presence + 0.4 per Glory consumed;
    # 40 maximum; 8 Strikes spend it
    from builder.search import valour

    honour = [t for t, _ in knight.NODES["Honourbound"][1]]
    gain, most, fill, held = valour.honourbound_cycle(honour, 2.0, 10.0, True)
    assert gain == pytest.approx(6.0) and fill == pytest.approx(40 / 6.0) and held == pytest.approx(4.0)
    assert valour.honourbound_cycle(honour, 2.0, 0.0, False)[2] == math.inf
    assert valour.honourbound_cycle(honour, 0.0, 0.0, True)[3] == math.inf  # (no Strike: Honourbound to the end)


class _Fake(SimpleNamespace):
    """A fake build whose bridge answers the Chariot's two calls (a 3,000 hit) and nothing else."""

    def call(self, method, **kwargs):
        if method == "weaponDamage":
            return {"found": True, "damage": {"Physical": [100, 200]}, "crit": 5, "type": "One Hand Sword"}
        if method == "grantedAttackHit":
            return {"AverageDamage": 3000.0 * kwargs["mult"] / 5.58}  # (R10 NEWD4: Explosion / Waves too)
        raise KeyError(method)


def _build(tags=("attack", "melee", "strike")):
    gems = {"Boneshatter": {"tags": list(tags)}}
    build = _Fake(ctx=SimpleNamespace(gems=gems), equipped={})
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
    # (R10 NEWD4, GGG tree 73854d1: no Empowered Attack Damage small; the second Armour and Evasion instead)
    assert not any(m.get("line") == "Empowered Attacks deal 20% increased Damage" for m in mods)
    assert sum(m.get("line") == "15% increased Armour and Evasion Rating" for m in mods) == 2
    uses, _ = knight.chariot_rate(2.0, 2.5, 0.0, knight.CHARIOT_TIME, 20.0)
    # (A67-61: the weapon's own 558% hit, not the main's supported hit; R10 NEWD4: + the crash Explosion, 240% x 3.1)
    chariot = next(n for n in notes if n["label"].startswith("Liberator's Chariot"))
    assert float(chariot["value"].split()[0].replace(",", "")) == pytest.approx(uses * 3000 * (1 + 240 / 180), abs=1)
    wave = next(n for n in notes if n["label"].startswith("Honourbound's Waves of Justice"))
    assert "80% at level 1" in wave["basis"] and float(wave["value"].split()[0].replace(",", "")) > 0
    assert added == pytest.approx(uses * 3000 * (1 + 240 / 180) + float(wave["value"].split()[0].replace(",", "")),
                                  abs=2)
    assert any(m.get("playerTime") for m in mods)  # (the charges' time taken from the main)
    labels = [n["label"] for n in notes]
    assert any(label.startswith("Honourbound's Waves of Justice") for label in labels)
    assert any(label.startswith("Oathsworn") for label in labels)
    # outside the Presence: no x1.15
    monkeypatch.setattr(conditions, "boss_in_presence", lambda build, texts=None: {"_boss_in_presence": False})
    mods, _, _ = knight.knight_model(build, SimpleNamespace(name="Boneshatter"), stats)
    assert not any(m.get("name") == "Damage" and m.get("type") == "MORE" for m in mods)
    assert any("Upper row" in n["basis"] for n in notes if n["label"].startswith("Liberator's Chariot"))
    # a spell main: no Glory from its hits; the flat Glory lines still fill it (2.5 a second)
    spell = _build(("spell",))
    uses, _ = knight.chariot_rate(0.0, 2.5, 0.0, knight.CHARIOT_TIME, 20.0)
    assert knight.knight_model(spell, SimpleNamespace(name="Boneshatter"), stats)[2] == pytest.approx(
        uses * 3000 * (1 + 240 / 180))  # (no Strike: no Wave)
    assert knight.glory_consumed(build, "Boneshatter", stats) > 0  # (A67-74: read now, not stored by knight_model)


def test_a_knight_goes_to_pob_as_a_mercenary_and_reads_back_as_a_knight():
    build = _build()
    facts = maa.after_call(build, "facts", {"className": "Mercenary", "ascendClassName": "None"})
    assert facts["className"] == "Duelist" and facts["ascendClassName"] == "Knight"
    assert facts["ascendancyAllocated"] == knight.POINTS
    lines = maa.after_call(build, "sourceLines", {"lines": []})["lines"]
    texts = [e["text"] for e in lines]
    assert "Skills which require Glory generate 3 Glory every 2 seconds" in texts  # (unparsed: the Glory model reads it)
    assert "Empowered Attacks deal 20% increased Damage" not in texts  # (PoB parses it: an assumption line)
    assert "Grants Skill: Liberator's Chariot" not in texts  # (modelled here: no generic 'not counted' row)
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
    chariot = next(n for n in search.assumptions.active if n.get("label", "").startswith("Liberator's Chariot"))
    assert "not scored" not in chariot["basis"], chariot["basis"]  # (A67-61: bridge.weaponDamage + grantedAttackHit ran)
    hit, how = knight.chariot_hit(search.build)
    print("CHARIOT", hit, how)
    assert hit > 0 or "no weapon" in how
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
    # A67-68 (b): no Valour held (the boss outside your Presence, no Glory consumed): Rage isn't blocked
    assert not valour.blocks_rage(honour, in_presence=False) and valour.blocks_rage(honour, False, 10.0)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not valour.blocks_rage(honour)


def test_oathsworns_shrine_is_the_hammer_of_faiths_pool(monkeypatch):
    """R104-8: one roll a becoming Honourbound; Acceleration and Diamond at their weights x the cycle share."""
    from builder.search import conditions

    monkeypatch.setattr(conditions, "boss_in_presence", lambda build, texts=None: {"_boss_in_presence": True})
    build = _build()
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 2.0,
             "CritChance": 20.0, "CritMultiplier": 2.0}
    mods, notes, _ = knight.knight_model(build, SimpleNamespace(name="Boneshatter"), stats)
    row = next(n for n in notes if n["label"].startswith("Oathsworn"))
    assert "Hammer of Faith" in row["basis"]
    speed = next(m for m in mods if m.get("name") == "Speed" and m.get("type") == "INC")
    roll = float(row["value"].split("%")[0]) / 100
    assert speed["value"] == pytest.approx(roll * 30 / 320 * 60, abs=0.05)
    assert any(m.get("name") == "DPS" and m.get("value", 0) > 0 for m in mods)  # (Diamond's crits, x2 / 1.2)


def test_the_valour_defence_reads_this_passs_glory_spend(monkeypatch):
    """AUDIT69 A67-74: glory_consumed reads the Chariot's spend NOW (chariot_spend), not knight_model's last pass: a fresh
    build gives the same number before knight_model ever ran; a build without Glorious Entrance or not a Knight: 0."""
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 2.0}
    build = _build()
    fresh = knight.glory_consumed(build, "Boneshatter", stats)
    uses, _ = knight.chariot_rate(2.0, 2.5, 0.0, knight.CHARIOT_TIME, 20.0)
    assert fresh == pytest.approx(uses * 100)  # (before any knight_model pass: the first pass reads it too)
    assert knight.chariot_spend(build, "Boneshatter", stats)["uses"] == pytest.approx(uses)
    build.knight_alloc = {**build.knight_alloc, "nodes": [n for n in build.knight_alloc["nodes"]
                                                         if n != "Glorious Entrance"]}
    assert knight.glory_consumed(build, "Boneshatter", stats) == 0.0
    plain = SimpleNamespace(ctx=SimpleNamespace(gems={}), equipped={})
    assert knight.glory_consumed(plain, "Boneshatter", stats) == 0.0


# (R10 NEWD4) Bannerlord's Standards from GGG's 1.0.0 preview tree export (73854d1, node 36189; 1.0 PREVIEW)
BANNER_ALLOC = ["Glory Generation", "Glorious Entrance", "Glory Generation (second)", "Banner Duration", "Bannerlord",
                "Banner Area", "Lead the Crusade"]


def test_the_standards_rates_come_from_the_placements():
    assert knight.standard_rate(3, 2.0, 1.0, []) == 0.0  # (no Banner, no Chariot: 0)
    one = [{"uses": 0.1, "stands": 10.0}]
    assert knight.standard_rate(3, 2.0, 1.0, one) == pytest.approx(0.1 * (3 + 5))
    assert knight.standard_rate(3, 2.0, 1.5, one) == pytest.approx(0.1 * (3 + 7.5))  # (Cooldown Recovery applies)
    charge = [{"uses": 0.1, "stands": 0.0, "charging": 1.0}]
    assert knight.standard_rate(0, 2.0, 1.0, charge) == pytest.approx(0.1 * 2 / 2)  # (+100% while charging)
    assert knight.standard_uptime(one) == pytest.approx(1.0) and knight.standard_uptime([]) == 0.0
    assert knight.maraketh_factor(3) == pytest.approx(4.0) and knight.maraketh_factor(1) == 1.0
    assert knight.maraketh_factor(9) == pytest.approx(4.0)  # (maximum 3 stages)
    assert knight.karui_explosions(2.0, 0.0) == 0.0  # (no Warcry: no explosion)
    assert knight.karui_explosions(2.0, 0.5) == pytest.approx(2.0)
    assert knight.karui_explosions(20.0, 0.5) == pytest.approx(5.0)  # (at most the limit of 10 a Warcry)


def _standard(monkeypatch, standard):
    from builder.search import conditions, missing10

    monkeypatch.setattr(knight, "STANDARD_SPREAD", False)  # (these ask for the rates and the hits; where the objects lie: test_fix5_standards)
    monkeypatch.setattr(conditions, "boss_in_presence", lambda build, texts=None: {"_boss_in_presence": True})
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 2.0}
    build = _build()
    monkeypatch.setattr(missing10, "runemark_allies", lambda b, rate: ([], "no minion"))  # (MISSING10 U76: its own test)
    build.knight_alloc = {"nodes": list(BANNER_ALLOC), "standard": standard, "crusade": 1}
    assert knight.legal(build.knight_alloc)
    _mods, notes, added = knight.knight_model(build, SimpleNamespace(name="Boneshatter"), stats)
    row = next(n for n in notes if n["label"].startswith("Bannerlord"))
    spend = knight.chariot_spend(build, "Boneshatter", stats)
    uses = spend["uses"]
    stands = min(12.5, 1 / uses)  # (10 s + 25% Banner Duration; one Chariot Banner at a time)
    return row, added, uses, stands, spend["use_time"]


def test_maraketh_whirlwinds_collapse_on_the_boss_from_the_chariots_banners(monkeypatch):
    row, _, uses, stands, charge = _standard(monkeypatch, "Maraketh Standard")
    made = uses * (3 + stands / 2.2 + charge * 2 / 2.2)
    hit = 3000 * (knight.knight_pct('Maraketh Standard', 15) * 4 / 100) / 5.58  # (the fake's grantedAttackHit; 3 stages: x4)
    # (AUDIT77 A67-123) ONE stage a second shared: at most stands / 2 of a placement's Whirlwinds reach 3 stages, the
    # rest collapse at stage 1 (x1 of x4); the old every-Whirlwind reading stays a row
    full = uses * min(3 + stands / 2.2 + charge * 2 / 2.2, stands / 2)
    assert full < made
    assert float(row["value"].split()[0].replace(",", "")) == pytest.approx(full * hit + (made - full) * hit / 4, abs=1)
    assert "A67-123" in row["basis"] and f"{made * hit:,.0f}" in row["basis"]
    assert "GGG tree 73854d1" in row["basis"] and "own Ally" in row["basis"] and "play" in row


def test_maraketh_stages_are_shared_by_the_banners_whirlwinds():
    # (AUDIT77 A67-123's example) a 10 s Banner, recovery 1: 3 + 10 / 2.2 = 7.5 made, at most 5 reach 3 stages:
    # 5 x 4 + 2.5 x 1 = 22.5 units against the every-Whirlwind reading's 30
    src = [{"uses": 1.0, "stands": 10.0}]
    made = knight.standard_rate(3, 2.2, 1.0, src)
    full = knight.maraketh_stage3_rate(src, 3, 2.2, 1.0)
    assert full == pytest.approx(5.0) and made == pytest.approx(3 + 10 / 2.2)
    assert full * 4 + (made - full) == pytest.approx(22.55, abs=0.01)
    assert knight.maraketh_stage3_rate([{"uses": 1.0, "stands": 1.0}], 3, 2.2, 1.0) == pytest.approx(0.5)
    assert knight.maraketh_stage3_rate(src, 3, 0.0, 1.0) == 0.0


def test_kalguuran_runemarks_hit_on_their_own_base(monkeypatch):
    row, _, uses, stands, charge = _standard(monkeypatch, "Kalguuran Standard")
    made = uses * (6 + stands / 0.75 + charge * 2 / 0.75)
    hit = 3000 * (knight.knight_pct('Kalguuran Standard', 15) / 100) / 5.58
    assert float(row["value"].split()[0].replace(",", "")) == pytest.approx(made * hit, abs=1)
    assert "7.8-148.4 Lightning" in row["basis"]


def test_karui_needs_the_builds_warcries(monkeypatch):
    from builder.search import assumptions

    row, _, _, _, _ = _standard(monkeypatch, "Karui Standard")
    assert row["value"] == "0 DPS"  # (the fake build has no Warcry)
    monkeypatch.setattr(assumptions, "warcries_used_recently", lambda build: (4.0, "test: one a second", 4.0))
    row, _, uses, stands, charge = _standard(monkeypatch, "Karui Standard")
    made = uses * (3 + stands / 1.4 + charge * 2 / 1.4)
    hit = 3000 * (knight.knight_pct('Karui Standard', 15) / 100) / 5.58
    assert float(row["value"].split()[0].replace(",", "")) == pytest.approx(min(made, 10.0) * hit, abs=1)


def test_vaal_fields_and_the_ezomyte_curse(monkeypatch):
    # (GEMR42, A67-509) the boss's escape from the field, read once (vaal_field_escape), weighs each field second
    monkeypatch.setattr(knight, "vaal_field_escape", lambda stats, radius=2.0: (0.1, 0.2, "how"))
    row, added, uses, stands, _ = _standard(monkeypatch, "Vaal Standard")
    # (GEMR41, RESEARCH131 Q5: an OVERCOUNT before) a field stands 4 s from its forming: the opening pair, then one every
    # 8 s over recovery, over each Banner's window; the old "whenever the Banner stands" reading is a row
    recovery = knight._recovery(_build())[0]
    timed = min(1.0, uses * knight.vaal_field_cover(stands, 4.0, 8.0 / recovery))
    assert timed < min(1.0, uses * stands)
    up = min(1.0, uses * knight.vaal_field_exposure(stands, 4.0, 8.0 / recovery, 0.1))
    assert up < timed
    assert float(row["value"].split()[0].replace(",", "")) == pytest.approx(up * 10.1 * knight.VAAL_DOT_GROWTH, abs=1)
    old = min(1.0, uses * stands) * 10.1 * knight.VAAL_DOT_GROWTH
    assert f"{old:,.1f}" in row["basis"] and "RESEARCH131" in row["basis"] and "Plant the Banner" in row["play"]
    row, _, _, _, _ = _standard(monkeypatch, "Ezomyte Standard")
    assert row["value"] == 0 and "UNDERCOUNT" in row["basis"]


def test_the_standards_read_the_builds_banners_on_real_pob(engine, monkeypatch):
    """(R10 NEWD4) Real PoB: a Boneshatter Knight with War Banner and Bannerlord. The Standard's placements are the War
    Banner's (Conditions.banner_placements, the BannerPlanted box's own reading) and the Chariot's; the Kalguuran
    Runemarks' flat 1-8 Lightning attack and the Maraketh Whirlwinds' weapon hit are scored by PoB."""
    from builder.search import conditions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx = Context(make_payload(BuildRequest(main_skill="Boneshatter", class_name="Duelist", ascendancies=["Knight"])))
    skeleton = enumerate_skeletons(ctx, ["Boneshatter"])[0][0]
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_group(gems=[{"name": "War Banner", "level": 20, "quality": 0}])
    placed, _ = conditions.Conditions(build, "Boneshatter").banner_placements(["War Banner"])
    print("PROBE placements", placed)
    assert placed and placed[0]["name"] == "War Banner" and placed[0]["duration"] > 0
    share = conditions.Conditions(build, "Boneshatter")._banner_share(["War Banner"])
    print("PROBE share", share)
    assert 0 <= share[0] <= 1 and "a placed banner stands" in share[1]
    for standard in ("Kalguuran Standard", "Maraketh Standard"):
        build.knight_alloc = {"nodes": list(BANNER_ALLOC), "standard": standard, "crusade": 1}
        search.resolve()
        row = next(n for n in search.assumptions.active if n.get("label", "").startswith("Bannerlord"))
        print("PROBE", standard, row["value"], row["basis"])
        assert "not scored" not in row["basis"] and "PoB scored no hit" not in row["basis"], row["basis"]
        assert "War Banner placed" in row["basis"] and "Chariot charge" in row["basis"]
    hit, how = knight.flat_attack_hit(build, "KalguuranRunemark", "Kalguuran Standard", 124.0,
                                      {"Lightning": [1.0, 8.0]}, ["Area", "Lightning"])
    print("PROBE runemark", hit, how)
    assert hit > 0, how


def test_the_knights_skills_read_the_granted_level():
    """AUDIT80 A80-19 (an UNDERCOUNT x1.28-1.57 at level 20): the Knight's granted skills at granted_level's level from
    the character level (PoB's rule, UNVERIFIED for 1.0), the 1.0 files' row at every level (MountedChargePlayer etc.)."""
    lvl = lambda c: knight.knight_level(SimpleNamespace(ctx=SimpleNamespace(level=c)))
    assert [lvl(c) for c in (64, 77, 78, 84, 90, 95)] == [15, 17, 18, 19, 20, 20]
    assert knight.knight_level(SimpleNamespace()) == 20  # (an unread level: the shared rule's 20)
    assert knight.chariot_pct(15) == 558.0 and knight.chariot_pct(20) == 876.0 and knight.chariot_pct(1) == 180.0
    assert knight.knight_pct("Explosion", 20) == 1168.0 and knight.knight_pct("Wave of Justice", 20) == 250.0
    assert knight.knight_pct("Kalguuran Standard", 18) == 161.0 and knight.knight_pct("Karui Standard", 19) == 475.0
    assert sorted(knight.KNIGHT_PCT) == list(range(1, 21))
    assert "level 15 " in knight.growth_rows(100.0, "Explosion", 20) and "level 20" not in knight.growth_rows(
        100.0, "Explosion", 20)


def test_the_standards_own_growth_by_granted_level():
    """(RECHECK2, the installed 1.0 27312575, at RECHECK5B's granted level) the Vaal Blood Field's own row (36.33 a minute
    at 1, 940.64 at 15, 2126.15 at 20), the Kalguuran Runemark's own Lightning base (0.4-8.1 at 1, 7.8-148.4 at 15,
    11.7-222.9 at 20), the Ezomyte less (55% at 1, 41% at 15, 36% at 20), the Chariot's fixed 0.5 s."""
    assert knight.vaal_growth(1) == 1.0 and knight.vaal_growth(15) == pytest.approx(25.89, abs=0.01)
    assert knight.vaal_growth(20) == pytest.approx(58.52, abs=0.01) and knight.VAAL_DOT_GROWTH == knight.vaal_growth(15)
    assert knight.kalguur_base(1) == (0.4, 8.1) and knight.kalguur_base(15) == (7.8, 148.4)
    assert knight.kalguur_base(20) == (11.7, 222.9)
    assert (knight.ezomyte_less(1), knight.ezomyte_less(15), knight.ezomyte_less(20)) == (55.0, 41.0, 36.0)
    assert knight.CHARIOT_TIME == 0.5
