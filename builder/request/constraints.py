"""Compile a BuildRequest against game data into the three constraint layers of PLAN.md §4:

1. Filters: what the search may never propose (banned gems, passives, uniques, ...).
2. Penalties: normalized floor deficits that steer the search toward feasible builds.
3. Checks: the final Requested vs Delivered table, run on a build's facts (bridge `facts`).

Unknown or misspelled names are errors with suggestions; nothing is silently dropped.
"""

from __future__ import annotations

import difflib
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache

from builder.data import GameData
from builder.request.schema import BuildRequest, DamageType, DefenceStyle, Offhand, WeaponSwap

FACT_FIELDS = [
    "FullDPS", "CombinedDPS", "Minion.CombinedDPS", "Life", "EnergyShield", "Mana", "Ward", "Armour", "Evasion",
    "FireResist", "ColdResist", "LightningResist", "ChaosResist", "PhysicalMaximumHitTaken",
    "FireMaximumHitTaken", "ColdMaximumHitTaken", "LightningMaximumHitTaken", "ChaosMaximumHitTaken",
    "EffectiveBlockChance", "EffectiveProjectileBlockChance", "EvadeChance", "SpiritUnreserved", "Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt",
    "MovementSpeedMod",  # (the movement speed floor, THE USER 23 Nov: objective.with_movement)
    "CritExtraDamageReduction",  # (MECHC85: boss_hits.crit_more, the survive check's critting row)
    "ItemRarityIncrease", "ItemRarityExclusive", "ItemRarityBlocked",  # (REQ1: the item rarity floor, bridge.setItemRarity)
]
RESIST_STAT = {d: f"{d.value.capitalize()}Resist" for d in DamageType}
MAX_HIT_STAT = {d: f"{d.value.capitalize()}MaximumHitTaken" for d in DamageType}
# Skill types whose gems the player doesn't press
NOT_A_BUTTON = {"Persistent", "Meta", "Triggered", "InbuiltTrigger"}
# ... except Invocations: meta skills you press to release the Energy they stored ("Using the
# Invocation once sufficient Energy is gathered will consume the Energy to trigger socketed Spells")
PRESSED_META = "Invocation"
# ... and totems: you raise a totem meta (Spell Totem, Ancestral Warrior Totem, Mortar Cannon) by pressing it, and the
# totem uses the skills socketed in it
PRESSED_TOTEM = "SummonsTotem"
# ... and meta Attacks and Warcries you use, which trigger what's socketed in them: Pounce (a Werewolf slam), Hand of
# Chayula (a Strike), Ferocious Roar (a Bear warcry). A Persistent meta (Called Shots, Mirage Archer) is no button.
PRESSED_META_USES = {"Attack", "Warcry"}
# ... and persistent buffs you press to release what they stored ("Using this Skill releases the
# stored damage as a nova of spikes"): their buff reserves Spirit, their use is a button
# (MECHR55 row 2) and Convalescence, whose gem grants a pressable "instantly begin Recharging Energy Shield" skill
# (ConvalescenceActivePlayer: Buff / Cooldown, not Triggered; inner.HIT_GATED_PRESSES charges its presses)
# (MECHR56 row 1, builder/search/persist_press.py's note) and the Banners: the gem's Persistent half only builds Glory
# ("When you have maximum Glory, you can place an inspiring Banner"); the placing (WarBannerPlayer / DefianceBannerPlayer
# / DreadBannerPlayer: Banner, Buff, castTime 0.5, not Triggered) is pressed, and the Banner's buff exists only placed
PRESSED_PERSISTENT = {"Iron Ward", "Plague Bearer", "Savage Fury", "Convalescence", "War Banner", "Defiance Banner",
                      "Dread Banner"}
OFFHAND_TYPES = {Offhand.SHIELD: {"Shield"}, Offhand.FOCUS: {"Focus"}, Offhand.QUIVER: {"Quiver"}}


@dataclass
class Issue:
    level: str  # "error" or "warning"
    field: str
    message: str


@dataclass
class Filters:
    ascendancies: list[str]
    forbidden_gems: set[str] = field(default_factory=set)
    forbidden_passives: set[str] = field(default_factory=set)
    forbidden_uniques: set[str] = field(default_factory=set)
    forbidden_item_classes: set[str] = field(default_factory=set)
    forbidden_augments: set[str] = field(default_factory=set)


@dataclass
class Penalty:
    label: str
    stat: str
    floor: float
    # A floor the search strives for without requiring it (the manager's ruling on THE USER's survive default, 23 Nov:
    # "should still STRIVE to make the build tanky enough", with an exception for builds that kill "faster than they
    # can retaliate"): it scores as a floor (objective.Objective.soft_deficits) but never makes a build infeasible, and
    # its row warns instead of failing (soft_check). CompiledRequest.soft_penalties holds them
    soft: bool = False

    def deficit(self, stats: dict) -> float:
        value = stats.get(self.stat)
        value = value if isinstance(value, (int, float)) else 0.0
        return max(0.0, self.floor - value) / max(self.floor, 1.0)


@dataclass
class CheckResult:
    label: str
    requested: str
    delivered: str
    ok: bool | None  # None: not checked yet (or a soft floor not met: `warning` says by how much)
    note: str = ""
    warning: str = ""  # a soft floor's plain warning when it isn't met (soft_check); the result is still delivered
    have: float | None = None  # (UI10) a floor's row: the figure `delivered` shows rounded (run.whole_below reads it)


Check = Callable[[dict], CheckResult]


@dataclass
class CompiledRequest:
    request: BuildRequest
    issues: list[Issue]
    filters: Filters
    penalties: list[Penalty]
    checks: list[Check]
    owned: list = field(default_factory=list)  # OwnedRead per request.owned_items (builder/request/owned.py), read
    soft_penalties: list[Penalty] = field(default_factory=list)  # (Penalty.soft: scored, never required)
    # (SLOTS1) the request's slot picks as the search reads them (builder/request/slot_picks.compile_picks)
    picks: dict = field(default_factory=dict)
    # (SQUIRE2) OwnedRead per item your Squire wears (request.owned_items with wearer "squire": squire_items.compile_items)
    squire_owned: list = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.level == "error"]

    def feasibility_penalty(self, stats: dict) -> float:
        return sum(penalty.deficit(stats) for penalty in self.penalties)

    def check(self, facts: dict) -> list[CheckResult]:
        # (UI9; UIBREAK2 F32) the floors' derived stats, as the search's objective makes them (MovementSpeedIncrease,
        # LifePlusEnergyShield), when the facts lack them: Check a build reads PoB's own fields only, so its movement
        # row said "delivered 0" beside a card of -3. Added to a copy; facts that have them keep theirs
        stats = facts.get("stats") or {}
        if (MOVEMENT_STAT not in stats and "MovementSpeedMod" in stats) or ("LifePlusEnergyShield" not in stats and "Life" in stats):
            from builder.search.objective import with_life_es, with_movement

            extra = with_life_es(with_movement(dict(stats)))
            facts = {**facts, "stats": {**extra, **stats}}
        return [check(facts) for check in self.checks]


# Facts helpers ---------------------------------------------------------------------------------


# (THE USER 23 Nov ~01:00) the default movement speed floor's stat: increased movement speed net of armour penalties,
# (PoB's MovementSpeedMod - 1) x 100 (objective.with_movement); applied from this level up ("outside of the campaign":
# the campaign ends around level 60-65; LOW, a reading of the user's words)
MOVEMENT_STAT = "MovementSpeedIncrease"
# (REQ1; THE USER 18 Dec 2026) the item rarity floor's stat: increased Rarity of Items found as the game applies it
# (bridge.setItemRarity: PoB's EffectiveLootRarityMod with its unparsed exclusion lines put right)
RARITY_STAT = "ItemRarityIncrease"
RARITY_LABEL = "Item rarity (% increased)"
ENDGAME_LEVEL = 65


