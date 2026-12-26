"""The Master at Arms (the Duelist's 1.0 ascendancy) as 1.0 preview content (R10 NEWD1; the manager, 9 Dec 23:03;
RESEARCH102 R102-52: GGG's official screenshots, research/master-at-arms-nodes-1-0.md). A Duelist is a Mercenary in PoB
(the same start, 1.0.0 line 827) with the ascendancy's nodes applied by builder/preview/master_at_arms.py."""

from __future__ import annotations

import faulthandler
import math
from types import SimpleNamespace

import pytest

from builder.data import GameData
from builder.preview import master_at_arms as maa


@pytest.fixture(autouse=True)
def _card_level(request, monkeypatch):
    """(RECHECK5B, A80-19) the model tests below pin the level-15 numbers (13 was the Blackguard's screenshot level: its
    expectations read granted_pct at 15 now); the granted level itself: test_..._read_the_granted_level."""
    if "read_the_granted_level" not in request.node.name:
        monkeypatch.setattr(maa, "granted_level_of", lambda build: 15)
from builder.request.schema import BuildRequest

pytestmark = pytest.mark.usefixtures("old_tree_file")  # (the Master at Arms as a preview: the old tree alone has them so)


def test_the_duelist_joins_the_classes_on_the_mercenarys_start():
    data = maa.add_class(GameData())
    assert data.classes["Duelist"] == ["Master at Arms", "Knight"] and "Master at Arms" in data.ascendancies  # (R10 NEWD2: + the Knight)
    start = {c["name"]: c["startNode"] for c in data.tree["classes"]}
    assert start["Duelist"] == start["Mercenary"]
    assert maa.add_class(data).classes["Duelist"] == ["Master at Arms", "Knight"]  # (once)
    assert "Duelist" not in GameData().classes  # (a fresh GameData: the 0.5 classes only)


def test_a_duelist_goes_to_pob_as_a_mercenary_and_reads_back_as_a_master_at_arms():
    build = SimpleNamespace()
    sent = maa.before_call(build, "setClass", {"className": "Duelist", "ascendancy": "Master at Arms"})
    assert sent == {"className": "Mercenary", "ascendancy": None} and maa.is_master(build)
    facts = maa.after_call(build, "facts", {"className": "Mercenary", "ascendClassName": "None", "level": 90})
    assert facts["className"] == "Duelist" and facts["ascendClassName"] == "Master at Arms"
    assert facts["ascendancyAllocated"] == maa.points(maa.default_allocation()) <= maa.POINTS
    lines = maa.after_call(build, "sourceLines", {"lines": []})["lines"]
    assert any(e["text"].startswith("Attacks gain added Physical damage equal to 15%") for e in lines)  # (unparsed)
    assert not any(e["text"] == "+200 to maximum Life" for e in lines)  # (PoB parses it: an assumption line)
    maa.before_call(build, "setClass", {"className": "Warrior"})
    assert not maa.is_master(build) and maa.after_call(build, "facts", {"className": "Warrior"})["className"] == "Warrior"


def test_every_choice_stays_within_the_eight_points():
    alloc = maa.default_allocation()
    for option in maa.options(alloc):
        assert maa.points(option) <= maa.POINTS
    full = {"formative": "Sand of the Dunes", "tradition": "Vaal", "defence": "Deflect", "lessons": None, "fan": [],
            "manifold": True, "mastery": "Malice"}
    # (R10 NEWD4, GGG tree 73854d1's links: Formative Years 2 behind its travel small, the rest 2 each)
    assert maa.points(full) == 8 and not any(o.get("lessons") for o in maa.options(full))
    lessons = {**full, "defence": None, "tradition": None, "lessons": "Forge of the Molten One", "fan": ["Heat Mirage"]}
    assert maa.points(lessons) == 7
    assert maa.points({**lessons, "fan": ["Heat Mirage", "Molten Offering"]}) == 8


