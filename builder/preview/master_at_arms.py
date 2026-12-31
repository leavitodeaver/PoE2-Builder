"""The Master at Arms (the Duelist's 1.0 ascendancy) as 1.0 preview content (R10 NEWD1; the manager, 9 Dec 23:03: THE USER's
link, GGG's post 683 with OFFICIAL screenshots; RESEARCH102 R102-52, research/master-at-arms-nodes-1-0.md, every node
word for word, MEDIUM-HIGH). Every line "subject to change": RE-CHECK at the 11 Dec data.

The class. The Duelist shares the Mercenary's start (checked: 1.0.0 line 827 "the south-east of the Duelist/Mercenary
starting location"; PoB's Mercenary starts at Str 11 / Dex 11 / Int 7, R53's Duelist the same, POE2T15027). PoB 0.5 has
no Duelist, so a Duelist build is a Mercenary with no ascendancy in PoB (Build.call's wrapper below: setClass is sent as
Mercenary; facts / summary read back Duelist / Master at Arms), and the ascendancy's nodes are applied by this module:
- lines PoB parses (checked one by one through bridge.parseLines, POE2T15027) go to PoB as assumption lines;
- lines it can't parse join the build's sourceLines, so the tool's text models read them as a passive's (e.g. the
  Aggravate model's "10% chance to Aggravate Bleeding on targets you Hit with Attacks"), and the granted skills /
  thrown-weapon nodes are modelled here (added DPS), each from the build's own rates (no flat rates).

The choice points (pick one each; the search scores each option on the build, choose()):
- Formative Years: Blades of the Blackguard / Blood of the Arena / Sand of the Dunes.
- Traditions of Combat: Vaal / Maraketh / Karui Artefacts.
- Defensive Styles: three options.
- Lessons in War: Forge of the Molten One / Tempest of the Snowy Peaks / Conduit of the Stormy Seas, each with its own 4
  nodes.
- Manifold Master, then 1 free Weapon Mastery for each Weapon Set: one applies to the main skill's set (LOW: which
  weapon each mastery needs isn't legible on the screenshot, so any mastery is allowed).
Point costs (R10 NEWD4: from the links in GGG's 1.0.0 preview tree export 73854d1, COST below; was R102-52's layout
guess): Formative Years 2, Traditions of Combat 2, Defensive Styles 2, Lessons in War 2 + 1 for each of its 4 nodes,
Manifold Master 2 (its travel small grants 1 Passive Skill Point), the masteries free; 8 points in all
(tree.ASCENDANCY_POINTS). Each travel small's line is applied with the choice behind it (TRAVEL_LINES).
"""

from __future__ import annotations

import functools
import math
import re
from copy import deepcopy
from typing import Any

from builder.preview import ASTERISK

CLASS, ASCENDANCY, HOST_CLASS = "Duelist", "Master at Arms", "Mercenary"
POINTS = 8
CONFIDENCE = "MEDIUM-HIGH for the text (GGG's official screenshots, post 683); the point costs and weapons LOW"

FORMATIVE = ("Blades of the Blackguard", "Blood of the Arena", "Sand of the Dunes")
DUNES = FORMATIVE[2]  # (its disks are Sand Disks: builder/preview/buried.disk_supply counts them)
TRADITIONS = ("Vaal", "Maraketh", "Karui")
DEFENCES = ("Rage", "Leech Overflow", "Deflect")
LESSONS = {
    "Forge of the Molten One": ("Forged in Pain", "Heat Mirage", "From the Ashes", "Molten Offering"),
    "Tempest of the Snowy Peaks": ("Myriad Flurry", "Avalanche", "One with Winter", "Mountain's Favour"),
    "Conduit of the Stormy Seas": ("Deadly Current", "Lightning Strikes", "The Storm Lord", "Tsoatha's Blessing"),
}
MASTERIES = ("Pinpoint", "Ruin", "Conviction", "Malice", "Consideration", "Bombardment", "Determination")
# (R10 NEWD4) the point costs from the links in GGG's 1.0.0 preview tree export (73854d1; scratch/ggg1/asc/
# Duelist1.cards.txt; 1.0 PREVIEW: subject to change). The start 62386 links to three travel smalls: 45394 Armour and
# Evasion -> Formative Years 30726 (2 points; was 1, R102-52's layout guess); 42459 Attack Speed -> Lessons in War 635
# (2), its 4 nodes 1 each; 34463 Passive Points -> Manifold Master 50042 (2). From Formative Years: 27144 Attack Damage
# -> Traditions of Combat 34566 (2), 1276 Armour and Evasion -> Defensive Styles 57008 (2). The masteries are free.
COST = {"formative": 2, "tradition": 2, "defence": 2, "lessons": 2, "fan": 1, "manifold": 2}
# Each travel small's line (text, parsed by PoB), taken with the choice it leads to
TRAVEL_LINES = {
    "formative": [("Armour and Evasion", "15% increased Armour and Evasion Rating", True)],  # 45394
    "tradition": [("Attack Damage", "15% increased Attack Damage", True)],  # 27144
    "defence": [("Armour and Evasion", "15% increased Armour and Evasion Rating", True)],  # 1276
    "lessons": [("Attack Speed", "4% increased Attack Speed", True)],  # 42459
    # 34463 {'grantedPassivePoints': 1}: PoB parses it to ExtraPoints, which bridge.pointBudget credits
    "manifold": [("Passive Points", "Grants 1 Passive Skill Point", True)],
}

# Each line: (text, parsed by PoB). Parsed: POE2T15027's parseLines (OK); the rest are modelled here or read as text.
TRADITION_LINES = {
    "Vaal": [("10% chance to Aggravate Bleeding on targets you Hit with Attacks", False),
             ("Martial Weapons have 30% reduced Attribute Requirements", False),
             ("Life Leech recovers based on your Fire damage as well as Physical damage", True)],
    "Maraketh": [("Cold Damage from Hits also Contributes to Flammability and Ignite Magnitudes", False),
                 ("Hits from your Sand Disks inflict 1 Wind Blade", False),
                 ("15% increased Strength", True)],
    "Karui": [("+200 to maximum Life", True),
              ("Attacks gain added Physical damage equal to 15% of their Life Cost", False),
              ("Using a Mana Flask grants Guard equal to 100% of Flask's recovery amount for 4 seconds", False)],
}
DEFENCE_LINES = {
    "Rage": [("Prevent 0.5% of Life Loss from Hits per Rage up to 50%, then lose that much Life over 4 seconds", False),
             ("30% less effects of Rage", False)],
    "Leech Overflow": [("Life Leech can Overflow maximum Life", False),
                       ("80% less amount of Life Leeched while on Full Life", True)],
    "Deflect": [("Deflect the next Hit you take if you haven't Deflected Recently", False),
                ("Deflecting grants a Frenzy Charge if you haven't Deflected Recently", False)],
}
FAN_LINES = {
    "Forged in Pain": [("Molten Eruptions grant Redblade-Forged on Hit", False)],
    "Heat Mirage": [("Consuming Redblade-Forged causes a Forged Mirage to Echo the Strike", False)],
    "From the Ashes": [("Ignites you inflict spread to other Enemies that stay within 1.5 metres for 0.5 seconds", False)],
    "Molten Offering": [("Gain added Fire Attack damage equal to 30% of thrown weapon's Fire damage", False)],
    "Myriad Flurry": [("Create 3 Tempests with 40% less Durability", False), ("Tempests no longer copy Projectiles", False)],
    "Avalanche": [("Tempests destroyed by Projectiles Trigger Icy Slam under enemies within their radius", False)],
    "One with Winter": [("Freeze you inflict can be Consumed +1 times before being removed", False)],
    "Mountain's Favour": [("Gain added Cold Attack damage equal to 30% of thrown weapon's Cold damage", False)],
    "Deadly Current": [("Brinerot Arcs Chain an additional time", False), ("Create an additional Conduit", False)],
    "Lightning Strikes": [("Strike Skills you use within the Conduit's radius also cause it to Trigger Brinerot Arc",
                           False)],
    "The Storm Lord": [("Lightning Damage from Hits does not contribute to Shock Chance", False),
                       ("Lightning damage from Hits Contributes to Electrocution Buildup", False),
                       ("Targets you Electrocute are Shocked", False)],
    "Tsoatha's Blessing": [("Gain added Lightning Attack damage equal to 30% of thrown weapon's Lightning damage", False)],
}
MANIFOLD_LINES = [("Gain an additional Weapon Set", False), ("Select 1 free Weapon Mastery for each Weapon Set", False),
                  ("Martial Weapons have 20% reduced Attribute Requirements", False),
                  ("6 Passive Skill Points become Weapon Set Skill Points", True)]  # (R10 NEWS3: POE2T15147 parses it)
# (R10 NEWS3, the manager 10 Dec 14:27) "Weapons have N% reduced Attribute Requirements" (Manifold Master 20, Vaal
# Artefacts 30): PoB 0.5 doesn't parse it (probe POE2T15147), so it goes as PoB's own weapon multiplier,
# GlobalWeaponAttributeRequirements INC -N (CalcPerform 1816: weapons only; the probe: a Temple Maul's 52 Str -> 41 at
# -20, the helmet's 19 unchanged). PoB's ReqStr / ReqDex / ReqInt then carry it into the search's requirement checks.
# (R10 NEWD5, AUDIT75 A67-122, an UNDERCOUNT once merged) GGG's tree export 73854d1 words both lines "Martial Weapons
# have N% reduced Attribute Requirements" (r10-newd 67966b867 sends that wording): both wordings are read. PoB's
# multiplier cuts every weapon's requirement, a held non-Martial weapon's too (a small OVERCOUNT on requirements only,
# no DPS: LOW; the Lessons in War skills need a Martial weapon anyway).
WEAPON_REQUIREMENT = re.compile(r"^(?:Martial )?Weapons have (\d+(?:\.\d+)?)% reduced Attribute Requirements$")
MANIFOLD_POINTS = 6  # (R10 NEWS3: "6 Passive Skill Points become Weapon Set Skill Points")

MASTERY_LINES = {
    "Pinpoint": [("20% more Ignite duration", True), ("20% increased Cooldown Recovery Rate", True),
                 ("20% less Movement Speed Penalty from using Skills while moving", False)],
    "Ruin": [("Strikes deal Splash Damage", False), ("Generate 1 Glory when you kill an enemy", False),
             ("Warcries Empower an additional Attack", True)],
    "Conviction": [("20% of Blood Loss on enemies Leeched as Life on Killing Blow", False),
                   ("Physical Damage with Hits is Lucky", True),
                   ("Final Strikes can be performed twice in succession", False)],
    "Malice": [("Hits with Empowered Attacks Impale", False),
               ("Ambushing Hits inflict Corrupted Blood equal to 30% of Damage", False),
               ("+5 to Maximum Darkness", True)],
    "Consideration": [("+15% to Block chance", True), ("10% increased Spirit", True),
                      ("Fissures Branch an additional time", False)],
    "Bombardment": [("Repeatable Attacks have 20% chance to Repeat an additional time", False),
                    ("Projectiles have 50% additional chance to Chain", False),
                    ("Targets can be affected by +1 of your Poisons at the same time", True)],
    "Determination": [("Intimidate enemies in your Presence on kill", False),
                      ("Parried Debuff lasts for an additional +1 second", False),
                      ("Your Strikes are Vampirically Boosted once every 6 seconds", False)],
}
# (AUDIT68 A67-58, an OVERCOUNT before: the mastery applied whatever the weapon) each mastery's weapon (matched on the
# item type's words, so a Crossbow isn't a Bow and a Quarterstaff isn't a Staff). R10 NEWD4: settled by each mastery's
# icon in GGG's 1.0.0 preview tree export (73854d1, GGG1's ASSUMPTIONS_CHECK A; 1.0 PREVIEW: subject to change): the five
# guesses CONFIRMED, Malice = Dagger (was "dagger or claw") and Consideration = Quarterstaff (was "staff or sceptre").
# Whether a mastery applies ONLY with its weapon stays UNVERIFIED (the text says "Select 1 free Weapon Mastery for each
# Weapon Set"; the icon gives the theme): kept (A67-58's reading), RE-CHECK at 1.0.
MASTERY_WEAPONS = {"Pinpoint": ("crossbow",), "Ruin": ("mace",), "Conviction": ("spear",), "Malice": ("dagger",),
                   "Consideration": ("quarterstaff",), "Bombardment": ("bow",), "Determination": ("sword",)}