def rarity_check(penalty: Penalty, facts: dict) -> CheckResult:
    """(REQ1) the item rarity floor's row: met, or short by how many points; the note says what counts."""
    stats = facts.get("stats") or {}
    have = stat(facts, RARITY_STAT)
    ok = have >= penalty.floor
    delivered = fmt(have) if ok else f"{fmt_against(have, penalty.floor)} (short by {fmt_gap(penalty.floor - have)})"
    note = ("increased Rarity of Items found from every source Path of Building applies (gear, passives, jewels, "
            "flasks and charms as the build's config uses them); conditional rarity (on Low Life, while a flask is "
            "active) counts only when the config has the condition on, and rarity from what kills an enemy (a "
            "Critical Hit, a Shocked or Frozen enemy) isn't counted")
    if stat(facts, "ItemRarityExclusive"):
        note += "; an item's 'Your other Modifiers to Rarity of Items found do not apply': only its own rarity counts"
    if stat(facts, "ItemRarityBlocked"):
        note += "; 'You cannot increase the Rarity of Items found': no increase counts"
    if RARITY_STAT not in stats:
        note += "; this build's facts carry no rarity reading (read as 0)"
    return CheckResult(penalty.label, f"≥ {fmt(penalty.floor)}", delivered, ok, note)


def mapping_packs(request: BuildRequest) -> bool:
    """(R10 MAP1: builder/search/packs.py) whether the request's enemy is the map packs: objective "mapping", no boss
    named, the pack model on."""
    from builder.search import packs, recovery

    return (packs.MAP_PACKS and recovery.MOM_MAPPING_PROFILE and not getattr(request, "boss", None)
            and str(getattr(request, "objective", "") or "") in ("mapping", "Objective.MAPPING"))


def survive_label(request: BuildRequest, damage: str) -> str:
    """The survive floor's row label: the boss's hit, or (mapping_packs) a map monster's."""
    return f"Survives {'a map monster' if mapping_packs(request) else 'the boss'}'s {damage.capitalize()} hit"


def survive_floors(request: BuildRequest) -> dict[DamageType, float]:
    """The survive floor's max-hit floors: one ordinary hit of each type the request's boss deals, headline reading
    (boss_hits.hit_sizes; the default boss is the Pinnacle worst case). The red-flash nukes are not in it."""
    from builder.search import boss_hits, bosses

    if mapping_packs(request):  # (R10 MAP1, THE USER 12 Dec: "Use the mapping profile": one map monster's hit)
        from builder.search import packs, recovery

        sizes = packs.survive_hits(min(request.level or 0, recovery.MAPPING_MAX_LEVEL),
                                   getattr(request, "map_juice", None))
        return {DamageType(t.lower()): round(hit) for t, hit in sizes.items() if hit > 0}
    sizes = boss_hits.hit_sizes(request.boss or bosses.DEFAULT)
    return {DamageType(t.lower()): round(hit) for t, hit in sizes.items() if hit > 0}


SOFT_NOTE = ("A default the search strives for, not a requirement (the request's survive_boss_hits; off = glass cannon; "
             "an explicit max-hit floor is a hard one): a build that can't meet it is still delivered, with this warning.")


def short_text(label: str, have: float, want: float) -> str:
    """'Fire max hit 4,200 of 8,993 (4,793 short, 53%)': a soft floor not met, and by how much."""
    return (f"{label} max hit {fmt_against(have, want)} of {fmt(want)} ({fmt_gap(want - have)} short, "
            f"{(want - have) / max(want, 1.0):.0%})")


def soft_check(penalty: Penalty, have: float) -> CheckResult:
    """A soft floor's row (Penalty.soft): ok when met; else ok None (not a failure: the result is still delivered and
    no requirement counts as broken) with a plain warning naming the type and how far short it is."""
    requested = f"≥ {fmt(penalty.floor)} (strived for)"
    if have >= penalty.floor:
        return CheckResult(penalty.label, requested, fmt(have), True, SOFT_NOTE)
    kind = (penalty.label.removeprefix("Survives the boss's ").removeprefix("Survives a map monster's ")
            .removesuffix(" hit"))
    warning = "WARNING: " + short_text(kind, have, penalty.floor) + ": one such hit kills the build"
    return CheckResult(penalty.label, requested, f"{fmt_against(have, penalty.floor)}: {warning}", None, SOFT_NOTE, warning)


# (SEARCH61; RAMP11's question, the manager's 12:33 4 Dec ruling) a build's main skill is the AUTHOR'S OWN PICK: the
# skill PoB computes the main group on (its mainActiveSkill), not the group's first active gem. 34 of NINJA1's 284 codes
# put a meta gem first in the main group (Cast on Critical, Spell Totem, Hollow Form, Ancestral Warrior Totem, ...); PoB's
# pick there is the skill it carries in 26 of them (5b81ee7c0b: Skyfall), the meta itself in 8 (POE2T11258). The first
# gem named the meta in all 34. ON by default since SEARCH64 (the manager's 16:41 5 Dec approval on SEARCH63's
# 21-build read: 10 the same, 7 higher incl. 69b25958d1's 0-DPS meta main x52.0, 3 lower within 2%, none past noise);
# POE2_MAIN_AUTHOR_PICK=0 = the group's first active gem, as before
AUTHOR_PICK = os.environ.get("POE2_MAIN_AUTHOR_PICK", "1") != "0"


def main_skill(facts: dict) -> str | None:
    """The build's main skill: the main group's first enabled active gem; with AUTHOR_PICK, the gem of the skill the
    author picked in that group (the facts' mainActiveGem, the bridge's displaySkillList entry), when it is an enabled
    active gem of the group (else the first, as before: an item- or tree-granted pick, or facts from an older bridge)."""
    for group in facts["skillGroups"]:
        if group["main"]:
            active = [gem["name"] for gem in group["gems"] if gem.get("enabled", True) and not gem["support"]]  # (MAINRULE5: as the bridge, enabled unless false)
            pick = group.get("mainActiveGem")
            if AUTHOR_PICK and pick and pick in active:
                return pick
            return active[0] if active else None
    return None


# (SEARCHD12; THE USER's ruling 9 Dec ~12:00, via the manager 12:02) 'minions required' on a request with NO named main
# skill means a MINION-DAMAGE build: the build's main damage comes from minions; a utility minion (Pain Offering, COV76's
# bt3) or a token minion beside a non-minion main doesn't meet it. Read: the main skill carries the minion mechanic (tag
# or skill type, as the mechanics check) and PoB's minion DPS for it (Minion.CombinedDPS) is above 0 and at least the
# player's own (CombinedDPS) on that main.
MINION_MECHANIC = "minion"


def minion_damage_main(facts: dict, carriers: dict[str, set[str]]) -> bool:
    main = main_skill(facts)
    if not main or MINION_MECHANIC not in carriers.get(main, ()):
        return False
    minion = stat(facts, "Minion.CombinedDPS")
    return minion > 0 and minion >= stat(facts, "CombinedDPS")


def presses(gem: dict) -> bool:
    """Is this gem (from facts or game data) a skill the player presses? Invocations and
    persistent buffs released by using them are; other persistent, meta and triggered skills and
    supports aren't."""
    if gem.get("itemTriggered"):  # (ROLES12: an item line triggers it, the bridge's facts flag: not a button)
        return False
    types = set(gem["skillTypes"])
    return not gem["support"] and (PRESSED_META in types or PRESSED_TOTEM in types or gem["name"] in PRESSED_PERSISTENT
                                   or ("Meta" in types and bool(types & PRESSED_META_USES) and "Persistent" not in types)
                                   or not types & NOT_A_BUTTON)


def meta_socketed(names: list[str], gems: dict[str, dict]) -> set[str]:
    """Of these required skills, the spells the search sockets into a required meta skill that
    gains Energy (Cast on Critical, an Invocation), which triggers them: they aren't pressed."""
    def types(name: str) -> set[str]:
        return set((gems.get(name) or {}).get("skillTypes") or [])

    if not any({"Meta", "GeneratesEnergy"} <= types(n) for n in names):
        return set()
    return {n for n in names if "Meta" not in types(n) and {"Spell", "Triggerable"} <= types(n)}


def item_skill_used(group: dict, gem: dict, used: bool, pressed: set[str] | frozenset[str]) -> bool:
    """Does the build press this item-granted skill (THE USER, 14 Nov: "Count it if used": an item-granted skill the build
    actually presses counts toward the button cap; one it never uses, an idle shield's Raise Shield, doesn't)? Yes when
    it is the main skill, a damage skill counted in Full DPS (its damage is counted at a use rate, so it is pressed), a
    skill the build presses for its effect (`pressed`: the search's chosen press rates, build.item_presses' rates such as
    Bastion of Light's Raise Shield taps, and the item skills a probe found the build's score uses: gems.pressed_item_skills,
    passed in the facts as "pressedSkills"), or a granted meta with a skill in it (as before)."""
    if "Meta" in gem["skillTypes"]:
        return used
    return bool(group.get("main")) or bool(group.get("fullDPS")) or gem["name"] in pressed


