"""(MISSING13, U270; AUDIT113's A67-683, an OVERCOUNT) Where a skill that is no gem comes from, and the last check that every
skill a delivered build uses has such a source.

The search offered 22 skills as gems that no uncut gem can be cut into: an item, a weapon, a rare's suffix or a passive gives
them (checked: game 27643583's live.json, every offered gem without a gem source, scratch/missing13/out/ctx270.py; its
SkillGems rows have CraftingLevel 0). The Ice Shot request came back as a Crushing Earth build with a bow, though only the
Druidic Staff and Ervig's Cane give that skill. builder/pob/data10.is_cut_gem now takes them all off the gem offer; this module
holds the sources Context.granted_by had no entry for, so that each stays choosable through its source (THE USER, 14 Dec:
"every granted skill must be choosable").

1. DEFAULT_ATTACKS: a weapon's own attack. The game's CharacterMeleeSkills names the skill for each pair of hands (Sword Slash
   for one- and two-handed Swords, Shrapnel Trap for every Trap tool, ...); Path of Building's CharacterMeleeSkills.lua is the
   same table, and it adds the attack itself ("Default Attack"). Its weapon types here are this tool's item types.
2. TALISMAN_BASICS: "Talismans ... grants a basic Attack for that form. You can change the Talisman's form at any time"
   (poe2db's Talismans page, 26 Dec 2026); the game's CharacterShapeShiftBasicSkills: form 1 Maul, 2 Shred, 4 Rend. So any
   Talisman gives all three. Path of Building has no such rule (checked: its table gives a Talisman the unarmed Punch only),
   so they stay skill groups of their own, usable with a Talisman in hand (their weapon type), at quality 0 (the bridge's
   gemInstance: there is no gem to put quality on). Not freed: the skill slot such a group takes (an UNDERCOUNT of one slot).
3. ITEM_OPTIONS: a passive that "Grants Item: X", where X's own skill is the source (ItemInherentSkills: Maligaro's Perfection,
   an IncursionArm, has Maligaro's Extraction). Path of Building skips the line; the bridge reads it as the skill's grant.
4. suffix_rows: a skill that only a rare's Bloodforged suffix triggers (bloodforged.py: Blood Nova on a Belt, Toxic Pustules on
   a Dagger or Bow, ...). A request that requires one gets a rare with that suffix in a slot that can hold it (suffix_slots;
   Gear.hold_suffixes keeps it there). The open search doesn't build round one: each is triggered, and no Bloodvial has a price.
   Buried Blade's row names no base (SpawnWeight has no tag), so how it reaches an item is not known (UNVERIFIED): not
   offered, and a request for it is told so.
"""
from __future__ import annotations

from typing import Any

from builder.search import bloodforged

DEFAULT_ATTACKS: dict[str, tuple[str, ...]] = {
    "Sword Slash": ("One Hand Sword", "Two Hand Sword"),
    "Axe Slash": ("One Hand Axe", "Two Hand Axe"),
    "Mace Strike": ("One Hand Mace", "Two Hand Mace"),
    "Claw Stab": ("Claw",),
    "Dagger Stab": ("Dagger",),
    "Flail Strike": ("Flail",),
    "Spear Stab": ("Spear",),
    "Spear Throw": ("Spear",),
    "Bow Shot": ("Bow",),
    "Crossbow Shot": ("Crossbow",),
    "Quarterstaff Strike": ("Staff",),  # (the Warstaff sub-type: skeletons.main_hands pairs an Attack's "Staff" with it)
    "Shrapnel Trap": ("TrapTool",),
}
TALISMAN_BASICS = {"Maul": "Bear", "Shred": "Wolf", "Rend": "Wyvern"}
ITEM_OPTIONS = {"Maligaro's Perfection": "Maligaro's Extraction"}
GRANTS_ITEM = "Grants Item: "
LABEL = "A skill nothing in the build gives"
MOD = "mod"  # Context.granted_by's kind for a rare's suffix; the source is its row's id