# (R10 NEWD4) every Lessons in War skill's card: "requires: Any non-Talisman Melee Martial Weapon" (GGG tree 73854d1,
# node 635's three variants): no throw with a Bow, Crossbow, Talisman or a caster weapon in Weapon 1 (an OVERCOUNT
# before; Weapon 1 read, the thrown weapon being the main hand's, LOW)
MELEE_MARTIAL = ("sword", "axe", "mace", "dagger", "claw", "spear", "quarterstaff", "flail")


def lessons_usable(held: list[str]) -> bool:
    words = set(held[0].lower().split()) if held else set()
    return "talisman" not in words and any(w in words for w in MELEE_MARTIAL)


def held_weapons(build: Any) -> list[str]:
    """The main skill's set's weapon types (Weapon 1 / Weapon 2; the tool's builds use one set)."""
    # (R10 NEWD4) PoB's Quarterstaff is type "Staff", subType "Warstaff" (Data/Bases/staff.lua; builder/search/alloys.py):
    # named "Quarterstaff" here, so Consideration (a Quarterstaff, by its icon) and the Lessons' melee requirement read it
    equipped = getattr(build, "equipped", None) or {}
    out = []
    for slot in ("Weapon 1", "Weapon 2"):
        o = equipped.get(slot)
        kind = getattr(o, "type", "") if o is not None else ""
        if kind:
            out.append("Quarterstaff" if kind == "Staff" and getattr(o, "sub_type", None) == "Warstaff" else kind)
    return out


def mastery_applies(mastery: str | None, held: list[str]) -> bool:
    words = {w for kind in held for w in kind.lower().split()}
    return bool(mastery) and any(w in words for w in MASTERY_WEAPONS.get(mastery, ()))


FORMATIVE_LINES = {
    "Blades of the Blackguard": [("Grants Skill: Blades of the Blackguard", False)],
    "Blood of the Arena": [("Grants Skill: Blood of the Arena", False)],
    "Sand of the Dunes": [("Grants Skill: Sand of the Dunes", False)],
}

# The granted skills' cards (R102-52)
BLACKGUARD_PCT, BLACKGUARD_RADIUS, BLACKGUARD_MAX, BLACKGUARD_AREA_EACH = 66.0, 1.0, 5, 2.5
BLACKGUARD_ID = "WeaponmasterTriggeredBladePillarPlayer"
BLACKGUARD_COOLDOWN, BLACKGUARD_USES = 0.5, 5  # (cooldown 0.5 s, 5 uses: at most 2 triggers a second sustained)
DUNES_PCT, DUNES_EVERY, DUNES_SECONDS = 47.0, 0.15, 1.4
REDBLADE_EVERY, SPHERE_SECONDS, LESSON_COOLDOWN = 0.6, 10.0, 6.0
THROWN_SHARE = 0.30
ADDS = re.compile(r"^Adds (\d+(?:\.\d+)?) to (\d+(?:\.\d+)?) (Fire|Cold|Lightning) Damage$", re.I)
FAN_ELEMENT = {"Molten Offering": "Fire", "Mountain's Favour": "Cold", "Tsoatha's Blessing": "Lightning"}


def default_allocation() -> dict:
    """The allocation a fresh Master at Arms starts from (choose() improves it): 8 points."""
    return {"formative": FORMATIVE[0], "tradition": "Karui", "defence": None,
            "lessons": None, "fan": [], "manifold": True, "mastery": "Conviction"}


def points(alloc: dict) -> int:
    used = COST["formative"] if alloc.get("formative") else 0
    used += COST["tradition"] if alloc.get("tradition") else 0
    used += COST["defence"] if alloc.get("defence") else 0
    if alloc.get("lessons"):
        used += COST["lessons"] + COST["fan"] * len(alloc.get("fan") or [])
    used += COST["manifold"] if alloc.get("manifold") else 0
    return used


def points_text(build: Any, alloc: dict, own: int, budget: int) -> str:
    """(GGG3, BUILDTEST7 F4b) "<spent> of <available> points" for an ascendancy's note. On PoB's tree 1_0 (a real
    allocation) PoB's own count (bridge.pointBudget's ascendancyUsed / ascendancy: every allocated ascendancy node but
    the start, a choose-one OPTION costing nothing, as PoB's PassiveSpec counts), not the preview's cost table (`own`),
    which knew neither the small travel nodes nor the Warband nodes: bt5 noted "6 of 8" while PoB counted 7. Else
    `own` of `budget`."""
    if alloc.get("real"):
        try:
            got = build.call("pointBudget")
            return f"{int(got['ascendancyUsed'])} of {int(got['ascendancy'])} points (PoB's count; an option costs none)"
        except Exception:
            pass
    return f"{own} of {budget} points"


def lines_of(alloc: dict, held: list[str] | None = None) -> list[tuple[str, str, bool]]:
    """(node, line, parsed by PoB) for every allocated line. `held` (the main skill's weapon types, A67-58): the Weapon
    Mastery's lines only when it matches them (mastery_applies); None lists them all (no gate: a listing)."""
    out = [(node, t, p) for key, lines in TRAVEL_LINES.items() if alloc.get(key) for node, t, p in lines]
    out += [(alloc["formative"], t, p) for t, p in FORMATIVE_LINES.get(alloc.get("formative") or "", [])]
    if alloc.get("tradition"):
        out += [(f"{alloc['tradition']} Artefacts", t, p) for t, p in TRADITION_LINES[alloc["tradition"]]]
    if alloc.get("defence"):
        out += [("Defensive Styles", t, p) for t, p in DEFENCE_LINES[alloc["defence"]]]
    if alloc.get("lessons"):
        out += [("Lessons in War", f"Grants Skill: {alloc['lessons']}", False)]
        out += [(fan, t, p) for fan in alloc.get("fan") or [] for t, p in FAN_LINES[fan]]
    if alloc.get("manifold"):
        out += [("Manifold Master", t, p) for t, p in MANIFOLD_LINES]
        if alloc.get("mastery") and (held is None or mastery_applies(alloc["mastery"], held)):
            out += [(f"Weapon Mastery: {alloc['mastery']}", t, p) for t, p in MASTERY_LINES[alloc["mastery"]]]
    return out


# The class in the game data --------------------------------------------------------------------------------------

# (R10 NEWS2, the manager 10 Dec 00:37: one wrapper shared, not copied) Other 1.0 classes PoB 0.5 lacks, on this same
# wrapper: a REGISTRATION LIST (the Duelist's lines below unchanged). Each entry: (class, PoB host class with the same
# start, its ascendancies, the module applying them). The module gives add_class(data) -> data,
# before_call(build, setClass kwargs) -> kwargs (sets build.virtual_ascendancy) and after_call(build, method, result).
VIRTUAL_CLASSES: list[tuple[str, str, tuple[str, ...], str]] = [
    ("Shadow", "Monk", ("Assassin", "Infiltrator"), "builder.preview.shadow"),  # (R10 NEWS2: builder/preview/shadow.py)
]


def virtual_module(class_name: str | None = None, ascendancy: str | None = None) -> Any:
    """(R10 NEWS2) The registered module for a class name or an ascendancy (VIRTUAL_CLASSES), else None."""
    import importlib

    for name, _host, ascendancies, module in VIRTUAL_CLASSES:
        if (class_name is not None and class_name == name) or (ascendancy is not None and ascendancy in ascendancies):
            return importlib.import_module(module)
    return None


def add_class(data: Any) -> Any:
    """Put the Duelist (on the Mercenary's start) and its two ascendancies, the Master at Arms and (R10 NEWD2) the Knight,
    into a GameData's tree classes (in place; once). They have no tree nodes (startNode None): this module and
    builder/preview/knight.py apply them."""
    from builder.preview import knight, real_tree

    if real_tree():  # (GGG1: PoB's tree 1_0 has the Duelist and the Shadow, with real nodes)
        return data
    for _name, _host, _ascendancies, _module in VIRTUAL_CLASSES:  # (R10 NEWS2: the registered classes, each once)
        virtual_module(class_name=_name).add_class(data)
    tree = data.tree
    if any(c["name"] == CLASS for c in tree["classes"]):
        return data
    host = next(c for c in tree["classes"] if c["name"] == HOST_CLASS)
    duelist = {"id": f"preview-{CLASS}", "name": CLASS, "startNode": host["startNode"], "preview": True,
               "ascendancies": [{"id": f"preview-{name}", "name": name, "startNode": None, "preview": True}
                                for name in (ASCENDANCY, knight.ASCENDANCY)]}
    data.__dict__["tree"] = {**tree, "classes": [*tree["classes"], duelist]}
    for cached in ("classes", "ascendancies"):
        data.__dict__.pop(cached, None)
    return data


# Node-granted buttons (AUDIT69 A67-71 (a); NEWS2's offer accepted, the manager 10 Dec 01:35) ----------------------------
# ONE list of the presses that ascendancy nodes grant (node-granted skills AND ascendancy Commands), for the button cap
# (constraints.player_buttons / Gems.buttons count granted_buttons(build)). Each lane registers a provider
# (build -> list of button names the build presses now, as its model last chose); NEWD2's new_nodes (Command:
# Instability, Dreamer's Path) here; NEWS2's shadow.granted_buttons registers itself the same way.
BUTTON_PROVIDERS: list = []


def register_buttons(provider) -> None:
    """Add a provider (build -> list[str]) once."""
    if provider not in BUTTON_PROVIDERS:
        BUTTON_PROVIDERS.append(provider)


def granted_buttons(build: Any) -> list[str]:
    """Every registered provider's pressed buttons for this build (in order, each name once; a failing provider gives
    none)."""
    out: list[str] = []
    for provider in BUTTON_PROVIDERS:
        try:
            names = provider(build) or []
        except Exception:
            names = []
        out += [n for n in names if n not in out]
    return out


def _register_own() -> None:
    from builder.preview import new_nodes

    register_buttons(new_nodes.pressed_buttons)


# The build's identity (state.Build.call's wrapper) -------------------------------------------------------------

def before_call(build: Any, method: str, kwargs: dict) -> dict:
    """A Duelist goes to PoB as a Mercenary with no ascendancy; the build remembers it is a Master at Arms (or, R10
    NEWD2, a Knight: builder/preview/knight.py)."""
    from builder.preview import knight, real_tree

    if real_tree():  # (GGG1) on PoB's tree 1_0 every class is PoB's own: nothing virtual, PoB's answers as they are
        build.virtual_ascendancy = None
        if method in ("newBuild", "loadXml"):
            build.class_ascendancy = None
        elif method == "setClass":
            build.class_ascendancy = kwargs.get("ascendancy") or ""
        return kwargs
    if method == "setClass" and (other := virtual_module(class_name=kwargs.get("className"))) is not None:
        return other.before_call(build, kwargs)  # (R10 NEWS2: a registered class, VIRTUAL_CLASSES)
    if method in ("newBuild", "loadXml"):
        build.virtual_ascendancy = None
        build.class_ascendancy = None  # (R10 NEWD2: unknown until a setClass; new_nodes reads facts then)
    elif method == "setClass":
        build.class_ascendancy = kwargs.get("ascendancy") or ""  # (R10 NEWD2: new_nodes_model's cheap check)
        if kwargs.get("className") == CLASS:
            build.virtual_ascendancy = kwargs.get("ascendancy") or ASCENDANCY
            if build.virtual_ascendancy == knight.ASCENDANCY:
                if not getattr(build, "knight_alloc", None):
                    build.knight_alloc = knight.default_allocation()
            elif not getattr(build, "maa_alloc", None):
                build.maa_alloc = default_allocation()
            return {**kwargs, "className": HOST_CLASS, "ascendancy": None}
        build.virtual_ascendancy = None
    return kwargs


def after_call(build: Any, method: str, result: Any) -> Any:
    """Facts / summaries read back the Duelist and the Master at Arms; sourceLines gains the allocated lines PoB can't
    parse (the tool's text models read them as a passive's)."""
    from builder.preview import knight

    if getattr(build, "virtual_ascendancy", None) is None or not isinstance(result, dict):
        return result
    if (other := virtual_module(ascendancy=build.virtual_ascendancy)) is not None:
        return other.after_call(build, method, result)  # (R10 NEWS2: a registered class, VIRTUAL_CLASSES)
    is_k = knight.is_knight(build)
    if method == "sourceLines":
        own = knight.lines_of(knight.allocation(build)) if is_k else lines_of(allocation(build), held_weapons(build))
        extra = [{"source": f"passive:{node}", "text": text} for node, text, parsed in own
                 if not parsed and not (is_k and text in knight.MODELLED_GRANTS)]
        return {**result, "lines": [*(result.get("lines") or []), *extra]}
    if result.get("className") == HOST_CLASS:
        result = {**result, "className": CLASS, "ascendClassName": build.virtual_ascendancy,
                  "ascendancyAllocated": knight.points(knight.allocation(build)) if is_k else points(allocation(build))}
    return result