def player_buttons(facts: dict, pressed: set[str] | None = None) -> list[str]:
    """Skills the player presses: Invocations, and active skills that aren't persistent, meta or
    triggered (also by a meta skill in their group). An item-granted skill is one when the build uses it
    (item_skill_used; `pressed` defaults to the facts' "pressedSkills", which the search fills); a pressed meta a
    passive or item grants (Hollow Form, channelled) is one; so is a damage flask (facts "damageFlasks") and each minion
    Command the build presses (facts "pressedCommands", R102-49)."""
    pressed = set(facts.get("pressedSkills") or ()) if pressed is None else set(pressed)
    names: list[str] = []
    for group in facts["skillGroups"]:
        if not group["enabled"]:
            continue
        gems = [g for g in group["gems"] if g["enabled"]]
        triggered_by_meta = any("Meta" in g["skillTypes"] for g in gems if not g["support"])
        used = len([g for g in gems if not g["support"]]) > 1  # (a granted meta with nothing in it isn't pressed)
        for gem in gems:
            if not presses(gem) or (triggered_by_meta and "Meta" not in gem["skillTypes"]):
                continue
            if group["fromItem"] and not item_skill_used(group, gem, used, pressed):
                continue
            if gem["name"] not in names:
                names.append(gem["name"])
    # (SEARCH44, THE USER 27 Nov ~10:45) a flask the build drinks for its damage, e.g. "Flask: Melting Maelstrom" (the
    # search fills "damageFlasks": gems.damage_flask_buttons)
    # search fills "damageFlasks": gems.damage_flask_buttons; MECH-C's flasks.damage_flasks_of publishes each as a row
    # with its "name", counted as "Flask: <name>": damage_flask_button)
    # (MECHD31; RESEARCH102 R102-49, HIGH: every minion Command is its own player skill on its own skill-bar slot) each
    # Command the build presses is a button (the search fills "pressedCommands": gems.pressed_commands), gem minions too
    names += [c for c in dict.fromkeys(facts.get("pressedCommands") or ()) if c not in names]
    flasks = [damage_flask_button(n) for n in facts.get("damageFlasks") or ()]
    names = names + [n for n in dict.fromkeys(flasks) if n and n not in names]
    # (R10 NEWS2) presses 1.0 ascendancy nodes grant (facts "grantedButtons": master_at_arms.granted_buttons, A67-71)
    return names + [n for n in dict.fromkeys(facts.get("grantedButtons") or ()) if n not in names]


def damage_flask_button(entry) -> str | None:
    """A damage flask's button name: "Flask: <name>" from a row with a "name" (MECH-C's flasks.damage_flasks_of) or the
    name already made (gems.damage_flask_buttons). A row measured at no damage gained ("damage" or "dps" 0, or "counts" False)
    is free; an unmeasured one (no number) counts (MECHC71's rule, the manager 27 Nov). A row marked "own" (its OWN line
    deals damage or adds Rage: Melting Maelstrom, Blood of the Warrior) always counts (THE USER, 29 Nov ~08:45; MECHC86)."""
    if isinstance(entry, dict):
        # (SEARCH47, settled with MECHC73's published rows: flasks.damage_flasks_of names it "dps"; "damage" kept)
        damage = entry.get("damage", entry.get("dps"))
        if not entry.get("name") or (not entry.get("own") and (entry.get("counts") is False or (
                isinstance(damage, (int, float)) and not isinstance(damage, bool) and damage <= 0))):
            return None
        entry = str(entry["name"])
    return entry if entry.startswith("Flask: ") else f"Flask: {entry}"


def enabled_gems(facts: dict) -> list[dict]:
    return [g for group in facts["skillGroups"] if group["enabled"] for g in group["gems"] if g["enabled"]]


def stat(facts: dict, name: str) -> float:
    value = facts["stats"].get(name)
    if value in ("inf", "-inf"):
        return float(value)
    return value if isinstance(value, (int, float)) else 0.0


def fmt(value: float) -> str:
    return "∞" if value == float("inf") else f"{value:,.0f}"


def fmt_against(have: float, floor: float) -> str:
    """(UI10; FRESH_AUDIT A10: "at least 25, delivered 25, FAIL" on 24.6) A figure shown beside the floor it is judged by:
    whole as everywhere else, with decimals only when the whole number would read as meeting a floor it misses."""
    if have >= floor or have != have or have == float("-inf"):
        return fmt(have)
    for digits in range(4):
        text = f"{have:,.{digits}f}"
        if float(text.replace(",", "")) < floor:
            return text
    return f"just under {fmt(floor)}"


def fmt_gap(gap: float) -> str:
    """(UI10; A10) How far short a floor is: whole, or with decimals when it would read 0."""
    for digits in range(4):
        text = f"{gap:,.{digits}f}"
        if gap <= 0 or float(text.replace(",", "")) > 0:
            return text
    return "under 0.001"


def listing(names: list[str] | set[str]) -> str:
    return ", ".join(sorted(names)) if names else "none"


# Passive names -----------------------------------------------------------------------------------


def requirable(node: dict) -> bool:
    """A node a request may require or ban by name: a notable or keystone, or (GGG2) an option of a choose-one node
    (isMultipleChoiceOption: PoB types them Normal; 1.0's Redblade, Bannerlord of the Karui, ...; 0.5's Bleeding
    Concoction, Choice of Power, ...). The search's ascendancy round allocates options and keeps the required ones
    (builder/search/tree.py _ascendancy_round: options per multiple-choice node, `required` by name), and the page
    offers 1.0's options as pickable nodes (TREE10UI)."""
    return node["type"] in ("Keystone", "Notable") or bool(node.get("isMultipleChoiceOption"))


def passive_names(data: GameData) -> list[str]:
    """Every notable and keystone name a request may require or ban: the tree's, plus the versions
    of a few nodes near the class starts that some classes get instead (Vile Wounds is Eagle Eye
    for a Huntress)."""
    names = {n["name"] for n in data.tree["nodes"] if requirable(n) and n["name"]}
    for node in data.tree["nodes"]:
        if requirable(node):
            names |= {v["name"] for v in (node.get("variants") or {}).values() if v.get("name")}
    return sorted(names)


@lru_cache(maxsize=4)
def passive_rules(data: GameData) -> dict[str, dict]:
    """Where a passive name exists, for the names that aren't available everywhere:
    {name: {"ascendancies": [...] | None, "classes": [...] | None, "note": str}}.

    `ascendancies`: only these ascendancies have a node of that name (ascendancies sharing a start
    node, like Lich and Abyssal Lich, count as one); None if a node outside the ascendancies has it.
    `classes`: only these classes have it; None if every class does. A node near a class start can
    be another passive for some classes: its base name exists for every other class, the version
    only for that class."""
    all_classes = set(data.classes)
    groups = ascendancy_groups(data)
    found: dict[str, dict] = {}
    for node in data.tree["nodes"]:
        if not requirable(node) or not node["name"]:
            continue
        variants = node.get("variants") or {}
        # (MECH141, JEWEL17's find) a variant keyed by an ASCENDANCY (Abyssal Lich's options on Lich's nodes; the tree
        # dump keeps them since MECH141's bridge change): that ascendancy gets the variant, the rest of its group the
        # base node; a class key works as before
        by_asc = {key: v for key, v in variants.items() if key not in all_classes}
        by_class = {key: v for key, v in variants.items() if key in all_classes}
        home = groups.get(node["ascendancy"], {node["ascendancy"]}) if node.get("ascendancy") else None
        entries = [(node["name"], all_classes - set(by_class) if by_class else all_classes,
                    home - set(by_asc) if home is not None else None)]
        entries += [(v["name"], {cls}, home) for cls, v in by_class.items() if v.get("name")]
        entries += [(v["name"], {owner} if (owner := ascendancy_class(data, asc)) else all_classes, {asc})
                    for asc, v in by_asc.items() if v.get("name")]
        for name, classes, ascendancies in entries:
            seen = found.setdefault(name, {"ascendancies": set(), "outside": False, "classes": set(), "notes": []})
            if ascendancies is not None:
                seen["ascendancies"] |= ascendancies
            else:
                seen["outside"] = True
            seen["classes"] |= classes
            for cls, v in variants.items():
                if name == node["name"]:
                    seen["notes"].append(f"{cls} gets {v['name']} in its place")
                elif name == v["name"]:
                    seen["notes"].append(f"{cls} gets it in place of {node['name']}")
    rules = {}
    for name, seen in found.items():
        ascendancies = None if seen["outside"] else sorted(seen["ascendancies"])
        classes = None if seen["classes"] >= all_classes else sorted(seen["classes"])
        if ascendancies is not None or classes is not None:
            rules[name] = {"ascendancies": ascendancies, "classes": classes, "note": "; ".join(dict.fromkeys(seen["notes"]))}
    return rules


