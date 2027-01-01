"""MISSING13 on real Path of Building, on the live tree: Time-Lost jewels asked about one after another (U247), and two whose
circles overlap (U248)."""
from __future__ import annotations

import faulthandler
import re

import pytest

from builder import rules10
from builder.data import GameData

SOCKETS = (31683, 33989)  # (two sockets whose small circles share passives: E2's list, POE2T39007)


def jewel(*lines, base="Time-Lost Ruby"):
    return "\n".join(["Rarity: Rare", "Probe Jewel", base, "Item Level: 80", "Radius: Small", "Implicits: 0", *lines])


LIFE = jewel("Small Passive Skills in Radius also grant +8 to maximum Life")
MORE = jewel("Small Passive Skills in Radius also grant +50 to maximum Life")
MANA = jewel("Small Passive Skills in Radius also grant +30 to maximum Mana")


@pytest.fixture(scope="module")
def engine():
    if not rules10.on():
        pytest.skip("the 1.0 tree")
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


@pytest.fixture(scope="module")
def circles(engine):
    """A build that holds both sockets and passives in their circles: (the slot names, the small passives in each circle)."""
    engine.call("newBuild")
    engine.call("setLevel", level=100)
    engine.call("setClass", className="Mercenary", ascendancy="Witchhunter")
    assert engine.call("allocate", add=list(SOCKETS), fields=[]) is not None
    nodes = {n["id"]: n for n in GameData().tree["nodes"]}
    small = {i for i, n in nodes.items() if n.get("type") == "Normal" and not n.get("isAttribute")
             and not (n.get("ascendancy") or n.get("ascendancyName"))}

    def inside(socket):  # (Radius: Small is 1,000 units, Data.lua jewelRadius; just inside it)
        at = nodes[socket]
        return {i for i in small if (nodes[i]["x"] - at["x"]) ** 2 + (nodes[i]["y"] - at["y"]) ** 2 <= 990 ** 2}

    a, b = (inside(s) for s in SOCKETS)
    engine.call("allocate", add=sorted(a & b)[:3] + sorted(a - b)[:3], fields=[])
    slots, near = [f"Jewel {s}" for s in SOCKETS], []
    for slot in slots:
        engine.call("equip", slot=slot, raw=LIFE, fields=[])
    for found in sorted(engine.call("radiusJewels")["jewels"], key=lambda j: SOCKETS.index(j["socket"])):
        near.append({i for i in found["affected"] if i in small})
    for slot in slots:
        engine.call("equip", slot=slot, raw=None, fields=[])
    print("PROBE circles", near)
    assert near[0] & near[1] and near[0] - near[1], near  # (radiusJewels lists the taken passives a jewel reaches)
    return slots, near


def stat(engine, name):
    return engine.call("stats", fields=[name])[name]


def asked(engine, slot, name, *raws):
    found = engine.call("itemDeltas", cases=[{"slot": slot, "raw": raw} for raw in raws], fields=[name])["results"]
    return [row[name] for row in found]


def worn(engine, name, jewels):
    """The stat with these jewels really in their sockets; the sockets are emptied again."""
    for slot, raw in jewels.items():
        engine.call("equip", slot=slot, raw=raw, fields=[])
    out = stat(engine, name)
    for slot in jewels:
        engine.call("equip", slot=slot, raw=None, fields=[])
    return out


def test_u247_jewels_asked_in_a_row_read_as_the_jewel_put_in(engine, circles):
    slot = circles[0][0]
    little, much, none = worn(engine, "Life", {slot: LIFE}), worn(engine, "Life", {slot: MORE}), stat(engine, "Life")
    assert none < little < much
    order = [LIFE, MORE, MANA, MORE, LIFE, LIFE, MANA, LIFE]
    truth = {LIFE: little, MORE: much, MANA: none}
    assert asked(engine, slot, "Life", *order) == [truth[raw] for raw in order]
    # the same with a jewel in the socket already
    engine.call("equip", slot=slot, raw=MORE, fields=[])
    try:
        assert asked(engine, slot, "Life", *order) == [truth[raw] for raw in order]
        assert stat(engine, "Life") == much
    finally:
        engine.call("equip", slot=slot, raw=None, fields=[])