# (R10 NEWD5; THE USER's top priority via TREAD1, the manager 10 Dec 23:42) On PoB's tree 1_0 (GGG's 1.0.0 preview export
# 73854d1, GGG1's loader: builder.preview.real_tree()) the Duelist and its ascendancies are PoB's own, so there is no
# virtual allocation: the models read the nodes the build has ACTUALLY taken (facts' passives), by node id. Real PoB
# (probe POE2T15094, scratch/newd5/probe_facts10.py) shows each choice's pick as its own allocated node (Blackguard
# Training 19496, Vaal Artefacts 1718, Brinerot 20051, Restraint 60964, ...) and every node line in sourceLines.
REAL_FORMATIVE = {19496: "Blades of the Blackguard", 49529: "Blood of the Arena", 52303: "Sand of the Dunes"}
REAL_TRADITION = {1718: "Vaal", 37: "Maraketh", 49874: "Karui"}
REAL_DEFENCE = {60964: "Rage", 14514: "Leech Overflow", 25284: "Deflect"}
REAL_LESSONS = {19007: "Forge of the Molten One", 19993: "Tempest of the Snowy Peaks", 20051: "Conduit of the Stormy Seas"}
REAL_FANS = {52449: "Forged in Pain", 15479: "Heat Mirage", 29066: "From the Ashes", 15234: "Molten Offering",
             40578: "Myriad Flurry", 26959: "Avalanche", 54987: "One with Winter", 38214: "Mountain's Favour",
             2349: "Deadly Current", 5252: "Lightning Strikes", 9029: "The Storm Lord", 62321: "Tsoatha's Blessing"}
REAL_MANIFOLD = 50042
# (every Weapon Mastery's only parent is Manifold Master 50042: checked, the export's in-links, Duelist1.cards.txt)
REAL_MASTERIES = {32805: "Ruin", 49122: "Pinpoint", 18378: "Bombardment", 18262: "Consideration", 8478: "Malice",
                  46444: "Determination", 13437: "Conviction"}


def real_passives(build: Any, ascendancy: str) -> list[dict] | None:
    """(R10 NEWD5) On PoB's tree 1_0: facts' passives of `ascendancy` when the build IS that ascendancy (its name kept in
    build.class_ascendancy: set by before_call's setClass, read from facts after a loadXml); None off tree 1_0, for
    another ascendancy, or without a bridge."""
    from builder.preview import real_tree

    if not real_tree():
        return None
    known = getattr(build, "class_ascendancy", None)
    if known is not None and known != ascendancy:
        return None
    try:
        facts = build.call("facts", fields=[])
    except Exception:
        return None
    build.class_ascendancy = facts.get("ascendClassName") or ""
    if build.class_ascendancy != ascendancy:
        return None
    return [p for p in facts.get("passives") or [] if p.get("ascendancy") == ascendancy]


def _ids(passives: list[dict]) -> set[int]:
    out = set()
    for p in passives:
        try:
            out.add(int(p.get("id")))
        except (TypeError, ValueError):
            pass
    return out


def real_allocation(passives: list[dict], held: list[str] | None = None) -> dict:
    """(R10 NEWD5) The allocation dict (default_allocation's keys) of the Master at Arms nodes PoB holds on tree 1_0. Two
    or more Weapon Masteries (one free a Weapon Set): `mastery` the first that applies to `held` (else the first),
    `masteries` all of them (only the main skill's set's weapons are scored: the others' Masteries an UNDERCOUNT, said)."""
    ids = _ids(passives)

    def one(table: dict) -> str | None:
        return next((name for node, name in table.items() if node in ids), None)

    masteries = [name for node, name in REAL_MASTERIES.items() if node in ids]
    usable = [m for m in masteries if held is not None and mastery_applies(m, held)]
    return {"formative": one(REAL_FORMATIVE), "tradition": one(REAL_TRADITION), "defence": one(REAL_DEFENCE),
            "lessons": one(REAL_LESSONS), "fan": [name for node, name in REAL_FANS.items() if node in ids],
            "manifold": REAL_MANIFOLD in ids, "mastery": (usable or masteries or [None])[0], "masteries": masteries,
            "real": True}


def is_master(build: Any) -> bool:
    """A Master at Arms: the virtual one (tree 0_5), or (R10 NEWD5) PoB's own on tree 1_0."""
    if getattr(build, "virtual_ascendancy", None) == ASCENDANCY:
        return True
    return real_passives(build, ASCENDANCY) is not None


def allocation(build: Any) -> dict:
    """The build's Master at Arms allocation: (R10 NEWD5) on tree 1_0 the nodes PoB holds (real_allocation, read each
    call, never stored as maa_alloc), else the virtual one."""
    if getattr(build, "virtual_ascendancy", None) != ASCENDANCY:
        passives = real_passives(build, ASCENDANCY)
        if passives is not None:
            return real_allocation(passives, held_weapons(build))
    alloc = getattr(build, "maa_alloc", None)
    if not alloc:
        alloc = build.maa_alloc = default_allocation()
    return alloc


# The model ------------------------------------------------------------------------------------------------------

def _tags(build: Any, name: str) -> set[str]:
    from builder.search.context import is_strike, skill_types_of  # (lazy: context imports search modules)

    gem = (getattr(getattr(build, "ctx", None), "gems", None) or {}).get(name) or {}
    tags = gem.get("tags") or []
    out = {t.lower() for t in (tags if isinstance(tags, list) else tags.keys())}
    # (FIXUP2 row 1) a Strike a form, an item or a weapon grants isn't in ctx.gems: its Strike type counts (is_strike);
    # (FIXUP2) and a Slam's, the same way (its Slam type, skill_types_of: gems then every gem)
    ctx = getattr(build, "ctx", None)
    if "strike" not in out and ctx is not None and is_strike(ctx, name):
        out.add("strike")
    if "slam" not in out and ctx is not None and "Slam" in skill_types_of(ctx, name):
        out.add("slam")
    return out


def blackguard_user(build: Any, name: str) -> tuple[bool, bool]:
    """(FIXUP5, AUDIT98 A67-370) (the skill is Triggered, it is used by a proxy: a totem) from its own skill types
    (skill_types_of: gems then every gem)."""
    from builder.search.context import skill_types_of  # (lazy: context imports search modules)

    ctx = getattr(build, "ctx", None)
    types = set(skill_types_of(ctx, name)) if ctx is not None else set()
    return "Triggered" in types, bool(types & {"UsedByProxy", "UsedByTotem"})


def weapon_adds(build: Any, element: str) -> float:
    """The average flat `element` damage Weapon 1's own lines add (the thrown weapon read as a copy of it in another
    Weapon Set, LOW: which weapon is thrown is the build's choice)."""
    item = (getattr(build, "equipped", None) or {}).get("Weapon 1")
    total = 0.0
    for text in (getattr(item, "raw", "") or "").splitlines():
        m = ADDS.match(text.strip())
        if m and m.group(3).lower() == element.lower():
            total += (float(m.group(1)) + float(m.group(2))) / 2
    return total


def as_element(damage: dict, element: str | None) -> dict:
    """(AUDIT69 A67-77) Weapon 1's damage table with its Physical moved to `element` (the hit's own type; its other
    elements kept); None or Physical keeps it as it is. Converted damage takes only its final type's modifiers (PoE2's
    conversion rule), so moving the base is the same as converting all of it."""
    if not element or element == "Physical":
        return dict(damage)
    out = {kind: list(rng) for kind, rng in damage.items() if kind != "Physical"}
    phys = damage.get("Physical")
    if phys:
        have = out.get(element) or [0, 0]
        out[element] = [float(have[0]) + float(phys[0]), float(have[1]) + float(phys[1])]
    return out


def granted_weapon_hit(build: Any, skill_id: str, name: str, pct: float, types: list[str] | None = None,
                       element: str | None = None) -> tuple[float, str]:
    """(R10 NEWD2; AUDIT69 A67-61's route, shared by the Knight's Chariot and the thrown skills here) (one hit, how): Weapon
    1's own damage (bridge.weaponDamage: base + local, the tooltip's) as a `pct`% attack scored by bridge.grantedAttackHit
    with the build's GLOBAL modifiers and none of the main skill's supports (PoB: hit and crit chance in); (0, why)
    without a weapon or a bridge. `element` (A67-77): the hit's own damage type, Weapon 1's Physical scored as it
    (as_element), so the boss's resistance, exposure and that type's own scaling apply."""
    from builder.search import models

    try:
        weapon = build.call("weaponDamage")
        if not weapon.get("found") or not weapon.get("damage"):
            return 0.0, "no weapon in Weapon 1: no hit"
        # (FIXUP7, an OVERCOUNT: `crit or 5` made a 0% crit weapon 5%; 1.0's Smooth / Dreaming Quarterstaff have
        # CritChanceBase 0, and bridge.weaponDamage already gives 5 only where PoB reads no CritChance)
        crit = weapon.get("crit")
        row = build.call("grantedAttackHit", id=skill_id, name=name, mult=pct / 100, crit=5 if crit is None else crit,
                         damage=as_element(weapon["damage"], element), types=list(types or []))
    except Exception as error:
        return 0.0, f"not scored ({type(error).__name__})"
    hit = models.number(row.get("AverageDamage"))
    if hit <= 0:
        return 0.0, f"PoB scored no hit ({row.get('reason') or 'no reason given'})"
    as_type = f", its Physical dealt as {element}" if element and element != "Physical" else ""
    return hit, (f"Weapon 1's own damage ({weapon.get('type') or 'weapon'}){as_type} at {pct:g}% with the build's global "
                 f"modifiers, none of the main skill's supports (PoB's grantedAttackHit)")


# (R10 NEWD4; the manager 10 Dec 21:44, GGG1) the thrown skills' sub-hits AS PRINTED in GGG's 1.0.0 preview tree export
# (grindinggear/poe2-skilltree-export 73854d1, node 635 "Lessons in War", its three variants' skill cards, LEVEL 1;
# scratch/ggg1/asc/Duelist1.cards.txt; 1.0 PREVIEW: subject to change). Before: one best-judgment 55% for every sub-hit
# (R104-1..3, "no source prints it"). Icy Slam (Avalanche) prints no number: best judgment Ice Burst's (the same
# Tempest's other hit, LOW).
THROWN_L1 = {"Flare": 45.0, "Molten Eruption": 90.0, "Ice Burst": 90.0, "Icy Slam": 90.0, "Living Bolt": 15.0,
             "Brinerot Arc": 60.0}
