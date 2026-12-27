"""Skeletons (PLAN.md §5.1): ascendancy + main skill + weapon archetype. Every combination the
request allows is enumerated; nothing is fixed by accident. Illegal combinations are dropped at
the source with a reason, so an empty list explains itself.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, replace

from builder.data.rules import OFF_HAND_ITEMS, rules as game_rules
from builder.preview import weapon_rule
from builder.request.constraints import main_skill as facts_main_skill, meta_socketed, presses
from builder.request.schema import Offhand, WeaponSwap
from builder.search import djinn_main, models, required_items
from builder.search.context import Context
from builder.search import afford  # (ITEMS30)
from builder.search import granted_sources  # (U270: where a skill that is no gem comes from)

# Weapons a spell or minion caster might hold: (item type, sub-type; "" = plain caster staff)
CASTER_WEAPONS = [("Wand", None), ("Sceptre", None), ("Staff", "")]
MELEE_FALLBACK = ["One Hand Mace", "Two Hand Mace", "Spear", "Staff"]
# (SEARCHB7; COV52's group A, the manager's 09:50 23 Nov) CASTER_WEAPONS is where the open search looks, not a game rule:
# of the 218 current non-attack gems with no PoB weaponTypes, 215 have ActiveSkills.WeaponRequirements None (Frostbolt and
# Supporting Fire among them; game 26650308, through GrantedEffects.ActiveSkill; tests/test_searchb7_weapon_rule.py
# rescans it). So a request that names a weapon type can hold such a skill on it. These three DO carry a requirement PoB's
# gem data doesn't list, and keep the old rule.
WEAPON_BOUND_NO_TYPES = frozenset({"Fortifying Cry", "Magma Barrier", "The Stars Answer"})
# (SEARCHB10; the manager, 26 Nov 01:33: "YES, but cheaply") A minion skill (CreatesMinion; no Attack, no PoB weaponTypes)
# also gets these main hands in the open search when POE2_SEARCH_MINION_MACES is "1" (OFF by default; read at call time).
# Why: two mace uniques carry "+N to Level of all Minion Skills" (Trenchtimbre, One Hand Mace; Chober Chaber, Two Hand
# Mace), and two of the four example builds with minion mains hold Chober Chaber beside a Sceptre under Giant's Blood
# (probe POE2T8449, real PoB, minion DPS: b06 Supporting Fire 5.19M with it vs 3.19M with a plain Leaden Greathammer in
# its place, x1.62; b17 Tamed Companion 16.0M vs 8.89M, x1.80); the open search offered them CASTER_WEAPONS only. The
# Sceptre beside a Two Hand Mace still needs Giant's Blood and POE2_SEARCH_GIANTS_BLOOD naming it (passive_offhand_archetypes).
MINION_MACES_SWITCH = "POE2_SEARCH_MINION_MACES"
MINION_MACES = [("One Hand Mace", None), ("Two Hand Mace", None)]


class NoMainSkill(RuntimeError):
    """(SEARCHB48; the manager, 22 Dec 20:18: "a setup whose main skill doesn't exist must never be tried, finished or
    delivered") The skill a setup is built around comes from an item or a passive, and isn't there once the setup is made
    (Search.adopt_granted_skill). The screen leaves such a setup out, a trial of it ends there (Run._record says why).
    Before, a side skill took the main's place: POE2T37277 delivered "Malice (from Font of Power)" with neither."""


@dataclass(frozen=True)
class Skeleton:
    class_name: str
    ascendancy: str
    main_skill: str
    weapon: str | None  # main-hand item type; None = unarmed
    weapon_sub: str | None  # "Warstaff" for quarterstaves, "" for caster staves, None = any
    offhand: str | None  # the off hand's item class: Shield, Focus, Quiver, Sceptre, One Hand Mace, ... or None
    # "passive:<name>", "unique:<name>", "base:<item type>" (every base of the type grants it: Spear Throw) or
    # "bases:<item type>" (some bases of it do: a Withered Wand's Chaos Bolt; that slot keeps to them) for skills only
    # those grant, or "mod:<row id>" (a rare's suffix does: granted_sources, U270)
    granted_by: str | None = None
    # Weapon set 2 (weapon swap): its main hand, sub-type and off hand, like the fields above
    swap: bool = False
    swap_weapon: str | None = None
    swap_sub: str | None = None
    swap_offhand: str | None = None
    seeded: bool = False  # starts from the request's PoB code (the seed) instead of from scratch
    # (SEARCH38, the manager 23 Nov 20:12) points an imported character holds past the budget, kept up to 2 in all:
    # R53-3 / R54-7's Martyr of the First Edict and Olroth's Boon
    import_points: int = 0
    # A passive the off hand needs (game_rules.yaml off_hand.passive_exceptions: Instruments of Power lets a Staff
    # hold a Focus); the search allocates it (inner.Search.setup)
    requires_passive: str | None = None
    # (SEARCHD3, A42-7) a unique that gives the off-hand pair instead of the banned passive (The Bringer of Rain for Giant's
    # Blood: the same line); the search wears it as a required unique (inner.Search.setup / setup_seed)
    requires_unique: str | None = None

    @property
    def label(self) -> str:
        kind, _, name = (self.granted_by or "").partition(":")
        source = " (from a rare's suffix)" if kind == granted_sources.MOD else f" (from any {name})" if kind == "base" else f" (from a {name} that grants it)" if kind == "bases"             else f" (from {name})" if self.granted_by else ""
        hands = _hands(self.weapon, self.weapon_sub, self.offhand)
        if self.requires_passive:
            hands += f" (with {self.requires_passive})"
        if self.requires_unique:
            hands += f" (with {self.requires_unique})"
        label = f"{self.ascendancy} · {self.main_skill}{source} · {hands}"
        if self.swap:
            label += f" · swap: {_hands(self.swap_weapon, self.swap_sub, self.swap_offhand)}"
        return label + (" · from your PoB code" if self.seeded else "")

    def as_dict(self) -> dict:
        return asdict(self)


def _hands(weapon: str | None, sub: str | None, offhand: str | None) -> str:
    name = "Quarterstaff" if sub == "Warstaff" else (weapon or "unarmed")
    return name + (f" + {offhand}" if offhand else "")


def is_button(gem: dict) -> bool:
    return presses(gem)


def offhand_weapon_types(ctx: Context, weapon: str | None) -> list[str]:
    """Weapons the game lets this main hand hold in the other hand (builder/data/game_rules.yaml,
    stricter than PoB): a sceptre beside a one-handed weapon other than a sceptre, and the same
    martial class for dual wielding (in 0.5, only One Hand Mace + One Hand Mace)."""
    forbidden = ctx.compiled.filters.forbidden_item_classes
    return [t for t in game_rules().off_hand_weapons(weapon) if t not in forbidden]


def offhand_types(ctx: Context, weapon: str | None, offhand: str | None) -> tuple[str, ...]:
    """Item types the off-hand slot of a skeleton takes."""
    return (offhand,) if offhand else ()


def weapon_archetypes(ctx: Context, skill: str, weapon_unique: str | None = None, swap: bool = False
                      ) -> tuple[list[tuple[str | None, str | None, str | None]], list[str]]:
    """(weapon, sub-type, offhand) choices for a main skill under the request. `weapon_unique`
    fixes the weapon (the request's, or a unique that grants the skill). For weapon set 2 (`swap`)
    the request's weapon, weapon type and offhand don't apply: they describe set 1."""
    mains, problems = main_hands(ctx, skill, weapon_unique, swap)
    rules = game_rules()
    forbidden = ctx.compiled.filters.forbidden_item_classes
    offhand_choice = Offhand.ANY if swap else Offhand(ctx.request.offhand)
    archetypes, problems = _with_offhands(skill, mains, problems, rules, forbidden, offhand_choice)
    # (SEARCHB7: a named main hand beside the skill's Shield.) (BUILDTEST6 bt3, POE2T20602: with NO weapon named, an Attack
    # needing a Shield and listing no weapon (Shield Charge, Shield Wall) took every melee fallback with any off hand, so
    # 7 of its 9 skeletons (a Focus, a Sceptre, a mace off hand, a Warstaff or a Two Hand Mace alone) can't use it: PoB
    # disables it and bt3 was delivered "all requirements met" with its main at 0 DPS beside a Warstaff. The Shield rule
    # holds whether or not a weapon is named.)
    needed = off_hand_needed(ctx.all_gems[skill])  # (SEARCHB48: Gladiator's Prowess needs a second Sword the same way)
    if beside := unique_off_hand(ctx, skill, weapon_unique, swap):
        needed = frozenset({beside})
    if needed is not None:
        archetypes = [a for a in archetypes if a[2] in needed]
        if not archetypes and not problems:
            what = "a Shield" if needed == {"Shield"} else f"a second weapon ({' or '.join(sorted(needed))})"
            problems.append(f"{skill} needs {what} in the off hand, and no weapon setup the request allows holds one")
    # (SEARCHB49, AUDIT110 A67-570) a skill whose own row names the weapon sets it takes (Cyclone: a Two Hand Sword, or two One Hand
    # Swords): 81 of its 135 setups held a pair it can't use (a One Hand Sword with a Shield, Focus or Sceptre), each scored for a 0
    if rule := weapon_rule.rule_of(skill):
        kept = [a for a in archetypes if weapon_rule.allowed(rule, [t for t in (a[0], a[2]) if t])]
        if archetypes and not kept and not problems:
            problems.append(f"{skill} needs {weapon_rule.said(rule)}, and no weapon setup the request allows holds that")
        archetypes = kept
    off = None if swap else owned_in(ctx, "Weapon 2")
    if off is not None and archetypes:  # (SEARCHB3) the user's own off hand fixes it
        archetypes = [a for a in archetypes if a[2] == off.type]
        if not archetypes:
            problems.append(f"{skill}'s weapon setups hold no {off.type} beside the main hand, so your {off.name} can't "
                            "be used")
    return archetypes, problems


def owned_in(ctx: Context, slot: str):
    """The user's own item for a slot (request.owned_items, read at compile time: builder/request/owned.py), if any."""
    return next((r for r in getattr(ctx.compiled, "owned", None) or [] if r.slot == slot), None)


def unique_off_hand(ctx: Context, skill: str, weapon_unique: str | None, swap: bool = False) -> str | None:
    """(SEARCHB49; AUDIT110 A67-562) The off-hand kind that holds the unique granting `skill`, when the request names another
    weapon for the main hand that may have it beside it: a Spear with Sylvan's Effigy, a Sceptre, for Azmerian Wolf. None: the
    unique takes the main hand as before (no weapon named, the same kind, no such pair in the game, or a skill bound to its
    own weapon). The pairs are game_rules.yaml's, a passive's too (Giant's Blood: a Two Hand Mace beside a Sceptre;
    RESEARCH64 R64-7), but not one that allows only a non-unique off hand (Lord of the Wilds)."""
    named = ctx.request.weapon_type
    if swap or not weapon_unique or not named or owned_in(ctx, "Weapon 1") is not None:
        return None
    gem, option = ctx.all_gems[skill], ctx.unique_option(weapon_unique)
    if option is None or option.type == named or gem.get("weaponTypes") or gem.get("name") in WEAPON_BOUND_NO_TYPES \
            or {"Attack", "RequiresShield"} & set(gem["skillTypes"]):
        return None
    rules = game_rules()
    kinds = {*rules.off_hands(named), *(r["off_hand"] for r in rules.passive_exceptions
                                        if r["main_hand"] == named and not r.get("non_unique"))}
    return option.type if option.type in kinds else None


def main_hands(ctx: Context, skill: str, weapon_unique: str | None = None, swap: bool = False
               ) -> tuple[list[tuple[str | None, str | None]], list[str]]:
    """(weapon, sub-type) main hands a main skill can use under the request (weapon_archetypes)."""
    gem = ctx.all_gems[skill]
    request = ctx.request
    if unique_off_hand(ctx, skill, weapon_unique, swap):
        weapon_unique = None  # (SEARCHB49: the off hand holds it, weapon_archetypes)
    else:
        weapon_unique = weapon_unique or (None if swap else request.weapon_unique)
    forbidden = ctx.compiled.filters.forbidden_item_classes
    problems: list[str] = []
    types = granted_sources.DEFAULT_ATTACKS.get(skill) if granted_sources.on() else None  # (U270: several gems share the name)
    types = list(types or gem.get("weaponTypes") or [])
    attack = "Attack" in gem["skillTypes"]
    # (SEARCH28; MECHB37's finding) a skill that lists weapon types needs one of them whether or not it is an Attack:
    # PoB disables a skill whose main hand isn't among them (CalcActiveSkill, "Skill requires a compatible main hand
    # weapon"), and the totems are no Attacks themselves (Artillery Ballista, Siege Ballista, Mortar Cannon: Crossbow;
    # Shockwave Totem, Ancestral Warrior Totem: their weapons), so they got caster skeletons and scored 0 until a
    # crossbow was put on by hand (MECHB37's probes POE2T3325-3328)
    if types:
        mains = [(t, "Warstaff" if t == "Staff" else None) for t in types if t != "None"]
        if "None" in types:
            mains.append((None, None))
    elif attack:
        mains = [(t, "Warstaff" if t == "Staff" else None) for t in MELEE_FALLBACK]
    else:
        mains = list(CASTER_WEAPONS)
        if "CreatesMinion" in gem["skillTypes"] and os.environ.get(MINION_MACES_SWITCH, "0").strip() == "1":
            mains += MINION_MACES

    if weapon_unique:
        option = ctx.unique_option(weapon_unique)
        if option is None:
            return [], [f"weapon {weapon_unique} isn't a known unique"]
        fixed = (option.type, option.sub_type or "") if option.type == "Staff" else (option.type, None)
        mains = [m for m in mains if m[0] == fixed[0] and (m[1] is None or m[1] == fixed[1])] or \
            ([(fixed[0], fixed[1] or None)] if not (attack or types) else [])
        if not mains:
            problems.append(f"{skill} can't be used with {weapon_unique} ({option.type})")
    owned = None if swap else owned_in(ctx, "Weapon 1")
    if owned is not None:  # (SEARCHB3) the user's own weapon fixes the main hand, as a weapon unique does
        fixed = (owned.type, owned.sub_type or "") if owned.type == "Staff" else (owned.type, None)
        mains = [m for m in mains if m[0] == fixed[0] and (m[1] is None or m[1] == fixed[1])] or             ([(fixed[0], fixed[1] or None)] if not (attack or types) else [])
        if not mains:
            problems.append(f"{skill} can't be used with your {owned.name} ({owned.type})")
    rules = game_rules()
    if not (swap or weapon_unique or owned is not None or request.weapon_type or types or attack
            or skill in WEAPON_BOUND_NO_TYPES or gem.get("name") in WEAPON_BOUND_NO_TYPES):
        # (SLOTS1; THE USER 11 Dec: a required Benevolence, a One Hand Sword, went to weapon swap) a skill with no weapon
        # requirement in the game (CASTER_WEAPONS is where the open search looks, not a rule: SEARCHB7's note above)
        # also gets the main hand of each required hand item, as a named weapon type gives it, so set 1 can hold it
        from builder.search.required_items import required_hand_items

        for _, kind, sub in required_hand_items(ctx):
            held = any(m[0] == kind and (sub is None or m[1] in (None, sub)) for m in mains)
            if kind not in OFF_HAND_ITEMS and not held:
                mains.append((kind, sub if kind == "Staff" else None))
    if request.weapon_type and not swap:
        if not rules.weapon_in_game(request.weapon_type):
            problems.append(f"{request.weapon_type}s aren't in the game in patch {rules.patch}")
        # (no weapon requirement in the game, or a shield skill: its weapon is the off hand's Shield, weapon_archetypes)
        # (SEARCHB48 row 4) a weapon the skill's own source fixes (a unique that grants it, the user's own weapon) is never
        # swapped for the named type: "Malice (from Font of Power)", a Sceptre, was set up on a Bow, where the build can't
        # wear the item, so it had no Malice at all. 50 of the 94 item-granted setups of THE USER's Bow request were such
        # setups, and they took 3 of its 6 trials (POE2T37277)
        free = weapon_unique is None and owned is None and not types and (
            "RequiresShield" in gem["skillTypes"] or (not attack and gem.get("name") not in WEAPON_BOUND_NO_TYPES))
        mains = [m for m in mains if m[0] == request.weapon_type] or ([(request.weapon_type, None)] if free else [])
        if not mains:
            problems.append(f"{skill} can't be used with a {request.weapon_type}")
    # Weapon classes PoB has bases for but the game doesn't drop yet are never a skeleton's weapons
    mains = [m for m in mains if m[0] is None or (m[0] not in forbidden and rules.weapon_in_game(m[0]))]
    return mains, problems


def _with_offhands(skill: str, mains: list[tuple[str | None, str | None]], problems: list[str], rules, forbidden,
                   offhand_choice: Offhand) -> tuple[list[tuple[str | None, str | None, str | None]], list[str]]:
    archetypes = []
    for weapon, sub in mains:
        # What the game lets this main hand hold in the off hand (game_rules.yaml)
        allowed = [o for o in rules.off_hands(weapon) if o not in forbidden]
        weapons = [o for o in allowed if o not in OFF_HAND_ITEMS]
        if offhand_choice == Offhand.WEAPON:
            if weapons:
                archetypes += [(weapon, sub, offhand) for offhand in weapons]
            else:
                problems.append(f"beside a {weapon} the off hand takes only {', '.join(allowed) or 'nothing'} "
                                f"(patch {rules.patch} rules and the request's bans)" if rules.off_hands(weapon) else
                                f"a {weapon or 'bare hand'} takes no off-hand weapon (two-handed weapons dual "
                                "wield with Giant's Blood, not modeled; a Talisman holds a non-unique Sceptre "
                                "with Lord of the Wilds, unless banned)")
            continue
        if not rules.off_hands(weapon) or weapon == "Bow":
            # Two-handed weapons and bare hands hold nothing else; a bow holds a quiver
            if "Quiver" in allowed and offhand_choice in (Offhand.ANY, Offhand.QUIVER):
                archetypes.append((weapon, sub, "Quiver"))
            elif offhand_choice in (Offhand.ANY, Offhand.NONE):
                archetypes.append((weapon, sub, None))
            continue
        if offhand_choice == Offhand.NONE:
            archetypes.append((weapon, sub, None))
        elif offhand_choice == Offhand.ANY:
            # Every legal off hand gets a skeleton: which pays more (a shield's block and armour, a
            # focus's mana and energy shield, a sceptre's Spirit, a second mace) depends on the request
            archetypes += [(weapon, sub, offhand) for offhand in allowed or [None]]
        elif offhand_choice in (Offhand.SHIELD, Offhand.FOCUS):
            name = "Shield" if offhand_choice == Offhand.SHIELD else "Focus"
            if name in allowed:
                archetypes.append((weapon, sub, name))
    if not archetypes and not problems:
        problems.append(no_setup(skill))
    return archetypes, problems


def no_setup(skill: str) -> str:
    return f"no weapon setup for {skill} satisfies the weapon, offhand and item-class rules"


_OFFHAND_CHOICES = {"Focus": (Offhand.ANY, Offhand.FOCUS), "Shield": (Offhand.ANY, Offhand.SHIELD),
                    "Quiver": (Offhand.ANY, Offhand.QUIVER)}


def passive_ascendancy(ctx: Context, name: str) -> str | None:
    """The ascendancy a passive belongs to (None: the main tree)."""
    return next((n.get("ascendancy") for n in ctx.data.tree["nodes"] if n.get("name") == name), None)


def passive_names(ctx: Context) -> frozenset[str]:
    """(FIXUP8) Every node name of the tree the search plans on (cached on the context's data)."""
    data = ctx.data
    names = getattr(data, "_fixup8_passive_names", None)
    if names is None:
        names = frozenset(n.get("name") for n in data.tree["nodes"] if n.get("name"))
        try:
            data._fixup8_passive_names = names
        except AttributeError:  # (a frozen / slotted stand-in: no cache)
            pass
    return names


GIANTS_BLOOD_SWITCH = "POE2_SEARCH_GIANTS_BLOOD"


def open_pair(rule: dict) -> bool:
    """(SEARCHB8 / SEARCHB9; OFF by default: the manager, 24 Nov 04:50) Whether the open search may take this named_only pair (Giant's Blood's) without the request
    naming it: POE2_SEARCH_GIANTS_BLOOD lists its off-hand kinds ("Two Hand Mace,Shield"), or "all". Read at call time, so
    a gate arm sets it per run. The request's own off-hand choice and bans still apply (passive_offhand_archetypes)."""
    value = os.environ.get(GIANTS_BLOOD_SWITCH, "").strip()
    if value in ("", "0", "off", "false") or rule.get("passive") != "Giant's Blood":
        return False
    return value == "all" or rule["off_hand"] in {v.strip() for v in value.split(",")}


# (FIXUP9) the most passive points the campaign's quests give: PoB's Data/QuestRewards.lua holds 12 rewards of 2 (24);
# under the 1.0 rules the bridge swaps the four Interlude books for four Act 5 / 6 books of 2 (BRIDGE_QUEST.GONE_10 /
# NEW_10), still 24. An upper bound (the level's reached rewards are the bridge's): passive_in_reach never under-offers.
QUEST_POINTS_MAX = 24


def passive_in_reach(ctx: Context, class_name: str, passive: str) -> bool:
    """(FIXUP9) Whether a main-tree passive is within the request's points from the class start: its hop distance (one
    point a node) against the level's points (level - 1), every quest point (QUEST_POINTS_MAX) and the request's extra
    points. A passive off the main tree, or not on the tree, isn't judged here (True)."""
    distances = ctx.main_tree_distances(class_name)
    hops = [distances[n["id"]] for n in ctx.data.tree["nodes"] if n.get("name") == passive and n["id"] in distances]
    if not hops:
        return True
    points = max(ctx.level - 1, 0) + QUEST_POINTS_MAX + int(getattr(ctx.request, "extra_passive_points", 0) or 0)
    return min(hops) <= points


def lazy_named(ctx: Context, rule: dict, named: bool) -> bool:
    """(FIXUP9) Whether the request names a lazy pair, so it is built up front: its main-hand type with a weapon off hand
    (`named`), a required item of the off hand's kind (a required Wand), or the pair's passive required."""
    if named or rule["passive"] in ctx.compiled.request.require.passives:
        return True
    return rule["off_hand"] in {kind for _, kind, _ in required_items.required_hand_items(ctx)}


def lazy_passives() -> frozenset[str]:
    """(FIXUP9) The passives of game_rules' lazy pairs (Arcane Archery)."""
    return frozenset(r["passive"] for r in game_rules().passive_exceptions if r.get("lazy"))


def lazy_twins(ctx: Context, skeletons: list[Skeleton], have: set[str] = frozenset()) -> list[Skeleton]:
    """(FIXUP9; the manager 17 Dec 07:46) The lazy pairs' setups (Arcane Archery: a Bow + Wand) for these skeletons:
    the twin of each plain one (no passive / unique route, not seeded) with the same ascendancy, skill and main hand,
    built through enumerate_skeletons (its swap, required-item and holder rules) with the lazy rows open, where the
    keystone is in reach of the level's points. `have`: labels already in the run (not built twice)."""
    passives = lazy_passives()
    if not passives:
        return []
    mains = {r["main_hand"] for r in game_rules().passive_exceptions if r.get("lazy")}

    def key(s: Skeleton) -> tuple:
        return s.ascendancy, s.main_skill, s.weapon, s.weapon_sub, s.granted_by

    want = {key(s) for s in skeletons
            if s.weapon in mains and not s.requires_passive and not s.requires_unique and not s.seeded}
    found: list[Skeleton] = []
    seen = set(have) | {s.label for s in skeletons}
    for skill in dict.fromkeys(k[1] for k in want):
        for twin in enumerate_skeletons(ctx, [skill], lazy=True)[0]:
            if twin.requires_passive in passives and key(twin) in want and twin.label not in seen:
                seen.add(twin.label)
                found.append(twin)
    return found


def _weapon_open(ctx: Context, skill: str, weapon_unique: str | None = None) -> bool:
    """(MISSING10 U119) Whether neither the skill nor the request sets the main hand."""
    gem, request = ctx.all_gems[skill], ctx.request
    return not (gem.get("weaponTypes") or "Attack" in gem["skillTypes"] or skill in WEAPON_BOUND_NO_TYPES
                or gem.get("name") in WEAPON_BOUND_NO_TYPES or weapon_unique or request.weapon_unique or request.weapon_type
                or owned_in(ctx, "Weapon 1") is not None)


def passive_offhand_archetypes(ctx: Context, skill: str, ascendancy: str, weapon_unique: str | None = None,
                               named_only: bool = False, lazy: bool = False,
                               dear: list[str] | None = None) -> list[tuple[str | None, str | None, str, str]]:
    """(weapon, sub-type, offhand, passive): off hands a passive lets a main hand hold (game_rules.yaml
    off_hand.passive_exceptions: Instruments of Power, a Disciple of Varashta notable, lets a caster Staff hold a
    Focus), for this ascendancy and request (its offhand choice, banned passives and item classes). A `named_only` rule
    (Giant's Blood) counts only when the request names both its main-hand type and that off hand's kind, so the open
    search's setups don't multiply (unless POE2_SEARCH_GIANTS_BLOOD opens it: open_pair); with `named_only=True`, only
    those rules (for a skill a passive or unique grants). `dear` collects why a pair the request names has no route left
    for the budget (A67-592)."""
    rules = game_rules()
    choice = Offhand(ctx.request.offhand)
    forbidden = ctx.compiled.filters.forbidden_item_classes
    found = []
    mains = None
    for rule in rules.passive_exceptions:
        passive, offhand = rule["passive"], rule["off_hand"]
        # (a named_only pair is named by the request's main-hand type and its off-hand kind: "weapon" for a Sceptre or a
        # martial weapon, "shield" for a Shield; SEARCHB8)
        named_kind = _OFFHAND_CHOICES.get(offhand, (Offhand.ANY, Offhand.WEAPON))[1]
        named = choice == named_kind and ctx.request.weapon_type == rule["main_hand"]
        # (SEARCHD3) required items that name both hands of the pair name it too (a required Two Hand Mace and a required
        # Shield: Giant's Blood holds both in weapon set 1)
        named = named or required_items.names_pair(ctx, rule["main_hand"], offhand)
        if (rule.get("named_only") and not named and not open_pair(rule)) \
                or (named_only and not rule.get("named_only")):
            continue
        # (FIXUP9) a lazy pair (Arcane Archery's Bow + Wand) up front only when the request names it; otherwise only on
        # lazy_twins' call (`lazy`), and only where the keystone is in reach of the level's points
        if rule.get("lazy") and not lazy_named(ctx, rule, named) \
                and not (lazy and passive_in_reach(ctx, ctx.class_of[ascendancy], passive)):
            continue
        if (beside := unique_off_hand(ctx, skill, weapon_unique)) and offhand != beside:
            continue  # (SEARCHB49: that hand holds the unique granting the skill)
        if offhand in forbidden or choice not in _OFFHAND_CHOICES.get(offhand, (Offhand.ANY, Offhand.WEAPON)):
            continue
        routes = [passive]
        # (FIXUP8) a passive the searched tree lacks can't be allocated: no setup needs it (Arcane Archery, a 1.0
        # keystone, under the 1.0 rules on PoB's 0_5 tree; the older rows' passives are in both trees, checked)
        if passive not in passive_names(ctx) and passive not in ctx.compiled.filters.forbidden_passives:
            continue
        if passive in ctx.compiled.filters.forbidden_passives:
            # (SEARCHD3 / SEARCHD4, A42-7) a banned passive: each unique carrying its effect holds the pair instead, one
            # skeleton per unique (The Bringer of Rain's Helmet and Treefingers' Gloves), the search's score choosing
            givers = [u for u in required_items.line_uniques(ctx, passive) if required_items.can_wear(ctx, u)]
            # (ITEMS30, A67-592) never one the search would pick by itself over the budget, or with no known price
            why = {u: reason for u in givers if (reason := afford.too_dear(ctx, u))}
            routes = [f"unique:{u}" for u in givers if u not in why]
            if not routes:
                if why and named and dear is not None:
                    dear.append(f"a {rule['main_hand']} with a {offhand} needs {passive}, which the request bans, or a unique "
                                f"that gives it: {'; '.join(why.values())}")
                continue
        elif passive_ascendancy(ctx, passive) not in (None, ascendancy):
            continue
        if mains is None:
            mains, _ = main_hands(ctx, skill, weapon_unique)
        # (MISSING10 U119) a Spell needs no weapon, so its open search looks at caster weapons alone (CASTER_WEAPONS), and a
        # request that requires Arcane Archery with a Spell got the keystone and no Bow + Wand to use it with
        free = (rule.get("lazy") and passive in ctx.compiled.request.require.passives and _weapon_open(ctx, skill, weapon_unique)
                and all(m[0] != rule["main_hand"] for m in mains))
        for weapon, sub in [*mains, *([(rule["main_hand"], None)] if free else [])]:
            if weapon != rule["main_hand"]:
                continue
            if "sub_type" in rule:
                if sub not in (None, rule["sub_type"]):
                    continue
                sub = rule["sub_type"]
            found += [(weapon, sub, offhand, route) for route in routes]
    return found


def route_fields(route: str | None) -> dict:
    """Skeleton fields for passive_offhand_archetypes' route: a passive the tree allocates, or a unique worn
    ("unique:<name>")."""
    if route and route.startswith("unique:"):
        return {"requires_unique": route.split(":", 1)[1]}
    return {"requires_passive": route}


def offhand_non_unique(passive: str | None, offhand: str | None) -> bool:
    """Whether the off hand a passive allows must be non-unique (Lord of the Wilds: "a non-Unique Sceptre")."""
    return bool(passive) and any(r["passive"] == passive and r["off_hand"] == offhand and r.get("non_unique")
                                 for r in game_rules().passive_exceptions)


def off_hand_needed(gem: dict) -> frozenset[str] | None:
    """(SEARCHB48 row 2; THE USER's own request) The off-hand items a skill can't be used without; None: any, or none held.
    Gladiator's Prowess ("Striking with both of your Swords") is typed DualWieldOnly: PoB disables it unless the off hand
    holds one of its weapon types too (CalcActiveSkill 559: "Off Hand weapon is not usable with this skill"). A shield
    skill (Shield Charge, Resonating Shield) needs a Shield. (checked: every active skill of the 27491293 table for a type
    naming a hand, a shield or dual wielding: DualWieldOnly sits on Prowess alone, RequiresShield on the shield skills;
    NoDualWield and RequiresBothHands are left as they were, neither is about the off hand's kind)"""
    kinds = gem.get("skillTypes") or ()
    if "DualWieldOnly" in kinds:
        return frozenset(gem.get("weaponTypes") or ())
    return frozenset({"Shield"}) if "RequiresShield" in kinds else None


def usable_with(gem: dict, weapon: str | None, offhands: tuple[str, ...] | None = None) -> bool:
    """Whether a skill works with a weapon set: a skill that lists weapon types needs one of them in the MAIN hand; a
    skill that lists none works with anything. `offhands`: what the off hand holds (() nothing, None not said): a skill
    that needs something there (off_hand_needed) can't be used without it. Before SEARCHB48 it didn't decide, so THE
    USER's required Gladiator's Prowess was delivered beside a Sceptre, where it can't be used, as "0 presses".
    (SEARCH68; TRAIN_BINDINGS 8 Dec 23:06 from NEWS1 bcaf5537) PoB disables any skill, Attack or not, whose main hand
    isn't among its weapon types (CalcActiveSkill.lua ~527-546: "Main Hand weapon is not usable with this skill"; the
    disable branch carries no attack condition; minion summon skills excepted, which list none here). Before, non-Attacks
    were let through whatever they listed (a required Contingency Plan, Dagger only, never got its set-2 Dagger) and an
    Attack whose type sat only in the OFF hand was read as usable (the manager 9 Dec 02:42: PoB disables it, so it got no
    set 2: an undercount). (checked: every gem's weaponTypes in data/pob-bb52d6b368/gems.json: no off-hand-only type is
    listed, so the off hand never was a case of its own; PoB's countsAsAll1H / asThoughUsing act on the main-hand item.)"""
    needed = off_hand_needed(gem)
    if needed is not None and offhands is not None and not needed & set(offhands):
        return False
    if offhands is not None and (rule := weapon_rule.rule_of(gem.get("name") or "")) \
            and not weapon_rule.allowed(rule, [t for t in (weapon, *offhands) if t]):
        return False  # (SEARCHB49, A67-570: Cyclone's pair of Swords)
    types = gem.get("weaponTypes") or []
    if not types:
        return True
    return (weapon or "None") in types


def swap_skills(ctx: Context, skeleton: Skeleton) -> list[str]:
    """Required skills (besides the main skill) weapon set 1 can't use: they need weapon set 2. Persistent skills are
    left out (set_one_skills): on set 2 they are off while set 1 is held (R88-3; the disabled-weapon-set grant was
    removed in 0.5.5), so set 2 can't carry them."""
    return [name for name in _unusable_required(ctx, skeleton) if not _persistent(ctx.gems[name])]


def set_one_skills(ctx: Context, skeleton: Skeleton) -> list[str]:
    """(SEARCH68) Required Persistent skills weapon set 1 can't use (a Herald, Wind Dancer, Mirage Archer ... beside a
    weapon not in its gem's list): set 2 can't carry them (swap_skills), so this skeleton can't run them at all."""
    return [name for name in _unusable_required(ctx, skeleton) if _persistent(ctx.gems[name])]


def _persistent(gem: dict) -> bool:
    return "Persistent" in (gem.get("skillTypes") or [])


def _unusable_required(ctx: Context, skeleton: Skeleton) -> list[str]:
    held = offhand_types(ctx, skeleton.weapon, skeleton.offhand)
    return [name for name in ctx.request.require.skills
            if name != skeleton.main_skill and name in ctx.gems and not usable_with(ctx.gems[name], skeleton.weapon, held)]


def with_swap(ctx: Context, skeleton: Skeleton) -> tuple[Skeleton, list[str]]:
    """The skeleton with weapon set 2 where the request calls for it: holding the weapons required
    skills need when set 1 can't use them (unless swapping is forbidden), or, when swapping is a
    must, a copy of set 1's weapon types for skills the search moves there."""
    policy = WeaponSwap(ctx.request.weapon_swap)
    needing = swap_skills(ctx, skeleton)
    if needing and policy == WeaponSwap.NEVER:
        return skeleton, [f"{', '.join(needing)} can't be used with a {skeleton.weapon or 'bare hand'}, and the "
                          "request forbids weapon swap"]
    if needing:
        archetypes, _ = weapon_archetypes(ctx, needing[0], swap=True)
        fits = [a for a in archetypes
                if all(usable_with(ctx.gems[n], a[0], offhand_types(ctx, a[0], a[2])) for n in needing)]
        if not fits:
            return skeleton, [f"no single weapon set holds weapons for {', '.join(needing)}"]
        weapon, sub, offhand = fits[0]
        return replace(skeleton, swap=True, swap_weapon=weapon, swap_sub=sub, swap_offhand=offhand), []
    if policy == WeaponSwap.MUST:
        return replace(skeleton, swap=True, swap_weapon=skeleton.weapon, swap_sub=skeleton.weapon_sub,
                       swap_offhand=skeleton.offhand), []
    return skeleton, []


def seed_hands(ctx: Context, items: dict[str, dict], main_slot: str, off_slot: str
               ) -> tuple[str | None, str | None, str | None]:
    """(weapon, sub-type, offhand) of a PoB code's weapon set, as skeletons write them."""
    weapon, off = items.get(main_slot), items.get(off_slot)
    kind = weapon["type"] if weapon else None
    sub = None
    if kind == "Staff":
        sub = (ctx.bases_by_name.get(weapon["base"]) or {}).get("subType") or ""
    offhand = None if off is None else off["type"]
    return kind, sub, offhand


def code_hands(ctx: Context, skill: str | None, hands: tuple[str | None, str | None, str | None], facts: dict,
               off_item: dict | None, swap: bool = False) -> tuple[bool, str | None]:
    """(SEARCHB7; COV52 group A) Can a PoB code keep its own weapons under the game's rules and the request? (legal, the
    passive its off hand needs). `skill` None: the off hand's rule alone. `swap`: weapon set 2, which the request's weapon
    type and off-hand choice don't describe."""
    weapon, sub, off = hands
    rules = game_rules()
    forbidden = ctx.compiled.filters.forbidden_item_classes
    if weapon in forbidden or off in forbidden or not rules.weapon_in_game(weapon):
        return False, None
    if not swap:
        request = ctx.request
        choice = Offhand(request.offhand)
        kinds = {Offhand.NONE: off is None, Offhand.SHIELD: off == "Shield", Offhand.FOCUS: off == "Focus",
                 Offhand.QUIVER: off == "Quiver", Offhand.WEAPON: off is not None and off not in OFF_HAND_ITEMS}
        if (request.weapon_type and request.weapon_type != weapon) or not kinds.get(choice, True):
            return False, None
    if skill is not None:
        gem = ctx.all_gems[skill]
        types, kinds_of = gem.get("weaponTypes") or [], gem["skillTypes"]
        if "RequiresShield" in kinds_of:
            fits = off == "Shield"
        elif types:
            fits = usable_with(gem, weapon, (off,) if off else ())
        else:  # (an Attack that lists no weapon stays on the old rule; other skills have no game weapon requirement)
            fits = "Attack" not in kinds_of and gem.get("name") not in WEAPON_BOUND_NO_TYPES
        if not fits:
            return False, None
    if off is None or off in rules.off_hands(weapon):
        return True, None
    code_passives = {p["name"] for p in facts.get("passives") or ()}
    for rule in rules.passive_exceptions:
        if rule["main_hand"] != weapon or rule["off_hand"] != off or rule["passive"] not in code_passives \
                or rule["passive"] in ctx.compiled.filters.forbidden_passives:
            continue
        if "sub_type" in rule and sub not in (None, rule["sub_type"]):
            continue
        if rule.get("non_unique") and str((off_item or {}).get("rarity") or "").upper() in ("UNIQUE", "RELIC"):
            continue
        return True, rule["passive"]
    return False, None


def seed_skeleton(ctx: Context, facts: dict, skill: str | None = None) -> tuple[Skeleton | None, list[str]]:
    """The PoB code's skeleton (_seed_skeleton), re-planned when its weapons can't hold the request's required items
    (SEARCHD3: THE USER's Liminal Coil, a Wand, beside a code's Sceptre + Focus): the main skill's legal setup closest to
    the code's (its off hand kept, else its main hand) whose set 1 holds them, else weapon set 2 where the request allows a
    swap. Neither: the code's own, with the game rule (the search's other skeletons are judged the same way)."""
    skeleton, notes = _seed_skeleton(ctx, facts, skill)
    if skeleton is None:
        return skeleton, notes
    found, why = required_items.fit(ctx, skeleton)
    if found is skeleton or not required_items.unheld(ctx, skeleton):  # (its hands hold them; a ring problem is said)
        return skeleton, notes + ([why] if why else [])
    unique = skeleton.granted_by.split(":", 1)[1] if (skeleton.granted_by or "").startswith("unique:") else None
    allowed, _ = weapon_archetypes(ctx, skeleton.main_skill, unique if unique and _is_weapon(ctx, unique) else None)
    plain = replace(skeleton, swap=False, swap_weapon=None, swap_sub=None, swap_offhand=None, requires_passive=None)
    holds = [a for a in allowed if not required_items.unheld(ctx, replace(plain, weapon=a[0], weapon_sub=a[1],
                                                                           offhand=a[2]))]
    holds.sort(key=lambda a: (a[2] != skeleton.offhand, a[0] != skeleton.weapon))
    what = ", ".join(name for name, _, _ in required_items.unheld(ctx, skeleton))
    if holds:
        weapon, sub, offhand = holds[0]
        moved = replace(skeleton, weapon=weapon, weapon_sub=sub, offhand=offhand, requires_passive=None)
        moved, _ = with_swap(ctx, replace(moved, swap=False, swap_weapon=None, swap_sub=None, swap_offhand=None))
        notes.append(f"your PoB code's weapons ({_hands(skeleton.weapon, skeleton.weapon_sub, skeleton.offhand)}) can't "
                     f"hold the required {what}; the search starts from {_hands(weapon, sub, offhand)} instead")
        # (SEARCHD4) the code's main-hand item kept in the off hand where a setup holding the required items allows it
        # (THE USER's Sylvan's Effigy, a Sceptre, beside the required Wand): a second seeded start, the score choosing
        for a_weapon, a_sub, a_offhand in holds[1:]:
            if a_offhand == skeleton.weapon and a_offhand != offhand:
                alt = replace(skeleton, weapon=a_weapon, weapon_sub=a_sub, offhand=a_offhand, requires_passive=None)
                alt, _ = with_swap(ctx, replace(alt, swap=False, swap_weapon=None, swap_sub=None, swap_offhand=None))
                ctx.__dict__["_seed_alternatives"] = [alt]
                break
        return moved, notes
    if found is not None:
        notes.append(f"your PoB code's weapons ({_hands(skeleton.weapon, skeleton.weapon_sub, skeleton.offhand)}) can't "
                     f"hold the required {what}, and no setup for {skeleton.main_skill} can: it goes in weapon set 2 "
                     f"({_hands(found.swap_weapon, found.swap_sub, found.swap_offhand)})")
        return found, notes
    return skeleton, notes + [why]


def seed_skeletons(ctx: Context, facts: dict, skill: str | None = None) -> tuple[list[Skeleton], list[str]]:
    """(SEARCHD4) seed_skeleton's skeleton, then the other seeded start its re-plan found worth scoring: the code's
    main-hand item moved into the off hand beside the required items (Wand + Sceptre keeping a code's Sceptre), where the
    game allows that off hand. Each starts from the code (Search.move_seed_weapons moves the item); the run's probes
    choose between them by score."""
    ctx.__dict__["_seed_alternatives"] = []
    skeleton, notes = seed_skeleton(ctx, facts, skill)
    alts = [a for a in ctx.__dict__.pop("_seed_alternatives", []) if skeleton is not None and a.label != skeleton.label]
    if skeleton is None:
        return [], notes
    notes += [f"the search also starts from {_hands(a.weapon, a.weapon_sub, a.offhand)}, your code's {a.offhand} kept in "
              "the off hand; the better of the two by score goes on" for a in alts]
    return [skeleton] + alts, notes


def _seed_skeleton(ctx: Context, facts: dict, skill: str | None = None) -> tuple[Skeleton | None, list[str]]:
    """The skeleton of the request's PoB code (its facts): its ascendancy, main skill (the request's,
    if it names one the code has) and weapons, as far as the request allows them. None, with the
    reason, when the request rules the code's ascendancy or main skill out. (SEARCHD4) `skill`: another main skill
    started from the same code (free_main_skills: a request that names none), which Search.setup_seed adds as the main
    group when the code lacks its gem."""
    ascendancy = facts.get("ascendClassName")
    if ascendancy not in ctx.compiled.filters.ascendancies:
        return None, [f"your PoB code's ascendancy ({ascendancy or 'none'}) isn't one the request allows"]
    if ascendancy not in (getattr(ctx, "ascendancies", None) or [ascendancy]):  # (MECHR61)
        lacks = [f"{name} ({' or '.join(sorted(homes))})" for name, (_, homes) in ctx.needs_ascendancy.items()
                 if ascendancy not in homes]
        return None, [f"your PoB code's ascendancy ({ascendancy}) can't have {', '.join(lacks)}, which you require"]
    chosen, notes = skill, []
    skill = skill or ctx.request.main_skill or central_of(ctx.request) or facts_main_skill(facts)  # (MAINRULE2)
    present = {gem["name"] for group in facts["skillGroups"] if group["enabled"] for gem in group["gems"]
               if not gem["support"]}
    if skill not in present and not chosen and not ctx.request.main_skill and (saved := facts_main_skill(facts)) in present:
        # (SEARCHB50, D54) the earlier result was set up around a skill its build doesn't hold (D21): refused, a Continue run
        # threw the delivered build away and began from nothing, and a one-part run gave no build at all
        notes.append(f"the earlier search set it up around {skill}, which the build doesn't hold; this search goes on from "
                     f"{saved}, the skill the code was saved on")
        skill = saved
    if skill is None or (skill not in present and not (chosen and skill in ctx.gems)):
        return None, [f"your PoB code has no {skill or 'main skill'} to keep as the main skill"]
    items = {item["slot"]: item for item in facts["items"]}
    policy = WeaponSwap(ctx.request.weapon_swap)
    # (SEARCHB7) a main skill the code uses from weapon set 2 is judged on set 2's weapons
    main_on_two = "Weapon 1 Swap" in items and policy != WeaponSwap.NEVER and any(
        g["enabled"] and g.get("main") and g.get("set1", True) is False for g in facts["skillGroups"])
    skill_hands = seed_hands(ctx, items, *(("Weapon 1 Swap", "Weapon 2 Swap") if main_on_two else ("Weapon 1", "Weapon 2")))
    # (a weapon's default attack is the code's own main skill only while the code holds that weapon)
    found = skill_problems(ctx, skill, default_ok=weapon_default(ctx, skill) and skill_hands[0] in (
        ctx.all_gems[skill].get("weaponTypes") or ()))
    if found:
        return None, found
    if lone := [row for row in granted_sources.sourceless(facts["skillGroups"], facts["items"], ctx.all_gems)
                if row["skill"] == skill and not row["worn"]]:
        # (U270: the code holds it as a gem; the setups that really have it are the open search's)
        return None, [f"your PoB code uses {skill} as a gem, but no gem gives it: it comes from {granted_sources.describe(ctx, skill)}, "
                      + (granted_sources.OTHER_SET if lone[0]["idle"] else "which your code doesn't have in either weapon set")]
    granted_by = None
    if skill not in ctx.gems:
        source = ctx.skill_source(skill, ascendancy)
        granted_by = f"{source[0]}:{source[1]}" if source else None
    hands = seed_hands(ctx, items, "Weapon 1", "Weapon 2")
    if main_on_two:
        fits, passive_two = code_hands(ctx, skill, skill_hands, facts, items.get("Weapon 2 Swap"), swap=True)
        first, passive_one = code_hands(ctx, None, hands, facts, items.get("Weapon 2"))
        if fits and first and (not passive_one or not passive_two or passive_one == passive_two):
            return Skeleton(ctx.class_of[ascendancy], ascendancy, skill, *hands, granted_by=granted_by, seeded=True,
                            requires_passive=passive_one or passive_two, swap=True, swap_weapon=skill_hands[0],
                            swap_sub=skill_hands[1], swap_offhand=skill_hands[2]), notes
    unique = granted_by.split(":", 1)[1] if granted_by and granted_by.startswith("unique:") else None
    allowed, _ = weapon_archetypes(ctx, skill, unique if unique and _is_weapon(ctx, unique) else None)
    passive = None
    if hands not in allowed:
        legal, passive = code_hands(ctx, skill, hands, facts, items.get("Weapon 2"))
        if allowed and not legal:
            same = [a for a in allowed if a[0] == hands[0]] or allowed
            notes.append(f"your PoB code's weapons ({_hands(*hands)}) don't fit the request; the search starts "
                         f"from {_hands(*same[0])} instead")
            hands, passive = same[0], None
    skeleton = Skeleton(ctx.class_of[ascendancy], ascendancy, skill, *hands, granted_by=granted_by, seeded=True,
                        requires_passive=passive)
    on_two = any(g["enabled"] and not g["fromItem"] and g.get("set1", True) is False for g in facts["skillGroups"])
    if on_two and "Weapon 1 Swap" in items and policy != WeaponSwap.NEVER:
        weapon, sub, offhand = seed_hands(ctx, items, "Weapon 1 Swap", "Weapon 2 Swap")
        return replace(skeleton, swap=True, swap_weapon=weapon, swap_sub=sub, swap_offhand=offhand), notes
    skeleton, found = with_swap(ctx, skeleton)
    return skeleton, notes + found


# (SEARCHD4; THE USER 28 Nov ~16:45: "it should find whatever skill(s) does the most damage based on the rest of the
# defined prerequisites if it's given free reign") An import whose request names no main skill also starts from its
# other damaging groups and from the skill screen's shortlist, each seeded with the import's items, tree and gems. How
# many: a search budget (each start is a probe), not a game number: the paste's groups first by PoB's reading as main,
# then the shortlist's best.
FREE_MAIN_FROM_PASTE = 3
FREE_MAIN_FROM_SCREEN = 2


# (SQUIRE2, U144; an UNDERCOUNT of a pasted Squire build) no build code holds what a Squire wears, so PoB reads him 0 and he
# lost his place among the paste's best to skills that deal a little: a build made around him was then searched around the
# skill its author last clicked (the build THE USER found is saved on a shield skill). His own start, past the cap
SQUIRE = "Summon Squire"


def paste_main_candidates(facts: dict, saved: str | None) -> list[str]:
    """The paste's enabled groups' active skills other than the saved main, in group order (each one a main-skill
    candidate for free_main_skills; supports and empty groups skipped)."""
    from builder.search.gear import squire_in

    names = []
    for group in facts.get("skillGroups") or []:
        if not group.get("enabled"):
            continue
        his = squire_in([group])  # (SQUIRE2: the skills in a Squire's gem are his, not yours: the group's candidate is he)
        for gem in group.get("gems") or []:
            if his and gem.get("name") != SQUIRE:
                continue
            if not gem.get("support") and gem.get("name") and gem["name"] != saved and gem["name"] not in names:
                names.append(gem["name"])
    return names


# (MAINRULE5; the manager's 21 Dec 06:26 decision on MAINRULE5's Q4, THE USER may overrule) an import gives each
# REQUIRED skill that deals damage its own seeded start, so the search tries it as the central skill (MAINRULE2's flag +
# variant needs a reading built around it; DPS first). Since MAINRULE2's fold a required skill got one only through the
# paste's top FREE_MAIN_FROM_PASTE by PoB reading or the shortlist's first FREE_MAIN_FROM_SCREEN. "Deals damage": PoB's
# reading with its paste group as main above 0 (paste_readings, already read: no extra settle) or the screen's reading
# above 0 (Run.skeletons' required_ranked, payload["screen_required"]); a required utility skill (both 0) gets none, and a
# required skill read by neither says so. These starts don't count against the caps. POE2_SEED_REQUIRED_STARTS=0: before
SEED_REQUIRED_STARTS = os.environ.get("POE2_SEED_REQUIRED_STARTS", "1") != "0"


def required_damage_starts(ctx: Context, saved: str | None, readings: dict[str, float],
                           screened: list[str] | None) -> tuple[list[str], list[str]]:
    """(MAINRULE5) (the required skills, other than the code's saved main, that deal damage by the paste's or the screen's
    reading, in the request's order; the required skills neither read). [] when off."""
    if not SEED_REQUIRED_STARTS:
        return [], []
    from builder.search import involvement

    screened_set = {str(n).lower() for n in screened or ()}
    damage, unread = [], []
    for name in involvement.required_of(ctx.request):
        if name == saved:
            continue
        if readings.get(name, 0.0) > 0 or name.lower() in screened_set:
            damage.append(name)
        elif name not in readings:
            unread.append(name)
    return damage, unread


def free_main_skills(ctx: Context, facts: dict, saved: Skeleton, readings: dict[str, float],
                     shortlist: list[str], screened_required: list[str] | None = None) -> tuple[list[Skeleton], list[str]]:
    """(SEARCHD4) The other seeded starts of an import whose request names no main skill: the paste's damaging groups
    (paste_main_candidates, the FREE_MAIN_FROM_PASTE best by `readings`, PoB's DPS with that group as main; a group PoB
    reads 0 still goes in while there's room: our models may count what PoB doesn't), then the screen's shortlist
    (FREE_MAIN_FROM_SCREEN not already in), each a seed_skeletons start on the same code. A NAMED main skill never gets
    here (the caller checks). Skills the request bans or that can't be a main skill drop out with their reasons."""
    if ctx.request.main_skill or central_of(ctx.request):  # (MAINRULE2: a Continue run keeps its central skill)
        return [], []
    required, unread = required_damage_starts(ctx, saved.main_skill, readings, screened_required)
    paste = sorted(paste_main_candidates(facts, saved.main_skill), key=lambda n: -readings.get(n, 0.0))
    his = [SQUIRE] if SQUIRE in paste and SQUIRE not in required else []
    paste = [n for n in paste if n not in required and n not in his]
    picked = paste[:FREE_MAIN_FROM_PASTE]
    picked += [n for n in shortlist if n != saved.main_skill and n not in picked and n not in required][:FREE_MAIN_FROM_SCREEN]
    starts, notes = [], []
    # (SEARCHB32, F28's import path: SEARCHB31's bf2152019 left it) a required martial weapon keeps the extra starts to
    # the attacks that use it, as Run.skeletons keeps the screen's (screen_rank.weapon_filter; none qualifying: unchanged)
    from builder.search import screen_rank

    request = ctx.request
    wielded = (screen_rank.required_weapon_kinds(ctx)
               if screen_rank.REQUIRED_WEAPON_MAIN and picked and not screen_rank.minion_main_wanted(request)
               and "spell" not in [k.lower() for k in screen_rank.main_kinds_wanted(request)] else [])
    if wielded:
        kept = screen_rank.weapon_filter(ctx, picked, wielded)
        if len(kept) < len(picked):
            notes.append(f"a required {' and '.join(wielded)}: the other starts are among the attacks that use it "
                         f"({', '.join(kept)}), so the weapon's lines pay off the main")
        picked = kept
    # (MAINRULE5: required damage skills first, past the weapon filter: the user's skills; SQUIRE2: then your Squire, whose
    # weapon is his own)
    picked = required + his + picked
    if unread:
        notes.append("no reading told whether " + ", ".join(unread) + " (required) deals damage (not in your code's "
                     "skill groups and not reached by the skill screen), so the search doesn't also start from your code "
                     "with it as the main skill")
    labels = {saved.label}
    for name in picked:
        if name in ctx.compiled.filters.forbidden_gems or name in UNCAPPED_MAIN or name in SCREEN_HELD:
            continue
        found, _ = seed_skeletons(ctx, facts, name)
        for skeleton in found[:1]:
            if skeleton.label not in labels:
                labels.add(skeleton.label)
                starts.append(skeleton)
    own = [s.main_skill for s in starts if s.main_skill in required]
    if own:  # (MAINRULE5)
        notes.append("each required skill that deals damage also gets its own start from your code, as the skill the "
                     "build is set up around: " + ", ".join(own))
    if starts:
        notes.append("no main skill was named, so the search also starts from your code with "
                     + ", ".join(s.main_skill for s in starts) + f" as the main skill (your code was saved on "
                     f"{saved.main_skill}); the best by score goes on")
    return starts, notes


# (R10 NEWD1) a 1.0 preview ascendancy with no PoB tree nodes, its nodes applied by the tool (builder/preview/
# master_at_arms.py); offered only where the preview game data names it (preview.add_class)
PREVIEW_ASCENDANCIES = frozenset({"Master at Arms", "Knight"})  # (R10 NEWD2: the Knight, builder/preview/knight.py)
PREVIEW_ASCENDANCIES = PREVIEW_ASCENDANCIES | {"Assassin", "Infiltrator"}  # (R10 NEWS2: the Shadow, builder/preview/shadow.py)


def usable_ascendancies(ctx: Context) -> list[str]:
    """Allowed ascendancies that have passives of their own. (MECHR61: and can have all the request requires,
    Context.ascendancies)"""
    names = []
    allowed = getattr(ctx, "ascendancies", None)
    for name in ctx.compiled.filters.ascendancies if allowed is None else allowed:
        start, adjacency = ctx.ascendancy_graph(name)
        if (start is not None and len(adjacency) > 1) or name in PREVIEW_ASCENDANCIES:
            names.append(name)
    return names


# Gems the search offers (Context.gems) but not as the main skill, because PoB scores them at a rate the game doesn't give and
# no model caps it yet; each stays usable beside the main skill, where its model prices it. COV26, Living Bomb: the game's
# text "Dealing enough damage to the enemy, or killing it outright, causes the seed to explode" (ActiveSkills
# LivingBombPlayer) and living_bomb_base_number_of_bombs_allowed 1, living_bomb_damage_threshold_%_of_ailment_threshold
# 200 (GrantedEffectStatSets); PoB reads no living_bomb stat in its Modules (checked: grep of src/Modules and
# SkillStatMap.lua) and counts an explosion every cast (the probe in test_engine_items.py: TotalDPS = AverageDamage x
# Speed). As a Remnant source beside the main skill, assumptions.living_bomb_rate prices its seeds (MECHC1). For MECH-C:
# its own explosions as the main skill at living_bomb_rate, then this entry goes.
UNCAPPED_MAIN = {
    "Living Bomb": "isn't offered as the main skill yet: PoB counts an explosion every cast, but the one seed explodes "
                   "only once the boss takes 200% of its Ailment Threshold (an OVERCOUNT until a model caps it); it "
                   "can still be required beside the main skill as a Fire Remnant source",
}


# (SEARCHD7, AUDIT49 A49-6) Skills the OPEN main-skill screen leaves out because its number as a main skill is a known
# OVERCOUNT that no model caps yet; a request that NAMES one still gets it (THE USER: a named main skill is always kept).
# Empty since SEARCHD10 (TRAIN 165): Walking Calamity was held here (probe POE2T6175, Titan: headline 12,010 = PoB's
# meteors counted always on); MECH-C's 84b7a310 (MECHC83, was 587643c8) now scores its meteors at the uptime glory_plan
# reads from the build's own Glory sources (Rage gained at maximum Rage, Glory lines incl. timed ones, main-skill events,
# Life / Ward spent, side Crushing Blows, Presence lines): 0 where nothing feeds it (12,010 -> 0 on that screen build),
# and a Glory main used 0 times scores 0, so its screened number is the build's, not PoB's always-on. Kept as the
# place for the next such skill; Run.skeletons says each one in the result.
SCREEN_HELD: dict[str, str] = {
    # (MISSING11, U209, an OVERCOUNT) As the main skill Path of Building fires its explosion on every cooldown, though it goes off only when an
    # enemy destroys a Shade or Hits you while you Sprint, and models.void_illusion_model and the swarm's sprint add those explosions too: twice.
    # On the gloom swarm's request 564 + 346 DPS, the best reading of the four setups tried (POE2T38745). Beside another main skill Path of
    # Building's flat rate is taken out (void_illusion_model's entry_cut). Until its own output as the main is taken out as well
    "Shadow Illusion": "isn't offered as the main skill: its explosions go off only when an enemy destroys a Shade or Hits you while you Sprint, "
                       "and they are counted beside whatever the main skill is",
    # (RECHECK7; GGG's 1.0.0 Hotfix 4, 12 Dec 2026, post 2895; an OVERCOUNT before, TEMPORARY) "Shroud is temporarily
    # not able to kill enemies with Hits, and cannot inflict damaging ailments." Its hits still take Life but never the
    # last of it, so as the main skill it can't finish the boss: the open screen (and a free main choice) doesn't offer
    # it. A request that NAMES it keeps it (THE USER's rule) with NAMED_MAIN_WARNINGS' warning first. Everywhere its
    # Bleed / Poison / Ignite are 0 (engine/bridge.lua installShroudNoAilments: a Shroud group in Full DPS counted them,
    # Calcs.lua 314); its hits keep their damage. Both rules (the live game is 1.0; the 0.5 path's preview Shroud is
    # the same skill). Take this, NAMED_MAIN_WARNINGS' entry and the bridge's out when GGG restores Shroud
    # (r10/recheck/RECHECK7.md).
    "Shroud": "isn't offered as the main skill for now: GGG's Hotfix 4 (12 Dec) made it temporarily unable to kill "
              "enemies with Hits or inflict damaging ailments, so it can't finish a boss; name it as the main skill to "
              "get it anyway, or take it beside the main skill to enter Stealth",
}
# (RECHECK7, the manager 12 Dec 04:21) a named main skill kept despite a known live-game problem: the result's first
# WARNING (Run.skeletons).
NAMED_MAIN_WARNINGS: dict[str, str] = {
    "Shroud": "Shroud can't currently kill enemies with hits or inflict damaging ailments (GGG Hotfix 4, temporary): "
              "this build can't finish a boss with it",
}


def weapon_default(ctx: Context, skill: str) -> bool:
    """(SEARCH36; the manager's 09:55 22 Nov, MECHB54's sweep) A weapon's default attack (PoB's PlayerDefault* gems:
    Crossbow Shot, Bow Shot, Mace Strike, Quarterstaff Strike, Spear Stab, Grenade, ...), which every base of that weapon
    gives (CalcSetup), not a passive or unique."""
    gem = (getattr(ctx, "all_gems", None) or {}).get(skill) or {}
    return "SkillGemPlayerDefault" in (gem.get("id") or "") and gem.get("name") == skill


def skill_problems(ctx: Context, skill: str, default_ok: bool = False) -> list[str]:
    """`default_ok` (SEARCHB7): a seeded code that holds the weapon whose default attack is its main skill."""
    if skill not in ctx.gems and not ctx.granted_by.get(skill) and not default_ok:
        if weapon_default(ctx, skill):  # (a TRUE refusal: never "no passive or unique grants it" for these)
            return [f"{skill} is the default attack its weapon type gives; the search doesn't build around a default "
                    "attack yet"]
        if skill in granted_sources.NO_KNOWN_BASE and granted_sources.on():  # (U270)
            return [f"{skill} {granted_sources.NO_KNOWN_BASE[skill]}"]
        return [f"{skill} isn't a gem a level {ctx.level} character can socket, and no passive or unique grants it"]
    if skill in ctx.compiled.filters.forbidden_gems:
        return [f"{skill} is banned by the request"]
    if skill in UNCAPPED_MAIN:
        return [f"{skill} {UNCAPPED_MAIN[skill]}"]
    buttons = {skill} if skill in ctx.gems and is_button(ctx.gems[skill]) else set()
    # Required spells the setup sockets into a required meta skill are triggered by it, not pressed
    socketed = meta_socketed([n for n in ctx.request.require.skills if n != skill], ctx.gems)
    for name in ctx.request.require.skills:
        gem = ctx.gems.get(name)
        if gem is None:
            if ctx.skill_source(name) is None and not base_grants(ctx, name) and not granted_sources.suffix_grant(ctx, name):
                return [f"required skill {name} isn't a gem, and no allowed passive, unique or weapon base grants it"]
            continue  # it comes with its source, and granted skills aren't buttons
        if is_button(gem) and name not in socketed:
            buttons.add(name)
    cap = ctx.request.max_buttons
    if cap is not None and len(buttons) > cap:
        return [f"{', '.join(sorted(buttons))} need {len(buttons)} buttons; the cap is {cap}"]
    return []


def required_holders(ctx: Context) -> list[tuple[str, str]]:
    """(skill, unique) for required skills that only a unique grants: that unique must be worn."""
    holders = []
    for name in ctx.request.require.skills:
        if name not in ctx.gems and (source := ctx.skill_source(name)) and source[0] == "unique":
            holders.append((name, source[1]))
    return holders


def base_grants(ctx: Context, skill: str) -> list[tuple[str, str]]:
    """(kind, item type) for the bases that grant `skill` ("base": every base of the type, "bases": some),
    unless its item class is banned."""
    banned = ctx.compiled.filters.forbidden_item_classes
    return [(k, t) for k, t, _ in ctx.granted_by.get(skill, []) if k in ("base", "bases") and t not in banned]


def slot_bases(ctx: Context, skeleton: Skeleton) -> tuple[tuple[str, ...], tuple[str, ...]] | None:
    """The bases the main hand and the off hand keep to (() = any) so the skeleton's skills that only weapon bases
    grant come with them: its main skill ("bases:<type>") and required skills no gem, allowed passive or unique
    gives (a required Spear Throw: a Spear main hand). A Shield / Focus / Quiver base sits in the off hand; a skill
    some bases of a type grant ("bases") comes from the main hand when it holds that type, else from the off hand
    (an off-hand Sceptre's Purity, Malice or Skeletal Warrior Minion). Spear Throw ("base") only from the main hand:
    CalcSetup's default attack. (checked, COV5: PoB adds every equipped item's grantedSkills, Weapon 2 included, with
    no hand test, CalcSetup.lua 1214-1250, Item.lua 2845-2857; poe2db's Sceptres page: "Sceptres can be equipped in
    your main hand or off hand", and no "Grants Skill" line there or in Bases.lua names a hand. That the game itself
    grants the skill from the off hand is not stated anywhere I read: test in game.) None when the skeleton can't
    hold them all."""
    needs: list[tuple[str, str, str]] = []
    kind, _, source = (skeleton.granted_by or "").partition(":")
    if kind in ("base", "bases"):
        needs.append((skeleton.main_skill, kind, source))
    for name in ctx.request.require.skills:
        # (MECHR61: this ascendancy's sources: Exsanguinate comes from a Blood Mage's passive, from a Wand on anyone else)
        if name != skeleton.main_skill and name not in ctx.gems and ctx.skill_source(name, skeleton.ascendancy) is None:
            if granted_sources.suffix_grant(ctx, name):
                continue  # (U270: a rare's suffix gives it, suffix_slots below)
            grants = base_grants(ctx, name)
            held = [g for g in grants if g[1] in (skeleton.weapon, skeleton.offhand)]
            if not held:
                return None
            needs.append((name, *held[0]))
    if granted_sources.suffix_slots(ctx, skeleton) is None:  # (U270: no item of this setup can carry the suffix)
        return None
    hands: list[set[str] | None] = [None, None]
    for skill, kind, item_type in needs:
        hand = grant_hand(kind, item_type, skeleton.weapon)
        if (skeleton.offhand if hand else skeleton.weapon) != item_type:
            return None
        if kind == "bases":
            names = set(ctx.granting_bases(skill, item_type))
            hands[hand] = names if hands[hand] is None else hands[hand] & names
            if not hands[hand]:
                return None
    return tuple(sorted(hands[0] or ())), tuple(sorted(hands[1] or ()))


def fits_holders(ctx: Context, weapon: str | None, offhand: str | None) -> bool:
    held = offhand_types(ctx, weapon, offhand)
    for _, unique in required_holders(ctx):
        option = ctx.unique_option(unique)
        if option is None:
            return False
        if option.type in ("Shield", "Focus", "Quiver") and option.type not in held:
            return False
        if option.type in ctx.data.weapon_types and option.type != weapon and option.type not in held:
            return False
    return True


def central_of(request) -> str | None:
    """(MAINRULE2) The central skill a Continue / focus run starts from (request.origin.central_skill: the earlier
    result's own Skeleton.main_skill, the search's choice), None otherwise. Never a user requirement: the request's one
    skill list is require.skills (THE USER 19 Dec)."""
    origin = getattr(request, "origin", None)
    return getattr(origin, "central_skill", None) or None


def enumerate_skeletons(ctx: Context, skills: list[str], lazy: bool = False) -> tuple[list[Skeleton], list[str]]:
    """`lazy` (FIXUP9; lazy_twins) opens game_rules' lazy pairs (Arcane Archery's Bow + Wand) to every skill."""
    problems: list[str] = []
    ascendancies = usable_ascendancies(ctx)
    if not ascendancies:
        problems.append(getattr(ctx, "ascendancy_conflict", None) or "no allowed ascendancy has passives to allocate")
    skeletons = []
    for skill in dict.fromkeys(skills):
        found = skill_problems(ctx, skill)
        if not found and (djinn := djinn_main.centre(skill)) != skill:
            # (SEARCHB49 row 3) a djinn's Command: the build is set up around the djinn; the Command, a required skill,
            # brings its own notable (Search.setup; skill_problems says when the request bans it)
            if djinn in skills:
                continue
            skill, found = djinn, skill_problems(ctx, djinn)
        if found:
            problems += found
            continue
        if skill in ctx.gems:
            archetypes, found = weapon_archetypes(ctx, skill)
            extra: set[str | None] = set()  # main hands a passive gives an off hand
            dear: list[str] = []
            for ascendancy in ascendancies:
                for weapon, sub, offhand in archetypes:
                    skeletons.append(Skeleton(ctx.class_of[ascendancy], ascendancy, skill, weapon, sub, offhand))
                # off hands a passive allows (Instruments of Power: a Staff with a Focus), the passive required
                for weapon, sub, offhand, passive in passive_offhand_archetypes(ctx, skill, ascendancy, lazy=lazy, dear=dear):
                    skeletons.append(Skeleton(ctx.class_of[ascendancy], ascendancy, skill, weapon, sub, offhand,
                                              **route_fields(passive)))
                    extra.add(weapon)
            problems += [] if archetypes or extra else dear
            problems += [p for p in found if not (extra and p == no_setup(skill))
                         and not any(p.startswith(f"a {w} takes no off-hand weapon") for w in extra)]
            continue
        # A skill only a passive or a unique grants: that source becomes part of the skeleton
        if skill not in ctx.all_gems:  # main_hands reads the skill's gem data by name (or PoB's baseTypeName)
            sources = ", ".join(sorted({s for _, s, _ in ctx.granted_by[skill]}))
            problems.append(f"{skill} is granted ({sources}) but PoB has no gem data for it, so the tool can't score it")
            continue
        # (SEARCHB48) what no allowed weapon setup holds is only said when no other source of the skill gives a setup (a Shield
        # gives Parry: "Parry comes from a Dagger, which no allowed weapon setup holds" was no problem of the request)
        made, unheld = len(skeletons), []
        for kind, source, source_ascendancy in ctx.granted_by.get(skill, []):
            # (ITEMS30, D45) a unique over the budget, or with no known price, that the user didn't require
            if kind == "unique" and (why := afford.dear_sources(ctx, skill).get(source)):
                problems.append(f"{skill} comes from a unique the search won't pick by itself: {why}")
                continue
            if kind == "passive" and source in ctx.compiled.filters.forbidden_passives:
                problems.append(f"{skill} comes from {source}, which the request bans")
                continue
            if kind == "unique" and source in ctx.compiled.filters.forbidden_uniques:
                problems.append(f"{skill} comes from {source}, which the request bans")
                continue
            archetypes, found = weapon_archetypes(ctx, skill, source if kind == "unique" and _is_weapon(ctx, source) else None)
            if kind in ("base", "bases"):  # (some of) this type's bases grant it: that hand holds one of them
                # (a Shield's Parry / Raise Shield: the off hand; a Sceptre's grant: either hand, slot_bases)
                archetypes = [a for a in archetypes if a[0 if grant_hand(kind, source, a[0]) == 0 else 2] == source]
                if not archetypes:
                    unheld.append(f"{skill} comes from a {source}, which no allowed weapon setup holds")
            if kind == granted_sources.MOD:  # (U270: the setups whose items can carry the suffix)
                kinds = granted_sources.suffix_types(ctx, granted_sources.row_of(source))
                if not kinds & {k for k, _ in granted_sources.ARMOUR_SLOTS}:
                    archetypes = [a for a in archetypes if a[0] in kinds or a[2] in kinds]
                if not archetypes:
                    unheld.append(f"{skill} comes from {granted_sources.describe(ctx, skill)}, which no allowed setup can hold")
            usable = [a for a in ascendancies if source_ascendancy in (None, a)
                      or kind == "passive" and a in (ctx.passive_homes(source, source_ascendancy) or ())]
            if not usable:
                problems.append(f"{skill} comes from the {source_ascendancy} passive {source}, which the request doesn't allow")
            named: set[str | None] = set()  # (SEARCHB7) main hands a named_only passive pair gives this granted skill
            for ascendancy in usable:
                for weapon, sub, offhand in archetypes:
                    skeletons.append(Skeleton(ctx.class_of[ascendancy], ascendancy, skill, weapon, sub, offhand,
                                              f"{kind}:{source}"))
                if kind in ("base", "bases", granted_sources.MOD):
                    continue
                for weapon, sub, offhand, passive in passive_offhand_archetypes(
                        ctx, skill, ascendancy, source if kind == "unique" and _is_weapon(ctx, source) else None,
                        named_only=True):
                    skeletons.append(Skeleton(ctx.class_of[ascendancy], ascendancy, skill, weapon, sub, offhand,
                                              f"{kind}:{source}", **route_fields(passive)))
                    named.add(weapon)
            unheld += [p for p in found if not (named and p == no_setup(skill))
                       and not any(p.startswith(f"a {w} takes no off-hand weapon") for w in named)]
        if len(skeletons) == made:
            problems += unheld
    kept = [s for s in skeletons if fits_holders(ctx, s.weapon, s.offhand) and slot_bases(ctx, s) is not None]
    if skeletons and not kept:
        held = [f"{skill} (from {unique})" for skill, unique in required_holders(ctx)]
        held += [f"{n} (from a {' or '.join(t for _, t in base_grants(ctx, n))})" for n in ctx.request.require.skills
                 if n not in ctx.gems and ctx.skill_source(n) is None and base_grants(ctx, n)]
        held += [f"{n} (from {granted_sources.describe(ctx, n)})" for n in ctx.request.require.skills
                 if n not in ctx.gems and granted_sources.suffix_grant(ctx, n)]  # (U270)
        problems.append(f"no weapon setup for the main skill can also hold {', '.join(held)}")
    # (SEARCHB48 row 2) a setup that can't use a required skill in either weapon set (the request forbids swapping, or no
    # single set holds the weapons) goes when another setup can: two Swords for Gladiator's Prowess, not the Sceptre beside
    # them. When none can, they all stay with the problem named, as before
    pairs = [with_swap(ctx, skeleton) for skeleton in kept]
    able = [(s, found) for s, found in pairs if not found and not set_one_skills(ctx, s)]
    swapped = [s for s, _ in able or pairs]
    problems += [p for _, found in able or pairs for p in found]
    # (SEARCH68) a required Persistent skill set 1 can't use (set 2 can't carry it): those skeletons go when another
    # holds it in set 1; when none does, they stay with the problem named (the skill is off there: PoB disables it)
    runs_all = [s for s in swapped if not set_one_skills(ctx, s)]
    if swapped and not runs_all:
        names = sorted({n for s in swapped for n in set_one_skills(ctx, s)})
        problems.append(f"{', '.join(names)} (persistent) can't be used from weapon set 2, and no weapon setup for the "
                        f"main skill holds a weapon {'they' if len(names) > 1 else 'it'} can use in weapon set 1")
    elif runs_all:
        swapped = runs_all
    # (SEARCHD3) required items before the weapons: only skeletons that hold every required weapon / off-hand item (set 1,
    # else weapon set 2 when the request allows a swap); none can: the closest, and the game rule that stops the rest
    swapped, found = required_items.choose(ctx, swapped)
    return swapped, sorted(set(problems + found))


# Item types only an off hand holds (a base of one that grants a skill sits in Weapon 2)
OFFHAND_ONLY = ("Shield", "Focus", "Quiver")


def grant_hand(kind: str, item_type: str, weapon: str | None) -> int:
    """Which hand (0 main, 1 off) holds the base that grants a skill: a Shield / Focus / Quiver the off hand; Spear
    Throw ("base") the main hand; a skill some bases grant ("bases": PoB grants item skills from any slot) the main
    hand if it is that type, else the off hand (slot_bases' docstring has the evidence)."""
    if item_type in OFFHAND_ONLY:
        return 1
    if kind == "bases" and weapon != item_type:
        return 1
    return 0


def _is_weapon(ctx: Context, unique: str) -> bool:
    option = ctx.unique_option(unique)
    return option is not None and option.type in ctx.data.weapon_types


def candidate_skills(ctx: Context) -> list[str]:
    """Main skills to screen when the request doesn't name one: every socketable, allowed active
    skill that isn't a support, meta or pure utility gem."""
    names = []
    for name, gem in ctx.gems.items():
        # Every socketable active skill; the screen drops those PoB gives no damage. Meta gems
        # only trigger other skills, so they aren't main skills themselves.
        # (SEARCHD7, AUDIT49 A49-6) Skills PoB marks HasUsageCondition (Glory, Combo, charges, Requiem: usage.py) are
        # screened too: inner.screen_task meets each with Usage.blockers, the rule a seeded or named main meets, and the
        # objective rates a main one at the rate the build feeds it (Assumptions.glory_main, main_cap's Combo / walking /
        # anguish share, the Wind Serpent's Fury and Charged Staff models). Before, the blanket skip kept all of them out
        # of an open search ("PoB would calculate it as if used at will"), which no longer held.
        types = gem["skillTypes"]
        if gem["support"] or "Meta" in types or name in ctx.compiled.filters.forbidden_gems or name in SCREEN_HELD:
            continue
        if not skill_problems(ctx, name):
            names.append(name)
    return sorted(names)


def granted_candidates(ctx: Context) -> list[str]:
    """(SEARCHD7, AUDIT49 A49-7) Main skills to screen that no socketable gem gives but an item base, a unique or a
    passive grants (Context.granted_by: a Staff's Firebolt, a Wand's Chaos Bolt, Liminal Coil's Coiling Bolts, an
    ascendancy's Elemental Storm, ...). Before, the open screen listed ctx.gems only, so these were mains only when the
    request named one. The same filter as candidate_skills (no support, no meta, not banned) on the skill's own PoB data;
    a skill PoB has no gem data for can't be scored and stays out (enumerate_skeletons says so for a named one). Each is
    screened from its source's skeletons (enumerate_skeletons), which hold or allocate what grants it."""
    names = []
    for name in ctx.granted_by:
        gem = ctx.all_gems.get(name)
        if name in ctx.gems or gem is None or djinn_main.command(name) or gem.get("support") or "Meta" in (gem.get("skillTypes") or []):
            continue
        if name in ctx.compiled.filters.forbidden_gems or name in SCREEN_HELD or skill_problems(ctx, name):
            continue
        if ctx.skill_source(name) is None and not base_grants(ctx, name):  # (every source banned or gone)
            continue
        if triggered_held(ctx, name) or afford.out_of_reach(ctx, name):  # (ITEMS30, D45)
            continue
        names.append(name)
    return sorted(names)


def granted_by_request(ctx: Context) -> dict[str, str]:
    """(MISSING11, U208: an UNDERCOUNT of what the search finds) {a skill the open screen can try as the central one: what grants it}
    for the skills that a passive or a unique the REQUEST requires grants. Who asks for Devotion to the King asks for Queen's
    Procession, but only a skill required by its own name was sure to be tried as the central skill (MAINRULE3). On the gloom swarm's request
    the screen reached 25 of 740 setups, the swarm's not among them, and the build went to Ravenous Swarm, beside which the swarm isn't
    worth sprinting for: 23 DPS from what was asked for (POE2T38743).
    (TRAIN195, A67-659) A djinn's Command (Kelari's Deception) is asked for by its passive too, and tried by its djinn (djinn_main.centre)."""
    asked = {("passive", n) for n in ctx.compiled.request.require.passives} | {("unique", n) for n in ctx.named_uniques}
    if not asked:
        return {}
    tried, out = set(granted_candidates(ctx)), {}
    for name in sorted(ctx.granted_by, key=lambda n: (djinn_main.centre(n) != n, n)):  # (a djinn's own passive before a Command's)
        of = next((s for k, s, _ in ctx.granted_by[name] if (k, s) in asked), None)
        if of is not None and djinn_main.centre(name) in tried:
            out.setdefault(djinn_main.centre(name), of)
    return out


def granted_words(name: str, of: str) -> str:
    """How a note says that the required `of` asks for the skill `name` (granted_by_request)."""
    return f"{'whose Command' if name != of and djinn_main.centre(of) == name else 'which'} your required {of} grants"


def dear_candidates(ctx: Context) -> dict[str, str]:
    """(ITEMS30, D45) {skill: why} of what granted_candidates leaves out for the price of the unique that gives it."""
    if ctx.ssf or ctx.budget == float("inf"):
        return {}
    out = {}
    for name in ctx.granted_by:
        gem = ctx.all_gems.get(name)
        if name in ctx.gems or gem is None or gem.get("support") or "Meta" in (gem.get("skillTypes") or []) \
                or name in ctx.compiled.filters.forbidden_gems or name in SCREEN_HELD or triggered_held(ctx, name):
            continue
        if (why := afford.out_of_reach(ctx, name)) and not skill_problems(ctx, name):
            out[name] = why
    return out


# (SEARCHD7) Granted skills PoB types Triggered whose open-screen main rating would be a flat rate: something else
# triggers them (a Cast-on, an ascendancy's or an item's condition), and with no model for that trigger a main triggered
# skill falls to Assumptions' cooldown fallback, "fires whenever its cooldown allows (its trigger isn't modeled in PoB;
# assumes the build provides the trigger often enough)" (assumptions.py, confidence "theory"): a FLAT RATE where the build
# decides the rate (CLAUDE.md). No socketable gem is Triggered (checked: candidate_skills on a level 99 Stormweaver /
# Titan, none), so the open screen never reached that fallback before A49-7; these stay out of the OPEN screen (a request
# that names one still gets it) until a model rates each one's trigger. TRIGGER_RATED: the ones a model rates as the main
# skill, by the granted effect's id (SEARCHD10; names clash: Choir of the Storm's Lightning Bolt is
# UniqueBreachLightningBoltPlayer, Voltaic Staff's and Earthbound's LightningBoltPlayer, which isn't Triggered):
# Hollow Resonance (HollowResonancePlayer: Assumptions.hollow_main, MECHB78) and every granted main models.GRANTED_MAINS
# rates from the build's other skills (MECH-B's e42142f1, was 5709ca06, TRAIN 165: Choir of the Storm's Lightning Bolt,
# Brutus' Lead Sprinkler's Molten Shower, Tempest Caller's Elemental Storm; 0 with a note where nothing feeds it, never
# the Cooldown cap). For MECH-B (triggered skills from items and passives): the rest stay held until a model rates them.
TRIGGER_RATED = {"HollowResonancePlayer"} | set(models.GRANTED_MAINS)


def central_hold(ctx: Context, name: str) -> str | None:
    """(MAINRULE3; the manager's Q1 decision, 19 Dec) Why the open screen never tries required skill `name` as the central
    skill (the one the build is set up around), in plain words, or None when it is a candidate as far as the skill itself
    goes. A known OVERCOUNT as the centre comes first (SCREEN_HELD, UNCAPPED_MAIN: it must not win the screen), then a
    granted skill whose trigger nothing models (triggered_held: its rate would be a guess), then what the skill is (a
    support, a meta skill), then skill_problems. The request's own screen filters (minions / Spell / Attack / a required
    weapon) are Run.skeletons'."""
    if name in SCREEN_HELD:
        return f"{name} {SCREEN_HELD[name]}"
    if name in UNCAPPED_MAIN:
        return f"{name} {UNCAPPED_MAIN[name]}"
    gem = ctx.gems.get(name) or ctx.all_gems.get(name) or {}
    if gem.get("support"):
        return f"{name} is a support"
    if "Meta" in (gem.get("skillTypes") or []):
        return f"{name} is a meta skill: it deals its damage through the skills socketed in it"
    if name not in ctx.gems and triggered_held(ctx, name):
        return (f"something else triggers {name}, and nothing models that trigger yet, so its rate as the central skill "
                "would be a guess (it stays in the build beside the central skill)")
    if found := skill_problems(ctx, name):
        return "; ".join(found)
    return None


def triggered_held(ctx: Context, name: str) -> bool:
    """Is `name` a Triggered granted skill the open screen leaves out (see above)? Every gem PoB has under that name (or
    baseTypeName) is read by its id: the name is held while any of them is Triggered and not TRIGGER_RATED."""
    gems = [g for g in ctx.data.gems if name in (g.get("name"), g.get("baseTypeName"))] or [ctx.all_gems.get(name) or {}]
    return any("Triggered" in (g.get("skillTypes") or []) and g.get("grantedEffectId") not in TRIGGER_RATED for g in gems)


def triggered_held_names(ctx: Context, ascendancy: str | None = None) -> list[str]:
    """The granted skills triggered_held leaves out of this request's open screen (for its note): those an item or
    `ascendancy`'s own passives would grant."""
    return sorted(n for n, sources in ctx.granted_by.items() if n not in ctx.gems and n in ctx.all_gems
                  and triggered_held(ctx, n)
                  and not (ctx.all_gems[n].get("support") or "Meta" in (ctx.all_gems[n].get("skillTypes") or []))
                  and any(kind != "passive" or source_asc in (None, ascendancy) for kind, _, source_asc in sources))