def test_the_travel_smalls_from_ggg_s_tree():
    """R10 NEWD4: each travel small's line with the choice behind it (GGG tree 73854d1: 45394, 27144, 1276, 42459,
    34463); Manifold Master's small grants 1 Passive Skill Point (PoB's ExtraPoints)."""
    lines = {(n, t) for n, t, _ in maa.lines_of({**maa.default_allocation(), "lessons": "Forge of the Molten One"})}
    assert ("Armour and Evasion", "15% increased Armour and Evasion Rating") in lines
    assert ("Attack Damage", "15% increased Attack Damage") in lines  # (Karui: a Tradition)
    assert ("Attack Speed", "4% increased Attack Speed") in lines
    assert ("Passive Points", "Grants 1 Passive Skill Point") in lines
    bare = {(n, t) for n, t, _ in maa.lines_of({**maa.default_allocation(), "tradition": None, "manifold": False})}
    assert not any(n in ("Attack Damage", "Passive Points", "Attack Speed") for n, _ in bare)


def test_the_granted_skills_from_the_builds_own_rates():
    # Blades of the Blackguard: a 2 m slam (12.6 m^2) erupts 5 Blades; within 1 m of a 0.4 m boss: 5 x 6.16 / 12.6
    dps, on_boss = maa.blackguard_dps(1.0, 1000.0, 200.0, 2.0, 0.4)
    assert on_boss == pytest.approx(5 * math.pi * 1.4 ** 2 / (math.pi * 4))
    assert dps == pytest.approx(on_boss * 1000 * 66 / 200)
    assert maa.blackguard_dps(5.0, 1000.0, 200.0, 2.0, 0.4)[0] == pytest.approx(2 * on_boss * 1000 * 66 / 200)  # (2/s)
    assert maa.blackguard_dps(0.0, 1000.0, 200.0, 2.0, 0.4)[0] == 0
    # Sand of the Dunes: a disk a Heavy Stun, 9 hits of 47%
    assert maa.dunes_dps(0.2, 1000.0, 100.0) == pytest.approx(0.2 * 9 * 470)
    assert maa.dunes_dps(0.0, 1000.0, 100.0) == 0  # (no Heavy Stun: 0)


def test_the_model_applies_the_allocation(monkeypatch):
    from builder.search import bosses

    monkeypatch.setattr(bosses, "hit_radius", lambda stats=None, reading="headline": (0.4, ""))
    gems = {"Boneshatter": {"tags": ["attack", "slam", "melee"]}, "Slicing Winds": {"tags": ["attack", "strike"]}}
    weapon = SimpleNamespace(raw="Rarity: Magic\nX\nAdds 10 to 30 Fire Damage\n", type="Spear")  # (Conviction's)
    build = SimpleNamespace(ctx=SimpleNamespace(gems=gems), equipped={"Weapon 1": weapon})
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 1.0,
             "AreaOfEffectRadius": 20.0, "LifeCost": 40.0}
    assert maa.maa_model(build, SimpleNamespace(name="Boneshatter"), stats) == ([], [], 0.0)  # (not a Master at Arms)
    maa.before_call(build, "setClass", {"className": "Duelist"})
    mods, notes, added = maa.maa_model(build, SimpleNamespace(name="Boneshatter"), stats)
    assert added == pytest.approx(maa.blackguard_dps(1.0, 1000.0, 200.0, 2.0, 0.4,
                                                     maa.granted_pct("Blades of the Blackguard", 15))[0])
    assert any(m.get("line") == "+200 to maximum Life" for m in mods)  # (Karui, PoB parses it)
    # (R10 NEWD5) Karui's 15% of the Life Cost: added by the shared Life Cost reader from sourceLines, not here too
    assert not any(m.get("line") == "Adds 1 to 1 Physical Damage to Attacks" for m in mods)
    assert any(n["label"].startswith("Karui Artefacts' added Physical") and n["value"] == "+6.0" for n in notes)
    assert any(m.get("line") == "Physical Damage with Hits is Lucky" for m in mods)  # (Conviction)
    build.maa_alloc = {**maa.default_allocation(), "manifold": False, "tradition": None,
                       "lessons": "Forge of the Molten One", "fan": ["Heat Mirage", "Molten Offering"]}
    mods, notes, added = maa.maa_model(build, SimpleNamespace(name="Slicing Winds"), stats)
    assert added == pytest.approx(1.0 * 500)  # (an Echo a Strike at half its hit, MISSING10 U152, at most one every 0.6 s; Blackguard: not a Slam)
    assert any(m.get("line") == "Adds 1 to 1 Fire Damage to Attacks" and m["scale"] == pytest.approx(6) for m in mods)
    assert any(m.get("value") == pytest.approx(-10) for m in mods)  # (a throw a 10 s sphere at 1 use/s: 10%)