def test_u248_a_passive_in_two_circles_gets_both_jewels(engine, circles):
    a, b = circles[0]
    none = {name: stat(engine, name) for name in ("Life", "Mana")}
    one, other = worn(engine, "Life", {a: LIFE}) - none["Life"], worn(engine, "Life", {b: MORE}) - none["Life"]
    assert one > 0 and other > 0
    assert worn(engine, "Life", {a: LIFE, b: MORE}) - none["Life"] == pytest.approx(one + other, abs=1.01)
    assert worn(engine, "Mana", {a: LIFE, b: MANA}) == worn(engine, "Mana", {b: MANA}) > none["Mana"]
    # a what-if beside a jewel already in reads the same
    engine.call("equip", slot=a, raw=LIFE, fields=[])
    try:
        assert asked(engine, b, "Life", MORE)[0] - none["Life"] == pytest.approx(one + other, abs=1.01)
    finally:
        engine.call("equip", slot=a, raw=None, fields=[])


def test_u248_two_increased_effects_add_up(engine, circles):
    """24% and 26% increased Effect of Small Passive Skills on a shared passive: 50%, not the last one's alone."""
    a, b = circles[0]
    grown = [jewel("Small Passive Skills in Radius also grant +100 to maximum Life",
                   f"{n}% increased Effect of Small Passive Skills in Radius") for n in (24, 26)]
    plain = jewel("Small Passive Skills in Radius also grant +100 to maximum Life")
    none = stat(engine, "Life")
    here, there = (len(circle) for circle in circles[1])
    shared = len(circles[1][0] & circles[1][1])
    a_line = (worn(engine, "Life", {a: plain}) - none) / here  # (what +100 to maximum Life is worth here)
    # alone in one circle: 1.24 or 1.26 of its own line; shared: both lines at 1.50 (each cut to a whole number)
    expected = a_line * ((here - shared) * 1.24 + (there - shared) * 1.26 + shared * 2 * 1.50)
    got = worn(engine, "Life", {a: grown[0], b: grown[1]}) - none
    print("PROBE effects", here, there, shared, a_line, got, expected)
    assert got == pytest.approx(expected, rel=0.01)


PLATE = "Rarity: Rare\nProbe Plate\nIron Cuirass\nItem Level: 80\nImplicits: 0\n+1000 to maximum Energy Shield"
RING = "Rarity: Rare\nProbe Band\nIron Ring\nItem Level: 80\nImplicits: 0\n"


def test_u249_lines_our_ledger_rewords_count_inside_a_circle_too(engine, circles):
    """(E2's U249) A line our ledger rewords, or one with a skill's name in it, gave a passive in a Time-Lost jewel's circle
    nothing; now what the same line gives on an item. The two Thresholds move a shown number."""
    slot, near = circles[0][0], circles[1][0]
    engine.call("equip", slot="Body Armour", raw=PLATE, fields=[])
    try:
        for name, kind in (("StunThreshold", "Stun"), ("AilmentThreshold", "Ailment")):
            none = stat(engine, name)
            once = worn(engine, name, {"Ring 1": RING + f"Gain 50% of maximum Energy Shield as additional {kind} Threshold"}) - none
            line = f"Small Passive Skills in Radius also grant Add 50% of maximum Energy Shield to your {kind} Threshold"
            circle = worn(engine, name, {slot: jewel(line)}) - none
            print("PROBE U249", name, none, once, circle, len(near))
            assert once > 0 and circle == pytest.approx(once * len(near), rel=5e-3)
    finally:
        engine.call("equip", slot="Body Armour", raw=None, fields=[])


def passive_lines(engine):
    out = {}
    for row in engine.call("sourceLines")["lines"]:
        if row["source"].startswith("passive:"):
            out.setdefault(row["source"], []).append(row["text"])
    return {k: sorted(v) for k, v in out.items()}


def first(text):
    found = re.search(r"\d*\.?\d+", text)
    return float(found.group()) if found else 0.0


def words(text):
    """(a line without its first number, the number): the same line of several passives in order."""
    return re.sub(r"\d*\.?\d+", "#", text, count=1), first(text)