# (RECHECK5, 11 Dec, R104-1: the 1.0 game files, build 27312575) each sub-hit's own Attack Damage per level, from
# GrantedEffectStatSetsPerLevel.BaseMultiplier (Attack Damage = 100% + BaseMultiplier / 100; the convention checked on
# Sand of the Dunes, SandDiskPlayer: 20% at L1 / 47% at L15, and Blades of the Blackguard,
# WeaponmasterTriggeredBladePillarPlayer: 66% at L13, both as the screenshots print). Rows: RedbladeForgeFlarePlayer,
# RedbladeForgeEruptionPlayer, MutewindTempestSnowballPlayer (Ice Burst), BrinerotArcingLightningPlayer,
# BrinerotLivingLightningZapPlayer (Living Bolt). The level-1 values equal the cards' (THROWN_L1). Was: the cards' level-1
# values x2.35 (Sand of the Dunes' growth, LOW): an UNDERCOUNT of ~12% on Flare / Eruption / Ice Burst, ~4% on Brinerot
# Arc, and an OVERCOUNT of ~7% on Living Bolt. Icy Slam (Avalanche) has no skill row of its own in the 1.0 files
# (checked: ActiveSkills / GrantedEffects ids and names with "IcySlam" / "Icy Slam" / "Mutewind": only the Tempest and
# its Snowball; the node's stat tempest_of_the_mutewind_projectile_destroyed_tempests_release_snowball_nova releases the
# Snowball), so it is read as Ice Burst's row. The tool keeps level 15 (Sand of the Dunes' screenshot level); rows:
# level 1 and level 20.
# (RECHECK5B, AUDIT80 A80-19, an UNDERCOUNT x1.21-1.37 at level 20) every gem level 1-20 from the same rows (and
# Sand of the Dunes' WeaponmasterEncrustSandDiskPlayer, Blades of the Blackguard's WeaponmasterTriggeredBladePillarPlayer:
# 47% at 15 / 66% at 13, as their screenshots print), read at the level the node grants the skill at:
# granted_level.granted_skill_level (PoB's rule, the highest level the character level allows: 20 from 90; UNVERIFIED
# for 1.0, no exported field gives it). Was level 15 for every build (13 for the Blackguard).
GRANTED_ROWS = {
    "Flare": (45, 49, 54, 60, 64, 70, 75, 80, 84, 89, 94, 100, 106, 112, 119, 127, 135, 143, 153, 163),
    "Molten Eruption": (90, 99, 109, 119, 129, 139, 149, 159, 168, 178, 188, 199, 211, 224, 238, 253, 269, 287, 306, 326),
    "Ice Burst": (90, 99, 109, 119, 129, 139, 149, 159, 168, 178, 188, 199, 211, 224, 238, 253, 269, 287, 306, 326),
    "Icy Slam": (90, 99, 109, 119, 129, 139, 149, 159, 168, 178, 188, 199, 211, 224, 238, 253, 269, 287, 306, 326),
    "Living Bolt": (15, 16, 18, 20, 21, 23, 24, 25, 26, 28, 29, 30, 31, 32, 33, 35, 36, 37, 38, 40),
    "Brinerot Arc": (60, 66, 73, 79, 85, 92, 98, 104, 109, 115, 121, 127, 133, 140, 147, 154, 162, 170, 178, 187),
    "Sand of the Dunes": (20, 22, 24, 26, 28, 30, 33, 34, 36, 38, 39, 41, 43, 45, 47, 49, 51, 53, 56, 58),
    "Blades of the Blackguard": (30, 33, 36, 40, 43, 46, 49, 52, 55, 57, 60, 63, 66, 70, 73, 77, 81, 85, 89, 94),
}
THROWN_BY_LEVEL = {level: {name: float(GRANTED_ROWS[name][level - 1]) for name in THROWN_L1} for level in range(1, 21)}
THROWN_BY_LEVEL[1] = THROWN_L1


def granted_level_of(build: Any) -> int:
    """The gem level the Master at Arms' nodes grant their skills at (granted_level's shared rule)."""
    from builder.search.granted_level import granted_skill_level

    return granted_skill_level(int(getattr(getattr(build, "ctx", None), "level", 0) or 0))


def granted_pct(name: str, level: int) -> float:
    """Sand of the Dunes' / Blades of the Blackguard's Attack Damage % at gem `level` (GRANTED_ROWS)."""
    return float(GRANTED_ROWS[name][level - 1])


THROWN_LEVEL = 15
THROWN_LEVEL_ROWS = (1, 20)
# "While Dual Wielding, both weapons Hit separately with 30% less damage" (Flare, Eruption, Ice Burst's tabs; not on
# Living Bolt's or Brinerot Arc's): x2 x 0.7 when dual wielding, the second weapon read as a copy of Weapon 1 (LOW)
THROWN_DUAL = {"Flare", "Molten Eruption", "Ice Burst"}
DUAL_LESS = 0.30
NOT_WEAPONS = ("shield", "buckler", "focus", "quiver")
LIVING_BOLTS = 3  # "Living Conduits disperse after 3 Bolts" (Living Conduit tab; limit 8 in 1.0, 30 s)
# (R10 NEWD5, AUDIT75 A67-117, an OVERCOUNT fixed) the card's other bounds (GGG's tree export 73854d1, node 635's
# Conduit of the Stormy Seas): "Limit 5 Living Conduits", and the Living Bolt tab's "Cooldown Time: 0.25s | Attack
# Speed: 25% of base". Each Living Conduit fires at min(1 / 0.25 s, 25% x the weapon's base attack rate) (the base
# read as Weapon 1's base item's AttackRateBase, the build's attack speed modifiers NOT applied: LOW, RE-CHECK at 1.0),
# so with at most 5 alive: Bolts a second = min(3 x Living Conduits a second, 5 x that rate). Row: no attack-speed
# bound (the cooldown alone).
# (RECHECK5, 11 Dec: the 1.0 game files, build 27312575) the limit is 8, not the preview card's 5: the Living Conduit
# skill's stat set BrinerotLivingLightningPlayer holds base_number_of_living_lightning_allowed = 8 (its stat text
# "[Limit] {0} Living Conduits", brinerot_conduit_living_lightning.csd); its 5 is the skill's StoredUses (5 uses, 0.2 s
# cooldown, GrantedEffectsPerLevel). The Bolt's 0.25 s cooldown and 25% of base (AttackSpeedMultiplier -75) and the 3
# Bolts (living_lightning_maximum_number_of_attacks) are as the card prints. Was 5: an UNDERCOUNT where the bound binds.
LIVING_LIMIT = 8
LIVING_BOLT_COOLDOWN = 0.25
LIVING_BOLT_SPEED = 0.25


def living_bolt_rate(base_rate: float | None) -> float:
    """One Living Conduit's Bolts a second: its 0.25 s cooldown, and 25% of the weapon's base attack rate when read."""
    cap = 1 / LIVING_BOLT_COOLDOWN
    return min(cap, LIVING_BOLT_SPEED * base_rate) if base_rate and base_rate > 0 else cap


def weapon_base_rate(build: Any) -> float | None:
    """Weapon 1's base attack rate (its base item's AttackRateBase, under 1.0 items10.base_10's numbers); None unread."""
    item = (getattr(build, "equipped", None) or {}).get("Weapon 1")
    name = getattr(item, "base", None) if item is not None else None
    if not name:
        return None
    row = re.search(r"^LedgerWeaponBase:AttackRateBase (-?[\d.]+)$", getattr(item, "raw", None) or "", re.M)
    if row:  # (ITEMS24: a unique's anvil weapon row, base_variants.weapon_row_copies: its own rate, not the base name's)
        return float(row.group(1))
    try:
        base = _bases_by_name().get(name)
    except Exception:
        return None
    if not base or not isinstance(base.get("weapon"), dict):
        return None
    from builder.search.items10 import base_10

    rate = (base_10(base).get("weapon") or {}).get("AttackRateBase")
    return float(rate) if rate else None


@functools.lru_cache(maxsize=1)
def _bases_by_name() -> dict:
    from builder.data import GameData

    return {b["name"]: b for b in GameData().bases}


def thrown_pct(sub: str, level: int = THROWN_LEVEL) -> float:
    return THROWN_BY_LEVEL[level][sub]


def dual_wielding(held: list[str]) -> bool:
    """Two weapons held (Weapon 2 not a Shield / Buckler / Focus / Quiver)."""
    return len(held) >= 2 and not any(w in held[1].lower() for w in NOT_WEAPONS)
SPHERE_DURABILITY, TEMPEST_DURABILITY, CONDUIT_DURABILITY = 6, 10, 10  # (Slams take 1 / 2 / -, Projectiles - / 1 / ?)
ARC_EVERY = 0.15  # "at most one Brinerot Arc every 0.15 seconds"
# (AUDIT69 A67-77; scored as Physical before: the build's elemental modifiers missed) each Lessons in War skill's own
# hits in its element (checked: the official cards, research/master-at-arms-nodes-1-0.md: Forge of the Molten One is
# tagged Fire ("a fiery flare", "an eruption of lava"), Tempest of the Snowy Peaks Cold ("bursts of ice", Icy Slam),
# Conduit of the Stormy Seas Lightning ("deadly Brinerot Arcs", "lightning bolts"); poe2db: no 1.0 page for any of them
# (R104: the 18 page names 404); 1.0.0: no line). How much is converted: ALL, now printed (R10 NEWD4: GGG's 1.0.0
# preview tree export 73854d1, node 635's cards: every sub-hit tab (Flare, Eruption, Ice Burst, Living Bolt, Brinerot
# Arc) says "Converts 100% of Physical damage to <element> damage"; was UNVERIFIED). The Physical reading stays a row.
THROWN_ELEMENT = {"Forge of the Molten One": "Fire", "Tempest of the Snowy Peaks": "Cold",
                  "Conduit of the Stormy Seas": "Lightning"}
VAMPIRIC_EVERY, VAMPIRIC_MORE = 6.0, 30.0  # (R104-4: "Vampirically Boosted ... 30% more Physical Damage", once / 6 s)


# (RECHECK5B, the manager's START HERE item 2; RECHECK5's finding 5) Each thrown object lasts its own duration: the
# Conduit 30 s, the Sphere and the Tempest 10 s (1.0 files 27312575 / GGG's cards); all three skills have a 6 s cooldown
# (GrantedEffectsPerLevel RedbladeForgePlayer / MutewindTempestPlayer / BrinerotConduitPlayer: Cooldown 6000, 1 use).
# Before, every object's durability was spread over 10 s (SPHERE_SECONDS), so the Conduit's 10 Hits went over 10 s, not
# 30. Now (the play that feeds it): an object spent before it expires is thrown again as soon as the cooldown allows, and
# one that isn't spent lasts its duration: a throw every max(cooldown, min(duration, capacity / its hits a second)), so
# its hits a second are min(the supply, capacity / that period). Moves DPS UP (an UNDERCOUNT before) for a build that
# spends an object in under 10 s (the 6 s cooldown, not the old 10 s, bounds it: x10/6 at most), unchanged for a slower
# feeder (the supply itself: a Conduit fed under 1/3 Hit a second expires unspent after 30 s, as before after 10 s). The
# 30 s alone, under the old one-throw-a-duration reading, would have cut the Conduit to 10 Hits / 30 s; with the re-throw
# it never binds below the old rate. The throws' own use time follows the same rate (lesson_throws, was one a 10 s: a
# small cost UP). Whether a new throw replaces a live object: as before (taken: one object at a time).
LESSON_SECONDS = {"Forge of the Molten One": SPHERE_SECONDS, "Tempest of the Snowy Peaks": SPHERE_SECONDS,
                  "Conduit of the Stormy Seas": 30.0}


def spent_period(capacity: float, supply: float, seconds: float) -> float:
    """Seconds between throws of an object holding `capacity` hits, fed `supply` a second, lasting `seconds`."""
    spent = capacity / supply if supply > 0 else float("inf")
    return max(LESSON_COOLDOWN, min(seconds, spent))


def spent_cap(capacity: float, supply: float, seconds: float) -> float:
    """Hits a second on such objects: the supply, at most their capacity once a throw period (note above)."""
    if supply <= 0 or capacity <= 0:
        return 0.0
    return min(supply, capacity / spent_period(capacity, supply, seconds))


def lesson_throws(lesson: str, fans: list[str], tags: set[str], uses: float, base_rate: float | None = None) -> float:
    """Throws a second: one a duration at least, one a cooldown at most, and one per object's capacity used up."""
    seconds = LESSON_SECONDS.get(lesson, SPHERE_SECONDS)
    used = _THROWN_USED.get(lesson)
    parts = dict(thrown_parts(lesson, fans, tags, uses, base_rate)[0])
    each = [rate / cap for name, cap in (used(fans) if used else []) if (rate := parts.get(name, 0.0)) > 0]
    return min(1 / LESSON_COOLDOWN, max([1 / seconds] + each))


def throw_seconds(build: Any, main: Any, uses: float) -> float:
    """(U435) The time one throw takes you: an attack at the main's own speed. A main that waits for its Cooldown is used less often than it
    could be: its use time then (models.press_action), not the Cooldown (6 s a throw were charged for about 1)."""
    from builder.search import models

    if uses <= 0:
        return 0.0
    group = getattr(main, "group", None)
    if not models.LEDGER_HELD_PACE or group is None:
        return 1 / uses
    row = next((r for r in build.call("useRates", indices=[group])["rates"] if r.get("index") == group), None) or {}
    if models.number(row.get("cooldown")) <= 0 or models.number(row.get("speed")) <= 0:
        return 1 / uses
    return min(models.press_action(row), 1 / uses)


def thrown_hits(lesson: str, fans: list[str], tags: set[str], uses: float,
                base_rate: float | None = None) -> tuple[float, str]:
    """(hits on the boss a second, how): thrown_parts' rates summed."""
    parts, how = thrown_parts(lesson, fans, tags, uses, base_rate)
    return sum(rate for _, rate in parts), how