def test_the_master_at_arms_is_offered_under_the_1_0_rules(monkeypatch):
    from builder.search.context import Context, make_payload
    from builder.search.skeletons import usable_ascendancies

    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx = Context(make_payload(BuildRequest(main_skill="Boneshatter", class_name="Duelist")))
    assert ctx.class_of["Master at Arms"] == "Duelist" and usable_ascendancies(ctx) == ["Master at Arms", "Knight"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "Duelist" not in Context(make_payload(BuildRequest(main_skill="Boneshatter"))).data.classes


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


def test_a_master_at_arms_search_scores_its_nodes_on_real_pob(engine, monkeypatch):
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx = Context(make_payload(BuildRequest(main_skill="Boneshatter", class_name="Duelist")))
    skeleton = enumerate_skeletons(ctx, ["Boneshatter"])[0][0]
    assert skeleton.class_name == "Duelist" and skeleton.ascendancy == "Master at Arms"
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    facts = search.build.call("facts", fields=[])
    assert facts["className"] == "Duelist" and facts["ascendClassName"] == "Master at Arms"
    assert engine.call("facts", fields=[])["className"] == "Mercenary"  # (PoB's own)
    search.build.maa_alloc = {**maa.default_allocation(), "tradition": None}
    search.resolve()
    bare = search.build.call("stats", fields=["Life"])["Life"]
    search.build.maa_alloc = maa.default_allocation()  # (Karui: +200 maximum Life, an assumption line PoB parses)
    search.resolve()
    assert search.build.call("stats", fields=["Life"])["Life"] > bare
    assert any(n.get("label", "").startswith("Master at Arms") for n in search.assumptions.active)
    search.tree.ascendancy_round()  # (the choice round: every option scored, the best kept, within 8 points)
    assert maa.points(search.build.maa_alloc) <= maa.POINTS and search.build.maa_chosen_for


def test_sand_of_the_dunes_disks_are_sand_disks_for_the_supports(monkeypatch):
    from builder.preview import buried
    from builder.search import models

    monkeypatch.setattr(buried, "_uses", lambda build, main, stats, name: (0.0, "", {}))
    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats: (0.3, "test"))
    build = SimpleNamespace()
    assert buried.disk_supply(build, SimpleNamespace(name="Boneshatter"), {}).rate == 0
    maa.before_call(build, "setClass", {"className": "Duelist"})
    build.maa_alloc = {**maa.default_allocation(), "formative": maa.DUNES}
    assert buried.disk_supply(build, SimpleNamespace(name="Boneshatter"), {}).rate == pytest.approx(0.3)