def test_u250_our_models_read_a_passives_line_with_its_effect(engine, circles):
    """(E2's U250) A Time-Lost jewel's own "Effect of Small Passive Skills in Radius" scales Path of Building's modifiers; the
    lines our models read held the written numbers."""
    slot, near = circles[0][0], circles[1][0]
    nodes = {n["id"]: n for n in GameData().tree["nodes"]}
    inside = {f"passive:{nodes[i]['name']}" for i in near}
    before = passive_lines(engine)
    engine.call("equip", slot=slot, raw=jewel("Small Passive Skills in Radius also grant 20% increased Damage",
                                              "50% increased Effect of Small Passive Skills in Radius"), fields=[])
    try:
        after = passive_lines(engine)
    finally:
        engine.call("equip", slot=slot, raw=None, fields=[])
    extra = [t for source, texts in after.items() if "(radius of" in source for t in texts]
    moved = {s for s in before if before[s] != after[s]}
    print("PROBE U250", [(s, before[s], after[s]) for s in sorted(moved)], extra)
    assert extra == ["30% increased Damage"] * len(near)  # (20% x 1.5, as Path of Building scales the granted line)
    assert passive_lines(engine) == before
    assert moved and moved <= inside  # (by name: a passive outside the circle may share one)
    for source in moved:
        for old, new in zip(sorted(before[source], key=words), sorted(after[source], key=words)):
            whole = first(old) == int(first(old))
            assert words(old)[0] == words(new)[0]
            assert first(new) == first(old) or first(new) == pytest.approx(
                int(first(old) * 1.5 + 1e-9) if whole else first(old) * 1.5, abs=0 if whole else 0.1), (old, new)


def test_u250_hulking_form(engine):
    """The Titan's "50% increased effect of Small Passive Skills": a small passive's line for our models, never a Notable's."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setClass", className="Warrior", ascendancy="Titan")
    nodes = GameData().tree["nodes"]
    titan = next(n["id"] for n in nodes if n["name"] == "Hulking Form")
    small = next(n for n in nodes if n["type"] == "Normal" and n.get("stats") == ["Minions deal 10% increased Damage"]
                 and not n.get("ascendancy"))
    other = next(n for n in nodes if n["type"] == "Notable" and not n.get("ascendancy")
                 and any(s.startswith("Minions deal ") for s in n.get("stats") or []))
    engine.call("allocate", add=[small["id"], other["id"]], fields=[])
    before = passive_lines(engine)
    engine.call("allocate", add=[titan], fields=[])
    after = passive_lines(engine)
    mine, notable = f"passive:{small['name']}", f"passive:{other['name']}"
    print("PROBE U250 Titan", before[mine], after[mine], before[notable], after[notable])
    assert "Minions deal 10% increased Damage" in before[mine] and "Minions deal 15% increased Damage" in after[mine]
    assert before[notable] == after[notable]


@pytest.fixture(scope="module")
def djinns(engine):
    """Disciple of Varashta with Ruzhan and Kelari: {summon's name: (group, the skill's position in it)}."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setClass", className="Sorceress", ascendancy="Disciple of Varashta")
    engine.call("allocate", add=[34207, 13289], fields=[])  # (Barya of Ruzhan, Barya of Kelari)
    engine.call("stats", fields=["Life"])
    found = {}
    for group in engine.call("groups")["groups"]:
        for at, skill in enumerate(group.get("skills") or [], 1):
            found.setdefault(skill["name"], (group["index"], at))
    return found


@pytest.mark.parametrize("command, second, ratio", [
    ("Ruzhan's Reckoning", 2, 9.36 / 2.72), ("Ruzhan's Trap", 3, 1.52 / 1.22), ("Kelari's Brutality", 2, 1.0),
    ("Kelari's Deception", 2, 1.0)])
def test_u234_a_djinn_commands_second_hit_is_counted_once(engine, djinns, command, second, ratio):
    """(E2's U234, and Kelari's Deception found with it) Path of Building's data gave the later stat set the first set's damage as well:
    twice the game's number. Both sets grow alike, so their hits stand as their effectiveness numbers do (GrantedEffectStatSets of
    27643583); the clone's explosion is the blast's hit again (+ its own 17 to 25 at this level, left out; PoB grew the pair it takes
    over by the clone's own number, 0.30 of the blast at level 90)."""
    from builder.search import models

    row = next(c for c in models.DJINN_COMMANDS if c.name == command)
    index, active = djinns[row.djinn]
    one, two = (engine.call("minionSkillHit", index=index, active=active, skill=row.skill, statSet=n) for n in (1, second))
    print("PROBE", command, one.get("AverageHit"), two.get("AverageHit"), one.get("reason"))
    assert one["AverageHit"] > 0 and two["AverageHit"] / one["AverageHit"] == pytest.approx(ratio, rel=4e-3)  # (whole numbers a hit)