def ascendancy_class(data: GameData, ascendancy: str) -> str | None:
    """The class an ascendancy belongs to (data.tree's classes), or None (MECH141)."""
    for cls in data.tree["classes"]:
        if any(asc["name"] == ascendancy for asc in cls["ascendancies"]):
            return cls["name"]
    return None


@lru_cache(maxsize=4)
def ascendancy_groups(data: GameData) -> dict[str, set[str]]:
    """Ascendancy -> the ascendancies sharing its start node, itself included. An alternate
    ascendancy (Abyssal Lich) has no nodes of its own: it uses the other's (Lich), which PoB
    switches to the alternate's version when it is selected."""
    by_start: dict[int, set[str]] = {}
    for cls in data.tree["classes"]:
        for asc in cls["ascendancies"]:
            by_start.setdefault(asc["startNode"], set()).add(asc["name"])
    return {name: group for group in by_start.values() for name in group}


@lru_cache(maxsize=4)
def choice_groups(data: GameData) -> dict[str, dict]:
    """(GGG3, UIBREAK3 G1-G3) The tree's choose-one nodes by name: {parent name: {"options": [option names], "parents":
    {node ids}}}. Kept general for a name that is a parent in more than one place. The parents an option sits under
    are in option_parents()."""
    nodes = {n["id"]: n for n in data.tree["nodes"]}
    groups: dict[str, dict] = {}
    for node in nodes.values():
        if not node.get("isMultipleChoice") or not node.get("name"):
            continue
        options = [nodes[j]["name"] for j in node.get("linked") or []
                   if nodes.get(j, {}).get("isMultipleChoiceOption") and nodes[j].get("name")]
        entry = groups.setdefault(node["name"], {"options": [], "parents": set()})
        entry["options"] += [o for o in options if o not in entry["options"]]
        entry["parents"].add(node["id"])
    return groups


@lru_cache(maxsize=4)
def option_parents(data: GameData) -> dict[str, frozenset[str]]:
    """(GGG3) Option name -> the names of the choose-one nodes it is an option of, for names that exist ONLY as
    options (a name that is also an ordinary node somewhere is left out: requiring it needn't take the option)."""
    nodes = {n["id"]: n for n in data.tree["nodes"]}
    parents: dict[str, set[str]] = {}
    plain: set[str] = set()
    for node in nodes.values():
        name = node.get("name")
        if not name:
            continue
        if not node.get("isMultipleChoiceOption"):
            plain.add(name)
            continue
        parents.setdefault(name, set()).update(
            nodes[j]["name"] for j in node.get("linked") or [] if nodes.get(j, {}).get("isMultipleChoice"))
    return {name: frozenset(p) for name, p in parents.items() if name not in plain and p}


def choice_issues(data: GameData, required: list[str], forbidden: list[str]) -> list[Issue]:
    """(GGG3, UIBREAK3 G1 / G2 / G3) Choose-one requests the game can't give:
    G1 two options of ONE choose-one node both required (only one can be taken: PoB's PassiveSpec AllocNode
       deallocates the other options when one is allocated, and the game offers one choice);
    G2 an option required while its choose-one node is banned (the option sits under the node: PoB asserts an
       allocated parent);
    G3 a choose-one node required with EVERY one of its options banned: the game won't let you take the node without
       picking one of its options (THE USER, 11 Dec 2026, from play: "No, must pick one"; relayed by the manager 11:06,
       which supersedes GGG4's warning 2d5430dc7). PoB 0.23.1's PassiveSpec charges the node 1 point and never requires
       an option, so the search keeps a parent with no option out itself (builder/search/tree.py)."""
    issues: list[Issue] = []
    under = option_parents(data)
    groups = choice_groups(data)
    banned = set(forbidden)
    by_parent: dict[str, list[str]] = {}
    for name in dict.fromkeys(required):
        parents = under.get(name)
        if not parents:
            continue
        if len(parents) == 1:
            by_parent.setdefault(next(iter(parents)), []).append(name)
        if parents <= banned:
            issues.append(Issue("error", "require.passives", f"{name} is an option of {listing(parents)}, which this "
                                f"request bans: the option can't be taken without it. Drop the ban, or drop {name}."))
    for parent, names in by_parent.items():
        if len(names) > 1:
            count = len(groups.get(parent, {}).get("options") or [])
            issues.append(Issue("error", "require.passives", f"Only one of {parent}'s {count} options can be taken, but "
                                f"this request requires {listing(names)}. Keep one."))
    for name in dict.fromkeys(required):
        group = groups.get(name)
        if group and group["options"] and set(group["options"]) <= banned:
            issues.append(Issue("error", "require.passives", f"A choose-one passive must take one of its options: "
                                f"{name} is required but all of its options are banned ({listing(group['options'])}). "
                                "Unban at least one."))
    return issues


def choice_parent_options(data: GameData) -> dict[int, frozenset[int]]:
    """(GGG5) {choose-one parent's node id: the ids of its options}, from the tree the search reads (isMultipleChoice /
    isMultipleChoiceOption, linked)."""
    nodes = {n["id"]: n for n in data.tree["nodes"]}
    return {i: frozenset(j for j in n.get("linked") or [] if nodes.get(j, {}).get("isMultipleChoiceOption"))
            for i, n in nodes.items() if n.get("isMultipleChoice")}


def bare_choice_check(data: GameData) -> Check:
    """(GGG5; THE USER, 11 Dec 2026, from play: a choose-one passive "must pick one" of its options; the manager 11:06)
    The end check: every allocated choose-one passive holds one of its options. PoB charges a bare parent a point and
    grants nothing; the game can't take it at all. Passes trivially on a build with no choose-one passive."""
    parents = choice_parent_options(data)
    names = {n["id"]: n["name"] for n in data.tree["nodes"]}

    def run(f: dict) -> CheckResult:
        held = {p.get("id") for p in f["passives"]}
        bare = sorted(names.get(i, str(i)) for i, opts in parents.items() if i in held and not opts & held)
        return CheckResult("Choose-one passives", "each with one of its options",
                           f"none chosen for {listing(bare)}" if bare else "every one has an option", not bare)
    return run


# Compiler --------------------------------------------------------------------------------------


class _Names:
    """Case-insensitive name lookup with suggestions."""

    def __init__(self, names: list[str]) -> None:
        self.by_lower = {name.lower(): name for name in names}

    def resolve(self, name: str) -> str | None:
        return self.by_lower.get(name.strip().lower())

    def suggest(self, name: str) -> list[str]:
        close = difflib.get_close_matches(name.lower(), list(self.by_lower), n=3, cutoff=0.6)
        return [self.by_lower[c] for c in close]


def _preview_on(request: BuildRequest) -> bool:
    from builder import preview

    return preview.on(request)


def _preview_uniques() -> set[str]:
    from builder import preview

    return set(preview.unique_names())