def test_the_weapon_mastery_applies_only_with_its_weapon():
    """AUDIT68 A67-58 (an OVERCOUNT before): a mastery's lines only when the main skill's set holds its best-guess weapon
    (R102-52, LOW): Conviction (spear) not on a sword build; Bombardment (bow) not on a crossbow."""
    alloc = maa.default_allocation()  # (Conviction)
    lucky = "Physical Damage with Hits is Lucky"
    assert lucky in [t for _n, t, _p in maa.lines_of(alloc, ["Spear"])]
    assert lucky not in [t for _n, t, _p in maa.lines_of(alloc, ["One Hand Sword"])]
    assert lucky not in [t for _n, t, _p in maa.lines_of(alloc, [])]
    assert not maa.mastery_applies("Bombardment", ["Crossbow"]) and maa.mastery_applies("Pinpoint", ["Crossbow"])
    assert maa.mastery_applies("Ruin", ["Two Hand Mace"])
    # (R10 NEWD4, the icons in GGG's tree 73854d1) Consideration = Quarterstaff, Malice = Dagger (not Claw / Staff)
    assert maa.mastery_applies("Consideration", ["Quarterstaff"]) and not maa.mastery_applies("Consideration", ["Staff"])
    assert maa.mastery_applies("Malice", ["Dagger"]) and not maa.mastery_applies("Malice", ["Claw"])
    # the Lessons' "Any non-Talisman Melee Martial Weapon"
    assert maa.lessons_usable(["Two Hand Sword"]) and maa.lessons_usable(["Quarterstaff"])
    assert not maa.lessons_usable(["Bow"]) and not maa.lessons_usable(["Crossbow"]) and not maa.lessons_usable([])
    assert not maa.lessons_usable(["Staff"]) and not maa.lessons_usable(["Wand"])
    # PoB's Quarterstaff is a Staff with subType Warstaff: named Quarterstaff; a caster Staff stays a Staff
    staves = SimpleNamespace(equipped={"Weapon 1": SimpleNamespace(type="Staff", sub_type="Warstaff")})
    assert maa.held_weapons(staves) == ["Quarterstaff"]
    assert maa.held_weapons(SimpleNamespace(equipped={"Weapon 1": SimpleNamespace(type="Staff", sub_type="")})) == ["Staff"]
    assert ("Manifold Master", "Martial Weapons have 20% reduced Attribute Requirements", False) in maa.lines_of(
        maa.default_allocation())
    build = SimpleNamespace(ctx=SimpleNamespace(gems={"Boneshatter": {"tags": ["attack", "slam"]}}),
                            equipped={"Weapon 1": SimpleNamespace(raw="", type="Two Hand Sword")})
    maa.before_call(build, "setClass", {"className": "Duelist"})
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 1.0}
    mods, notes, _ = maa.maa_model(build, SimpleNamespace(name="Boneshatter"), stats)
    assert not any(m.get("line") == lucky for m in mods)
    assert any(n["label"].startswith("Weapon Mastery: Conviction") and n["value"] == 0 for n in notes)
    assert any("any weapon" in n["label"] for n in notes)
    lines = maa.after_call(build, "sourceLines", {"lines": []})["lines"]
    assert not any(e["text"] == "Final Strikes can be performed twice in succession" for e in lines)


def test_the_thrown_skills_hits_from_the_cards():
    """RESEARCH104 R104-1..3: the rates from the cards; the damage a LOW best judgment (55%, rows 0 / 47 / 66%)."""
    rate, _ = maa.thrown_hits("Forge of the Molten One", [], {"attack", "strike"}, 3.0)
    assert rate == pytest.approx(1 / 0.6)  # (a Flare a Redblade-Forged, one every 0.6 s)
    assert maa.thrown_hits("Forge of the Molten One", [], {"attack", "slam"}, 3.0)[0] == pytest.approx(1.0)  # (6 / the 6 s cooldown: spent in 2 s; RECHECK5B, was 6 / 10 s)
    assert maa.thrown_hits("Tempest of the Snowy Peaks", [], {"slam"}, 3.0)[0] == pytest.approx(5 / 6)  # (10 / 2 / the 6 s cooldown; was / 10 s)
    assert maa.thrown_hits("Tempest of the Snowy Peaks", ["Myriad Flurry"], {"slam"}, 3.0)[0] == pytest.approx(1.5)
    assert maa.thrown_hits("Conduit of the Stormy Seas", [], {"projectile"}, 3.0)[0] == pytest.approx(10 / 6)  # (10 / the 6 s cooldown; was 10 / 10 s)
    # (R10 NEWD4) a Strike on the Conduit makes a Living Conduit (10 Hits a Conduit), 3 Bolts each; no Arc without
    # Lightning Strikes
    parts, _ = maa.thrown_parts("Conduit of the Stormy Seas", [], {"strike"}, 3.0)
    assert dict(parts) == {"Brinerot Arc": 0.0, "Living Bolt": pytest.approx(5.0)}  # (3 x 10 / 6 s)
    assert dict(maa.thrown_parts("Conduit of the Stormy Seas", ["Deadly Current"], {"strike"}, 3.0)[0])[
        "Living Bolt"] == pytest.approx(9.0)  # (two Conduits: 20 Hits in 6.7 s, the supply binds)