@pytest.fixture(scope="module")
def rows(engine):
    """rows(skill, weapon, lines, of, **boxes): {part's label: its numbers} of one skill with a weapon in hand, or of the skill `of`
    that it triggers; both found by name."""
    def ask(skill, weapon, lines="nil", of=None, **boxes):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("setClass", className="Warrior", ascendancy="Titan")
        engine.call("equip", slot="Weapon 1", raw=f"Rarity: Rare\nProbe Weapon\n{weapon}\nItem Level: 80\nImplicits: 0", fields=[])
        engine.call("setGroup", gems=[{"name": skill, "level": 20, "quality": 0}], main=True, fullDPS=True, fields=[])
        engine.call("setConfig", vars={"customMods": lines, **boxes})
        group, at = next((g, i) for g in engine.call("groups")["groups"] for i, s in enumerate(g.get("skills") or [], 1)
                         if s["name"] == (of or skill))
        return {s["label"]: s for s in engine.call("setRates", index=group["index"], active=at)["sets"]}
    yield ask
    engine.call("setConfig", vars={"customMods": "nil"})


@pytest.mark.parametrize("skill", ["Whirling Slash", "Whirlwind Lance"])
def test_u236_a_whirlwind_widens_with_its_stages(rows, skill):
    """(E2's U236) 0.3 m a stage on 1.8 m: 2.4 m at the third; before, 1.8 m at every stage."""
    one, three = (rows(skill, "Hardwood Spear", whirlwindStages=n)["Whirlwind"] for n in (1, 3))
    print("PROBE", skill, one.get("AreaOfEffectRadius"), three.get("AreaOfEffectRadius"))
    assert one["AreaOfEffectRadius"] == pytest.approx(18, abs=0.2)
    assert three["AreaOfEffectRadius"] == pytest.approx(24, abs=0.2)


def test_u236_perforates_drill_with_a_two_handed_sword(rows):
    """(E2's U236) 100% more area with a two-handed weapon: the radius x1.41. No other part of it moves."""
    one, two = (rows("Perforate", sword) for sword in ("Shortsword", "Keyblade"))
    print("PROBE", {k: (one[k].get("AreaOfEffectRadius"), two[k].get("AreaOfEffectRadius")) for k in one})
    for label in one:
        a, b = (x[label].get("AreaOfEffectRadius") or 0 for x in (one, two))
        assert b == pytest.approx(a * (2 ** 0.5 if label == "Drill" else 1), rel=0.02), label


@pytest.mark.parametrize("skill, weapon, of, part, melee_part", [
    ("Whirlwind Lance", "Hardwood Spear", None, "Whirlwind", None), ("Charged Slash", "Keyblade", None, "Projectiles", "Base"),
    ("Earthrend", "Keyblade", "Buried Blade", "Charged Blades", "Eruption")])
def test_u242_a_part_the_game_marks_as_no_melee_is_not_melee(rows, skill, weapon, of, part, melee_part):
    """(E0's U242) KeywordPopups Melee: "Any Projectiles these attacks create do not count as Melee damage"; the beams of Charged
    Blades carry attack_is_not_melee_override as well."""
    flat = "Adds 1000 to 1000 Physical Damage to Attacks\nYour hits can't be Evaded"  # (a hit of 1 is lost in PoB's rounding)
    plain, melee, shot, area = (rows(skill, weapon, f"{flat}\n{line}", of) for line in (
        "", "100% increased Melee Damage", "100% increased Projectile Damage", "100% increased Area Damage"))
    ratio = lambda r, label=part: r[label]["AverageDamage"] / plain[label]["AverageDamage"]
    print("PROBE", of or skill, [round(ratio(r), 3) for r in (melee, shot, area)], {k: round(plain[k]["AverageDamage"], 1) for k in plain})
    assert ratio(melee) == pytest.approx(1, abs=2e-3)
    assert ratio(shot) > 1.5 if of is None else ratio(shot) == pytest.approx(1, abs=2e-3)
    if melee_part:  # (the part before it stays melee; the later one takes back its area mark)
        assert ratio(melee, melee_part) > 1.5 and ratio(area) == pytest.approx(1, abs=2e-3)


@pytest.mark.parametrize("skill, weapon, of, part, area_part", [
    ("Frostbolt", "Ashen Staff", None, "Projectile", "Explosion"), ("Pestilent Volley", "Simple Dagger", None, "Projectiles", "Hidden"),
    ("Eviscerate", "Keyblade", None, "Eviscerate", None), ("Sandblast", "Keyblade", None, "Base", "Sand Disk"),
    ("Shadow Extraction", "Simple Dagger", "Backstab", "Backstab", None), ("Blade Conduit", "Keyblade", None, "Blade Conduit", None),
    ("Earthrend", "Keyblade", None, "Earthrend", "Fissures")])