def fold_skill_parts(request: BuildRequest, data: GameData) -> tuple[BuildRequest, list[Issue]]:
    """(MAINRULE3; THE USER 14 Dec, "every granted skill must be choosable") A request that names a skill's PART (Archon of
    Chayula's tornado "Chayula's Will": builder/data/skill_parts) names the gem it comes with, which is the thing a build
    can hold: the part is folded onto its gem in the required / banned skills and the per-skill support pins / bans, each
    with a warning saying so. A real skill of that name always wins. Returns (the request, the warnings); the request
    itself when nothing names a part. A SUPPORT's part (Doom Blast) isn't folded (which tier of the support is meant isn't
    known): compile_request refuses it naming the support."""
    from builder.data import skill_parts

    by_lower = {part.lower(): (part, gem) for part, gem in skill_parts.part_names(data.active_skills).items()}
    # (MECHR61, THE USER 14 Dec, "every granted skill must be choosable") the name an item's "Grants Skill" line uses, where
    # the gem list has another (PoB's baseTypeName: The Last Lament's "Compose Requiem" is gem Requiem, Penance's "Load
    # Graven Stakes" Graven Stakes, a Sceptre's "Skeletal Warrior Minion" Skeletal Warrior), was refused as unknown
    called = {alias.lower(): (alias, g["name"]) for g in data.gems
              if not g["support"] and (alias := g.get("baseTypeName")) and alias != g["name"] and "{" not in alias
              and not g["name"].startswith("[")}
    by_lower = {**called, **by_lower}
    if not by_lower:
        return request, []
    real = {name.lower() for name in data.active_skills}
    issues: list[Issue] = []

    def fold(name: str, field_name: str, verb: str) -> str:
        key = name.strip().lower()
        if key in real or key not in by_lower:
            return name
        part, gem = by_lower[key]
        issues.append(Issue("warning", field_name, f"{part} is the name items use for {gem}, so this request {verb} {gem}."
                            if called.get(key) == (part, gem) else
                            f"{part} is part of {gem} (it comes with it and can't be had apart), so this request {verb} {gem}."))
        return gem

    def folded(names: list[str], field_name: str, verb: str) -> list[str]:
        return list(dict.fromkeys(fold(n, field_name, verb) for n in names))

    if not any(n.strip().lower() in by_lower and n.strip().lower() not in real for n in
               [*request.require.skills, *request.forbid.skills, *(p.skill for p in request.skill_supports),
                *(b.skill for b in request.skill_banned_supports)]):
        return request, []
    require = request.require.model_copy(update={"skills": folded(request.require.skills, "require.skills", "requires")})
    forbid = request.forbid.model_copy(update={"skills": folded(request.forbid.skills, "forbid.skills", "bans")})
    pins = [p.model_copy(update={"skill": fold(p.skill, f"skill_supports[{i}].skill", "pins those supports to")})
            for i, p in enumerate(request.skill_supports)]
    bans = [b.model_copy(update={"skill": fold(b.skill, f"skill_banned_supports[{i}].skill", "bans those supports from")})
            for i, b in enumerate(request.skill_banned_supports)]
    return request.model_copy(update={"require": require, "forbid": forbid, "skill_supports": pins,
                                      "skill_banned_supports": bans}), issues