def test_the_thrown_sub_hits_as_printed_on_ggg_s_tree():
    """R10 NEWD4 (GGG's 1.0.0 preview tree export 73854d1, node 635's cards, level 1): each sub-hit its own Attack
    Damage; RECHECK5 (11 Dec, the 1.0 game files 27312575, GrantedEffectStatSetsPerLevel.BaseMultiplier): the tool's
    level 15 from the files (was the cards' level 1 x2.35, Sand of the Dunes' growth); dual wielding x2 at 30% less on
    the three sub-hits whose tabs say so."""
    assert maa.THROWN_L1 == {"Flare": 45.0, "Molten Eruption": 90.0, "Ice Burst": 90.0, "Icy Slam": 90.0,
                             "Living Bolt": 15.0, "Brinerot Arc": 60.0}
    assert maa.THROWN_BY_LEVEL[1] is maa.THROWN_L1  # (the files' level 1 = the cards: -5500 / -1000 / -8500 / -4000)
    assert maa.THROWN_LEVEL == 15
    assert {sub: maa.thrown_pct(sub) for sub in maa.THROWN_L1} == {
        "Flare": 119.0, "Molten Eruption": 238.0, "Ice Burst": 238.0, "Icy Slam": 238.0, "Living Bolt": 33.0,
        "Brinerot Arc": 147.0}  # (BaseMultiplier 1900 / 13800 / 13800 / - / -6700 / 4700)
    assert maa.thrown_pct("Brinerot Arc", 20) == 187.0 and maa.thrown_pct("Living Bolt", 20) == 40.0
    assert maa.dual_wielding(["One Hand Sword", "One Hand Sword"]) and not maa.dual_wielding(["One Hand Sword", "Shield"])
    assert not maa.dual_wielding(["Two Hand Sword"]) and maa.THROWN_DUAL == {"Flare", "Molten Eruption", "Ice Burst"}


class _Bridge(SimpleNamespace):
    def call(self, method, **kwargs):
        if method == "weaponDamage":
            return {"found": True, "damage": {"Physical": [10, 20]}, "crit": 5, "type": "One Hand Sword"}
        if method == "grantedAttackHit":
            return {"AverageDamage": 10.0 * kwargs["mult"] * 100}
        raise KeyError(method)


def test_vampiric_boost_and_the_thrown_hits_in_the_model(monkeypatch):
    from builder.search import bosses

    monkeypatch.setattr(bosses, "hit_radius", lambda stats=None, reading="headline": (0.4, ""))
    build = _Bridge(ctx=SimpleNamespace(gems={"Slicing Winds": {"tags": ["attack", "strike"]}}),
                    equipped={"Weapon 1": SimpleNamespace(raw="", type="One Hand Sword")})
    maa.before_call(build, "setClass", {"className": "Duelist"})
    build.maa_alloc = {**maa.default_allocation(), "tradition": None, "mastery": "Determination",
                       "lessons": "Forge of the Molten One", "fan": []}
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 2.0}
    mods, notes, added = maa.maa_model(build, SimpleNamespace(name="Slicing Winds"), stats)
    boost = next(m for m in mods if m.get("name") == "PhysicalDamage")
    assert boost["value"] == pytest.approx(30 / 12, abs=1e-3)  # (one Strike in 12: 2/s over 6 s)
    # (Flares at 119% of the weapon's 10 in the fake bridge: level 15 in the 1.0 files, RECHECK5)
    assert added == pytest.approx((1 / 0.6) * 10 * 119)
    note = next(n for n in notes if n["label"].startswith("Forge of the Molten One's own hits"))
    assert "GrantedEffectStatSetsPerLevel" in note["basis"]
    assert f"level 1 {(1 / 0.6) * 10 * 45:,.0f}" in note["basis"] and f"level 20 {(1 / 0.6) * 10 * 163:,.0f}" in note["basis"]
    build.equipped["Weapon 2"] = SimpleNamespace(raw="", type="One Hand Sword")  # (dual wielding: x2 at 30% less)
    assert maa.maa_model(build, SimpleNamespace(name="Slicing Winds"), stats)[2] == pytest.approx(
        (1 / 0.6) * 10 * 119 * 1.4)