def thrown_parts(lesson: str, fans: list[str], tags: set[str], uses: float,
                 base_rate: float | None = None) -> tuple[list[tuple[str, float]], str]:
    """([(sub-hit, hits on the boss a second)], how) of the chosen Lessons in War skill's own hits from the main skill's
    uses (`tags`: its gem tags): a Sphere / Tempest / Conduit thrown every 10 s (its duration), the boss taken within its
    reach. Each sub-hit is a THROWN_L1 key (its own printed Attack Damage). `base_rate`: Weapon 1's base attack rate
    (Living Bolts' 25% of base; None: the cooldown alone)."""
    life = LESSON_SECONDS.get(lesson, SPHERE_SECONDS)
    if lesson == "Forge of the Molten One":
        flares = min(uses, 1 / REDBLADE_EVERY) if "strike" in tags else 0.0
        eruptions = spent_cap(SPHERE_DURABILITY, uses, life) if "slam" in tags else 0.0
        return [("Flare", flares), ("Molten Eruption", eruptions)], (
            f"Flares: a Strike consuming Redblade-Forged (one every 0.6 s within 3 m) {flares:.2f}/s; Molten Eruptions: a "
            f"Slam each, 6 a Sphere (its durability) {eruptions:.2f}/s")
    if lesson == "Tempest of the Snowy Peaks":
        tempests, durability = (3, 6) if "Myriad Flurry" in fans else (1, TEMPEST_DURABILITY)
        bursts = spent_cap(tempests * durability / 2, uses, life) if "slam" in tags else 0.0
        slams = 0.0
        if "Avalanche" in fans and "projectile" in tags and "Myriad Flurry" not in fans:
            slams = spent_cap(tempests, uses / durability, life)  # (a Tempest destroyed by Projectiles: 1 each)
        elif "Avalanche" in fans and "projectile" in tags:
            slams = spent_cap(tempests, uses / durability, life)
        return [("Ice Burst", bursts), ("Icy Slam", slams)], (
            f"{tempests} Tempest(s) of {durability} durability: Ice Bursts from Slams (2 each) {bursts:.2f}/s; "
            f"Avalanche's Icy Slams (4 m: the boss inside) {slams:.2f}/s. Not counted: the Tempest's copied Projectiles "
            f"(a row: UNDERCOUNT)")
    if lesson == "Conduit of the Stormy Seas":
        conduits = 2 if "Deadly Current" in fans else 1
        through = uses if "projectile" in tags else 0.0
        if "Lightning Strikes" in fans and "strike" in tags:
            through += uses
        arcs = spent_cap(CONDUIT_DURABILITY * conduits, min(through, 1 / ARC_EVERY), life)
        # (R10 NEWD4, the 1.0 card: "Striking the Conduit Triggers Living Conduits ... Living Conduits disperse after 3
        # Bolts", limit 5, 0.20 s cooldown (5 uses)) a Strike on the Conduit, 10 Hits a Conduit, 3 Bolts each
        living = spent_cap(CONDUIT_DURABILITY * conduits, uses, life) if "strike" in tags else 0.0
        each_rate = living_bolt_rate(base_rate)
        bolts = min(LIVING_BOLTS * living, LIVING_LIMIT * each_rate)
        uncapped = min(LIVING_BOLTS * living, LIVING_LIMIT / LIVING_BOLT_COOLDOWN)
        return [("Brinerot Arc", arcs), ("Living Bolt", bolts)], (
            f"Brinerot Arcs: Projectiles through the Conduit"
            + (" and Strikes within it (Lightning Strikes)" if "Lightning Strikes" in fans else "")
            + f", at most one every 0.15 s and 10 a Conduit (each Arc taken to cost 1 durability, LOW; a Conduit lasts 30 s, a spent one thrown again on the 6 s cooldown): {arcs:.2f}/s; "
              f"Living Bolts: a Living Conduit for each Strike on the Conduit (10 Hits a Conduit, LOW), 3 Bolts each, at "
              f"most 5 alive, each firing {each_rate:.2f}/s ("
              + (f"25% of the weapon's base {base_rate:.2f} attacks a second, its 0.25 s cooldown at most: LOW"
                 if base_rate else "the weapon's base attack rate unread: its 0.25 s cooldown alone")
              + f"): {bolts:.2f}/s"
              + (f" (row, no attack-speed bound: {uncapped:.2f}/s)" if abs(uncapped - bolts) > 1e-9 else "")
              + "; chains: no second target on a lone boss")
    return [], ""


# (U406; AUD1, real-search build 0006: Ice Burst 8,126 of 8,631 DPS, an OVERCOUNT) a thrown weapon's hidden half as the main skill: PoB
# rates it as an attack of yours, nonstop; the game Triggers it at ANOTHER skill's Slams, Strikes or Projectiles. {its skill's id: the sub-hit}
THROWN_HALVES = {"RedbladeForgeFlarePlayer": "Flare", "RedbladeForgeEruptionPlayer": "Molten Eruption",
                 "MutewindTempestSnowballPlayer": "Ice Burst", "BrinerotArcingLightningPlayer": "Brinerot Arc",
                 "BrinerotLivingLightningZapPlayer": "Living Bolt"}
SAME_SKILL = {"Ice Burst": ("Ice Burst", "Icy Slam")}  # (Avalanche's Icy Slam releases the same Snowball: GRANTED_ROWS' note)
SET_OFF_BY = {"Flare": "Strikes", "Living Bolt": "Strikes", "Brinerot Arc": "Projectiles"}  # (the others: Slams)


def thrown_half(build: Any) -> str | None:
    """(U406) The thrown weapon's sub-hit that is the build's main skill, None for any other main."""
    from builder.search import follow_ups

    return next((sub for skill_id, sub in THROWN_HALVES.items() if follow_ups.scored(build, skill_id)), None)


def half_rate(parts: list[tuple[str, float]], half: str) -> float:
    return sum(rate for sub, rate in parts if sub in SAME_SKILL.get(half, (half,)))


def thrown_feed(build: Any, lesson: str, fans: list[str], half: str, base_rate: float | None) -> tuple[str, float, set[str]] | None:
    """(U406) (name, uses a second, tags) of the build's own Attack in another group that sets off the most of `half`; you play for it, so
    it is used all the time but for the throws (one attack's time each). None: nothing in the build sets it off."""
    from builder.search import models
    from builder.search.context import skill_types_of

    main = (build.main_group() or {}).get("index")
    spots = [(g["index"], n, s["name"]) for g in build.groups() if g.get("enabled") is not False and g["index"] != main
             for n, s in enumerate(g.get("skills") or [], start=1) if not s.get("disabled")
             and "Attack" in (kinds := set(skill_types_of(build.ctx, s["name"]))) and not kinds & {"Triggered", "UsedByTotem"}]
    rows = build.call("useRates", indices=[i for i, _, _ in spots], actives=[n for _, n, _ in spots])["rates"] if spots else []
    best = None
    for (_, _, name), row in zip(spots, rows):
        speed = models.number(row.get("speed"))
        if row.get("triggered") or speed <= 0:
            continue
        tags = _tags(build, name) | ({"projectile"} if "Projectile" in skill_types_of(build.ctx, name) else set())
        uses = max(speed - lesson_throws(lesson, fans, tags, speed, base_rate), 0.0)
        rate = half_rate(thrown_parts(lesson, fans, tags, uses, base_rate)[0], half)
        if rate > 0 and (best is None or rate > best[0]):
            best = (rate, (name, uses, tags))
    return best[1] if best else None


def half_note(name: str, lesson: str, half: str, feed: tuple | None, rate: float, rate_how: str) -> dict:
    """(U406) The note of a hidden half `name` as the main skill."""
    by = SET_OFF_BY.get(half, "Slams")
    head = f"{lesson} deals no damage itself: another skill's {by} set {name} off"
    return {"label": f"{name}: only at what sets it off{ASTERISK}", "value": f"{rate:.2f} a second", "confidence": "LOW",
            "basis": (f"{head}. Taken: {feed[0]} {feed[1]:.2f}/s beside your throws; {rate_how}. {feed[0]}'s own damage isn't counted here "
                      f"(an UNDERCOUNT where it isn't in Full DPS){ASTERISK}") if feed else f"{head}, and the build has none: 0{ASTERISK}",
            "play": (f"Throw {lesson} next to the boss, then use {feed[0]} on it: without that {name} never comes; with it {rate:.2f} a "
                     "second") if feed else f"{name} needs {by} from another skill: this build has none"}


def second_weapon_note(build: Any, lesson: str) -> list[dict]:
    """(U406, 2) display_thrown_weapon_is_unusable: nothing told the player to hold a second weapon; [] where Weapon Set 2 has one."""
    if (getattr(build, "equipped", None) or {}).get("Weapon 1 Swap") is not None:
        return []
    return [{"label": f"{lesson}: you need a second weapon{ASTERISK}", "value": "not in the item list", "confidence": "HIGH",
             "basis": ("\"Cannot Attack with thrown weapon until recalled\" (the skill's own line): what this build does after the throw is "
                       "counted with a copy of Weapon 1 in the second Weapon Set, which the item list and the price don't "
                       f"hold{ASTERISK}"),
             "play": (f"Put a second weapon like your first into Weapon Set 2: {lesson} throws one, and it can't attack until you recall "
                      "it; you fight on with the other")}]


# (RECHECK5B) the parts that use up an object, with its capacity, for lesson_throws
_THROWN_USED = {
    "Forge of the Molten One": lambda fans: [("Molten Eruption", SPHERE_DURABILITY)],
    "Tempest of the Snowy Peaks": lambda fans: [
        ("Ice Burst", (3 * 6 if "Myriad Flurry" in fans else TEMPEST_DURABILITY) / 2)],
    "Conduit of the Stormy Seas": lambda fans: [
        ("Brinerot Arc", CONDUIT_DURABILITY * (2 if "Deadly Current" in fans else 1))],
}


def malice_impale(build: Any, stats: dict, attack: bool) -> tuple[float, str, float]:
    """(added DPS, how, the row with an Impale per Empowered HIT) of Malice's "Hits with Empowered Attacks Impale" (R104-5,
    HIGH rules / MEDIUM 30%): each hit of an Empowered use of the main skill Impales (1.0: per hit; 30% of its Physical hit stored, x the build's
    Impale effect); 1.0.0 line 565: a hit that can Impale can't Extract, so the main skill's NEXT non-Empowered hit
    Extracts it; x2 on a Poisoned boss (line 564, at its Poisoned share). The Empowered rate is the build's own
    (Assumptions.empowered_uses with no support filter: every other group's Warcry / Empowering skill at its own use rate,
    PoB's Empowered count from Power; no flat rate: CLAUDE.md); none: 0."""
    from types import SimpleNamespace

    from builder.search import assumptions, models

    if not attack:
        return 0.0, "the main skill isn't an Attack: no Empowered Attacks", 0.0
    uses = models.number(models.at_main_share(stats).get("Speed"))
    try:
        emp, emp_how = assumptions.Assumptions.empowered_uses(SimpleNamespace(build=build), stats, None)
        row = build.call("stats", fields=models.IMPALE_FIELDS)
    except Exception as error:
        return 0.0, f"the build's Empowered uses not read ({type(error).__name__}): 0", 0.0
    emp = min(max(emp, 0.0), uses)
    if emp <= 0:
        return 0.0, f"no Empowered Attacks of the main skill ({emp_how}): 0", 0.0
    if models.number(row.get("LedgerImpaleChance")) > 0 or models.number(row.get("LedgerImpaleChanceCrit")) > 0:
        return 0.0, (f"{emp:.3f} Empowered uses/s Impale, but the main skill's every hit can Impale, so none of its hits "
                     f"Extract (1.0.0 line 565): 0 here (an Attack in another group would Extract them: not counted, "
                     f"an UNDERCOUNT there)"), 0.0
    if models.number(row.get("LedgerImpaleExtract")) <= 0:
        return 0.0, f"{emp:.3f} Empowered uses/s Impale, but the main skill's hits can't Extract: 0", 0.0
    extracted = min(emp, max(0.0, uses - emp))  # (each Impale Extracted by a following non-Empowered use)
    crit = min(models._impale_field(row, "CritChance"), 100.0) / 100
    phys = (crit * models._impale_field(row, "PhysicalCritAverage")
            + (1 - crit) * models._impale_field(row, "PhysicalHitAverage"))
    effect = models.number(row.get("LedgerImpaleEffect")) or 1.0
    stored = models.IMPALE_STORED * effect * phys
    poisoned, poisoned_how = assumptions.impale_poisoned_share(build)
    blast = models.impale_explosion_factor(poisoned)
    dps = extracted * stored * blast
    hits = models.number(row.get("TotalDPS")) / models._impale_field(row, "AverageHit") if models._impale_field(
        row, "AverageHit") > 0 else 0.0
    per_hit = hits / models.number(row.get("Speed")) if models.number(row.get("Speed")) > 0 else 1.0
    # (RECHECK2, 11 Dec: the installed 1.0) Malice 8478's stat is empowered_attacks_inflict_impale_X_times_on_hit = 1
    # ("Hits with Empowered Attacks Impale"): ONE Impale per HIT of an Empowered attack, so a multi-hit use Impales once
    # a hit (the headline now); each Extracted by a following non-Empowered hit. Was one per use (now the row).
    per_use_dps = dps
    hits_each = max(per_hit, 1.0)
    extracted = min(emp * hits_each, max(0.0, uses - emp) * hits_each)
    dps = extracted * stored * blast
    return dps, (f"{emp_how}; {extracted:.3f} Impales Extracted a second (each hit of an Empowered use Impales once, "
                 f"{hits_each:.2f} hits a use; the next non-Empowered hits Extract them), each {stored:,.0f} Physical "
                 f"(30% x{effect:.2f} effect of the hit's "
                 f"{phys:,.0f} Physical, the boss's mitigation in, as impale_model)"
                 + (f"; x{blast:.2f}: the Extraction explodes on the Poisoned boss ({poisoned_how})" if blast > 1 else "")
                 ), per_use_dps