# Skills whose one source names no base (SpawnWeight without a tag): what a request for one is told
NO_KNOWN_BASE = {"Buried Blade": "comes from a rare's Bloodforged suffix, and the game's data names no item that can roll it, so "
                                 "the search can't put it on a build"}


def on() -> bool:
    from builder import rules10

    return rules10.on()


# (item type, slots) in the order a suffix is placed; the weapon slots go by the setup's own hands
ARMOUR_SLOTS = (("Belt", ("Belt",)), ("Amulet", ("Amulet",)), ("Ring", ("Ring 1", "Ring 2")), ("Boots", ("Boots",)),
                ("Gloves", ("Gloves",)), ("Helmet", ("Helmet",)), ("Body Armour", ("Body Armour",)))


def suffix_rows() -> dict[str, dict]:
    """{skill: the Bloodforged row that triggers or grants it}, the rows a base can roll (bloodforged.pool's rule)."""
    out: dict[str, dict] = {}
    if bloodforged.enabled():
        for row in bloodforged.rows():
            for gem in row["pob_gems"] if row["tags"] else ():
                out.setdefault(gem, row)
    return out


def row_of(row_id: str) -> dict | None:
    return next((r for r in bloodforged.rows() if r["id"] == row_id), None)


def add_sources(ctx: Any, grants: dict[str, list[tuple[str, str, str | None]]]) -> None:
    """(Context.granted_by) The sources above that no "Grants Skill:" line of a base, unique or passive names."""
    types = {b["type"] for b in ctx.data.bases if not b.get("hidden")}
    for skill, kinds in DEFAULT_ATTACKS.items():
        rows = grants.setdefault(skill, []) if skill in ctx.all_gems else []
        for at, kind in enumerate(k for k in kinds if k in types):
            if not any(k in ("base", "bases") and t == kind for k, t, _ in rows):
                rows.insert(at, ("base", kind, None))  # (every base of the type; before the uniques, as a base's own line is)
    for node in ctx.data.tree["nodes"]:
        for line in node.get("stats") or []:
            skill = ITEM_OPTIONS.get(line[len(GRANTS_ITEM):].strip()) if line.startswith(GRANTS_ITEM) else None
            if skill and ("passive", node["name"], node.get("ascendancy")) not in grants.get(skill, []):
                grants.setdefault(skill, []).append(("passive", node["name"], node.get("ascendancy")))
    for skill, row in suffix_rows().items():
        if skill in ctx.all_gems and skill not in ctx.gems and not grants.get(skill):  # (no other way to get it)
            grants[skill] = [(MOD, row["id"], None)]
    for skill in [s for s, rows in grants.items() if not rows]:
        del grants[skill]


def names(game: Any) -> set[str]:
    """(web.app.granted_skill_names) Every skill the sources above give, for the request form's list."""
    options = {line[len(GRANTS_ITEM):].strip() for node in game.tree["nodes"] for line in node.get("stats") or []
               if line.startswith(GRANTS_ITEM)}
    return {*DEFAULT_ATTACKS, *TALISMAN_BASICS, *suffix_rows(), *(s for item, s in ITEM_OPTIONS.items() if item in options)}


def suffix_grant(ctx: Any, skill: str) -> dict | None:
    """The suffix row that gives `skill` when nothing else does (Context.granted_by's "mod" entry), else None."""
    source = next((s for kind, s, _ in ctx.granted_by.get(skill, []) if kind == MOD), None)
    return row_of(source) if source else None


def suffix_types(ctx: Any, row: dict) -> set[str]:
    """The item types with a base this suffix can roll on."""
    from builder.search.rares import pool_tags

    cache = ctx.__dict__.setdefault("_suffix_types", {})
    if row["id"] not in cache:
        cache[row["id"]] = {b["type"] for b in ctx.data.bases if not b.get("hidden") and pool_tags(b) & set(row["tags"])}
    return cache[row["id"]]