def test_node_granted_buttons_are_one_list():
    """A67-71 (a): node-granted presses (new_nodes' Command / Dreamer's Path) through master_at_arms.granted_buttons."""
    build = SimpleNamespace(new_nodes_buttons=["Command: Instability"])
    assert maa.granted_buttons(build) == ["Command: Instability"]
    maa.register_buttons(lambda b: ["Other", "Command: Instability"])
    try:
        assert maa.granted_buttons(build) == ["Command: Instability", "Other"]
    finally:
        maa.BUTTON_PROVIDERS.pop()


def test_the_thrown_hits_are_scored_in_their_element(monkeypatch):
    """AUDIT69 A67-77: each Lessons in War skill's hits in its card's element (Fire / Cold / Lightning), Weapon 1's
    Physical moved to it (best judgment: all of it), the Physical reading a row."""
    from builder.search import bosses

    assert maa.as_element({"Physical": [10, 20], "Fire": [1, 2]}, "Fire") == {"Fire": [11.0, 22.0]}
    assert maa.as_element({"Physical": [10, 20], "Cold": [1, 2]}, "Lightning") == {"Cold": [1, 2], "Lightning": [10.0, 20.0]}
    assert maa.as_element({"Physical": [10, 20]}, None) == {"Physical": [10, 20]}
    assert maa.THROWN_ELEMENT == {"Forge of the Molten One": "Fire", "Tempest of the Snowy Peaks": "Cold",
                                  "Conduit of the Stormy Seas": "Lightning"}
    seen = []

    class Bridge(_Bridge):
        def call(self, method, **kwargs):
            if method == "grantedAttackHit":
                seen.append((kwargs["types"], kwargs["damage"]))
            return super().call(method, **kwargs)

    monkeypatch.setattr(bosses, "hit_radius", lambda stats=None, reading="headline": (0.4, ""))
    build = Bridge(ctx=SimpleNamespace(gems={"Slicing Winds": {"tags": ["attack", "strike"]}}),
                   equipped={"Weapon 1": SimpleNamespace(raw="", type="One Hand Sword")})
    maa.before_call(build, "setClass", {"className": "Duelist"})
    build.maa_alloc = {**maa.default_allocation(), "tradition": None, "lessons": "Forge of the Molten One", "fan": []}
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 2.0}
    _, notes, _ = maa.maa_model(build, SimpleNamespace(name="Slicing Winds"), stats)
    assert (["Fire"], {"Fire": [10.0, 20.0]}) in seen and (["Physical"], {"Physical": [10, 20]}) in seen
    note = next(n for n in notes if n["label"].startswith("Forge of the Molten One's own hits"))
    assert "row as Physical" in note["basis"] and "dealt as Fire" in note["basis"]


def test_malices_empowered_impale_from_the_builds_empowered_uses(monkeypatch):
    """NEWD3 job (3), R104-5: Malice's Empowered hits Impale, the next non-Empowered hit Extracts; the Empowered rate is
    the build's own (Assumptions.empowered_uses); none: 0; a main skill whose hits can all Impale Extracts none."""
    from builder.search import assumptions

    row = {"LedgerImpaleChance": 0.0, "LedgerImpaleChanceCrit": 0.0, "LedgerImpaleExtract": 1.0,
           "LedgerImpaleEffect": 1.0, "CritChance": 0.0, "PhysicalHitAverage": 1000.0, "PhysicalCritAverage": 2000.0,
           "AverageHit": 1000.0, "TotalDPS": 2000.0, "Speed": 2.0}

    class Build(SimpleNamespace):
        def call(self, method, **kwargs):
            assert method == "stats"
            return dict(row)

    monkeypatch.setattr(assumptions, "impale_poisoned_share", lambda build: (0.0, "no Poison"))
    rate = {"value": 0.5}
    monkeypatch.setattr(assumptions.Assumptions, "empowered_uses",
                        lambda self, stats, support="x", only=None: (rate["value"], "a Warcry"))
    stats = {"Speed": 2.0}
    dps, how, _ = maa.malice_impale(Build(), stats, True)
    assert dps == pytest.approx(0.5 * 0.30 * 1000)  # (0.5 Impales a second, each 30% of a 1,000 Physical hit)
    assert "a Warcry" in how
    rate["value"] = 0.0
    assert maa.malice_impale(Build(), stats, True)[0] == 0.0  # (no Empowering skill: 0)
    rate["value"] = 1.5
    assert maa.malice_impale(Build(), stats, True)[0] == pytest.approx(0.5 * 300)  # (only 0.5 non-Empowered uses Extract)
    assert maa.malice_impale(Build(), stats, False)[0] == 0.0  # (not an Attack)
    row["LedgerImpaleChance"] = 20.0
    rate["value"] = 0.5
    assert maa.malice_impale(Build(), stats, True)[0] == 0.0  # (1.0.0 line 565: hits that can Impale can't Extract)