def blackguard_dps(slams: float, hit: float, own_pct: float, slam_radius: float, boss_radius: float,
                   pct: float = BLACKGUARD_PCT, blade_radius: float = 1.0) -> tuple[float, float]:
    """(added DPS, blades on the boss a slam): a Blade per 2.5 m^2 of the slam's area up to 5, each erupting 1 m (66%);
    those within 1 m + the boss's radius of the boss, spread evenly over the slam's area, hit it (LOW). `blade_radius`
    (MECHR13, RESEARCH120 B18): the factor on the eruption's 1 m (sqrt(1.25) when the Blades are Ancestrally Boosted)."""
    if own_pct <= 0 or slams <= 0 or hit <= 0:
        return 0.0, 0.0
    area = math.pi * max(slam_radius, 0.5) ** 2
    blades = min(BLACKGUARD_MAX, max(1.0, area / BLACKGUARD_AREA_EACH))
    reach = math.pi * (BLACKGUARD_RADIUS * max(blade_radius, 0.0) + max(0.0, boss_radius)) ** 2
    on_boss = blades * min(1.0, reach / area)
    triggers = min(slams, 1 / BLACKGUARD_COOLDOWN)  # (0.5 s a Trigger, 5 stored: 2 a second sustained)
    return triggers * on_boss * hit * pct / own_pct, on_boss


def dunes_dps(heavy: float, hit: float, own_pct: float, pct: float = DUNES_PCT) -> float:
    """A Sand Disk on each Heavy Stun, hitting every 0.15 s for 1.4 s (9 hits; the boss taken to stay in it, LOW)."""
    if own_pct <= 0:
        return 0.0
    return max(0.0, heavy) * math.floor(DUNES_SECONDS / DUNES_EVERY) * max(0.0, hit) * pct / own_pct


def dunes_blade_source(build: Any, physical_hit: float) -> tuple[float, float, str] | None:
    """(MECHR34, for mechr1.disk_blade_sources) Sand of the Dunes' disk HITS a second on the boss and a hit's Physical:
    a disk a Heavy Stun hitting every 0.15 s for 1.4 s (dunes_dps's reading, LOW), each at `physical_hit` (the main's
    Physical hit after mitigation) x the granted row / the main's own multiplier. maa_model publishes build.dunes_disks
    (hits a second, that ratio, how) each pass: read a round behind, as build.sand_disks. None without them."""
    got = getattr(build, "dunes_disks", None) if is_master(build) else None
    if not got or got[0] <= 0 or got[1] <= 0 or physical_hit <= 0:
        return None
    return got[0], physical_hit * got[1], got[2]


def _ledger_line_mods(lines: list[str], tag: str) -> list[dict]:
    """A ledger entry's replacement lines as model mods: `mod:` lines as PoB's raw modifier, text lines for PoB to
    parse; `flag:` / `if:` / `mult:` / `share:` lines nothing (their text models read the line itself)."""
    from builder import ledger
    from builder.search import models

    out = []
    for line in lines:
        if m := ledger.RAW_MOD.match(line):
            out.append(models.raw_mod(m.group(1), m.group(2), float(m.group(3)), tag=tag))
        elif not ledger.SYNTAX.match(line):
            out.append(models.line(line, 1.0, tag=tag))
    return out


def virtual_wrong_entry(text: str) -> Any:
    """The `pob_wrong` entry the real 1.0 tree would apply to this node line (passive_models.wrong_tree_lines' rule:
    the first one whose pattern finds the line), else None."""
    from builder.ledger import entries

    return next((e for e in entries() if e.kind == "pob_wrong" and e.pattern is not None and e.pattern.search(text)),
                None)


def virtual_line_mods(text: str, parsed: bool, tag: str = "MasterAtArms") -> list[dict]:
    """(MECHR35, row 1: the class of MECHR34's Storm Lord gap) A VIRTUAL node line (the 0.5-tree launcher's Master at
    Arms, Knight, Assassin / Infiltrator) as PoB's tree 1_0 treats the same node line:
    - a `pob_wrong` entry's line: on tree 1_0 the bridge drops PoB's parse and adds the entry's stand-in
      (context.passive_corrections -> passive_models.wrong_tree_lines, for EVERY node line, parsed or not); the virtual
      path sent the line as it is (parsed) or nothing (unparsed). Two lines had it (checked: scratch/mechr35/virt_cov.py,
      every virtual Master at Arms / Knight / Assassin / Infiltrator / route-small line against every active pob_wrong
      and pob_gap entry, 18 Dec; the six 1.0 nodes on older ascendancies, new_nodes.py, send no node text lines, only their own modelled effects): The Storm Lord's "Lightning damage
      from Hits Contributes to Electrocution Buildup" (PoB's misspelt flag; the stand-in makes Lightning hits
      Electrocute: an UNDERCOUNT, and its "Targets you Electrocute are Shocked", conditions.shock_share, needs it; real
      PoB POE2T32701: ElectrocuteBuildupAvg 0 -> 0.054 a hit) and the Assassin's Marked for
      Death route small "12% increased Effect of your Mark Skills" (PoB reads it as a flask's own effect: Marks got
      nothing, an UNDERCOUNT);
    - else a parsed line goes as it is;
    - else the gap rewrite (virtual_ledger_mods)."""
    if (entry := virtual_wrong_entry(text)) is not None:
        return _ledger_line_mods(entry.translate(text) or [], tag)
    if parsed:
        from builder.search import models

        return [models.line(text, 1.0, tag=tag)]
    return virtual_ledger_mods(text, tag)


def virtual_ledger_mods(text: str, tag: str = "MasterAtArms") -> list[dict]:
    """(MECHR34, an OVERCOUNT / UNDERCOUNT on the 0.5-tree launcher) A VIRTUAL node line PoB can't parse, through the
    ledger's tree rewrite, as PoB's own 1_0 node line gets it (context.py's translate(tree=True)). Before, these lines
    only joined sourceLines (the text models), so every pob_gap rewrite of a Master at Arms line was lost on tree 0_5:
    The Storm Lord's "Lightning damage from Hits does not Contribute to Shock Chance" (mechr18-lightning-no-shock-chance:
    Lightning hits kept Shocking, an OVERCOUNT; real tree POE2T32506: ShockChancePerHit 13.2 -> 0, DPS x0.833), "30% less
    effects of Rage" (mechr18-rage-effect-less), "Projectiles have 50% additional chance to Chain", "Cold Damage from Hits
    also Contributes to Flammability and Ignite Magnitudes". A `mod:` line goes as PoB's raw modifier, a text line for
    PoB to parse; `flag:` / `if:` / `mult:` / `share:` lines and model-only entries (no replace: their text models read
    sourceLines) add nothing here."""
    from builder import ledger

    got = ledger.translate(text, tree=True)
    return [] if got is None else _ledger_line_mods(got[1], tag)


