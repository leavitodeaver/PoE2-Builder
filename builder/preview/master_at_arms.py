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
Point costs (LOW: the travel nodes' text and the links aren't shown; R102-52's layout): Formative Years 1 (next to the
start), Traditions of Combat 2, Defensive Styles 2, Lessons in War 2 + 1 for each of its 4 nodes, Manifold Master 2,
the masteries free; 8 points in all (tree.ASCENDANCY_POINTS).
"""

from __future__ import annotations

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
COST = {"formative": 1, "tradition": 2, "defence": 2, "lessons": 2, "fan": 1, "manifold": 2}

# Each line: (text, parsed by PoB). Parsed: POE2T15027's parseLines (OK); the rest are modelled here or read as text.
TRADITION_LINES = {
    "Vaal": [("10% chance to Aggravate Bleeding on targets you Hit with Attacks", False),
             ("Weapons have 30% reduced Attribute Requirements", False),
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
                  ("Weapons have 20% reduced Attribute Requirements", False),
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
# (AUDIT68 A67-58, an OVERCOUNT before: the mastery applied whatever the weapon) each mastery's weapon, R102-52's best
# reading from the themes and flavour (research/master-at-arms-nodes-1-0.md 'Which weapon each mastery belongs to': the
# icons aren't legible; LOW, RE-CHECK at 1.0): a mastery applies only when the main skill's set holds one of these
# (matched on the item type's words, so a Crossbow isn't a Bow and a Quarterstaff isn't a Staff)
MASTERY_WEAPONS = {"Pinpoint": ("crossbow",), "Ruin": ("mace",), "Conviction": ("spear",), "Malice": ("dagger", "claw"),
                   "Consideration": ("staff", "sceptre"), "Bombardment": ("bow",), "Determination": ("sword",)}


def held_weapons(build: Any) -> list[str]:
    """The main skill's set's weapon types (Weapon 1 / Weapon 2; the tool's builds use one set)."""
    from builder.preview.weapon_rule import held_types

    return held_types(build)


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


def lines_of(alloc: dict, held: list[str] | None = None) -> list[tuple[str, str, bool]]:
    """(node, line, parsed by PoB) for every allocated line. `held` (the main skill's weapon types, A67-58): the Weapon
    Mastery's lines only when it matches them (mastery_applies); None lists them all (no gate: a listing)."""
    out = [(alloc["formative"], t, p) for t, p in FORMATIVE_LINES.get(alloc.get("formative") or "", [])]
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


def is_master(build: Any) -> bool:
    return getattr(build, "virtual_ascendancy", None) == ASCENDANCY


def allocation(build: Any) -> dict:
    alloc = getattr(build, "maa_alloc", None)
    if not alloc:
        alloc = build.maa_alloc = default_allocation()
    return alloc


# The model ------------------------------------------------------------------------------------------------------

def _tags(build: Any, name: str) -> set[str]:
    gem = (getattr(getattr(build, "ctx", None), "gems", None) or {}).get(name) or {}
    tags = gem.get("tags") or []
    return {t.lower() for t in (tags if isinstance(tags, list) else tags.keys())}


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
        row = build.call("grantedAttackHit", id=skill_id, name=name, mult=pct / 100, crit=weapon.get("crit") or 5,
                         damage=as_element(weapon["damage"], element), types=list(types or []))
    except Exception as error:
        return 0.0, f"not scored ({type(error).__name__})"
    hit = models.number(row.get("AverageDamage"))
    if hit <= 0:
        return 0.0, f"PoB scored no hit ({row.get('reason') or 'no reason given'})"
    as_type = f", its Physical dealt as {element}" if element and element != "Physical" else ""
    return hit, (f"Weapon 1's own damage ({weapon.get('type') or 'weapon'}){as_type} at {pct:g}% with the build's global "
                 f"modifiers, none of the main skill's supports (PoB's grantedAttackHit)")


# (RESEARCH104 R104-1..3, LOW, RE-CHECK at 1.0) the thrown skills' own hits (Flare, Molten Eruption, Ice Burst, Icy Slam,
# Brinerot Arc) print no damage anywhere: best judgment ~55% Attack Damage a hit (the tree's other triggered attacks:
# Sand of the Dunes L15 47%, Blades of the Blackguard L13 66%), rows 0 / 47 / 66%; each on Weapon 1's damage (the thrown
# weapon read as a copy of it, LOW). Their rates from the cards (R102-52 / R104):
THROWN_PCT, THROWN_ROWS = 55.0, (0.0, 47.0, 66.0)
SPHERE_DURABILITY, TEMPEST_DURABILITY, CONDUIT_DURABILITY = 6, 10, 10  # (Slams take 1 / 2 / -, Projectiles - / 1 / ?)
ARC_EVERY = 0.15  # "at most one Brinerot Arc every 0.15 seconds"
# (AUDIT69 A67-77; scored as Physical before: the build's elemental modifiers missed) each Lessons in War skill's own
# hits in its element (checked: the official cards, research/master-at-arms-nodes-1-0.md: Forge of the Molten One is
# tagged Fire ("a fiery flare", "an eruption of lava"), Tempest of the Snowy Peaks Cold ("bursts of ice", Icy Slam),
# Conduit of the Stormy Seas Lightning ("deadly Brinerot Arcs", "lightning bolts"); poe2db: no 1.0 page for any of them
# (R104: the 18 page names 404); 1.0.0: no line). The sub-hits' own tabs aren't shown, so how much of each hit is
# converted is UNVERIFIED: best judgment all of Weapon 1's Physical dealt as the element (LOW, RE-CHECK at 1.0), the
# Physical reading a row.
THROWN_ELEMENT = {"Forge of the Molten One": "Fire", "Tempest of the Snowy Peaks": "Cold",
                  "Conduit of the Stormy Seas": "Lightning"}
VAMPIRIC_EVERY, VAMPIRIC_MORE = 6.0, 30.0  # (R104-4: "Vampirically Boosted ... 30% more Physical Damage", once / 6 s)


def thrown_hits(lesson: str, fans: list[str], tags: set[str], uses: float) -> tuple[float, str]:
    """(hits on the boss a second, how) of the chosen Lessons in War skill's own hits from the main skill's uses (`tags`:
    its gem tags): a Sphere / Tempest / Conduit thrown every 10 s (its duration), the boss taken within its reach."""
    life = SPHERE_SECONDS
    if lesson == "Forge of the Molten One":
        flares = min(uses, 1 / REDBLADE_EVERY) if "strike" in tags else 0.0
        eruptions = min(uses, SPHERE_DURABILITY / life) if "slam" in tags else 0.0
        return flares + eruptions, (f"Flares: a Strike consuming Redblade-Forged (one every 0.6 s within 3 m) "
                                    f"{flares:.2f}/s; Molten Eruptions: a Slam each, 6 a Sphere (its durability) "
                                    f"{eruptions:.2f}/s")
    if lesson == "Tempest of the Snowy Peaks":
        tempests, durability = (3, 6) if "Myriad Flurry" in fans else (1, TEMPEST_DURABILITY)
        bursts = min(uses, tempests * durability / 2 / life) if "slam" in tags else 0.0
        slams = 0.0
        if "Avalanche" in fans and "projectile" in tags and "Myriad Flurry" not in fans:
            slams = min(uses / durability, tempests / life)  # (a Tempest destroyed by Projectiles: 1 each)
        elif "Avalanche" in fans and "projectile" in tags:
            slams = min(uses / durability, tempests / life)
        return bursts + slams, (f"{tempests} Tempest(s) of {durability} durability: Ice Bursts from Slams (2 each) "
                                f"{bursts:.2f}/s; Avalanche's Icy Slams (4 m: the boss inside) {slams:.2f}/s. Not "
                                f"counted: the Tempest's copied Projectiles (a row: UNDERCOUNT)")
    if lesson == "Conduit of the Stormy Seas":
        through = uses if "projectile" in tags else 0.0
        if "Lightning Strikes" in fans and "strike" in tags:
            through += uses
        arcs = min(through, 1 / ARC_EVERY, CONDUIT_DURABILITY * (2 if "Deadly Current" in fans else 1) / life)
        return arcs, (f"Brinerot Arcs: Projectiles through the Conduit"
                      + (" and Strikes within it (Lightning Strikes)" if "Lightning Strikes" in fans else "")
                      + f", at most one every 0.15 s and 10 a Conduit (each Arc taken to cost 1 durability, LOW): "
                        f"{arcs:.2f}/s; chains: no second target on a lone boss")
    return 0.0, ""


def malice_impale(build: Any, stats: dict, attack: bool) -> tuple[float, str, float]:
    """(added DPS, how, the row with an Impale per Empowered HIT) of Malice's "Hits with Empowered Attacks Impale" (R104-5,
    HIGH rules / MEDIUM 30%): each Empowered use of the main skill Impales (30% of its Physical hit stored, x the build's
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
    per_hit_row = min(emp * max(per_hit, 1.0), max(0.0, uses - emp) * max(per_hit, 1.0)) * stored * blast
    return dps, (f"{emp_how}; {extracted:.3f} Impales Extracted a second (each Empowered use Impales once; the next "
                 f"non-Empowered use Extracts it), each {stored:,.0f} Physical (30% x{effect:.2f} effect of the hit's "
                 f"{phys:,.0f} Physical, the boss's mitigation in, as impale_model)"
                 + (f"; x{blast:.2f}: the Extraction explodes on the Poisoned boss ({poisoned_how})" if blast > 1 else "")
                 ), per_hit_row


def blackguard_dps(slams: float, hit: float, own_pct: float, slam_radius: float, boss_radius: float) -> tuple[float, float]:
    """(added DPS, blades on the boss a slam): a Blade per 2.5 m^2 of the slam's area up to 5, each erupting 1 m (66%);
    those within 1 m + the boss's radius of the boss, spread evenly over the slam's area, hit it (LOW)."""
    if own_pct <= 0 or slams <= 0 or hit <= 0:
        return 0.0, 0.0
    area = math.pi * max(slam_radius, 0.5) ** 2
    blades = min(BLACKGUARD_MAX, max(1.0, area / BLACKGUARD_AREA_EACH))
    reach = math.pi * (BLACKGUARD_RADIUS + max(0.0, boss_radius)) ** 2
    on_boss = blades * min(1.0, reach / area)
    triggers = min(slams, 1 / BLACKGUARD_COOLDOWN)  # (0.5 s a Trigger, 5 stored: 2 a second sustained)
    return triggers * on_boss * hit * BLACKGUARD_PCT / own_pct, on_boss


def dunes_dps(heavy: float, hit: float, own_pct: float) -> float:
    """A Sand Disk on each Heavy Stun, hitting every 0.15 s for 1.4 s (9 hits; the boss taken to stay in it, LOW)."""
    if own_pct <= 0:
        return 0.0
    return max(0.0, heavy) * math.floor(DUNES_SECONDS / DUNES_EVERY) * max(0.0, hit) * DUNES_PCT / own_pct


def maa_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) of the build's Master at Arms allocation (none for any other build)."""
    from builder.search import bosses, models

    if main is None or not is_master(build):
        return [], [], 0.0
    alloc = allocation(build)
    mods: list[dict] = []
    notes: list[dict] = []
    added = 0.0
    held = held_weapons(build)
    for node, text, parsed in lines_of(alloc, held):
        if parsed:
            mods.append(models.line(text, 1.0, tag="MasterAtArms"))
        elif m := WEAPON_REQUIREMENT.match(text):  # (R10 NEWS3: PoB can't parse it; its own weapon multiplier)
            mods.append(models.raw_mod("GlobalWeaponAttributeRequirements", "INC", -float(m.group(1)),
                                       tag="MasterAtArms"))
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
             + f"; {points(alloc)} of {POINTS} points)")
    notes.append({"label": f"{ASCENDANCY}{ASTERISK}", "value": "allocated", "confidence": CONFIDENCE,
                  "basis": (f"{taken}. A Duelist is scored as a Mercenary (the same start, 1.0.0 line 827) with these "
                            f"nodes applied by the tool: the lines PoB parses as passives, the others read by the "
                            f"tool's models or below; RE-CHECK at the 11 Dec data{ASTERISK}")})
    # Formative Years
    if alloc["formative"] == "Blades of the Blackguard":
        label = f"Blades of the Blackguard{ASTERISK}"
        if "slam" in tags:
            radius = models.number(stats.get("AreaOfEffectRadius")) / 10
            dps, on_boss = blackguard_dps(uses, hit, own, radius, boss_radius)
            added += dps
            notes.append({"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                          "basis": (f"each {main.name} use ({uses:.2f}/s; a Trigger every 0.5 s at most) erupts a Blade per "
                                    f"2.5 m^2 of its {radius:.1f} m area (up to 5), {on_boss:.2f} of them within 1 m of the "
                                    f"{boss_radius:g} m boss, each {BLACKGUARD_PCT:g}% against {main.name}'s {own:.0f}%. Not "
                                    f"counted: their Chain Lightning when charged by Lightning beams{ASTERISK}"),
                          "play": f"Slam the boss: Blades of the Blackguard erupt around it{ASTERISK}"})
        else:
            notes.append({"label": label, "value": 0, "confidence": "MEDIUM",
                          "basis": f"Triggered by Slams; {main.name} isn't a Slam: 0 (a side Slam's not counted){ASTERISK}"})
    elif alloc["formative"] == "Sand of the Dunes":
        heavy, heavy_how = models.heavy_stun_rate(stats)
        dps = dunes_dps(heavy, hit, own)
        added += dps
        notes.append({"label": f"Sand of the Dunes{ASTERISK}", "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                      "basis": (f"a Sand Disk on each Heavy Stun ({heavy:.3f}/s: {heavy_how}; none: 0), hitting every "
                                f"0.15 s for 1.4 s (9 hits, the boss taken to stay in it), each {DUNES_PCT:g}% against "
                                f"{main.name}'s {own:.0f}%{ASTERISK}"),
                      "play": f"Heavy Stun the boss: each Heavy Stun drops a Sand Disk under it{ASTERISK}"})
    else:
        notes.append({"label": f"Blood of the Arena{ASTERISK}", "value": 0, "confidence": "LOW",
                      "basis": ("20% of Physical Hit damage causes Blood Loss, leeched on a killing blow or when "
                                "consumed: Life recovery. Blood Loss is a tally, no damage by itself (KeywordPopups "
                                "BloodLoss; R104-6, checked: every blood_loss stat's users and poe2db's list): on a boss "
                                "alone 0; it pays only through Blood Hunt (Life Loss = 25% of Consumed Blood Loss) or "
                                "Bloodhound's Mark (Heavy Stun buildup), which their own models read, and Herald of Blood "
                                f"on kills{ASTERISK}")})
    # Traditions of Combat: Karui's added Physical from the Life Cost
    if alloc.get("tradition") == "Karui":
        cost = models.number(stats.get("LifeCost"))
        if cost > 0:
            mods.append(models.line("Adds 1 to 1 Physical Damage to Attacks", 0.15 * cost, skill=main.name,
                                    tag="MasterAtArms"))
        notes.append({"label": f"Karui Artefacts' added Physical{ASTERISK}", "value": f"+{0.15 * cost:,.1f}",
                      "confidence": "MEDIUM",
                      "basis": f"15% of {main.name}'s Life Cost ({cost:,.0f}; none: 0){ASTERISK}"})
    # Lessons in War
    lesson = alloc.get("lessons")
    if lesson:
        share = (1 / uses) / SPHERE_SECONDS if uses > 0 else 0.0  # (a throw a 10 s sphere, at the main's attack time)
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
                dps = echoes * hit
                added += dps
                notes.append({"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                              "basis": (f"Redblade-Forged every 0.6 s within 3 m of the Molten Sphere (thrown every 10 s, "
                                        f"its duration), each consumed by a Strike whose Forged Mirage Echoes it: "
                                        f"{echoes:.2f} echoes a second at the Strike's hit {hit:,.0f} (an Echo taken at "
                                        f"full damage, LOW: unpublished; row at half: {dps / 2:,.0f}). The Flares' damage "
                                        f"isn't published: 0{ASTERISK}"),
                              "play": f"Throw Forge of the Molten One next to the boss every 10 s and Strike beside "
                                      f"it{ASTERISK}"})
            else:
                notes.append({"label": label, "value": 0, "confidence": "MEDIUM",
                              "basis": f"Echoes a Strike; {main.name} isn't a Strike: 0{ASTERISK}"})
        rate, rate_how = thrown_hits(lesson, list(alloc.get("fan") or []), tags, uses)
        element = THROWN_ELEMENT[lesson]
        one, one_how = granted_weapon_hit(build, f"Thrown{lesson.split()[0]}", lesson, THROWN_PCT, [element],
                                          element) if rate > 0 else (0.0, "")
        phys, _ = granted_weapon_hit(build, f"Thrown{lesson.split()[0]}Physical", lesson, THROWN_PCT,
                                     ["Physical"]) if rate > 0 else (0.0, "")
        dps = rate * one
        added += dps
        rows = ", ".join(f"{pct:g}%: {dps * pct / THROWN_PCT:,.0f}" for pct in THROWN_ROWS)
        rows += (f"; scored as {element} (the card tags the skill {element}; the share converted UNVERIFIED, best "
                 f"judgment all, A67-77), row as Physical: {rate * phys:,.0f}")
        notes.append({"label": f"{lesson}'s own hits{ASTERISK}", "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                      "basis": (f"{rate_how}; each hit {one:,.0f} ({one_how or 'none'}) at {THROWN_PCT:g}% Attack Damage, "
                                f"BEST JUDGMENT (no source prints it: R104-1..3; RE-CHECK at 1.0), rows {rows}; its throw "
                                f"every 10 s costs {main.name} {share:.1%} of the fight{ASTERISK}")})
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
                      "basis": (f"{how}. Rows: without an Empowering skill 0; an Impale on every hit of an Empowered "
                                f"use {per_hit:,.0f} DPS (R104-5's rules HIGH, the 30% MEDIUM; RE-CHECK at 1.0)"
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
    if not is_master(build):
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