def test_living_bolts_keep_the_cards_limit_and_attack_speed():
    """(R10 NEWD5, AUDIT75 A67-117) GGG's tree 73854d1, node 635's Conduit card: Living Bolt "Cooldown Time: 0.25s |
    Attack Speed: 25% of base": Bolts a second = min(3 x Living Conduits, LIMIT x min(4, 0.25 x the weapon's base
    rate)); the base unread: the cooldown alone (the old 3 x Strikes). The limit: 8 in the 1.0 files (RECHECK5:
    BrinerotLivingLightningPlayer base_number_of_living_lightning_allowed; the card's 5 was its StoredUses)."""
    assert maa.LIVING_LIMIT == 8
    from types import SimpleNamespace

    assert maa.living_bolt_rate(1.5) == pytest.approx(0.375) and maa.living_bolt_rate(None) == pytest.approx(4.0)
    assert maa.living_bolt_rate(20.0) == pytest.approx(4.0)  # (the 0.25 s cooldown)
    parts, how = maa.thrown_parts("Conduit of the Stormy Seas", [], {"strike"}, 3.0, 1.0)
    assert dict(parts)["Living Bolt"] == pytest.approx(8 * 0.25)  # (2.0, not 3)
    assert "25% of the weapon's base 1.00" in how and "no attack-speed bound: 5.00/s" in how
    slow, _ = maa.thrown_parts("Conduit of the Stormy Seas", [], {"strike"}, 0.2, 1.5)
    assert dict(slow)["Living Bolt"] == pytest.approx(0.6)  # (few Strikes: the Conduits' own 3 Bolts bind)
    assert maa.weapon_base_rate(SimpleNamespace(equipped={})) is None
    try:
        bases = maa._bases_by_name()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    name = next(n for n, b in bases.items() if isinstance(b.get("weapon"), dict) and b["weapon"].get("AttackRateBase"))
    held = SimpleNamespace(equipped={"Weapon 1": SimpleNamespace(base=name)})
    assert maa.weapon_base_rate(held) and maa.weapon_base_rate(held) > 0


def test_karuis_life_cost_line_reaches_the_shared_reader():
    """(R10 NEWD5) maa_model no longer adds Karui's 15% itself: the line must reach sourceLines (after_call, an unparsed
    line) and match the shared reader (r10_mechb3.LIFE_COST_PHYSICAL), so it is counted exactly once."""
    from builder.search import r10_mechb3

    line = "Attacks gain added Physical damage equal to 15% of their Life Cost"
    assert (maa.TRADITION_LINES["Karui"][1] == (line, False))
    assert r10_mechb3.life_cost_percent([line]) == pytest.approx(15.0)
    build = SimpleNamespace(virtual_ascendancy=maa.ASCENDANCY, equipped={},
                            maa_alloc={**maa.default_allocation(), "tradition": "Karui"})
    out = maa.after_call(build, "sourceLines", {"lines": []})
    assert {"source": "passive:Karui Artefacts", "text": line} in out["lines"]


