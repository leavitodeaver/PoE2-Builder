"""SQUIRE2 (U144; THE USER 24 Dec: "I don't know if the pob code will show how his squire is geared (something we need in our
version)"): the items your SQUIRE wears, in a request.

Summon Squire has gear of his own, given in the Skills Panel: six slots, a weapon, a shield, helmet, body armour, gloves and
boots (RESEARCH119 V2: the 1.0 panel seen, HIGH), "Can only use Non-Talisman Melee Martial Weapons" (his gem's own line).
Path of Building has no place for them, so a build code never holds them (SQUIRE1: a real Squire build's code read 0 damage).
(FIX1, U311: THE SECOND WEAPON) His other hand takes a weapon as yours does: a one-handed one beside a one-handed one, and with
Giant's Blood on an item of HIS OWN (Treefingers) two-handed axes, maces and swords in both hands (seen in game, 30 Dec 2026).

An item of the user's own carries `wearer`: "me" (default) or "squire". The Squire's go to CompiledRequest.squire_owned, apart
from `owned`, whose readers all go by YOUR slots; the search puts them on him at no cost (builder/search/squire_gear.py)."""
from __future__ import annotations

import xml.etree.ElementTree as ET

ME, SQUIRE = "me", "squire"
SLOTS = ("Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots")
SHIELD_SLOT = "Weapon 2"  # his other hand: a shield, or a second weapon (FIX1, U311)
TWO_HANDED = frozenset({"Two Hand Axe", "Two Hand Mace", "Two Hand Sword", "Staff"})
GIANTS_BLOOD, GIANTS = "Giant's Blood", TWO_HANDED - {"Staff"}  # (the keystone's own words: Axes, Maces and Swords)
GEM, SKILL_ID = "Summon Squire", "SquireCompanionPlayer"
MISSING = ("Your Squire's gear is missing, so this number is too low: a Path of Building code can't hold what he wears. Paste "
           "his items under \"Your own items\" and choose \"worn by: my Squire\".")


def weapon_kind(kind: str | None, sub_type: str | None) -> str | None:
    """The weapon class a Squire may wield, or None: a non-Talisman melee martial weapon (PoB's "Staff" is a caster's staff
    unless its sub type is Warstaff, the game's Quarterstaff)."""
    from builder.search.models import SQUIRE_WEAPONS

    if kind == "Staff" and sub_type != "Warstaff":
        return None
    return kind if kind in SQUIRE_WEAPONS else None


def slot_of(kind: str, sub_type: str | None) -> str | None:
    """The Squire's slot an item class goes in, or None."""
    if weapon_kind(kind, sub_type):
        return "Weapon 1"
    if kind == "Shield":
        return SHIELD_SLOT
    return kind if kind in SLOTS else None


def slots_of(kind: str, sub_type: str | None) -> list[str]:
    """Every slot of his an item class may go in: a weapon in either hand, but a Spear and a Quarterstaff in his main hand alone
    (PoB's ItemsTab 2718-2721, the rule of your own hands)."""
    slot = slot_of(kind, sub_type)
    return [] if slot is None else [slot, SHIELD_SLOT] if slot == "Weapon 1" and kind not in ("Spear", "Staff") else [slot]


def hands_clash(main: str | None, other: str, giants: bool) -> str | None:
    """Why a weapon or shield of class `other` can't stand in his other hand beside `main`; None where it can. `giants`: an item
    of his own gives Giant's Blood."""
    if main == "Staff":
        return "a Quarterstaff takes both hands"
    two = [k for k in (main, other) if k in TWO_HANDED]
    if two and not giants:
        return (f"a two-handed {two[0]} takes both hands" + (
            f" unless {GIANTS_BLOOD} is on an item of his own (Treefingers)" if two[0] in GIANTS else ""))
    return None


def refuse(kind: str, sub_type: str | None) -> str:
    """Why a Squire can't wear an item of this class."""
    if kind in ("Amulet", "Belt", "Ring", "Flask", "Charm"):
        return f"a Squire has no {kind} slot (he wears a weapon, a shield, a helmet, body armour, gloves and boots)"
    name = "caster staff" if kind == "Staff" else kind
    return f"a Squire can't use a {name} (only melee martial weapons, no Talismans, or a Shield)"