def compile_request(request: BuildRequest, data: GameData) -> CompiledRequest:
    request, issues = fold_skill_parts(request, data)
    from builder.request import mechanics_catalog

    # (UI6) the curated catalog's entry names (they win a case-folded tie: 'Melee' the entry over 'melee' the tag) and
    # every raw tag / skillType (saved requests): mechanics_catalog.tags_for reads either
    mechanic_names = sorted({t for g in data.gems for t in g["tags"]} | {t for g in data.gems for t in g["skillTypes"]})         + [e[1] for e in mechanics_catalog.ENTRIES]
    lookups = {
        "skills": _Names(data.active_skills),
        "supports": _Names(data.supports),
        "passives": _Names(passive_names(data)),
        # (MAINRULE3) the 1.0 uniques (builder/preview/uniques.json: Benevolence) whenever the request sees 1.0 content,
        # also when a caller passes plain GameData (REFBUILD1's probe: "Unknown unique 'Benevolence'"); the form
        # (preview.data_for) and the search (context.preview_data) add them to the data already
        "uniques": _Names(sorted(set(data.unique_names) | (_preview_uniques() if _preview_on(request) else set()))),
        "item_classes": _Names(data.item_classes),
        "augments": _Names(data.augments),
        "mechanics": _Names(mechanic_names),
    }

    def resolve(category: str, name: str, field_name: str) -> str | None:
        found = lookups[category].resolve(name)
        if found is None:
            suggestions = lookups[category].suggest(name)
            hint = f" Did you mean {', '.join(suggestions)}?" if suggestions else ""
            from builder import preview  # (PREVIEW1) a 1.0 preview name asked for without the switch

            if not preview.on(request) and name in preview.names() | preview.unique_names():
                hint = (" It is announced 1.0 content (*subject to change): tick 'Include 1.0 preview content' "
                        "(preview_1_0) to use it.")
            if name in preview.TRAP_SKILLS:
                hint = f" {preview.TRAP_HOLD}"
            if category == "skills":  # (MAINRULE3) a skill a SUPPORT grants: the support is what a build can hold
                from builder.data import skill_parts

                tiers = [g for part, gems in skill_parts.parts().items() if part.lower() == name.strip().lower()
                         for g, support in gems if support and g in set(data.supports)]
                if tiers:
                    hint = (f" {name.strip()} is a skill the support {' / '.join(tiers)} grants: require that support "
                            "(Supports) instead.")
            issues.append(Issue("error", field_name, f"Unknown {category.replace('_', ' ').rstrip('s')} '{name}'.{hint}"))
        return found

    def resolve_choices(choices, prefix: str) -> dict[str, list[str]]:
        resolved: dict[str, list[str]] = {}
        for category, names in choices.__dict__.items():
            resolved[category] = [r for n in names if (r := resolve(category, n, f"{prefix}.{category}"))]
        return resolved

    required = resolve_choices(request.require, "require")
    forbidden = resolve_choices(request.forbid, "forbid")
    # (UI2) supports pinned to one skill (request.skill_supports): their names, for the end check below
    pins: list[tuple[str, list[str]]] = []
    for i, pin in enumerate(request.skill_supports):
        skill = resolve("skills", pin.skill, f"skill_supports[{i}].skill")
        supports = [r for n in pin.supports if (r := resolve("supports", n, f"skill_supports[{i}].supports"))]
        if skill and supports:
            pins.append((skill, supports))
    # (UI5) supports banned from one skill (request.skill_banned_supports): the end check below
    skill_bans: list[tuple[str, list[str]]] = []
    for i, ban in enumerate(request.skill_banned_supports):
        skill = resolve("skills", ban.skill, f"skill_banned_supports[{i}].skill")
        supports = [r for n in ban.supports if (r := resolve("supports", n, f"skill_banned_supports[{i}].supports"))]
        if skill and supports:
            skill_bans.append((skill, supports))

    # Identity
    classes = data.classes
    if request.class_name and request.class_name not in classes:
        issues.append(Issue("error", "class_name", f"Unknown class '{request.class_name}'. Classes: {', '.join(classes)}."))
    for ascendancy in request.ascendancies:
        if ascendancy not in data.ascendancies:
            issues.append(Issue("error", "ascendancies", f"Unknown ascendancy '{ascendancy}'."))
        elif request.class_name in classes and ascendancy not in classes[request.class_name]:
            issues.append(Issue("error", "ascendancies", f"{ascendancy} isn't a {request.class_name} ascendancy."))
    if request.ascendancies:
        allowed_ascendancies = [a for a in request.ascendancies if a in data.ascendancies]
    elif request.class_name in classes:
        allowed_ascendancies = list(classes[request.class_name])
    else:
        allowed_ascendancies = list(data.ascendancies)
    # (UI3) banned ascendancies: out of what the request allows; none left is an error
    for ascendancy in request.banned_ascendancies:
        if ascendancy not in data.ascendancies:
            issues.append(Issue("error", "banned_ascendancies", f"Unknown ascendancy '{ascendancy}'."))
    if request.banned_ascendancies:
        allowed_ascendancies = [a for a in allowed_ascendancies if a not in request.banned_ascendancies]
        if not allowed_ascendancies:
            issues.append(Issue("error", "banned_ascendancies", "Every ascendancy the request allows is banned: allow one."))

    # The classes the request allows, and which passives that rules out
    if request.class_name in classes:
        allowed_classes = {request.class_name}
    elif request.ascendancies:
        allowed_classes = {c for c, names in classes.items() if set(names) & set(allowed_ascendancies)}
    else:
        allowed_classes = set(classes)
    rules = passive_rules(data)
    groups = ascendancy_groups(data)
    usable_ascendancies = set().union(*(groups.get(a, {a}) for a in allowed_ascendancies)) if allowed_ascendancies else set()
    narrowed = set(allowed_classes)
    for name in required["passives"]:
        rule = rules.get(name)
        if not rule:
            continue
        if rule["ascendancies"] is not None and not usable_ascendancies & set(rule["ascendancies"]):
            home = " or ".join(rule["ascendancies"])
            issues.append(Issue("error", "require.passives", f"{name} is an ascendancy passive ({home}), but this request "
                                f"doesn't allow {home}. Allow it, or drop {name}."))
        elif rule["classes"] is not None:
            usable = set(rule["classes"]) & allowed_classes
            if not usable:
                where = request.class_name or " or ".join(sorted(allowed_classes))
                issues.append(Issue("error", "require.passives", f"{name} isn't available for {where}: it exists for "
                                    f"{', '.join(rule['classes'])} only ({rule['note']})."))
            elif not request.class_name and not request.ascendancies:
                narrowed &= usable  # no class asked for: only those that have it can be proposed
    issues += choice_issues(data, required["passives"], forbidden["passives"])
    if narrowed != allowed_classes and not request.ascendancies:
        allowed_ascendancies = [a for a in allowed_ascendancies if any(a in classes[c] for c in narrowed)]

    # (MAINRULE1) every named main resolved as main_skill was; `main` stays the first (the setup's main group)
    names = list(getattr(request, "main_skills", None) or ([request.main_skill] if request.main_skill else []))
    mains = [m for m in (resolve("skills", n, "main_skill") for n in names) if m]
    main = mains[0] if mains else None
    weapon_type = request.weapon_type
    if weapon_type and weapon_type not in data.weapon_types:
        issues.append(Issue("error", "weapon_type", f"Unknown weapon type '{weapon_type}'. Types: {', '.join(data.weapon_types)}."))
    weapon_unique = resolve("uniques", request.weapon_unique, "weapon_unique") if request.weapon_unique else None

    # Layer 1: filters
    mechanics = set().union(*(mechanics_catalog.tags_for(m) for m in forbidden["mechanics"]))  # (UI6: an entry = its raw names)
    forbidden_gems = set(forbidden["skills"]) | set(forbidden["supports"])
    for gem in data.gems:
        if mechanics & {t.lower() for t in gem["tags"] + gem["skillTypes"]}:
            forbidden_gems.add(gem["name"])
    for named in mains:
        if named in forbidden_gems:
            issues.append(Issue("error", "main_skill", f"Main skill {named} is excluded by the banned mechanics."))
    filters = Filters(
        ascendancies=allowed_ascendancies,
        forbidden_gems=forbidden_gems,
        forbidden_passives=set(forbidden["passives"]),
        forbidden_uniques=set(forbidden["uniques"]),
        forbidden_item_classes=set(forbidden["item_classes"]),
        forbidden_augments=set(forbidden["augments"]),
    )

    # Layer 2: penalties
    floors = request.floors
    penalties: list[Penalty] = []
    for label, stat_name, floor in (
        ("Life", "Life", floors.life), ("Energy shield", "EnergyShield", floors.energy_shield),
        ("Life + Energy shield", "LifePlusEnergyShield", floors.life_es),
        ("Mana", "Mana", floors.mana), ("Runic ward", "Ward", floors.ward),
        ("Block chance", "EffectiveBlockChance", floors.block),
        ("Evade chance", "EvadeChance", floors.evade), ("Spare spirit", "SpiritUnreserved", floors.spare_spirit),
        ("Recovery vs boss damage %", "BossRecoveryPercent", floors.recovery),
    ):
        if floor is not None:
            penalties.append(Penalty(label, stat_name, floor))
    for damage, floor in floors.resists.items():
        penalties.append(Penalty(f"{damage.capitalize()} resistance", RESIST_STAT[DamageType(damage)], floor))
    survive = survive_floors(request) if floors.survive_boss_hits else {}
    for damage, floor in floors.max_hit.items():
        if survive.get(DamageType(damage), 0.0) > floor:
            continue  # (the survive floor asks more of this type)
        penalties.append(Penalty(f"{damage.capitalize()} max hit", MAX_HIT_STAT[DamageType(damage)], floor))
    # (the manager's ruling, 23 Nov: the DEFAULT survive floor is SOFT, an explicit max_hit floor stays hard)
    soft_penalties = [Penalty(survive_label(request, damage), MAX_HIT_STAT[damage], hit, soft=True)
                      for damage, hit in survive.items() if hit > (floors.max_hit.get(damage) or 0)]
    if floors.movement_speed is not None and request.level >= ENDGAME_LEVEL:
        penalties.append(Penalty("Movement speed (% increased)", MOVEMENT_STAT, floors.movement_speed))
    if getattr(floors, "item_rarity", None) is not None:  # (REQ1: optional, off by default; any level)
        penalties.append(Penalty(RARITY_LABEL, RARITY_STAT, floors.item_rarity))

    # Layer 3: checks
    checks: list[Check] = []

    if request.class_name:
        checks.append(lambda f: CheckResult("Class", request.class_name, f["className"], f["className"] == request.class_name))
    if request.ascendancies or request.class_name or request.banned_ascendancies:
        checks.append(lambda f: CheckResult("Ascendancy", " or ".join(allowed_ascendancies), f["ascendClassName"],
                                            f["ascendClassName"] in allowed_ascendancies))
    if main:  # (MAINRULE1: the setup's main group is one of the named mains)
        checks.append(lambda f: CheckResult("Main skill", " or ".join(mains), main_skill(f) or "none",
                                            main_skill(f) in mains))
    if request.max_buttons:
        checks.append(lambda f: CheckResult(
            "Buttons", f"at most {request.max_buttons}", f"{len(player_buttons(f))} ({listing(player_buttons(f))})",
            len(player_buttons(f)) <= request.max_buttons,
            "counts skills you press, Invocations and item-granted skills the build uses included; other persistent, "
            "meta and triggered skills excluded"))

    def presence_check(label: str, names: list[str], present: Callable[[dict], set[str]], want: bool) -> None:
        if not names:
            return
        def run(f: dict) -> CheckResult:
            found = present(f) & set(names)
            ok = found == set(names) if want else not found
            return CheckResult(label, ("all of: " if want else "none of: ") + listing(names), listing(found), ok)
        checks.append(run)

    gems_present = lambda f: {g["name"] for g in enabled_gems(f)}
    # (GGG3) a same-named choose-one option is known by its own name (builder.data.name_same_named_options): read it by id
    renamed = {n["id"]: n["name"] for n in data.tree["nodes"] if n.get("pobName")}
    passives_present = lambda f: {renamed.get(p.get("id"), p["name"]) for p in f["passives"]}
    uniques_present = lambda f: {i["name"] for i in f["items"] if i["rarity"] == "UNIQUE"}
    augments_present = lambda f: {r for i in f["items"] for r in i["runes"] if isinstance(r, str)}
    classes_present = lambda f: {i["type"] for i in f["items"]}
    def skills_present(f: dict) -> set[str]:  # (SEARCHB49: a djinn's Command has no gem: the djinn and its notable)
        from builder.search import djinn_main

        return gems_present(f) | djinn_main.held(f["skillGroups"], passives_present(f))

    presence_check("Required skills", required["skills"], skills_present, True)
    presence_check("Required supports", required["supports"], gems_present, True)
    for skill, supports in pins:  # (UI2) each pinned support in its own skill's group, not just somewhere
        def pin_check(f: dict, skill: str = skill, supports: list[str] = supports) -> CheckResult:
            held: set[str] = set()
            for group in f["skillGroups"]:
                gems = [g for g in group["gems"] if g["enabled"]] if group["enabled"] else []
                if any(not g["support"] and g["name"] == skill for g in gems):
                    held |= {g["name"] for g in gems if g["support"]}
            found = held & set(supports)
            return CheckResult(f"Supports pinned to {skill}", "all of: " + listing(supports), listing(found),
                               found == set(supports))
        checks.append(pin_check)
    for skill, supports in skill_bans:  # (UI5) none of them in this skill's group (another group may hold them)
        def ban_check(f: dict, skill: str = skill, supports: list[str] = supports) -> CheckResult:
            held: set[str] = set()
            for group in f["skillGroups"]:
                gems = [g for g in group["gems"] if g["enabled"]] if group["enabled"] else []
                if any(not g["support"] and g["name"] == skill for g in gems):
                    held |= {g["name"] for g in gems if g["support"]}
            found = held & set(supports)
            return CheckResult(f"Supports banned from {skill}", "none of: " + listing(supports), listing(found), not found)
        checks.append(ban_check)
    presence_check("Banned skills and supports", sorted(set(forbidden["skills"]) | set(forbidden["supports"])), gems_present, False)
    presence_check("Required passives", required["passives"], passives_present, True)
    presence_check("Banned passives", forbidden["passives"], passives_present, False)
    checks.append(bare_choice_check(data))  # (GGG5) a choose-one passive held with none of its options: not a build
    presence_check("Required uniques", required["uniques"], uniques_present, True)
    doubled = {n: required["uniques"].count(n) for n in dict.fromkeys(required["uniques"]) if required["uniques"].count(n) > 1}
    if doubled:  # (UI5) a unique required twice is worn twice
        def copies_check(f: dict, doubled: dict = doubled) -> CheckResult:
            worn = [i["name"] for i in f["items"] if i["rarity"] == "UNIQUE"]
            have = {n: worn.count(n) for n in doubled}
            return CheckResult("Required copies", ", ".join(f"{n} x{k}" for n, k in doubled.items()),
                               ", ".join(f"{n} x{k}" for n, k in have.items()), all(have[n] >= k for n, k in doubled.items()))
        checks.append(copies_check)
    presence_check("Banned uniques", forbidden["uniques"], uniques_present, False)
    presence_check("Required augments", required["augments"], augments_present, True)
    presence_check("Banned augments", forbidden["augments"], augments_present, False)
    # (SEARCHD3) a required item class was never checked (nor searched for): a build without one now shows it unmet
    presence_check("Required item classes", required["item_classes"], classes_present, True)
    presence_check("Banned item classes", forbidden["item_classes"], classes_present, False)
    if required["mechanics"]:  # (SEARCHD3: never checked before; a gem the build uses that carries it, by tag or type)
        carriers = {g["name"]: {t.lower() for t in g["tags"] + g["skillTypes"]} for g in data.gems}

        minion_main = not main and MINION_MECHANIC in {m.lower() for m in required["mechanics"]}
        # (SEARCHD13, COV80's bt5; screen_rank.MAIN_KINDS) no main named: Spell / Attack required = the main skill carries it
        kinds = [] if main or os.environ.get("POE2_SCREEN_MAIN_KIND", "1") == "0" else [
            k for k in ("spell", "attack") if k in {m.lower() for m in required["mechanics"]}]

        def mechanics_check(f: dict) -> CheckResult:
            used = [g["name"] for g in enabled_gems(f)]
            found = {m for m in required["mechanics"]
                     if any(mechanics_catalog.carries(carriers.get(n, set()), m) for n in used)}
            if minion_main:  # (SEARCHD12; THE USER 9 Dec ~12:00) no main named: minions = the main's damage is minions'
                found = {m for m in found if m.lower() != MINION_MECHANIC or minion_damage_main(f, carriers)}
            if kinds:
                head = main_skill(f)
                found = {m for m in found if m.lower() not in kinds
                         or (head and mechanics_catalog.carries(carriers.get(head, set()), m))}
            wanted = "all of: " + listing(required["mechanics"]) + (" (minion: the main skill's damage from its minions)"
                                                                     if minion_main else "")
            if kinds:
                wanted += f" ({' / '.join(kinds)}: the main skill)"
            return CheckResult("Required mechanics", wanted, listing(found), found == set(required["mechanics"]))
        checks.append(mechanics_check)
    if forbidden["mechanics"]:
        checks.append(lambda f: (lambda hit: CheckResult(
            "Banned mechanics", "none of: " + listing(forbidden["mechanics"]), listing(hit), not hit))(
            {g["name"] for g in enabled_gems(f) if not g["support"] and g["name"] in forbidden_gems}))

    def slot_item(f: dict, slot: str) -> dict | None:
        return next((i for i in f["items"] if i["slot"] == slot), None)

    if weapon_type:
        checks.append(lambda f: (lambda w: CheckResult("Weapon type", weapon_type, w["type"] if w else "none",
                                                       bool(w) and w["type"] == weapon_type))(slot_item(f, "Weapon 1")))
    if weapon_unique:
        checks.append(lambda f: (lambda w: CheckResult("Weapon", weapon_unique, w["name"] if w else "none",
                                                       bool(w) and w["name"] == weapon_unique))(slot_item(f, "Weapon 1")))
    if request.offhand != Offhand.ANY:
        def offhand_check(f: dict) -> CheckResult:
            item = slot_item(f, "Weapon 2")
            delivered = item["type"] if item else "none"
            if request.offhand == Offhand.NONE:
                ok = item is None
            elif request.offhand == Offhand.WEAPON:
                ok = item is not None and item["type"] in data.weapon_types
            else:
                ok = item is not None and item["type"] in OFFHAND_TYPES[Offhand(request.offhand)]
            return CheckResult("Offhand", request.offhand, delivered, ok)
        checks.append(offhand_check)
    if request.weapon_swap != WeaponSwap.MAY:
        def swap_check(f: dict) -> CheckResult:
            gear = any(i["slot"].endswith("Swap") for i in f["items"])
            # Skill groups only weapon set 2 uses (item-granted groups, e.g. a weapon's default
            # attack, don't count as using it)
            on_two = [g["gems"][0]["name"] for g in f["skillGroups"] if g["enabled"] and not g["fromItem"]
                      and g["gems"] and g.get("set1", True) is False]
            used = gear and bool(on_two)
            ok = used if request.weapon_swap == WeaponSwap.MUST else not gear and not on_two
            delivered = (f"set 2: {listing(on_two)}" if used else "set 2 gear, no skill on it" if gear
                         else "skills on set 2 without gear" if on_two else "not used")
            return CheckResult("Weapon swap", request.weapon_swap, delivered, ok,
                               "a skill group assigned to weapon set 2 only, with gear in the swap slots")
        checks.append(swap_check)

    if request.defence != DefenceStyle.ANY:
        layers = {
            DefenceStyle.ARMOUR: {"Armour"}, DefenceStyle.EVASION: {"Evasion"},
            DefenceStyle.ENERGY_SHIELD: {"EnergyShield"}, DefenceStyle.ARMOUR_EVASION: {"Armour", "Evasion"},
            DefenceStyle.ARMOUR_ENERGY_SHIELD: {"Armour", "EnergyShield"},
            DefenceStyle.EVASION_ENERGY_SHIELD: {"Evasion", "EnergyShield"},
            DefenceStyle.HYBRID: {"Armour", "Evasion", "EnergyShield"},
        }[DefenceStyle(request.defence)]

        def defence_check(f: dict) -> CheckResult:
            values = {name: stat(f, name) for name in ("Armour", "Evasion", "EnergyShield")}
            biggest = max(values.values()) or 1.0
            leaned = {name for name, value in values.items() if value >= 0.1 * biggest and value > 0}
            delivered = ", ".join(f"{name} {fmt(value)}" for name, value in values.items())
            return CheckResult("Defence style", request.defence, delivered, leaned == layers,
                               "approximate: a layer counts when it's at least 10% of the largest")
        checks.append(defence_check)

    for penalty in penalties:
        if penalty.stat == RARITY_STAT:
            checks.append(lambda f, p=penalty: rarity_check(p, f))
            continue
        # (UI9; F32) the movement floor is the request's default from ENDGAME_LEVEL (THE USER 23 Nov): its row says so
        note = (f"the request's movement floor (25 unless changed: Min move speed % on the Build page), applied from level "
                f"{ENDGAME_LEVEL}; increased movement speed net of armour penalties") if penalty.stat == MOVEMENT_STAT else ""
        checks.append(lambda f, p=penalty, n=note: CheckResult(p.label, f"≥ {fmt(p.floor)}", fmt_against(stat(f, p.stat), p.floor),
                                                                    stat(f, p.stat) >= p.floor, n, have=stat(f, p.stat)))
    for penalty in soft_penalties:
        checks.append(lambda f, p=penalty: soft_check(p, stat(f, p.stat)))

    # Always checked: things the game itself enforces, which PoB only warns about
    # (ITEMS29) a requirement the search lowered (lines PoB doesn't read: Treefingers, Jarngreipr ...) says so in the
    # check's note (the finished facts' "reqOverrideNotes", inner.req_override_notes)
    checks.append(lambda f: (lambda short: CheckResult(
        "Attribute requirements", "met", "met" if not short else "short: " + ", ".join(short), not short,
        "; ".join(f.get("reqOverrideNotes") or [])))(
        [f"{a} {fmt_against(stat(f, a), stat(f, 'Req' + a))}/{fmt(stat(f, 'Req' + a))}" for a in ("Str", "Dex", "Int") if stat(f, a) < stat(f, "Req" + a)]))
    if floors.spare_spirit is None:
        checks.append(lambda f: CheckResult("Spirit", "not over-reserved", f"{fmt(stat(f, 'SpiritUnreserved'))} spare",
                                            stat(f, "SpiritUnreserved") >= 0))
    checks.append(lambda f: CheckResult("PoB warnings", "none", "; ".join(f["warnings"]) or "none", not f["warnings"],
                                        "PoB flags things the game wouldn't allow, e.g. too many gem groups"))

    # Always reported, not enforced (MECHC6; the manager's ruling ~11:02): one hit of each damage type the boss deals, at
    # the game's sizes (builder/search/boss_hits.py), against the build's maximum hit taken; the harsher reading without
    # unique rarity's 35% less and the converted-only low bound are in the row's text
    def map_hit_check(f: dict) -> CheckResult:
        """(R10 MAP1) a mapping request's row: one map monster's hit of each type (survive_floors) against PoB's
        {Type}MaximumHitTaken."""
        sizes = {t.value.capitalize(): hit for t, hit in survive_floors(request).items()}
        fails = [t for t, hit in sizes.items() if stat(f, f"{t}MaximumHitTaken") < hit]
        requested = "; ".join(f"{t} {fmt(hit)}" for t, hit in sizes.items())
        delivered = "; ".join(f"{t} {fmt(stat(f, f'{t}MaximumHitTaken'))}" for t in sizes)
        from builder.search import packs

        note = (f"{packs.burst_count(getattr(request, 'map_juice', None))} map monsters' hits landing together at the "
                "request's level (capped at 80, 1.0's top map level), one a Rare's with its damage modifiers (THE USER: "
                "'Several hits + Rare mods'), each PoB's non-boss enemy's whole hit in that type, x the map juice's "
                "monster damage (LOW-MEDIUM; builder/search/packs.py survive_hits)")
        warning = ""
        ok: bool | None = None  # (reported, not enforced, as the boss row)
        if floors.survive_boss_hits:
            ok = True if not fails else None
            if fails:
                warning = "WARNING: one hit of these kills the build: " + "; ".join(
                    short_text(t, stat(f, f"{t}MaximumHitTaken"), sizes[t]) for t in fails)
            note = SOFT_NOTE + " " + note
        return CheckResult("Survives a map monster's hits", requested, delivered, ok, note, warning)

    def boss_hit_check(f: dict) -> CheckResult:
        from builder.search import boss_hits
        if mapping_packs(request):
            return map_hit_check(f)
        requested, delivered, ok, note = boss_hits.survival_text(f["stats"])
        warning = ""
        if floors.survive_boss_hits:  # (THE USER 23 Nov: a default floor; the manager's ruling: one the search strives
            fails = boss_hits.survival(f["stats"])["fails"]["headline"]  # for, a warning when not met, not a failure)
            sizes = boss_hits.hit_sizes(boss_hits.boss_name(f["stats"]))
            ok = True if not fails else None
            if fails:
                warning = "WARNING: one hit of these kills the build: " + "; ".join(
                    short_text(t, stat(f, f"{t}MaximumHitTaken"), sizes[t]) for t in fails)
            note = (SOFT_NOTE + " " + note)
        return CheckResult("Survives the boss's hits", requested, delivered, ok, note, warning)
    checks.append(boss_hit_check)

    if request.dps_gate:
        # (SEEDFIX1, A67-318) PoB's raw number, for a code with no search behind it (the page's inspect); a search's
        # result replaces it with its Full DPS headline (run.dps_gate_on_headline)
        def dps_check(f: dict) -> CheckResult:
            dps = max(stat(f, "FullDPS"), stat(f, "CombinedDPS"), stat(f, "Minion.CombinedDPS"))
            return CheckResult("DPS gate", f"≥ {fmt(request.dps_gate)}", fmt_against(dps, request.dps_gate), dps >= request.dps_gate,
                               "PoB number before ledger corrections", have=dps)
        checks.append(dps_check)

    if request.budget.divines is not None:
        checks.append(lambda f: CheckResult("Budget", f"≤ {request.budget.divines:g} divine", "not priced yet", None,
                                            "item pricing arrives in Phase 3"))

    owned = owned_items(request, data, issues, filters, weapon_unique)
    from builder.request import slot_picks  # (SLOTS1: a pasted pick joins `owned`; problems are errors)

    picks = slot_picks.compile_picks(request, data, issues, owned)
    # (UI3) requests no build can meet: builder/request/legal.py's rule table (errors stop Optimize; warnings show)
    from builder.request import legal

    issues.extend(legal.issues(request, data, required, forbidden, filters.ascendancies, owned))
    if owned:
        def owned_check(f: dict) -> CheckResult:
            missing = [o.name for o in owned if (lambda i: not i or i["name"] != o.name)(slot_item(f, o.slot))]
            return CheckResult("Your own items", "in their slots: " + listing([f"{o.name} ({o.slot})" for o in owned]),
                               "missing: " + listing(missing) if missing else "all in place", not missing,
                               "owned, not counted in the budget")
        checks.append(owned_check)
    if picks.get("uniques") or picks.get("rares"):
        checks.append(slot_picks.picks_check(picks))
    from builder.request import squire_items

    his = squire_items.compile_items(request, data, issues, filters)  # (SQUIRE2: what your Squire wears)
    return CompiledRequest(request, issues, filters, penalties, checks, owned, soft_penalties, picks, his)