def test_u266_a_part_the_game_does_not_mark_deals_no_area_damage(rows, skill, weapon, of, part, area_part):
    """(from U242's scan; an OVERCOUNT) The game marks the parts whose hits are Area Damage (is_area_damage); the mark is the switch: GGG's
    fixes of 0.3.0b and 0.3.0c ("not scaling with modifiers to area damage") are that mark on nine skills, novas among them. PoB's
    hand-written flag called these parts area as well. The size of the area stays."""
    flat = "Adds 1000 to 1000 Physical Damage to Attacks\nYour hits can't be Evaded"
    plain, area, wide = (rows(skill, weapon, f"{flat}\n{line}", of) for line in (
        "", "100% increased Area Damage", "100% increased Area of Effect"))
    ratio = lambda label: area[label]["AverageDamage"] / plain[label]["AverageDamage"]
    print("PROBE", of or skill, {k: (round(v["AverageDamage"], 1), v.get("AreaOfEffectRadius")) for k, v in plain.items()},
          {k: round(ratio(k), 3) for k in plain if plain[k]["AverageDamage"]}, wide[part].get("AreaOfEffectRadius"))
    assert plain[part]["AverageDamage"] > 0 and ratio(part) == pytest.approx(1, abs=2e-3)
    if area_part and plain[area_part]["AverageDamage"]:  # (the part the game marks keeps it)
        assert ratio(area_part) > 1.5
    if plain[part].get("AreaOfEffectRadius"):
        assert wide[part]["AreaOfEffectRadius"] > plain[part]["AreaOfEffectRadius"]


NO_AREA = {"TriggeredFistOfKalguurPlayer: Rune",  # (U866)
             # (each checked in the game's stat set tables of 27643583: none holds is_area_damage; scratch/missing13/out/raw266*.py)
    "BatwingBrumePlayer: Batwing Brume", "BladeConduitPlayer: Blade Conduit",
    "BrinerotConduitPlayer: Conduit of the Stormy Seas", "CGESanctumBlackStriderWeb: Web Ground",
    "ChayulaCloneBodySwapPlayer: Dreamer's Path", "ChayulasGraspPlayer: Hands", "CloneSiegeOfSandsDashPlayer: Sand Dash",
    "CloneSiegeOfTimeDashPlayer: Sand Dash", "CulturalBannerKalguurRunePlayer: Runemark", "EarthrendPlayer: Earthrend",
    "EvisceratePlayer: Eviscerate", "FrostboltPlayer: Projectile", "FungalTerrainPlayer: Mushroom",
    "GravenStakesPlayer: Projectile", "HeraldOfChayulaPlayer: Buff", "MaligarosPerfectionPlayer: Blades",
    "MaligarosPerfectionPlayer: Extraction", "MassFusilladeFireDjinn: Projectile",
    "MeleeAtAnimationSpeedBoss: Basic Attack", "MeleeCrossbowPlayer: Crossbow Shot", "MoltenForgeFallPlayer: Forge Slam",
    "NightmarePlayer: Nightmare", "PerfectDrawPlayer: Dash", "PerfectDrawPlayer: Perfect Dash",
    "PerfectSquallPlayer: Arrow", "PestilentVolleyPlayer: Projectiles",
    "QueensProcessionReservationPlayer: Queen's Procession", "SandblastPlayer: Base",
    "SeethingMetalReservationPlayer: Buff", "ShadowExtractionBackstabPlayer: Backstab",
    "SiegeOfSandsPlayer: Siege of Sands", "SiegeOfTimePlayer: Siege of Time", "TrapConduitBeamPlayer: Beam",
    "TriggeredChargedflamePlayer: Volatile Sparks", "TriggeredExplosiveGrowthAttackPlayer: Accelerated Growth ()",
    "TriggeredExplosiveGrowthAttackPlayerTwo: Malignant Growth ([Matching|A])",
    "TriggeredHoarfrostPlayer: [DNT-UNUSED] triggered_hoarfrost", "TriggeredShockingRiftAttackPlayer: Final Pulse",
    "TriggeredShockingRiftAttackPlayer: Pulse", "TriggeredStaticShocksAttackPlayer: Static Shocks ()",
    "VoltaicBarrierTriggeredChainLightningPlayer: Beam"}


def test_u266_the_parts_it_touches(engine):
    """Path of Building's flag against the game's marks, part by part: the whole list, so that new data shows what it changes. A part
    that is missing here has got its mark from GGG (as ten skills did before): take it off the list."""
    parts = set(engine.call("noAreaParts")["parts"])
    print("PROBE new", sorted(parts - NO_AREA), "gone", sorted(NO_AREA - parts))
    assert parts == NO_AREA