def in_code(code: str | None) -> bool:
    """Whether a build code's active skill set has an enabled Summon Squire with a skill of his beside it. False for no code
    or one that can't be read here (a share link is fetched later)."""
    if not code:
        return False
    try:
        from builder.pob import codes

        return in_xml(codes.decode(code.strip()))
    except Exception:  # noqa: BLE001 (a code that doesn't decode is told elsewhere)
        return False


def in_xml(xml: str) -> bool:
    skills = ET.fromstring(xml).find("Skills")
    if skills is None:
        return False
    sets = skills.findall("SkillSet")
    chosen = [s for s in sets if s.get("id") == skills.get("activeSkillSet")] or sets[:1] or [skills]
    for group in chosen[0].iter("Skill"):
        gems = [g for g in group.iter("Gem") if g.get("enabled", "true") != "false"]
        his = [g for g in gems if g.get("nameSpec") == GEM or g.get("skillId") == SKILL_ID]
        others = [g for g in gems if g not in his and "Support" not in (g.get("gemId") or "") + (g.get("skillId") or "")]
        if group.get("enabled", "true") != "false" and his and others:
            return True
    return False


def in_request(request) -> bool:
    """Whether a request holds a Squire: an item he wears, a build code with him, or his gem or the notable that grants it
    (Esteemed Mentor) among what is asked for. The page shows his boxes then."""
    if given(request) or in_code(request.seed_code):
        return True
    asked = request.model_dump_json(include={"require", "main_skill", "main_skills", "skill_supports", "slot_picks"})
    return GEM in asked or "Esteemed Mentor" in asked


def given(request) -> bool:
    """Whether the request says what the Squire wears (his items pasted, or the ones an earlier result gave him)."""
    return (any(i.wearer == SQUIRE for i in request.owned_items)
            or bool(request.origin is not None and request.origin.squire_items))


def compile_items(request, data, issues: list, filters) -> list:
    """The Squire's pasted items read (OwnedRead), each problem an error naming why, as constraints.owned_items does for
    yours. Also the warning for a pasted Squire build whose gear nobody gave."""
    from builder.request.constraints import Issue
    from builder.request.owned import read_item
    from builder.search.rares import active_lines

    reads: list = []
    for n, item in enumerate(request.owned_items):
        if item.wearer != SQUIRE:
            continue
        where = f"owned_items.{n}"
        read = read_item(item.text, data, item.slot, taken=[r.slot for r in reads], wearer=SQUIRE)
        label = f"your Squire's {read.name or 'item'}"
        if read.error:
            issues.append(Issue("error", where, f"{label}: {read.error}."))
            continue
        problems = []
        if read.unique and read.name in filters.forbidden_uniques:
            problems.append("it's a banned unique")
        if any(r.slot == read.slot for r in reads):
            problems.append(f"another of his items already takes {read.slot}")
        if problems:
            issues.append(Issue("error", where, f"{label} ({read.slot}): " + "; ".join(problems) + "."))
            continue
        if read.level > request.level - 1:
            issues.append(Issue("warning", where, f"{label} needs level {read.level}, and a Squire is one level lower than you "
                                                  f"({request.level - 1}); it is used as pasted."))
        issues.extend(Issue("warning", where, f"{label} ({read.slot}): {remark}") for remark in read.remarks)
        reads.append(read)
    main = next((r for r in reads if r.slot == "Weapon 1"), None)
    shield = next((r for r in reads if r.slot == SHIELD_SLOT), None)
    giants = any(line.strip().lower() == GIANTS_BLOOD.lower() or "wield two-handed axes" in line.lower()
                 for r in reads for line in active_lines(r.text))
    if shield and (clash := hands_clash(main.type if main else None, shield.type, giants)):
        issues.append(Issue("error", "owned_items", f"your Squire can't hold {shield.name}"
                                                    + (f" beside {main.name}" if main else "") + f": {clash}."))
        reads.remove(shield)
    if not reads and not given(request) and in_code(request.seed_code):
        issues.append(Issue("warning", "rules.squire_gear", MISSING))  # (the page shows "rules." warnings by itself)
    return reads