def maa_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) of the build's Master at Arms allocation (none for any other build)."""
    from builder.search import bosses, follow_ups, models

    if main is None:
        return [], [], 0.0
    build.dunes_disks = None  # (MECHR34: Sand of the Dunes' disk hits, dunes_blade_source; a main-less pass keeps them)
    if not is_master(build):
        return [], [], 0.0
    alloc = allocation(build)
    real = bool(alloc.get("real"))
    mods: list[dict] = []
    notes: list[dict] = []
    added = 0.0
    held = held_weapons(build)
    # (R10 NEWD5) on tree 1_0 PoB holds the nodes: it applies the lines it parses itself, and the 1_0 ledger entries
    # (TREAD1's tree10-a: the Martial Weapons requirement cut, ...) rewrite others; only the virtual nodes are sent here
    for node, text, parsed in ([] if real else lines_of(alloc, held)):
        if not parsed and (m := WEAPON_REQUIREMENT.match(text)):  # (R10 NEWS3: PoB can't parse it; its own multiplier)
            mods.append(models.raw_mod("GlobalWeaponAttributeRequirements", "INC", -float(m.group(1)),
                                       tag="MasterAtArms"))
        else:
            mods.extend(virtual_line_mods(text, parsed))  # (MECHR35: pob_wrong stand-ins too, as tree 1_0)
    hit = models.number(stats.get("AverageHit") or stats.get("MainHand.AverageHit"))
    hit *= min(models.number(stats.get("HitChance")) or 100.0, 100.0) / 100
    own = models.number(stats.get("LedgerBaseMultiplier")) * 100
    uses = models.number(models.at_main_share(stats).get("Speed"))
    tags = _tags(build, main.name)
    boss_radius = bosses.hit_radius(stats)[0]
    taken = (f"{ASCENDANCY} (1.0 preview, GGG's screenshots; {alloc['formative']}"
             + (f", {alloc['tradition']} Artefacts" if alloc.get("tradition") else "")
             + (f", Defensive Styles: {alloc['defence']}" if alloc.get("defence") else "")
             + (f", {alloc['lessons']} + {', '.join(alloc['fan']) or 'no node'}" if alloc.get("lessons") else "")
             + (f", Manifold Master + Weapon Mastery: {alloc['mastery']}" if alloc.get("manifold") else "")
             + f"; {points_text(build, alloc, points(alloc), POINTS)})")
    notes.append({"label": f"{ASCENDANCY}{ASTERISK}", "value": "allocated", "confidence": CONFIDENCE,
                  "basis": ((f"{taken}. On PoB's 1.0 tree (GGG's 1.0.0 preview export 73854d1): the nodes are PoB's own, "
                             f"read from the build's allocation; PoB applies the lines it parses, the rest are read by "
                             f"the tool's models or below"
                             + (f"; {len(alloc['masteries'])} Weapon Masteries taken ({', '.join(alloc['masteries'])}): "
                                f"only {alloc['mastery']}, for the main skill's weapons, is scored (the other Weapon "
                                f"Sets' an UNDERCOUNT)" if len(alloc.get("masteries") or []) > 1 else "")
                             + f"; RE-CHECK at the 11 Dec data{ASTERISK}") if real else
                            (f"{taken}. A Duelist is scored as a Mercenary (the same start, 1.0.0 line 827) with these "
                             f"nodes applied by the tool: the lines PoB parses as passives, the others read by the "
                             f"tool's models or below; RE-CHECK at the 11 Dec data{ASTERISK}"))})
    # Formative Years
    if alloc["formative"] == "Blades of the Blackguard":
        label = f"Blades of the Blackguard{ASTERISK}"
        triggered, proxy = blackguard_user(build, main.name)
        from builder.search import follow_ups, mechr1 as bb_mechr1, r10_models10 as bb_r10  # (MECHR7: Boosted Buried Blades)

        bb_lines = bb_r10.build_lines(build)
        bb_boost, bb_how = bb_mechr1.buried_boost(bb_lines)
        # (MECHR65, an UNDERCOUNT) the Slams you use beside the main skill Trigger it too, sharing its two Triggers a second
        slams = follow_ups.side_slams(build)
        asked = sum(u for _, u, _ in slams) + (uses if "slam" in tags and not triggered else 0.0)
        room = min(1.0, 1 / BLACKGUARD_COOLDOWN / asked) if asked > 0 else 1.0
        if slams:
            bb_pct = granted_pct("Blades of the Blackguard", granted_level_of(build))
            blade, blade_how = granted_weapon_hit(build, BLACKGUARD_ID, "Blades of the Blackguard", bb_pct,
                                                  ["Melee", "Area", "Physical"])
            side_dps, parts = 0.0, []
            for s_name, s_uses, s_radius in slams:
                each, s_on = blackguard_dps(s_uses * room, blade, bb_pct, s_radius, boss_radius, bb_pct,
                                            bb_mechr1.buried_boost_radius(bb_lines))
                side_dps += each * bb_boost
                parts.append(f"{s_name} {s_uses:.2f}/s, {s_on:.2f} Blades of its {s_radius:.1f} m area on the boss")
            added += side_dps
            notes.append({"label": f"Blades of the Blackguard from your other Slams{ASTERISK}",
                          "value": f"{side_dps:,.0f} DPS", "confidence": "LOW",
                          "basis": (f"{'; '.join(parts)}; x{room:.2f} for its Trigger every 0.5 s, shared with the main "
                                    f"skill's; each Blade {blade:,.0f}: {blade_how}{ASTERISK}"),
                          "play": f"Slam the boss: Blades of the Blackguard erupt around it{ASTERISK}"})
        if "slam" in tags and triggered:
            # (FIXUP5, AUDIT98 A67-370, an OVERCOUNT) "This Skill is Triggered when you use a Slam" (game 27404403,
            # weaponmaster_triggered_blade_pillar/statset_0.csd, weaponmaster_trigger_buried_blade_on_slam) and
            # "Triggering a Skill does not count as using it" (KeywordPopups 196): a Triggered Slam (Fist of Kalguur,
            # Mountain's Wake, Thunderous Impact, Anchor Drop, ...) never uses a Slam, so it Triggers no Blade.
            notes.append({"label": label, "value": 0, "confidence": "HIGH",
                          "basis": (f"Triggered when you USE a Slam; {main.name} is a Triggered Slam and triggering a "
                                    f"skill doesn't count as using it (KeywordPopups 196): 0 (its parent Slam's "
                                    f"Blades, if it has one, not counted){ASTERISK}")})
        elif "slam" in tags:
            radius = models.number(stats.get("AreaOfEffectRadius")) / 10
            dps, on_boss = blackguard_dps(uses * room, hit, own, radius, boss_radius,
                                          granted_pct("Blades of the Blackguard", granted_level_of(build)),
                                          bb_mechr1.buried_boost_radius(bb_lines))  # (MECHR13, B18: 25% increased area)
            dps *= bb_boost
            added += dps
            notes.append({"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                          "basis": (f"each {main.name} use ({uses:.2f}/s; a Trigger every 0.5 s at most) erupts a Blade per "
                                    f"2.5 m^2 of its {radius:.1f} m area (up to 5), {on_boss:.2f} of them within 1 m of the "
                                    f"{boss_radius:g} m boss, each {granted_pct('Blades of the Blackguard', granted_level_of(build)):g}% (gem level {granted_level_of(build)}, the granted level: PoB's rule, UNVERIFIED for 1.0) against {main.name}'s {own:.0f}%. Not "
                                    f"counted: their Chain Lightning when charged by Lightning beams"
                                    + (f"; x{bb_boost:.2f}: {bb_how}" if bb_boost != 1 else "") + f"{ASTERISK}"),
                          "play": f"Slam the boss: Blades of the Blackguard erupt around it{ASTERISK}"})
            if proxy:  # (FIXUP5, A67-370) a totem's Slam: "Totems ... use skills for you" (KeywordPopups 81)
                notes[-1]["basis"] += (f" {main.name} is used by a totem (UsedByProxy): whether a totem's Slam is one "
                                       f"\"you use\" is UNVERIFIED, counted as yours")
        else:
            notes.append({"label": label, "value": 0, "confidence": "MEDIUM",
                          "basis": (f"Triggered by Slams; {main.name} isn't a Slam: 0"
                                    f"{' (your other Slams: the row above)' if slams else ''}{ASTERISK}")})
    elif alloc["formative"] == "Sand of the Dunes":
        heavy, heavy_how = models.heavy_stun_rate(stats)
        dps = dunes_dps(heavy, hit, own, granted_pct("Sand of the Dunes", granted_level_of(build)))
        added += dps
        if heavy > 0 and own > 0:
            dn_hits = math.floor(DUNES_SECONDS / DUNES_EVERY)
            dn_pct = granted_pct("Sand of the Dunes", granted_level_of(build))
            build.dunes_disks = (heavy * dn_hits, dn_pct / own,
                                 f"Sand of the Dunes: a disk a Heavy Stun ({heavy:.3f}/s: {heavy_how}), {dn_hits} hits "
                                 f"each at {dn_pct:g}% / {own:.0f}% of the main's hit (LOW)")
        notes.append({"label": f"Sand of the Dunes{ASTERISK}", "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                      "basis": (f"a Sand Disk on each Heavy Stun ({heavy:.3f}/s: {heavy_how}; none: 0), hitting every "
                                f"0.15 s for 1.4 s (9 hits, the boss taken to stay in it), each {granted_pct('Sand of the Dunes', granted_level_of(build)):g}% (gem level {granted_level_of(build)}) against "
                                f"{main.name}'s {own:.0f}%{ASTERISK}"),
                      "play": f"Heavy Stun the boss: each Heavy Stun drops a Sand Disk under it{ASTERISK}"})
    else:
        notes.append({"label": f"Blood of the Arena{ASTERISK}", "value": 0, "confidence": "LOW",
                      "basis": ("20% of Physical Hit damage causes Blood Loss, leeched on a killing blow or when "
                                "consumed: Life recovery. Blood Loss is a tally, no damage by itself (KeywordPopups "
                                "BloodLoss; R104-6, checked: every blood_loss stat's users and poe2db's list): on a boss "
                                "alone 0; it pays only through Blood Hunt (Life Loss = 25% of Consumed Blood Loss) and "
                                "Rending Dash (50%), whose models read it (MECHR9: mechr1.arena_blood_loss), "
                                "Bloodhound's Mark (Heavy Stun buildup: models.hit_blood_loss_share, MECHR9) "
                                f"and Herald of Blood on kills{ASTERISK}")})
    # Traditions of Combat: Karui's added Physical from the Life Cost
    # (R10 NEWD5, an OVERCOUNT fixed) its line "Attacks gain added Physical damage equal to 15% of their Life Cost" is
    # in the build's sourceLines (after_call on tree 0_5, PoB's own node on 1_0), where the shared reader
    # (r10_mechb3.life_cost_physical, ledger model-r10-mechbc1-life-cost-physical, assumptions.py) already adds it to
    # the main Attack: this model added it a second time. A row only now.
    if alloc.get("tradition") == "Karui":
        cost = models.number(stats.get("LifeCost"))
        notes.append({"label": f"Karui Artefacts' added Physical{ASTERISK}", "value": f"+{0.15 * cost:,.1f}",
                      "confidence": "MEDIUM",
                      "basis": (f"15% of {main.name}'s Life Cost ({cost:,.0f}; none: 0): added by the shared Life Cost "
                                f"reader (model-r10-mechbc1-life-cost-physical), counted once{ASTERISK}")})
    # Lessons in War
    lesson = alloc.get("lessons")
    half = thrown_half(build) if lesson else None  # (U406)
    beside_mods, beside_names = follow_ups.beside(build, THROWN_HALVES)
    mods += beside_mods
    notes += follow_ups.beside_note(beside_names, ASTERISK)
    if half and not lessons_usable(held):
        mods += follow_ups.at_rate(main.name, 0.0, main.group)
    if lesson and not lessons_usable(held):
        notes.append({"label": f"{lesson}{ASTERISK}", "value": 0, "confidence": "MEDIUM-HIGH",
                      "basis": (f"its card requires 'Any non-Talisman Melee Martial Weapon' (GGG's 1.0.0 preview tree "
                                f"73854d1, node 635); Weapon 1 is {held[0] if held else 'empty'}: no throw, 0{ASTERISK}")})
        lesson = None
    if lesson:
        # (a throw at the main's attack time; RECHECK5B: as often as lesson_throws says, was one a 10 s)
        share = (throw_seconds(build, main, uses)  # (U435)
                 * lesson_throws(lesson, list(alloc.get("fan") or []), tags, uses, weapon_base_rate(build))
                 if uses > 0 and not half else 0.0)
        if share > 0:
            mods.append({**models.raw_mod("DPS", "MORE", -100 * share, main.name),
                         models.PLAYER_TIME_KEY: f"{lesson}'s throws"})
        for fan in alloc.get("fan") or []:
            element = FAN_ELEMENT.get(fan)
            if element:
                flat = THROWN_SHARE * weapon_adds(build, element)
                if flat > 0:
                    mods.append(models.line(f"Adds 1 to 1 {element} Damage to Attacks", flat, tag="MasterAtArms"))
                notes.append({"label": f"{fan}{ASTERISK}", "value": f"+{flat:,.1f} {element}", "confidence": "LOW",
                              "basis": (f"30% of the thrown weapon's {element} damage, the thrown weapon read as a copy "
                                        f"of Weapon 1 in another Weapon Set (its own Adds lines; none: 0){ASTERISK}")})
        if lesson == "Forge of the Molten One" and "Heat Mirage" in (alloc.get("fan") or []):
            label = f"Heat Mirage's Forged Mirages{ASTERISK}"
            if "strike" in tags:
                echoes = min(uses, 1 / REDBLADE_EVERY)
                from builder.search import missing10

                dps = echoes * hit * missing10.ECHO_SIZE  # (MISSING10 U152, an OVERCOUNT x2: it "Echoes" the Strike)
                added += dps
                if uses > 0:
                    missing10.add_echo(build, getattr(main, "group", None), main.name, echoes / uses)
                notes.append({"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                              "basis": (f"Redblade-Forged every 0.6 s within 3 m of the Molten Sphere (thrown every 10 s, "
                                        f"its duration), each consumed by a Strike whose Forged Mirage Echoes it: "
                                        f"{echoes:.2f} echoes a second at half the Strike's hit {hit:,.0f} (an Echo deals 50% "
                                        f"less: KeywordPopups Echo; at full damage: {2 * dps:,.0f}). The Flares' damage "
                                        f"isn't published: 0{ASTERISK}"),
                              "play": f"Throw Forge of the Molten One next to the boss every 10 s and Strike beside "
                                      f"it{ASTERISK}"})
            else:
                notes.append({"label": label, "value": 0, "confidence": "MEDIUM",
                              "basis": f"Echoes a Strike; {main.name} isn't a Strike: 0{ASTERISK}"})
        fans, base_rate = list(alloc.get("fan") or []), weapon_base_rate(build)
        if half:
            feed = thrown_feed(build, lesson, fans, half, base_rate)
            parts, rate_how = thrown_parts(lesson, fans, feed[2], feed[1], base_rate) if feed else ([], "nothing in the build sets it off")
            rate = half_rate(parts, half)
            parts = [(sub, r) for sub, r in parts if sub not in SAME_SKILL.get(half, (half,))]  # (the main's is PoB's own entry)
            mods += follow_ups.at_rate(main.name, rate, main.group)
            notes.append(half_note(main.name, lesson, half, feed, rate, rate_how))
        else:
            parts, rate_how = thrown_parts(lesson, fans, tags, uses, base_rate)
        notes += second_weapon_note(build, lesson)
        element = THROWN_ELEMENT[lesson]
        dual = dual_wielding(held)
        dps = phys_dps = 0.0
        lvl = granted_level_of(build)
        level_dps = {level: 0.0 for level in (1, 15, 20) if level != lvl}
        each = []
        for sub, rate in parts:
            if rate <= 0:
                continue
            pct = thrown_pct(sub, lvl)
            weapons = 2 * (1 - DUAL_LESS) if dual and sub in THROWN_DUAL else 1.0
            one, one_how = granted_weapon_hit(build, f"Thrown{sub.replace(' ', '')}", sub, pct, [element], element)
            phys, _ = granted_weapon_hit(build, f"Thrown{sub.replace(' ', '')}Physical", sub, pct, ["Physical"])
            dps += rate * one * weapons
            phys_dps += rate * phys * weapons
            for level in level_dps:  # (the hit scales with the Attack Damage %: PoB's grantedAttackHit mult)
                level_dps[level] += rate * one * weapons * thrown_pct(sub, level) / pct
            each.append(f"{sub} {rate:.2f}/s x {one:,.0f} at {pct:g}% (level {lvl}; {THROWN_L1[sub]:g}% at "
                        f"level 1)"
                        + (" x2 weapons at 30% less (dual wielding)" if weapons != 1.0 else "")
                        + (f" [{one_how}]" if one_how and not each else ""))
        added += dps
        rows = ", ".join(f"level {level} {value:,.0f}" for level, value in level_dps.items())
        rows += (f"; scored as {element} (the cards: 'Converts 100% of Physical damage to {element} damage' on each "
                 f"sub-hit, GGG tree 73854d1), row as Physical: {phys_dps:,.0f}")
        notes.append({"label": f"{lesson}'s own hits{ASTERISK}", "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                      "basis": (f"{rate_how}; " + ("; ".join(each) or "no sub-hit lands") + ". Each sub-hit's Attack "
                                f"Damage from the 1.0 game files (GrantedEffectStatSetsPerLevel, gem level {lvl}: "
                                f"PoB's granted-skill level from the character level; the game's is UNVERIFIED), "
                                f"rows {rows}; its throw every 10 s costs {main.name} {share:.1%} of the fight{ASTERISK}")})
    if alloc.get("manifold"):
        notes += manifold_notes(main.name)
    if alloc.get("manifold") and alloc.get("mastery") == "Determination" and mastery_applies("Determination", held):
        boosted = min(1.0, 1 / (VAMPIRIC_EVERY * uses)) if "strike" in tags and uses > 0 else 0.0
        if boosted > 0:
            mods.append(models.raw_mod("PhysicalDamage", "MORE", round(VAMPIRIC_MORE * boosted, 3), main.name,
                                       tag="MasterAtArms"))
        notes.append({"label": f"Determination: Vampiric Boost{ASTERISK}", "value": f"x{1 + 0.3 * boosted:.3f} Physical",
                      "confidence": "MEDIUM",
                      "basis": (f"one Strike every 6 s Vampirically Boosted: 30% more Physical Damage, 50% of it Leeched "
                                f"(poe2db's 1.0 keyword, R104-4); {main.name} {'a Strike' if 'strike' in tags else 'not a Strike: 0'}"
                                f" at {uses:.2f}/s: {boosted:.1%} of its uses. The Leech: recovery, not counted here; it "
                                f"counts as Empowered (feeds Empowered lines; not added here){ASTERISK}")})
    if alloc.get("manifold") and alloc.get("mastery") == "Malice" and mastery_applies("Malice", held):
        dps, how, per_hit = malice_impale(build, stats, "attack" in tags)
        added += dps
        notes.append({"label": f"Malice: Empowered Attacks Impale{ASTERISK}", "value": f"{dps:,.0f} DPS",
                      "confidence": "LOW",
                      "basis": (f"{how}. Rows: without an Empowering skill 0; one Impale per Empowered use (the old "
                                f"reading) {per_hit:,.0f} DPS (per hit: the 1.0 stat, RECHECK2; the 30% MEDIUM)"
                                f"{ASTERISK}"),
                      "play": (f"Feed Malice: use a Warcry (or another Empowering skill) before your attacks; each "
                               f"Empowered hit Impales and your next hit Extracts it. Without it 0; with it "
                               f"{dps:,.0f} DPS{ASTERISK}")})
    if alloc.get("manifold") and alloc.get("mastery"):
        mastery = alloc["mastery"]
        fits = mastery_applies(mastery, held)
        guess = " or ".join(MASTERY_WEAPONS.get(mastery, ()))
        notes.append({"label": f"Weapon Mastery: {mastery}{ASTERISK}", "value": "applied" if fits else 0,
                      "confidence": "LOW",
                      "basis": (f"one free mastery a Weapon Set, the one on {main.name}'s set; {mastery} read as the "
                                f"{guess} mastery (R102-52's best reading: the icons aren't legible, LOW); this build "
                                f"holds {', '.join(held) or 'no weapon'}: {'applied' if fits else 'NOT applied'}. Not "
                                f"modelled: Splash, the repeat chance (UNDERCOUNTs "
                                f"where they apply); the third Weapon Set and the 6 Weapon Set points: their own rows"
                                f"{ASTERISK}")})
        notes.append({"label": f"Weapon Mastery, any weapon (other reading){ASTERISK}", "value": "row only",
                      "confidence": "LOW",
                      "basis": (f"if a mastery isn't tied to a weapon, {mastery}'s lines "
                                f"({'; '.join(t for t, _ in MASTERY_LINES[mastery])}) would apply to any build: not "
                                f"taken (A67-58: the lower reading until the 1.0 data names each mastery's weapon)"
                                f"{ASTERISK}")})
    return mods, notes, added