def wanted_rows(ctx: Any, skeleton: Any) -> list[tuple[str, dict]]:
    """(skill, suffix row) for the setup's main skill and each required skill that only a suffix gives."""
    main = skeleton.main_skill if str(getattr(skeleton, "granted_by", None) or "").startswith(MOD + ":") else None
    named = [n for n in dict.fromkeys([main, *ctx.request.require.skills]) if n and n not in ctx.gems]
    return [(n, row) for n in named if (row := suffix_grant(ctx, n)) is not None]


def suffix_slots(ctx: Any, skeleton: Any) -> dict[str, dict] | None:
    """{slot: the suffix row its rare must carry} for the setup, one Bloodforged suffix an item ("An item may only have a
    single Bloodmark"), or None when its items can't hold them all."""
    wanted = wanted_rows(ctx, skeleton)
    if not wanted:
        return {}
    slots = [(slot, kind) for kind, names_ in ARMOUR_SLOTS for slot in names_]
    slots += [("Weapon 1", skeleton.weapon), ("Weapon 2", skeleton.offhand)]

    def place(at: int, taken: dict[str, dict]) -> dict[str, dict] | None:
        if at == len(wanted):
            return taken
        row = wanted[at][1]
        types = suffix_types(ctx, row)
        for slot, kind in slots:
            if slot not in taken and kind in types and (found := place(at + 1, {**taken, slot: row})) is not None:
                return found
        return None

    return place(0, {})


def carries(raw: str | None, row: dict) -> bool:
    """Whether an item's text carries the suffix (its stand-in "Grants Skill" line, else its own line)."""
    lines = bloodforged.lines(row)
    return bool(raw) and lines[-1] in raw


def describe(ctx: Any, skill: str) -> str:
    """What gives `skill`, in plain words ("a Druidic Staff, Ervig's Cane")."""
    if skill in TALISMAN_BASICS:
        return f"any Talisman, in {TALISMAN_BASICS[skill]} form"
    out: list[str] = []
    for kind, source, ascendancy in ctx.granted_by.get(skill, []):
        if kind == "bases":
            out += [f"a {name}" for name in ctx.granting_bases(skill, source)]
        elif kind == "base":
            out.append(f"any {source}")
        elif kind == MOD:
            row = row_of(source) or {}
            out.append(f"a rare with the Bloodforged suffix \"{(row.get('lines') or [skill])[-1]}\"")
        elif kind == "passive":
            out.append(f"the passive {source}" + (f" ({ascendancy})" if ascendancy else ""))
        else:
            out.append(source)
    return ", ".join(dict.fromkeys(out)) or "nothing a new character can get"


# The last check --------------------------------------------------------------------------------


def not_gems(groups: list[dict]) -> dict[str, str]:
    """{skill: what our game data says gives it} of the skills in these groups' gems that no gem gives (data10.no_gem)."""
    from builder.pob import data10

    if not on():
        return {}
    found = {}
    for group in groups:
        for gem in group.get("gems") or []:
            name = gem.get("name")
            if name and name not in found and (why := data10.no_gem(name)):
                found[name] = why
    return found


def weapon_set(slot: str | None) -> int | None:
    """The weapon set (1 or 2) a slot belongs to; None: worn with both."""
    return {"Weapon 1": 1, "Weapon 2": 1, "Weapon 1 Swap": 2, "Weapon 2 Swap": 2}.get(slot or "")