def owned_items(request: BuildRequest, data: GameData, issues: list[Issue], filters: Filters,
                weapon_unique: str | None) -> list:
    """The request's owned items read (builder/request/owned.py), each problem an error naming why: an item PoB's
    data can't read, a slot two items claim, and an item the request rules out (a banned unique or item class, the
    weapon type or weapon unique asked for, the off-hand rule, an off hand beside a two-handed weapon)."""
    from builder.request.owned import read_item

    reads = []
    for n, item in enumerate(request.owned_items, start=1):
        if item.wearer == "squire":  # (SQUIRE2: squire_items.compile_items)
            continue
        read = read_item(item.text, data, item.slot)
        label = read.name or f"owned item {n}"
        where = f"owned_items.{n - 1}"
        if read.error:
            issues.append(Issue("error", where, f"{label}: {read.error}."))
            continue
        problems = []
        if read.unique and read.name in filters.forbidden_uniques:
            problems.append("it's a banned unique")
        if read.type in filters.forbidden_item_classes:
            problems.append(f"{read.type} is a banned item class")
        if read.slot == "Weapon 1":
            if request.weapon_type and read.type != request.weapon_type:
                problems.append(f"the request asks for a {request.weapon_type}, this is a {read.type}")
            if weapon_unique and read.name != weapon_unique:
                problems.append(f"the request's weapon is {weapon_unique}")
            if read.two_handed and read.type != "Bow" and request.offhand not in (Offhand.ANY, Offhand.NONE):
                problems.append(f"a two-handed {read.type} holds no off hand, and the request asks for one "
                                f"({request.offhand})")
        if read.slot == "Weapon 2":
            offhand = Offhand(request.offhand)
            if offhand == Offhand.NONE:
                problems.append("the request asks for no off hand")
            elif offhand == Offhand.WEAPON and read.type not in data.weapon_types:
                problems.append("the request asks for an off-hand weapon")
            elif offhand in OFFHAND_TYPES and read.type not in OFFHAND_TYPES[offhand]:
                problems.append(f"the request asks for a {offhand} off hand")
        if any(r.slot == read.slot for r in reads):
            problems.append(f"another owned item already takes {read.slot}")
        if problems:
            issues.append(Issue("error", where, f"{label} ({read.slot}): " + "; ".join(problems) + "."))
            continue
        issues.extend(Issue("warning", where, f"{label} ({read.slot}): {remark}") for remark in read.remarks)  # (UI10; A14)
        reads.append(read)
    main = next((r for r in reads if r.slot == "Weapon 1"), None)
    off = next((r for r in reads if r.slot == "Weapon 2"), None)
    if main and off and main.two_handed and not (main.type == "Bow" and off.type == "Quiver"):
        issues.append(Issue("error", "owned_items", f"{off.name} can't go beside {main.name}: a two-handed {main.type} "
                                                    "holds no off hand (a Bow holds a Quiver)."))
        reads.remove(off)
    return reads