def manifold_notes(main: str) -> list[dict]:
    """(R10 NEWS3, the manager 10 Dec 14:27, THE USER's find) Manifold Master's third Weapon Set and its 6 Weapon Set
    points: what they do for the main skill, and the gap PoB 0.5's two sets leave."""
    return [
        {"label": f"Manifold Master: a third Weapon Set (NOT calculated){ASTERISK}", "value": 0, "confidence": "HIGH",
         "basis": ("'Gain an additional Weapon Set': PoB 0.5 holds two Weapon Sets, so a third set's weapons, its "
                   "skills and its own passives can't be calculated: nothing from it is counted (an UNDERCOUNT for a "
                   f"build that would use one; {main} is scored on its own set). The third set's free Weapon Mastery is "
                   f"the same: only the main set's mastery reaches {main}. RE-CHECK with 1.0's PoB{ASTERISK}"),
         "play": ("Manifold Master gives you a third Weapon Set (and a free Weapon Mastery for it): the tool can't "
                  "calculate one yet (PoB 0.5 has two sets), so this build leaves it empty; you can fill it in game, "
                  f"e.g. a weapon for a utility skill, at no cost to {main}{ASTERISK}")},
        {"label": f"Manifold Master: {MANIFOLD_POINTS} Weapon Set Skill Points{ASTERISK}", "value": "x1.000",
         "confidence": "MEDIUM",
         "basis": (f"'{MANIFOLD_POINTS} Passive Skill Points become Weapon Set Skill Points', sent to PoB as it parses "
                   "it (PassivePointsToWeaponSetPoints: each set's allowance +6). A Weapon Set point is spent "
                   "separately in each set (a node in set 1 and another in set 2 cost one point; PoB Build.lua 1005-1047, "
                   "the same wording as the Witchhunter's 'Weapon Master'). So the points stay in the budget and 6 more "
                   f"of them can differ between sets: {main}'s set gets no extra point: x1.000. Rows: a skill used from "
                   "another set could take up to 6 more of that set's own nodes (not modelled: the search allocates no "
                   "per-set node, an UNDERCOUNT there); if instead the 6 points leave the main budget (the other "
                   "reading: poe2db's text doesn't say, UNVERIFIED), the main set still spends them as its own set-1 "
                   "nodes, except on keystones and jewel sockets (PoB never makes those set nodes): x1.000 unless "
                   f"the tree needs every point on those{ASTERISK}")},
    ]


# The choice round (Tree.ascendancy_round) ------------------------------------------------------------------------

def options(alloc: dict) -> list[dict]:
    """Every allocation one choice away from `alloc` within the 8 points."""
    out = []
    for f in FORMATIVE:
        out.append({**alloc, "formative": f})
    for t in (None, *TRADITIONS):
        out.append({**alloc, "tradition": t})
    for d in (None, *DEFENCES):
        out.append({**alloc, "defence": d})
    for lesson in (None, *LESSONS):
        out.append({**alloc, "lessons": lesson, "fan": []})
    if alloc.get("lessons"):
        for fan in LESSONS[alloc["lessons"]]:
            have = list(alloc.get("fan") or [])
            out.append({**alloc, "fan": [x for x in have if x != fan] if fan in have else have + [fan]})
    out.append({**alloc, "manifold": not alloc.get("manifold")})
    if not alloc.get("manifold"):
        # (R10 NEWS3, the manager 10 Dec 14:27) Manifold Master taken WITH each mastery: the main set's free mastery
        # applies only on its own weapon (mastery_applies), so taking the node with a leftover mastery of another
        # weapon scored 2 points for nothing, and the right one was a second change the ascent never reached
        out += [{**alloc, "manifold": True, "mastery": m} for m in MASTERIES if m != alloc.get("mastery")]
    if alloc.get("manifold"):
        for m in MASTERIES:
            out.append({**alloc, "mastery": m})
    return [o for o in out if points(o) <= POINTS and o != alloc]


def choose(tree: Any, passes: int = 3) -> bool:
    """Each choice scored on the build through resolve (its own skills and models), the best kept: steepest ascent
    from the current allocation (every option one change away, within the 8 points; the best taken; again, up to
    `passes` times). Once per main skill (a later round keeps it). Ties keep the current one. True when it changed."""
    build = tree.build
    if getattr(build, "virtual_ascendancy", None) != ASCENDANCY:  # (R10 NEWD5: on tree 1_0 the search's own round)
        return False
    main = (build.call("summary") or {}).get("mainSkill")
    if getattr(build, "maa_chosen_for", None) == main:
        return False
    from builder.search.tree import EPSILON

    start = deepcopy(allocation(build))

    def score(alloc: dict) -> float:
        build.maa_alloc = deepcopy(alloc)
        if tree.resolve is not None:
            tree.resolve()
        build.refresh()
        return build.score

    best, best_score = start, score(start)
    for _ in range(passes):
        scored = [(score(option), option) for option in options(best)]
        top = max(scored, key=lambda pair: pair[0], default=None)
        if top is None or top[0] <= best_score + EPSILON:
            break
        best_score, best = top
    score(best)
    build.maa_chosen_for = main
    return best != start


_register_own()


def _register_virtual_classes() -> None:
    """(R10 NEWS2, AUDIT69 A67-71) Each registered class's node presses (VIRTUAL_CLASSES' modules' granted_buttons:
    the Shadow's Bloodstalker, Assassin's Mark, Izaro's Prototype) on the one node-granted button list."""
    for name, _host, _ascendancies, _module in VIRTUAL_CLASSES:
        module = virtual_module(class_name=name)
        if callable(getattr(module, "granted_buttons", None)):
            register_buttons(module.granted_buttons)


_register_virtual_classes()


# The virtual state across a reload (R10 NEWS3, the manager 10 Dec 13:09 grant) ---------------------------------------

# What the tool, not PoB, holds about a 1.0 class / ascendancy / node PoB 0.5 lacks: PoB's XML has only the host class
# (a Mercenary / Monk with no ascendancy) and no virtual node, and before_call clears these on every loadXml. A build
# passed between pool tasks (inner.Search.state / load) or reloaded from its exported code (inner.reload_code,
# fresh_score) went on as the host class with no ascendancy: POE2T15140's Infiltrator search delivered "Monk / None"
# with no Infiltrator node. A module adding such a field adds its name here (a registration list).
VIRTUAL_FIELDS: list[str] = [
    "virtual_ascendancy", "class_ascendancy",  # (this file: the class read back; NEWD2's new_nodes' cheap check)
    "maa_alloc", "maa_chosen_for", "knight_alloc", "knight_chosen_for",  # (this file, knight.py)
    "shadow_alloc", "shadow_chosen_for",  # (shadow.py)
    "new_nodes", "new_nodes_chosen_for", "new_nodes_buttons",  # (new_nodes.py: virtual nodes on PoB's ascendancies)
]


def virtual_state(build: Any) -> dict:
    """The build's VIRTUAL_FIELDS that are set (deep copies), for put_virtual_state after a loadXml."""
    return {k: deepcopy(v) for k in VIRTUAL_FIELDS if (v := getattr(build, k, None)) is not None}


def put_virtual_state(build: Any, saved: dict | None) -> None:
    """Put virtual_state's values back (call it right after a loadXml of the same build's XML); None / {} is a no-op
    (a state saved before this hook, or a build with no virtual class)."""
    for k, v in (saved or {}).items():
        setattr(build, k, deepcopy(v))