def sourceless(groups: list[dict], items: list[dict], gems: dict[str, dict] | None = None) -> list[dict]:
    """(THE USER 30 Nov: a granted skill is held once, from its item, and takes no gem) The groups of the build's own (not an
    item's or a passive's: "fromItem") that are switched on and hold a skill no gem gives and nothing in the build gives either:
    rows {index, skill, why, worn, idle}.

    What the build has shows in Path of Building's own groups: it adds a bare group for each skill a worn item or a taken passive
    grants. One group of the build's own may stand for each of those (GEM59, assumptions.granted_twins: exported codes write a
    granted skill as a group with its supports, beside the bare one, which the fold switches off; without this, every result of a
    build whose Herald of Chayula comes from Herald of the Dreamer read as one with no source). Not a copy inside another
    gem's sockets, though (Dominate in Blasphemy, three results of 14 Dec): what isn't a gem can't be socketed. `worn`: such a
    pair where both copies count in Full DPS, so the skill counts twice. A Talisman's basic attacks need a Talisman in either
    weapon set. `items`: the build's items, each with "type".

    A weapon in the OTHER weapon set gives its skill too (THE USER, 26 Dec: Crushing Earth from a Druidic Staff beside a bow is played
    with a set each; using it swaps by itself, RESEARCH88 R88-3): Path of Building adds a group for the items of both sets. Not a
    lasting one (Persistent: an aura, a minion that stays), though: it is off while you hold the other set (0.5.5: "Fixed a bug which
    would allow Auras and Support Gems from an inactive Weapon Set to still apply to the player"; R88-3, HIGH). `idle`: such a row;
    the set in use is the main group's. `gems`: every skill's data by name (Context.all_gems), for its types."""
    from builder.pob import data10

    holds = lambda name: bool((data10.live_entry(name) or {}).get("meta"))  # noqa: E731  (a meta gem: others go in its sockets)
    main = next((g for g in groups if g.get("main")), None)
    in_use = None if main is None else 2 if main.get("set1", True) is False else 1
    lasting = lambda gem: "Persistent" in (gem.get("skillTypes") or ((gems or {}).get(gem.get("name")) or {}).get("skillTypes") or ())  # noqa: E731
    given: dict[str, list[bool]] = {}  # skill -> for each group a source brings: does it count in Full DPS?
    idle: set[str] = set()
    for group in groups:
        away = in_use is not None and weapon_set(group.get("slot")) not in (None, in_use)
        for gem in (group.get("gems") or []) if group.get("fromItem") else []:
            if away and lasting(gem):
                idle.add(gem.get("name"))
                continue
            given.setdefault(gem.get("name"), []).append(group.get("enabled") is not False and bool(group.get("fullDPS")))
    talisman = any(item.get("type") == "Talisman" for item in items)
    own = [g for g in groups if not g.get("fromItem") and g.get("enabled") is not False]
    why = not_gems(own)
    rows = []
    for at, group in enumerate(own):
        for gem in group.get("gems") or []:
            name = gem.get("name")
            if name in TALISMAN_BASICS and talisman or name not in why or gem.get("enabled") is False:
                continue
            socketed = not holds(name) and any(holds(g.get("name")) for g in group["gems"] if g is not gem and not g.get("support"))
            paired = bool(given.get(name)) and not socketed
            twice = given[name].pop() and bool(group.get("fullDPS")) if paired else False
            if not paired or twice:
                rows.append({"index": group.get("index", at + 1), "skill": name, "why": why[name], "worn": twice,
                             "idle": not twice and name in idle})
    return rows


OTHER_SET = ("whose weapon is in the other weapon set: a lasting skill (an aura, a minion that stays) works only while you hold the "
             "weapon that gives it")


def refusal(ctx: Any | None, rows: list[dict]) -> str:
    """Why a build with these rows (sourceless) isn't delivered, in plain words."""
    said, other = [], []
    for skill in dict.fromkeys(row["skill"] for row in rows):
        row = next(r for r in rows if r["skill"] == skill)
        if row.get("idle"):
            other.append(f"{skill}, {OTHER_SET}")
        else:
            said.append(f"{skill} twice, once as a gem beside its item's own" if row["worn"] else
                        f"{skill}, which comes only from {describe(ctx, skill) if ctx is not None else row['why']}")
    whole = ["the build uses " + "; ".join(said) + ": no gem gives it and nothing in the build does, in either weapon set"] if said else []
    whole += ["the build counts " + "; ".join(other)] if other else []
    return "; and ".join(whole) + ", so no player can have this build"
