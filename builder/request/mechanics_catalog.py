"""(UI6; THE USER's note, 10 Dec, scratch/manager/UI_USER_NOTES_10DEC.md) The Mechanics box as a CURATED catalog.

Before: the box listed every gem tag and PoB skillType raw (233 names, 37 of them case twins, many internal flags).
Now: one entry per mechanic a player means, with a clear name, a group and the game's own definition (KeywordPopups)
as its tooltip. Each entry maps to the raw tags / skillTypes it means (case-folded). Require / Ban keep their meaning:
"the build uses / doesn't use a skill of this kind" = a gem carrying ANY of the entry's raw names.

A request may still name a raw tag or skillType (saved requests, the API): it loads as before (`tags_for`), and the
page shows the entry it belongs to (`entry_for_raw`), or the raw name with a note when it belongs to none.

Raw names NOT offered (`DROPPED`), each family with its evidence (CLAUDE.md: checked, not assumed). Dropping a name
here only hides it from the picker: a request naming it still works, nothing is zeroed or excluded by it.
Names this file doesn't know yet (new data) go to the 'Other (the game's own names)' group, never vanish
(`catalog()`; test_ui6 checks every raw name of the data is an entry's, a dropped one's or shown under Other).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache

GROUPS = ("Damage types", "Skill kinds", "Delivery", "Ailments & debuffs", "Minions & companions", "Totems",
          "Charges & resources", "Movement", "Stealth & Shades", "Weapons", "Shapeshifting", "Gem kinds",
          "Other (the game's own names)")

# (id, name, group, KeywordPopups Id or None, raw tags / skillTypes, case-folded when matched)
ENTRIES = (
    # Damage types
    ("physical", "Physical damage", "Damage types", "Physical", ("physical",)),
    ("fire", "Fire damage", "Damage types", "Fire", ("fire",)),
    ("cold", "Cold damage", "Damage types", "Cold", ("cold",)),
    ("lightning", "Lightning damage", "Damage types", "Lightning", ("lightning",)),
    ("chaos", "Chaos damage", "Damage types", "Chaos", ("chaos",)),
    ("dot", "Damage over time", "Damage types", None, ("DamageOverTime",)),
    # Skill kinds
    ("attack", "Attacks", "Skill kinds", "Attack", ("attack",)),
    ("spell", "Spells", "Skill kinds", "Spell", ("spell",)),
    ("melee", "Melee skills", "Skill kinds", "Melee", ("melee", "MeleeSingleTarget")),
    ("strike", "Strikes", "Skill kinds", "Strike", ("strike",)),
    ("slam", "Slams", "Skill kinds", "Slam", ("slam",)),
    ("ranged_attack", "Ranged attacks", "Skill kinds", None, ("RangedAttack",)),
    ("warcry", "Warcries", "Skill kinds", "Warcry", ("warcry",)),
    ("curse", "Curses", "Skill kinds", "Curse", ("curse", "AppliesCurse")),
    ("mark", "Marks", "Skill kinds", "Mark", ("mark",)),
    ("aura", "Auras", "Skill kinds", "Aura", ("aura",)),
    ("herald", "Heralds", "Skill kinds", "Herald", ("herald",)),
    ("banner", "Banners", "Skill kinds", "Banner", ("banner",)),
    ("buff", "Buffs", "Skill kinds", "Buff", ("buff",)),
    ("persistent", "Persistent skills (reserve Spirit)", "Skill kinds", "Persistent", ("persistent", "HasReservation")),
    ("channelling", "Channelling skills", "Skill kinds", "Channelling", ("channelling", "Channel")),
    ("sustained", "Sustained skills", "Skill kinds", "Sustained", ("sustained",)),
    ("invocation", "Invocations", "Skill kinds", "Invocation", ("invocation",)),
    ("meta", "Meta gems", "Skill kinds", "Meta", ("meta",)),
    ("energy", "Generates Energy (for meta gems)", "Skill kinds", "Energy", ("GeneratesEnergy",)),
    # (UI6; AUDIT74 A67-106) the 'trigger' gem tag is on both kinds (of its active gems 18 trigger others, 16 are
    # triggered): its own entry; 'Triggered' / 'InbuiltTrigger' (is triggered) and 'Triggers' (triggers others) apart
    ("trigger_tag", "Trigger skills (either kind)", "Skill kinds", "Trigger", ("trigger",)),
    ("triggered", "Triggered skills", "Skill kinds", "Trigger", ("Triggered", "InbuiltTrigger")),
    ("triggers", "Triggers other skills", "Skill kinds", "Trigger", ("Triggers",)),
    ("empowers", "Empowers the next skill", "Skill kinds", "Empowered", ("EmpowersOtherSkill", "ModifiesNextSkill")),
    ("conditional", "Conditional usage", "Skill kinds", "Conditional", ("conditional", "HasUsageCondition")),
    ("payoff", "Payoff skills", "Skill kinds", "Payoff", ("payoff",)),
    ("repeatable", "Repeating skills", "Skill kinds", "Repeat", ("repeatable",)),
    ("cooldown", "Cooldown skills", "Skill kinds", "CooldownRecovery", ("Cooldown", "DynamicCooldown")),
    ("cooldown_rate", "Affected by cooldown recovery", "Skill kinds", "CooldownRecovery", ("AffectedByCooldownRate",)),
    ("duration", "Duration skills", "Skill kinds", "DurationSkill", ("duration",)),
    ("instant", "Instant skills", "Skill kinds", None, ("Instant",)),
    ("limit", "Limited skills (a cap on instances)", "Skill kinds", "Limit", ("Limit",)),
    ("stages", "Stage-gaining skills", "Skill kinds", "GainsStages", ("stages", "GainsStages")),
    ("combo", "Combo", "Skill kinds", "Combo", ("ComboStacking",)),
    ("final_strike", "Final strike", "Skill kinds", "FinalStrike", ("PerformsFinalStrike",)),
    ("perfect_timing", "Perfect timing", "Skill kinds", "PerfectTiming", ("PerfectTiming",)),
    ("offering", "Offerings", "Skill kinds", "Offering", ("Offering",)),
    ("presence", "Affects Presence", "Skill kinds", "Presence", ("AffectsPresence",)),
    ("storm", "Storm skills", "Skill kinds", "Storm", ("storm",)),
    ("wind", "Wind skills", "Skill kinds", "Wind", ("wind",)),
    ("plant", "Plant skills", "Skill kinds", "Plant", ("plant", "Nature")),
    ("ancestral", "Ancestral boost", "Skill kinds", "AncestralBoost", ("SpecialAncestralBoost",)),
    ("block", "Active block", "Skill kinds", "Block", ("ActiveBlock", "active_blocking")),  # (UI14: 1.0's tag)
    ("parry", "Parry", "Skill kinds", "Parry", ("SkillConsumesParried", "AppliesParried")),
    ("guard", "Guard skills", "Skill kinds", "Guard", ("Guard",)),
    ("merging", "Merging bolts", "Skill kinds", "Merging", ("merging",)),
    ("corpses", "Uses corpses", "Skill kinds", "Corpse", ("TargetsDestructibleCorpses", "TargetsDestructibleRareCorpses")),
    # (UI14) 1.0's skill kinds
    ("bone", "Bone skills", "Skill kinds", "BoneSkill", ("bone",)),
    ("ready_stance", "Ready Stance skills", "Skill kinds", "ReadyStance", ("EntersReadiedStance", "ReadiedSkill")),
    ("link", "Link skills", "Skill kinds", "Link", ("link",)),
    ("coating", "Consumes weapon coatings", "Skill kinds", None, ("ConsumesCoating",)),
    ("slice", "Killing blows slice enemies", "Skill kinds", None, ("KillingBlowsSliceEnemies",)),
    ("aegis", "Aegis skills", "Skill kinds", None, ("Aegis",)),
    # Delivery
    ("area", "Area of effect", "Delivery", "AoESkill", ("area",)),
    ("area_spell", "Area spells", "Delivery", "AoESkill", ("AreaSpell",)),
    ("projectile", "Projectiles", "Delivery", "Projectile",
     ("projectile", "ProjectilesFromUser", "ProjectilesNotFromUser", "GroundTargetedProjectile", "ProjectileSpiral",
      "SingleMainProjectile")),
    ("chain", "Chaining skills", "Delivery", "Chain", ("chaining", "Chains")),
    ("nova", "Novas", "Delivery", "Nova", ("nova",)),
    ("orb", "Orbs", "Delivery", "Orb", ("orb",)),
    ("wall", "Walls", "Delivery", None, ("Wall",)),
    ("rain", "Rains", "Delivery", None, ("Rain",)),
    ("grenade", "Grenades", "Delivery", "Grenade", ("grenade",)),
    ("detonator", "Detonators", "Delivery", "Detonator", ("detonator",)),
    ("delayed", "Detonates after a delay", "Delivery", "DetonationTime", ("DetonatesAfterTime",)),
    ("hazard", "Hazards", "Delivery", "Hazard", ("hazard",)),
    ("remnant", "Remnants", "Delivery", "Remnant", ("remnant", "GeneratesRemnants")),
    ("ground", "Ground effects", "Delivery", None, ("CreatesGroundEffect",)),
    ("elemental_ground", "Elemental ground", "Delivery", "ElementalGround", ("InteractsWithElementalGround",)),
    ("fissure", "Fissures", "Delivery", "MoltenFissure", ("CreatesFissure",)),
    ("ice_crystal", "Ice crystals", "Delivery", "IceCrystals", ("IceCrystal",)),
    ("ground_rune", "Ground runes", "Delivery", None, ("CreatesGroundRune",)),
    ("seals", "Seals", "Delivery", None, ("HasSeals",)),
    ("traps", "Traps", "Delivery", "Trap", ("trap", "Trapped")),  # (UI14) 1.0's traps
    ("fragments", "Fragments", "Delivery", "Fragment", ("fragment", "IceFragment")),
    ("buried_blades", "Buried Blades", "Delivery", "BuriedBlade", ("BuriedBlade", "CreatesBuriedBlades")),
    ("sand_disks", "Sand Disks", "Delivery", None, ("CreatesSandDisk",)),
    ("gas_cloud", "Gas clouds", "Delivery", None, ("CreatesGasCloud",)),
    # Ailments & debuffs
    ("burning", "Burning", "Ailments & debuffs", "Burning", ("CausesBurning",)),
    ("consumes_bleeding", "Consumes Bleeding", "Ailments & debuffs", "Bleeding", ("SkillConsumesBleeding",)),
    ("consumes_ignite", "Consumes Ignite", "Ailments & debuffs", "Ignite", ("SkillConsumesIgnite",)),
    ("consumes_freeze", "Consumes Freeze", "Ailments & debuffs", "Freeze", ("SkillConsumesFreeze",)),
    ("consumes_shock", "Consumes Shock", "Ailments & debuffs", "Shock", ("SkillConsumesShock",)),
    ("armour_break", "Consumes fully broken Armour", "Ailments & debuffs", "ArmourBreak", ("ConsumesFullyBrokenArmour",)),
    ("decay", "Decay", "Ailments & debuffs", "Decay", ("AppliesDecay",)),  # (UI14) 1.0
    ("wind_blades", "Wind Blades", "Ailments & debuffs", "WindBlades", ("AppliesWindBlades",)),
    # Minions & companions
    ("minion", "Minions", "Minions & companions", "Minion", ("minion", "CreatesMinion")),
    ("skeletons", "Minions: Skeletons", "Minions & companions", None, ("CreatesSkeletonMinion",)),
    ("undead", "Minions: Undead", "Minions & companions", "Undead", ("CreatesUndeadMinion", "undead")),
    ("demons", "Minions: Demons", "Minions & companions", None, ("CreatesDemonMinion",)),
    ("stone_elementals", "Minions: Stone elementals", "Minions & companions", None,
     ("CanCreateStoneElementals",)),
    # (UI6; A67-106) 'command' = skills that command a minion; 'CommandableMinion' = minions that can be commanded
    ("command", "Minion commands", "Minions & companions", "Command", ("command", "CommandsMinions")),
    ("commandable", "Commandable minions", "Minions & companions", "Command", ("CommandableMinion",)),
    ("companion", "Companions", "Minions & companions", "Companion", ("companion", "CreatesCompanion")),
    ("pack", "Companion packs", "Minions & companions", "PackCompanion", ("CreatesPackCompanion", "pack")),  # (UI14)
    # Totems
    ("totem", "Totems", "Totems", "Totem", ("totem", "SummonsTotem", "SummonsAttackTotem")),
    ("ballista", "Ballista totems", "Totems", "Ballista", ("TotemsAreBallistae",)),
    # Charges & resources
    ("consumes_charges", "Consumes charges", "Charges & resources", "Charges", ("ConsumesCharges", "RequiresCharges")),
    ("generates_charges", "Generates charges", "Charges & resources", "Charges", ("GeneratesCharges",)),
    ("endurance", "Consumes Endurance charges", "Charges & resources", "Charges", ("SkillConsumesEnduranceChargesOnUse",)),
    ("frenzy", "Consumes Frenzy charges", "Charges & resources", "Charges", ("SkillConsumesFrenzyChargesOnUse",)),
    ("power", "Consumes Power charges", "Charges & resources", "Charges", ("SkillConsumesPowerChargesOnUse",)),
    ("rage", "Consumes Rage", "Charges & resources", "Rage", ("ConsumesRage",)),
    ("infusion", "Elemental infusions", "Charges & resources", "ElementalInfusion", ("GeneratesInfusion",)),
    ("consumes_infusion", "Consumes infusions", "Charges & resources", "ElementalInfusion", ("ConsumesInfusion",)),  # (UI14)
    ("glory", "Glory skills", "Charges & resources", "Glory", ("CanGainGlory",)),
    # Movement
    ("travel", "Travel skills", "Movement", "Travel", ("travel",)),
    ("movement", "Movement skills", "Movement", None, ("Movement",)),
    ("jumping", "Leaps", "Movement", None, ("Jumping",)),
    ("dodge", "Dodge roll replacements", "Movement", None, ("DodgeReplacement",)),
    # (UI14) 1.0's Stealth and Shades
    ("grants_stealth", "Grants Stealth", "Stealth & Shades", "Stealth", ("GrantsStealth",)),
    ("keeps_stealth", "Doesn't break Stealth", "Stealth & Shades", "Stealth", ("DoesNotBreakStealth",)),
    ("stealth_cooldown", "Cooldown recovers in Stealth", "Stealth & Shades", "Stealth", ("TicksCooldownInStealth",)),
    ("shades", "Creates Shades", "Stealth & Shades", "Shade", ("CreatesShades",)),
    # Weapons
    ("bow", "Bow skills", "Weapons", "Bow", ("Bow",)),
    ("crossbow", "Crossbow ammunition", "Weapons", "Ammunition", ("ammunition", "CrossbowAmmoSkill", "CrossbowSkill")),
    ("spear", "Spear skills", "Weapons", "Spear", ("Spear",)),
    ("shield", "Shield skills", "Weapons", "Shield", ("RequiresShield", "RequiresBuckler", "ShieldSkill")),  # (RECHECK2: 1.0's type)
    ("dual_wield", "Dual wielding only", "Weapons", "DualWield", ("DualWieldOnly",)),
    ("palm", "Palm skills (unarmed)", "Weapons", "UnarmedAttack", ("Palm",)),
    ("non_weapon", "Attacks without a weapon's damage", "Weapons", None, ("NonWeaponAttack",)),
    ("sword", "Sword skills", "Weapons", "Sword", ("sword",)),  # (UI14) 1.0
    ("both_hands", "Uses both hands", "Weapons", None, ("RequiresBothHands",)),
    # Shapeshifting
    ("shapeshift", "Shapeshifting", "Shapeshifting", "Shapeshift", ("shapeshift",)),
    ("bear", "Bear form", "Shapeshifting", "Bear", ("bear",)),
    ("wolf", "Werewolf form", "Shapeshifting", "Werewolf", ("wolf",)),
    ("wyvern", "Wyvern form", "Shapeshifting", "Wyvern", ("wyvern",)),
    # Gem kinds
    ("lineage", "Lineage supports", "Gem kinds", "LineageSupports", ("lineage",)),
    ("strength", "Strength gems", "Gem kinds", "Strength", ("strength",)),
    ("dexterity", "Dexterity gems", "Gem kinds", "Dexterity", ("dexterity",)),
    ("intelligence", "Intelligence gems", "Gem kinds", "Intelligence", ("intelligence",)),
)

# Raw names NOT offered, by family, with the evidence (checked 10 Dec, UI6: PoB-PoE2's skill data,
# vendor/PathOfBuilding-PoE2/src/Data/Skills/*.lua; the counts are the data's gems carrying each).
DROPPED = {
    "support-compatibility flags (what a SUPPORT may do to the skill, not what the skill does)": (
        ("Barrageable", "Cascadable", "Multicastable", "Totemable", "Trappable", "Mineable", "Triggerable",
         "Unleashable", "Invokable", "MirageArcherCanUse", "CanBecomeArrowRain", "MinionsCanExplode",
         "UsableWhileMoving", "UsableWhileMounted", "UsableWhileShapeshifted", "ProjectileNumber", "ProjectileSpeed"),
        "PoB's supports name them in requireSkillTypes (e.g. act_str.lua 534 'SkillType.Attack, SkillType.Totemable', "
        "sup_int.lua 8420 'SkillType.Unleashable, SkillType.Spell'): a skill carrying 'Totemable' can be put on a totem, "
        "it isn't a totem skill (Totems are the 'Totems' entry)."),
    "negative flags (a support's effect does NOT apply)": (
        ("CannotChain", "CannotConsumeCharges", "CannotCreateJaggedGround", "CannotSpiritStrike", "CannotTerrainChain",
         "NoDualWield", "ProjectilesNumberModifiersNotApplied", "RemnantCannotBeShared"),
        "Each says what the skill can't take (PoB: excludeSkillTypes on supports); requiring one would mean 'a skill "
        "that can't chain', not a mechanic."),
    "client / input / display flags": (
        ("GamepadDeflectable", "GamepadDoNotChannelSkillAtLocation", "GamepadDoNotForceSkillAtLocation",
         "ToggleSpawnedObjectTargetable_DefaultOff", "ToggleSpawnedObjectTargetable_DefaultOn", "CanCancelActions",
         "InstantNoRepeatWhenHeld", "InstantShiftAttackForLeftMouse", "PersistentShowsCastTime", "AttackInPlace",
         "AttackInPlaceIsDefault"),
        "Controller targeting, toggles, input handling and the tooltip's cast-time display: they change how the skill "
        "is aimed or shown, not what it does (PoB's Modules / Classes read none of them: grep, 10 Dec)."),
    "calculation flags": (
        ("UseGlobalStats", "DegenOnlySpellDamage", "FixedCastTime", "IndeterminateEmpowermentAmount",
         "ManualCooldownConsumption", "MultipleReservation", "ReserveInAllSets", "NoAttackOrCastTime",
         "MinionsAreUndamagable", "ProjectileNoCollision", "IsBlasphemy"),
        "How PoB or the game computes the skill (global stats, fixed times, reservation bookkeeping, one gem's own "
        "marker: PoB's calcs read only MultipleReservation, IsBlasphemy (CalcDefence) and MinionsAreUndamagable "
        "(CalcPerform), as bookkeeping): the mechanic they belong to is its own entry (Curses for Blasphemy, "
        "Persistent skills, Minions)."),
    "1.0 engine flags (UI14, 16 Dec)": (
        ("ChannelSkillCanRequeue", "NotUsedByDuplicants", "IsTempestBell"),
        "Declared in the 1.0 overlay's Data/Global.lua skill types; PoB's Modules and Classes read none of them (checked: "
        "grep of vendor/PathOfBuilding-PoE2/src/Modules and src/Classes, 16 Dec). ChannelSkillCanRequeue (Parry, "
        "Redirection): a held channel queues again, input handling; NotUsedByDuplicants (Parry, Raise Shield, Arcane Parry, "
        "Kinetic Overload): Duplicity's Shades don't copy the skill; IsTempestBell: Tempest Bell's own marker, as "
        "IsBlasphemy. The mechanics they touch have their own entries (Active block, Parry, Creates Shades)."),
    "on every gem of a kind": (
        ("grants_active_skill", "support", "Damage"),
        "'grants_active_skill' is on every skill gem (451) and 'support' on every support (568): requiring one is "
        "always met, banning one bans every gem of the kind. 'Damage' is PoB's support-matching class for 'deals "
        "damage' (168 requireSkillTypes lines in Data/Skills name it)."),
}
# Not sure what they mean for a player (OngoingSkill, ObjectDurability, ReservesManually, TotemCastsAlone,
# UnlimitedTotems, CanHaveMultipleOngoingSkillInstances, Necrotic, ...): NOT dropped, shown under 'Other'.

_MARKUP = re.compile(r"\[([^\]|]+)\|([^\]]+)\]|\[([^\]]+)\]")


def _plain(text: str) -> str:
    """KeywordPopups markup to plain text: [Id|Shown] -> Shown, [Word] -> Word."""
    return _MARKUP.sub(lambda m: m.group(2) or m.group(3), text or "").replace("\r\n", "\n").strip()


@lru_cache(maxsize=4)
def _popups(game_dir: str) -> dict[str, dict]:
    try:
        rows = json.loads(open(f"{game_dir}/tables/KeywordPopups.json", encoding="utf-8").read())
    except OSError:
        return {}
    return {r["Id"]: {"term": r.get("Term") or r["Id"], "definition": _plain(r.get("Definition") or "")} for r in rows}


def _by_raw() -> dict[str, str]:
    return {raw.lower(): e[0] for e in ENTRIES for raw in e[4]}


def dropped_names() -> dict[str, str]:
    """raw name (lower) -> its family, for the names not offered."""
    return {n.lower(): fam for fam, (names, _) in DROPPED.items() for n in names}


def entry(name: str):
    """The entry whose DISPLAY name is `name` (case-insensitive), or None. (UI6; AUDIT74 A67-106) Never by id: a raw
    tag that happens to equal an id ('trigger', 'command', 'area', ...) keeps its own meaning (tags_for); no display
    name equals a raw name of the data (test_ui6)."""
    key = (name or "").strip().lower()
    for e in ENTRIES:
        if key == e[1].lower():
            return e
    return None


def entry_by_id(eid: str):
    return next((e for e in ENTRIES if e[0] == eid), None)


def entry_for_raw(raw: str):
    """The entry a raw tag / skillType belongs to, or None (dropped or unknown)."""
    eid = _by_raw().get((raw or "").strip().lower())
    return entry_by_id(eid) if eid else None


def tags_for(name: str) -> set[str]:
    """The raw names (lower-case) a request's mechanic means: an entry's raw names, or the raw name itself."""
    e = entry(name)
    if e:
        return {raw.lower() for raw in e[4]}
    return {(name or "").strip().lower()}


def carries(tags_lower: set[str], name: str) -> bool:
    """Whether a gem (its tags + skillTypes, lower-case) carries the mechanic `name` (an entry or a raw name)."""
    return bool(tags_lower & tags_for(name))


def raw_names(data) -> dict[str, str]:
    """Every raw tag / skillType of the data (lower -> as written; tags before skillTypes)."""
    out: dict[str, str] = {}
    for g in data.gems:
        for t in list(g["tags"]) + list(g["skillTypes"]):
            out.setdefault(t.lower(), t)
    return out


# (UI8; UIBREAK1 F23, THE USER's "no tooltips" note) entries the game's KeywordPopups don't define: one plain line of
# this tool's own wording, what the entry's tag picks out (read from the gems that carry it, 10 Dec data); the page
# adds a few of those gems as examples, from the data in use, so the examples follow new data
DESCRIPTIONS = {
    "dot": "Skills that deal damage over time: damage each second while the effect lasts, not as a hit.",
    "ranged_attack": "Attacks made from range: bow and crossbow shots, thrown spears, grenades.",
    "instant": "Skills that happen at once, without a use time.",
    "wall": "Skills that raise a wall.",
    "rain": "Skills that bring arrows, strikes or growths down onto an area from above.",
    "ground": "Skills that leave an effect on the ground for a while (burning, chilled or consecrated ground and the like).",
    "ground_rune": "Skills that place a rune on the ground.",
    "seals": "Skills that gather seals over time and spend them when used.",
    "skeletons": "Skills that summon Skeleton minions.",
    "undead": "Skills that create Undead minions (Skeletons, Spectres).",
    "demons": "Skills that summon Demon minions.",
    "stone_elementals": "Skills that can create Stone Elementals.",
    "movement": "Skills that move the character.",
    "jumping": "Skills in which the character leaps.",
    "dodge": "Skills that take the place of the dodge roll.",
    "non_weapon": "Attacks whose damage doesn't come from the weapon in hand.",
    # (UI14) 1.0 skill types the game's KeywordPopups don't define
    "coating": "Skills that use up a coating applied to your weapon.",
    "slice": "Skills whose killing blows slice the enemy apart.",
    "aegis": "Skills the game marks as Aegis skills (a protective ward).",
    "sand_disks": "Skills that create Sand Disks.",
    "gas_cloud": "Skills that create a cloud of gas.",
    "both_hands": "Skills the game marks as needing both hands.",
}


def game_dir(data) -> str | None:
    """The newest exported game files beside the PoB data (data/game-<build>/tables/KeywordPopups.json), or None (a
    hosted copy without them: the entries carry no tooltip)."""
    root = getattr(data, "dir", None)
    if root is None:
        return None
    found = sorted((p for p in root.parent.glob("game-*") if (p / "tables" / "KeywordPopups.json").exists()),
                   key=lambda p: p.name)
    return str(found[-1]).replace("\\", "/") if found else None


def catalog(data, game_dir: str | None = None) -> dict:
    """The page's catalog: groups, entries (id, name, group, tooltip, raw names, gem count) and the raw names of the
    data no entry or dropped family covers (shown under 'Other'), plus the dropped families with their evidence."""
    raws = raw_names(data)
    counts: dict[str, int] = {}
    for g in data.gems:
        for t in {t.lower() for t in list(g["tags"]) + list(g["skillTypes"])}:
            counts[t] = counts.get(t, 0) + 1
    pop = _popups(game_dir) if game_dir else {}
    entries = []
    for eid, name, group, kp, rs in ENTRIES:
        mine = [r for r in rs if r.lower() in raws]
        twins = [raws[r.lower()] for r in raws if r in {x.lower() for x in rs}]
        gems = sum(1 for g in data.gems if {t.lower() for t in g["tags"] + g["skillTypes"]} & {r.lower() for r in rs})
        if not mine:
            continue  # (no gem of this data carries it: nothing to require or ban)
        p = pop.get(kp) if kp else None
        entry = {"id": eid, "name": name, "group": group, "raw": sorted(set(mine) | set(twins)), "gems": gems,
                 "tooltip": p["definition"] if p else "", "term": p["term"] if p else ""}
        if not p and eid in DESCRIPTIONS:
            wanted = {r.lower() for r in rs}
            some = sorted(g["name"] for g in data.gems if {t.lower() for t in g["tags"] + g["skillTypes"]} & wanted)[:3]
            entry["tooltip"] = DESCRIPTIONS[eid] + (f" For example {', '.join(some)}." if some else "")
            entry["note"] = "this tool's wording: the game has no definition for it"
        entries.append(entry)
    known = set(_by_raw()) | set(dropped_names())
    other = sorted((raws[r] for r in raws if r not in known), key=str.lower)
    for raw in other:
        entries.append({"id": f"raw:{raw}", "name": raw, "group": GROUPS[-1], "raw": [raw], "gems": counts.get(raw.lower(), 0),
                        "tooltip": "", "term": "", "note": "a game tag / PoB skill type this catalog doesn't name yet"})
    return {
        "groups": [g for g in GROUPS if any(e["group"] == g for e in entries)],
        "entries": entries,
        "dropped": [{"family": fam, "names": list(names), "evidence": ev}
                    for fam, (names, ev) in DROPPED.items()],
        "raw_to_entry": {raws[r]: eid for r, eid in _by_raw().items() if r in raws},
    }