def test_thrown_objects_last_their_own_duration_and_are_rethrown_on_the_cooldown():
    """RECHECK5B (item 2): the Conduit lasts 30 s, the Sphere / Tempest 10 s; all three a 6 s cooldown (1.0 files
    27312575: Cooldown 6000). A spent object is thrown again on the cooldown; an unspent one lasts its duration."""
    assert maa.LESSON_SECONDS["Conduit of the Stormy Seas"] == 30.0 and maa.LESSON_COOLDOWN == 6.0
    assert maa.spent_cap(10, 3.0, 30.0) == pytest.approx(10 / 6)  # (spent in 3.3 s: the cooldown binds)
    assert maa.spent_cap(10, 0.5, 30.0) == pytest.approx(0.5)  # (spent in 20 s: the supply)
    assert maa.spent_cap(10, 0.2, 30.0) == pytest.approx(0.2)  # (expires unspent: the supply)
    assert maa.spent_cap(6, 0.2, 10.0) == pytest.approx(0.2) and maa.spent_cap(6, 0.0, 10.0) == 0.0
    for supply in (0.05, 0.2, 0.5, 1.0, 1.5, 3.0, 9.0):  # (never below the old one-a-10-s cap)
        assert maa.spent_cap(10, supply, 30.0) >= min(supply, 10 / 10.0) - 1e-12
    assert maa.lesson_throws("Conduit of the Stormy Seas", [], {"projectile"}, 3.0) == pytest.approx(1 / 6)
    assert maa.lesson_throws("Conduit of the Stormy Seas", [], {"projectile"}, 0.1) == pytest.approx(1 / 30)
    assert maa.lesson_throws("Forge of the Molten One", [], {"slam"}, 0.3) == pytest.approx(1 / 10)  # (6 / 0.3 = 20 s > its 10 s: one a duration)


def test_the_master_at_arms_skills_read_the_granted_level():
    """AUDIT80 A80-19 (an UNDERCOUNT x1.21-1.37 at level 20): every granted skill's Attack Damage at granted_level's
    level (PoB's rule from the character level, UNVERIFIED for 1.0); the 1.0 files' rows at every level."""
    from types import SimpleNamespace

    lvl = lambda c: maa.granted_level_of(SimpleNamespace(ctx=SimpleNamespace(level=c)))
    assert [lvl(c) for c in (52, 64, 78, 90, 95)] == [13, 15, 18, 20, 20]
    assert maa.granted_pct("Sand of the Dunes", 15) == 47.0 and maa.granted_pct("Sand of the Dunes", 1) == 20.0
    assert maa.granted_pct("Blades of the Blackguard", 13) == 66.0 and maa.granted_pct("Blades of the Blackguard", 20) == 94.0
    assert maa.thrown_pct("Flare", 20) == 163.0 and maa.thrown_pct("Living Bolt", 18) == 37.0
    assert maa.thrown_pct("Molten Eruption", 15) == 238.0 and sorted(maa.THROWN_BY_LEVEL) == list(range(1, 21))
    assert maa.dunes_dps(0.2, 1000.0, 100.0, maa.granted_pct("Sand of the Dunes", 20)) == pytest.approx(0.2 * 9 * 580)


def test_malice_impales_once_a_hit_of_an_empowered_use(monkeypatch):
    """(RECHECK2, the installed 1.0 27312575) Malice 8478's empowered_attacks_inflict_impale_X_times_on_hit = 1: one
    Impale per HIT of an Empowered attack (3 hits a use: 3 Impales), each Extracted by a following non-Empowered hit;
    one per use (the old reading) is the row."""
    from builder.search import assumptions

    row = {"LedgerImpaleChance": 0.0, "LedgerImpaleChanceCrit": 0.0, "LedgerImpaleExtract": 1.0,
           "LedgerImpaleEffect": 1.0, "CritChance": 0.0, "PhysicalHitAverage": 1000.0, "PhysicalCritAverage": 2000.0,
           "AverageHit": 1000.0, "TotalDPS": 6000.0, "Speed": 2.0}  # (6 hits a second over 2 uses: 3 a use)

    class Build(SimpleNamespace):
        def call(self, method, **kwargs):
            return dict(row)

    monkeypatch.setattr(assumptions, "impale_poisoned_share", lambda build: (0.0, "no Poison"))
    monkeypatch.setattr(assumptions.Assumptions, "empowered_uses",
                        lambda self, stats, support="x", only=None: (0.5, "a Warcry"))
    dps, how, per_use = maa.malice_impale(Build(), {"Speed": 2.0}, True)
    assert dps == pytest.approx(0.5 * 3 * 0.30 * 1000)  # (1.5 Impales a second Extracted by the 1.5 other uses' hits)
    assert per_use == pytest.approx(0.5 * 0.30 * 1000) and "3.00 hits a use" in how
