"""(UI3) Requests no build can meet: ONE rule table, shared by the form (/api/validate, /api/rules) and the search
(compile_request adds its issues, so an "error" stops Optimize on the server too).

THE USER, 10 Dec 2026: "I can currently select any number of requirements that could never exist together in one build
... This game has a ton of exceptions for every rule, so making blanket rules needs to be done VERY carefully, but some
of the obvious stuff can be disallowed." So every rule names its evidence and the exceptions searched for by meaning;
a rule whose reading isn't certain is a "warning" (shown, never blocking). A rule found wrong is fixed HERE only.

The exception searches (10 Dec, UI3; scripts scratch/ui3/probe2.py, probe4.py) read every unique's text (PoB's data),
every passive tree node's stats and every mod for: "maximum life is", "life is 1", "you have no mana", "blood magic",
"chaos inoculation", "slot(s)", "additional ring / amulet / belt / helmet / weapon", "can wield", "in one hand",
"can equip", "level requirement", "requirements of / on"; and 1.0.0.md for the same names (lines cited per rule).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from builder import rules10, timeless_draw
from builder.data import unique_levels

ERROR = "error"
WARNING = "warning"

# Armour and jewellery slots per item class (PoB's slots, the game's equipment screen)
ONE_SLOT = ("Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt")
RING_SLOTS = 2
EXTRA_RING_STAT = "+1 Ring Slot"  # Ritualist's Unfurled Finger (the only source found: see RULES["slots"])
OFF_HANDS = ("Shield", "Focus", "Quiver")
TWO_HANDED = ("Bow", "Crossbow", "Staff", "Talisman", "Two Hand Axe", "Two Hand Mace", "Two Hand Sword")
ONE_HAND_FOR_GIANTS = ("Two Hand Axe", "Two Hand Mace", "Two Hand Sword")  # Giant's Blood / The Bringer of Rain
OWNED_SLOT_CLASS = {"Ring 1": "Ring", "Ring 2": "Ring", "Ring 3": "Ring"}
# (UI5; THE USER spotted it, 10 Dec) Master at Arms' Manifold Master: "Gain an additional Weapon Set" (a THIRD set;
# scratch/manager/research/master-at-arms-nodes-1-0.md line 192, GGG's 1.0 screenshots, MEDIUM-HIGH). A Duelist
# ascendancy of 1.0, not in PoB 0.5's data: read from the request when the data doesn't have it
MASTER_AT_ARMS, DUELIST = "Master at Arms", "Duelist"
# (UI10; FRESH_AUDIT B8) PoB added a third set in v0.25.0, 11 Dec 2026 (its release notes); the tool's pinned copy is
# older (engine/pob-pin.json: v0.23.1). RE-CHECK both texts (here, slot_picks.slot_layout) when the pin moves
OLD_POB_TWO_SETS = ("the Path of Building version this tool runs has two weapon sets (a third came in v0.25.0, which the "
                    "tool hasn't moved to yet)")
THIRD_SET_NOTE = (f"a third weapon set needs Master at Arms' Manifold Master, and the tool can't fill one yet: {OLD_POB_TWO_SETS}, "
                  "so weapons beyond two sets won't be used")
MAX_RESIST_CAP = 90  # PoB's MaxResistCap (Modules/Data.lua 249): see RULES["resist_cap"]
LIMIT_LINE = re.compile(r"^Limited to: (\d+)(?: (\w+))?$")


@dataclass(frozen=True)
class Rule:
    id: str
    level: str  # ERROR blocks Optimize; WARNING is shown only
    title: str
    evidence: str
    exceptions: str


RULES = {r.id: r for r in (
    Rule("slots", ERROR, "More required uniques (and your own items) than the slots they go in",
         "One Helmet, Body Armour, Gloves, Boots, Amulet and Belt slot, two Ring slots (PoB's slot list; the game's "
         "equipment screen). Your own pasted items take their slot too.",
         "Searched every unique, tree node and mod for slot lines: the only one adding a gear slot is '+1 Ring Slot' "
         "(Ritualist's Unfurled Finger), so a THIRD ring is a warning naming it while Ritualist is allowed and Unfurled "
         "Finger isn't banned, an error otherwise. Charm and skill slots aren't counted here. Two copies of one unique "
         "CAN be asked for (UI5; THE USER: 'if I own two of something and want them both used in a build, then I'll add "
         "another'): each copy counts here."),
    Rule("hands", ERROR, "More required weapons and off-hands than the hands of every weapon set the build can have",
         "(UI6; THE USER, 10 Dec: 'you could pick master at arms and giant's blood ... and have 6 two-handed weapons, two "
         "per weapon set'.) Hands = 2 per weapon set x the sets the build can have: 1 when Weapon swap is 'never', 2 with "
         "the swap, 3 while Master at Arms can be in the build (Manifold Master: 'Gain an additional Weapon Set', 1.0; "
         "GGG's screenshots, research master-at-arms-nodes-1-0.md line 192; a Duelist or no class, no other ascendancy "
         "chosen, Master at Arms not banned). A two-handed weapon takes 2 hands, or 1 while an exception can be in the "
         "build (below); the exceptions COMBINE with the third set. Blocked only when even every exception the request "
         "leaves possible can't fit; a fit that needs an exception or the third set is a WARNING naming what it needs.",
         "Searched by meaning (10 Dec, UI6, scratch/ui6/probe_giants.py, probe_stat.py: every unique's text, tree node and "
         "mod for 'in one hand', 'can wield', 'can equip', 'giant's blood', 'dual wield', 'weapon set', 'both hand'; every "
         "stat description in the game's files for 'you can equip / wield', 'hand slot', 'while wielding'; the stats' "
         "users in Mods / PassiveSkills / ModType): a two-handed AXE, MACE or SWORD in one hand: the Giant's Blood "
         "keystone (stat keystone_giants_blood; also mod UniqueGiantsBlood1 = Treefingers, and a Flesh Crucible variant; "
         "From Nothing only frees passives in its radius) and The Bringer of Rain (stat "
         "can_wield_2h_axe_sword_mace_in_one_hand, its only user: mod UniqueUseTwoHandedWeaponOneHand1); a Focus beside "
         "a Staff: Instruments of Power (can_equip_staff_with_focus); a NON-unique Sceptre beside a Talisman: Lord of the "
         "Wilds; a Quiver beside a Bow (the game's normal pairing). Under Giant's Blood (the keystone, Treefingers, a "
         "Flesh Crucible variant) or The Bringer of Rain a two-handed axe, mace or sword is held in ONE hand, so a "
         "Shield, Focus, Sceptre or another weapon can sit beside it (THE USER, 10 Dec; game_rules.yaml's Giant's Blood "
         "pair, Two Hand Mace + Sceptre, RESEARCH64 R64-7 seen in game; R57-16). None for a Bow, Crossbow, Staff or "
         "Talisman held in one hand, so nothing but a Quiver (Bow) or a Focus (Staff, Instruments of Power) sits beside "
         "those (a Shield beside a Staff is blocked). No source adds a hand ('as though ... both of your hand slots are "
         "empty': Facebreaker, Hollow Palm Technique, frees hands). 1.0.0.md: Treefingers 'now grants Ignore Strength "
         "requirements of main hand Weapon' (new copies; whether they keep Giant's Blood is UNVERIFIED: counted as a "
         "source). A source counts as possible unless the request bans it (the keystone as a passive, a unique by name "
         "or class)."),
    Rule("hands_set1", ERROR, "More required weapons and off-hands than weapon set 1 holds, none ticked for weapon swap",
         "(SLOTS1; THE USER, 11 Dec: a required Benevolence was put in weapon swap 'instead of the primary'; 27 Nov: 'the "
         "very first rule is use what I tell you I want in the build'.) A required hand item goes in weapon set 1, where "
         "the main skill uses it; weapon set 2 (and Master at Arms' third set) only for an item ticked 'may go in weapon "
         "swap' (request.weapon_swap_items). Set 1 has 2 hands; a two-hander takes both unless an exception of rule "
         "'hands' can be in the build. BLOCKS Optimize (THE USER, 11 Dec 15:16, a card: 'more required weapons than "
         "set 1 holds with none ticked: Check request BLOCKS with the reason').",
         "The exceptions are rule 'hands'' (same search). An item from a required skill's source unique is used from "
         "the set that holds it, so the search lets it sit in set 2 (required_items.swap_ok); this check counts only "
         "required uniques, item classes and owned weapons."),
    Rule("two_handed", WARNING, "Two-handed weapons that fit only with an exception",
         "A two-handed weapon fills both hands of its set (game rule; stat local_weapon_uses_both_hands).",
         "See rule 'hands' for the exceptions searched: Giant's Blood (keystone, Treefingers, Flesh Crucible) and The "
         "Bringer of Rain for two-handed axes / maces / swords; Instruments of Power (Focus with a Staff); Lord of the "
         "Wilds (a NON-unique Sceptre with a Talisman). A fit that needs one is a warning naming it; the search must "
         "take it."),
    Rule("ci_life", ERROR, "Chaos Inoculation with a minimum Life above 1",
         "Chaos Inoculation: 'Maximum Life is 1' (the passive tree's stats); PoB sets Life to 1 under it "
         "(CalcDefence.lua: output.Life = 1), so the floor can never be met.",
         "Nothing raises Life above 1 under it (checked: every unique, node and mod for 'maximum life is' / 'life is 1'; "
         "1.0.0.md: no Chaos Inoculation line). Required as a passive only: Flesh Crucible's Chaos Inoculation is one "
         "variant of a random jewel, so requiring that jewel doesn't make it certain. A Life + Energy Shield floor is "
         "not affected."),
    Rule("no_mana", ERROR, "Blood Magic with a minimum Mana",
         "Blood Magic: 'You have no Mana' (tree stats; Mask of the Sanguimancer's own line); PoB: Mana OVERRIDE 0 "
         "(ModParser 'you have no mana'), so the floor can never be met.",
         "Sources searched by meaning: the keystone, Mask of the Sanguimancer (an unconditional line: certain), Flesh "
         "Crucible (one random variant: not certain, not counted), Blood Price (1.0.0.md line 220: grants Blood Magic, "
         "'existing versions ... unaffected': a WARNING). Eldritch Battery's mana doesn't survive the override in PoB."),
    Rule("blood_price", WARNING, "Blood Price may grant Blood Magic (1.0), with a minimum Mana",
         "1.0.0.md line 220: Blood Price 'now grants ... Blood Magic. Existing versions of this Unique are unaffected'.",
         "A pre-1.0 copy has no Blood Magic, so this can't be blocked."),
    Rule("iron_reflexes", WARNING, "Iron Reflexes with a minimum evade chance",
         "Iron Reflexes: 'Converts all Evasion Rating to Armour' (tree stats).",
         "Whether any evade chance remains (a flat chance from another source) is UNVERIFIED: a warning. 1.0.0.md line "
         "480: The Knight-errant no longer grants Iron Reflexes (new copies)."),
    Rule("two_ascendancies", ERROR, "Ascendancy passives from two different ascendancies",
         "A character has one ascendancy (the game's Ascendancy table: one per class choice); PoB allows one.",
         "Ascendancies sharing a start node count as one (Lich and Abyssal Lich: constraints.ascendancy_groups)."),
    Rule("unique_level", ERROR, "A required unique needs a higher level than the request's",
         "A unique's level requirement (PoB's 'LevelReq', the lowest over its base variants) above the character's "
         "level can't be equipped.",
         "No level-requirement reducer exists (checked: uniques, tree, mods for 'level requirement'; attribute "
         "requirement lines only: Giant's Blood, Jarngreipr, Treefingers, Adaptive Capability). (UI7; AUDIT74 A67-102) It was "
         "a WARNING under the 1.0 rules while the levels read were PoB 0.5's; (FIX5, U706) an ERROR again: the levels are the "
         "live cards' now (builder/data/unique_levels.py, 461 uniques checked on 31 Dec 2026)."),
    Rule("banned_class", ERROR, "A required unique of a banned item class",
         "A unique's item class is fixed by its base (PoB's unique data).",
         "None: a unique can't change class."),
    # (UI10; FRESH_AUDIT A7) requests that contradict themselves, which Check request passed with no word
    Rule("required_banned", ERROR, "The same thing required and banned",
         "The request's own checks (constraints.compile_request) want every required name in the build and no banned one, "
         "so both can't hold. The schema refuses the same spelling in both lists; this rule compares the names once "
         "they are resolved ('spark' is Spark), and a required mechanic or skill with the mechanics banned.",
         "A required mechanic counts only when EVERY tag it stands for is banned (mechanics_catalog.tags_for), and a "
         "required skill when one of its own tags is (the 'Banned mechanics' check reads the same tags). A required "
         "SUPPORT with a banned tag is a warning: that check leaves supports out."),
    Rule("weapon_conflict", ERROR, "The weapon asked for contradicts the request's other weapon rules",
         "The weapon type and the weapon unique are both checked on the item in weapon set 1's main hand, and a banned "
         "item class on every item, so a unique of another class, or a banned class, can't meet both. An off hand asked "
         "for is checked the same way against the banned classes.",
         "None looked for: these are the request's own rules against each other, not the game's."),
    Rule("skill_weapon", WARNING, "A required skill can't be used with the weapon asked for",
         "Read with the search's own weapon rule (skeletons.main_hands: the weapon types the gem lists; an Attack that "
         "lists none takes the melee weapons).",
         "A warning only: the skill can still be used from weapon set 2 with a weapon of its own, and a passive or item "
         "that lifts a skill's weapon requirement isn't searched for here (UNVERIFIED whether one fits the request)."),
    Rule("ledger_ids", WARNING, "A banned ledger entry the ledger doesn't have",
         "request.forbid_ledger_entries is compared with the ids of the ledger's active entries (builder/ledger).",
         "A warning only: an unknown id stops nothing, it is most likely a typo or an entry since removed."),
    Rule("unique_limit", ERROR, "More copies of a unique than its 'Limited to' line allows",
         "A unique's 'Limited to: N' line (N copies per character; 'Limited to: 1 Historic': one of the Historic jewels "
         "at all). PoB reads it for Jewels (Classes/Item.lua 843: 'Limited to' when type is Jewel).",
         "Searched every unique's text by meaning (10 Dec, UI5, scratch/ui5/probe_limit.py: 'limited to', 'only one', "
         "'one per', 'can only equip / wear / use', 'you can only', 'limit'): the per-character limits are ALL on Jewels "
         "(Against the Darkness, Controlled Metamorphosis, Flesh Crucible, From Nothing, Heart of the Well, Megalomaniac, "
         "Prism of Belief, Split Personality, The Adorned, Voices: 1; Grand Spectrum: 3; Heroic Tragedy and Undying "
         "Hate: 1 Historic between them). No gear unique carries one, so two copies of a ring or a one-handed weapon "
         "are limited only by the slots and hands rules (checked: the same search; PoB's parser, Item.lua; poe2db not "
         "read this turn: UNVERIFIED there)."),
    Rule("timeless_seed", WARNING, "Your own Timeless jewel without the number on it",
         "The number on a Heroic Tragedy or Undying Hate (its seed) decides what each notable around it becomes "
         "(builder/timeless_draw.py, held to published in-game readings).",
         "Not owned: any number may be looked for, and the result lists the best ones."),
    Rule("buttons", WARNING, "More required skills you press than the button cap",
         "Counted with the search's own button rule (constraints.presses).",
         "A required skill may end up socketed in a meta or triggered (not pressed): a warning."),
    # (UI8; UIBREAK1 F9) floors no build reaches were accepted with no word
    Rule("resist_cap", WARNING, "A resistance floor above the highest maximum resistance",
         f"PoB caps every maximum resistance at {MAX_RESIST_CAP} (Modules/Data.lua 249 MaxResistCap; CalcDefence.lua 954: "
         "min(MaxResistCap, the build's maximum)) and the floor is read on the capped resistance (constraints.RESIST_STAT), "
         "so a floor above it can't be met in PoB.",
         "PoB lets an OVERRIDE bypass the cap ('Your Maximum Resistances are N%', ModParser 5219). The mods that carry "
         "it, all BELOW 90: UniqueMaximumResistancesOverride1 (75-80%) and UniqueMaximumResistancesOverride1BigRange "
         "(50-82%), the second rolled by Loreweave (Ornate Ringmail; PoB Data/Uniques/Special/Generated.lua 273-286, "
         "ModCache 9982-9984) (checked: the game's Mods table, both exports 26476662 / 26650308, every Id with "
         "'MaximumResistancesOverride': these two only; PoB ModItemExclusive.lua 1622-1623; AUDIT74 A67-114 found "
         "Loreweave, which UI8's first search missed by reading only the plain unique lists). The 1.0 data isn't "
         "exported yet (UNVERIFIED for 1.0): a warning, not a block."),
    Rule("max_hit_negative", WARNING, "A negative max-hit floor",
         "A max-hit floor is the smallest hit of that type the build must survive; a negative one is met by every build.",
         "None: it changes nothing, so it's a warning only (the field may simply hold a typo)."),
)}


@dataclass
class Found:
    rule: str
    message: str


def unique_info(data) -> dict[str, dict]:
    """name -> {type, level (unique_levels: what its card or its text or base asks for, 0 when nothing), lines}."""
    info = {}
    bases = {b["name"]: (b.get("req") or {}).get("level") or 0 for b in data.bases} if unique_levels.ON else {}
    for u in data.uniques:
        raw = u.get("raw") or ""
        levels = [int(m) for m in re.findall(r"^LevelReq: (\d+)", raw, re.M)]
        needs = (unique_levels.unique_level(u["name"], raw, bases.get(u.get("base"), 0)) if unique_levels.ON
                 else min(levels, default=0))  # (FIX5, U706)
        info.setdefault(u["name"], {"type": u.get("type"), "level": needs,
                                    "lines": [re.sub(r"^(\{[^}]*\})+", "", line).strip() for line in raw.splitlines()]})
    return info


def check(request, data, required: dict[str, list[str]], forbidden: dict[str, list[str]], allowed_ascendancies: list[str],
          owned_reads: list | None = None) -> list[Found]:
    """Every rule's findings for this request (names already resolved: `required` / `forbidden` per category)."""
    from builder.request.constraints import ascendancy_groups, passive_rules, presses

    uniques = unique_info(data)
    out: list[Found] = []
    add = lambda rule, message: out.append(Found(rule, message))
    req_uniques = list(required.get("uniques") or [])  # (UI5: a name twice = two copies)
    if request.weapon_unique and request.weapon_unique not in req_uniques:
        req_uniques.append(request.weapon_unique)
    req_uniques_all = list(req_uniques)
    passives = set(required.get("passives") or [])
    banned_passives = set(forbidden.get("passives") or [])

    # slots: required uniques + owned items, per armour / jewellery class
    by_class: dict[str, list[str]] = {}
    for name in req_uniques:
        kind = (uniques.get(name) or {}).get("type")
        if kind:
            by_class.setdefault(kind, []).append(name)
    for read in owned_reads or []:
        kind = OWNED_SLOT_CLASS.get(read.slot, read.slot if read.slot in ONE_SLOT else None)
        if kind:
            by_class.setdefault(kind, []).append(f"your {read.name}")
    for kind in ONE_SLOT:
        names = by_class.get(kind, [])
        if len(names) > 1:
            add("slots", f"{' and '.join(names)} are {'both' if len(names) == 2 else 'all'} {kind}s, and a build has one "
                         f"{kind} slot. Keep one.")
    rings = by_class.get("Ring", [])
    if len(rings) > RING_SLOTS:
        extra = [n["name"] for n in data.tree["nodes"] if EXTRA_RING_STAT in (n.get("stats") or [])]
        rules = passive_rules(data)
        homes = {a for name in extra for a in ((rules.get(name) or {}).get("ascendancies") or [])}
        usable = [name for name in extra if name not in banned_passives] if homes & set(allowed_ascendancies) else []
        if len(rings) > RING_SLOTS + 1 or not usable:
            how = (f" ({' / '.join(extra)}, a {' / '.join(sorted(homes))} passive, gives a third: "
                   f"{'banned or not allowed by this request' if extra else 'none found'})")
            add("slots", f"{len(rings)} rings ({', '.join(rings)}), and a build has {RING_SLOTS} ring slots{how}.")
        else:
            out.append(Found("slots:warning", f"3 rings ({', '.join(rings)}): only with {usable[0]} ('+1 Ring Slot', "
                                              f"{' / '.join(sorted(homes))}): the search must take it."))

    # hands
    hand_items = [(n, (uniques.get(n) or {}).get("type")) for n in req_uniques]
    hand_items = [(n, t) for n, t in hand_items if t in data.weapon_types or t in OFF_HANDS]
    hand_items += [(f"your {r.name}", r.type) for r in owned_reads or [] if r.slot in ("Weapon 1", "Weapon 2")]
    held = [t for _, t in hand_items]  # a required item class of a hand kind needs a hand unless a unique of it is held
    for kind in required.get("item_classes") or []:  # (as the search counts them: required_items.required_hand_items)
        if kind in data.weapon_types or kind in OFF_HANDS:
            if kind in held:
                held.remove(kind)
            else:
                hand_items.append((f"a {kind}", kind))
    out.extend(hand_findings(request, data, hand_items, req_uniques, forbidden, allowed_ascendancies, uniques))
    out.extend(set_one_findings(request, hand_items, req_uniques, forbidden, uniques))

    # (UI5) a unique's 'Limited to' line: copies per character (Jewels; Historic shares one)
    counts: dict[str, int] = {}
    for name in req_uniques_all:
        counts[name] = counts.get(name, 0) + 1
    groups_used: dict[str, list[str]] = {}
    for name, n in counts.items():
        for line in (uniques.get(name) or {}).get("lines", []):
            m = LIMIT_LINE.match(line)
            if not m:
                continue
            limit, group = int(m.group(1)), m.group(2)
            if group:
                groups_used.setdefault(group, []).extend([name] * n)
                groups_used.setdefault(f"{group}#limit", [str(limit)])
            elif n > limit:
                add("unique_limit", f"{n} copies of {name}, and it is 'Limited to: {limit}'.")
            break
    for group, names in groups_used.items():
        if group.endswith("#limit"):
            continue
        limit = int(groups_used[f"{group}#limit"][0])
        if len(names) > limit:
            add("unique_limit", f"{', '.join(names)}: {group} jewels are 'Limited to: {limit} {group}' together.")

    known = {asked.name for asked in request.timeless_seeds}
    for name in dict.fromkeys(request.owned_uniques):
        if name in timeless_draw.VERSIONS and name not in known:
            add("timeless_seed", f"You own a {name}: type the number on it and the name after it beside it, and the build counts "
                                 "what yours really does. Without them it counts the average of every one there is.")

    # life and mana
    floors = request.floors
    if "Chaos Inoculation" in passives and floors.life is not None and floors.life > 1:
        add("ci_life", f"Chaos Inoculation makes maximum Life 1, so a minimum Life of {floors.life:,} can't be met. "
                       "Drop one (a Life + Energy Shield floor is fine).")
    if floors.mana:
        sources = (["Blood Magic"] if "Blood Magic" in passives else []) + [
            n for n in req_uniques if n != "Blood Price" and "Blood Magic" in (uniques.get(n) or {}).get("lines", [])]
        if sources:
            add("no_mana", f"{' and '.join(sources)}: 'You have no Mana', so a minimum Mana of {floors.mana:,} can't be met.")
        elif "Blood Price" in req_uniques:
            out.append(Found("blood_price", f"Blood Price grants Blood Magic on copies made from 1.0 (no Mana): a "
                                            f"minimum Mana of {floors.mana:,} holds only with an older copy."))
    if "Iron Reflexes" in passives and floors.evade:
        out.append(Found("iron_reflexes", f"Iron Reflexes converts all Evasion to Armour: a {floors.evade}% evade "
                                          "chance needs evade from elsewhere (UNVERIFIED that any exists)."))

    # ascendancy passives from two ascendancies
    rules = passive_rules(data)
    groups = ascendancy_groups(data)
    homes = {}
    for name in passives:
        ascs = (rules.get(name) or {}).get("ascendancies")
        if ascs:
            homes[name] = set().union(*(groups.get(a, {a}) for a in ascs))
    if len(homes) > 1 and not set.intersection(*homes.values()):
        parts = [f"{name} ({' / '.join(sorted(rules[name]['ascendancies']))})" for name in sorted(homes)]
        add("two_ascendancies", f"{', '.join(parts)} belong to different ascendancies, and a character has one.")

    # unique level and banned class
    for name in req_uniques:
        u = uniques.get(name) or {}
        if u.get("level", 0) > request.level:
            # (UI7; AUDIT74 A67-102: a warning under the 1.0 rules while the levels were 0.5's; U706: the live cards' now)
            old = rules10.on() and not unique_levels.ON
            add("unique_level" + (":warning" if old else ""), f"{name} needs level {u['level']}; the request's "
                f"level is {request.level}" + (" (in 0.5's data: 1.0 lowers some requirements, so this may fit)."
                                               if old else "."))
        if u.get("type") and u["type"] in (forbidden.get("item_classes") or []):
            add("banned_class", f"{name} is a {u['type']}, and {u['type']} is banned.")

    out.extend(self_contradictions(request, data, required, forbidden, req_uniques, uniques, owned_reads))

    # buttons
    if request.max_buttons:
        gems = {g["name"]: g for g in data.gems}
        pressed = [n for n in dict.fromkeys(([request.main_skill] if request.main_skill else []) + list(required.get("skills") or []))
                   if n in gems and presses(gems[n])]
        if len(pressed) > request.max_buttons:
            out.append(Found("buttons", f"{len(pressed)} required skills you press ({', '.join(pressed)}) and a cap of "
                                        f"{request.max_buttons} buttons: some must be triggered or socketed in a meta."))
    # (UI8; UIBREAK1 F9) floors past what PoB can compute
    floors = request.floors
    for damage, floor in floors.resists.items():
        if floor is not None and floor > MAX_RESIST_CAP:
            out.append(Found("resist_cap", f"{str(getattr(damage, 'value', damage)).capitalize()} resistance floor {floor}%: "
                                           f"PoB caps maximum resistance at {MAX_RESIST_CAP}%, so no build it computes reaches it."))
    for damage, floor in floors.max_hit.items():
        if floor is not None and floor < 0:
            out.append(Found("max_hit_negative", f"{str(getattr(damage, 'value', damage)).capitalize()} max-hit floor {floor}: "
                                                 f"every build meets a negative floor, so it asks nothing. Did you mean {-floor}?"))
    return out


CHOICE_WORDS = {"skills": "skill", "supports": "support", "passives": "passive", "uniques": "unique",
                "item_classes": "item class", "augments": "augment", "mechanics": "mechanic"}


def self_contradictions(request, data, required, forbidden, req_uniques, uniques, owned_reads=None) -> list[Found]:
    """(UI10; FRESH_AUDIT A7) Rules 'required_banned', 'weapon_conflict', 'skill_weapon' and 'ledger_ids': a request that
    contradicts itself. The names in `required` / `forbidden` are already resolved, so spelling and case don't hide one."""
    from builder.request import mechanics_catalog
    from builder.request.constraints import OFFHAND_TYPES
    from builder.request.schema import Offhand

    out: list[Found] = []
    # one name in both lists
    for category, word in CHOICE_WORDS.items():
        banned = {n.lower() for n in forbidden.get(category) or []}
        for name in dict.fromkeys(required.get(category) or []):
            if name.lower() in banned:
                out.append(Found("required_banned", f"{name} is both required and banned ({word}). Drop one."))
    if request.weapon_unique and request.weapon_unique not in (required.get("uniques") or []) \
            and request.weapon_unique in (forbidden.get("uniques") or []):
        out.append(Found("required_banned", f"{request.weapon_unique} is the weapon asked for and a banned unique. "
                                            "Drop one."))
    # the mechanics banned against the mechanics, skills and supports required
    banned_names = {n.lower() for n in forbidden.get("mechanics") or []}
    banned_by = {tag: name for name in forbidden.get("mechanics") or [] for tag in mechanics_catalog.tags_for(name)}
    if banned_by:
        for name in dict.fromkeys(required.get("mechanics") or []):
            tags = mechanics_catalog.tags_for(name)
            if tags and name.lower() not in banned_names and tags <= set(banned_by):
                by = sorted({banned_by[t] for t in tags})
                out.append(Found("required_banned", f"The mechanic {name} is required, and banning {' and '.join(by)} "
                                                    "rules out everything that has it. Drop one."))
        gems = {g["name"]: g for g in data.gems}
        for category in ("skills", "supports"):
            for name in dict.fromkeys(required.get(category) or []):
                gem = gems.get(name)
                by = sorted({banned_by[t.lower()] for t in gem["tags"] + gem["skillTypes"] if t.lower() in banned_by}) \
                    if gem else []
                if by:
                    out.append(Found("required_banned" + ("" if category == "skills" else ":warning"),
                                     f"{name} is required, and it is a {' / '.join(by)} {CHOICE_WORDS[category]}, which "
                                     f"this request bans (Mechanics). Drop one."))

    # the weapon asked for against the bans and the weapon unique
    banned_classes = set(forbidden.get("item_classes") or [])
    weapon_type = request.weapon_type if request.weapon_type in data.weapon_types else None
    if weapon_type and weapon_type in banned_classes:
        out.append(Found("weapon_conflict", f"The weapon type asked for is {weapon_type}, and {weapon_type} is a banned "
                                            "item class. Drop one."))
    unique_type = (uniques.get(request.weapon_unique) or {}).get("type") if request.weapon_unique else None
    if weapon_type and unique_type and unique_type != weapon_type:
        out.append(Found("weapon_conflict", f"The weapon type asked for is {weapon_type}, and the weapon asked for, "
                                            f"{request.weapon_unique}, is a {unique_type}. Drop one."))
    offhand = Offhand(request.offhand)
    if offhand in OFFHAND_TYPES and OFFHAND_TYPES[offhand] and set(OFFHAND_TYPES[offhand]) <= banned_classes:
        out.append(Found("weapon_conflict", f"The off hand asked for is a {offhand.value}, and that item class is banned. "
                                            "Drop one."))

    # a required skill the weapon asked for can't use
    if not any(f.rule == "weapon_conflict" for f in out):
        for name, why in unusable_skills(request, data, required.get("skills") or [], uniques, owned_reads):
            swap = ("weapon swap is 'never', so it would sit in the build unused" if request.weapon_swap == "never" else
                    "it would need a weapon of its own in weapon set 2")
            out.append(Found("skill_weapon", f"{why}: {swap}."))

    if request.forbid_ledger_entries:
        import difflib

        from builder.ledger import entries

        ids = [e.id for e in entries()]
        for name in dict.fromkeys(request.forbid_ledger_entries):
            if name not in ids:
                close = difflib.get_close_matches(name, ids, n=3, cutoff=0.6)
                out.append(Found("ledger_ids", f"No ledger entry has the id '{name}', so that ban may do nothing."
                                               + (f" Did you mean {', '.join(close)}?" if close else "")))
    return out


def unusable_skills(request, data, skills, uniques, owned_reads=None) -> list[tuple[str, str]]:
    """(UI10; A7) (skill, why) for the required skills whose weapon types leave out the main hand the request fixes: its
    weapon type, its weapon unique or the user's own weapon. The rule is the search's (skeletons.main_hands), read
    through a stand-in for its context that has only what that function reads."""
    from types import SimpleNamespace

    owned = [r for r in owned_reads or [] if r.slot == "Weapon 1"]
    if not (request.weapon_type in data.weapon_types or request.weapon_unique or owned):
        return []
    from builder.search import skeletons

    bases = {b["name"]: b for b in data.bases}

    def unique_option(name):
        for u in data.uniques:
            if u["name"] == name and u.get("type"):
                return SimpleNamespace(type=u["type"], sub_type=(bases.get(u.get("base")) or {}).get("subType"))
        return None

    gems = {g["name"]: g for g in data.gems}
    ctx = SimpleNamespace(all_gems=gems, request=request, unique_option=unique_option, compiled=SimpleNamespace(
        request=request, owned=owned, filters=SimpleNamespace(forbidden_item_classes=set())))
    out = []
    for name in dict.fromkeys(skills):
        gem = gems.get(name)
        if gem is None or gem.get("support"):
            continue
        mains, problems = skeletons.main_hands(ctx, name)
        if not mains and problems:
            out.append((name, problems[0]))
    return out


THIRD_SET_WITH = " (with Master at Arms' third set)"
GIANTS_LINES = ("Giant's Blood", "You can wield Two-Handed Axes, Maces and Swords in one hand")


def _source_possible(keystone, lines, req_uniques, forbidden, uniques) -> list[str]:
    """(UI6) The sources of an exception the request leaves possible: the keystone (unless banned as a passive), every
    REQUIRED unique carrying one of `lines`, and every other such unique not banned by name or class."""
    banned_p = set(forbidden.get("passives") or [])
    banned_u = set(forbidden.get("uniques") or [])
    banned_c = set(forbidden.get("item_classes") or [])
    found = [keystone] if keystone not in banned_p else []
    for name, u in uniques.items():
        if any(line in lines for line in u.get("lines", [])):  # ({variant:N} prefixes are already stripped)
            if name in req_uniques or (name not in banned_u and u.get("type") not in banned_c):
                found.append(name)
    return found


def hand_slots(types: list[str], giants=False, focus_staff=False, sceptre_talisman=False) -> int:
    """(UI6) Hand slots the items fill with the given exceptions: a two-hander 2 (1 for an axe / mace / sword under
    Giant's Blood); a Quiver beside a Bow, a Focus beside a Staff (Instruments of Power), a Sceptre beside a Talisman
    (Lord of the Wilds) shares the two-hander's set (0)."""
    slots = sum(1 if t not in TWO_HANDED or (giants and t in ONE_HAND_FOR_GIANTS) else 2 for t in types)
    paired = min(types.count("Quiver"), types.count("Bow"))
    if focus_staff:
        paired += min(types.count("Focus"), types.count("Staff"))
    if sceptre_talisman:
        paired += min(types.count("Sceptre"), types.count("Talisman"))
    return slots - paired


def hand_findings(request, data, hand_items, req_uniques, forbidden, allowed_ascendancies, uniques) -> list[Found]:
    """(UI6) Rules 'hands' / 'two_handed', COMBINED: hands = 2 x the sets the build can have (1 / 2 / 3 with Master at
    Arms); two-handers take 1 hand while Giant's Blood can be in the build; the pairings share a set. An ERROR only when
    even every possible exception can't fit; a WARNING names what a fit needs."""
    if not hand_items:
        return []
    names = ", ".join(n for n, _ in hand_items)
    types = [t for _, t in hand_items]
    base = 1 if request.weapon_swap == "never" else 2
    third = base == 2 and master_at_arms_possible(request, data, allowed_ascendancies)
    most = base + (1 if third else 0)
    giants = _source_possible("Giant's Blood", GIANTS_LINES, req_uniques, forbidden, uniques) \
        if any(t in ONE_HAND_FOR_GIANTS for t in types) else []
    banned_p = set(forbidden.get("passives") or [])
    iop = "Instruments of Power" not in banned_p and "Focus" in types and "Staff" in types
    lotw = "Lord of the Wilds" not in banned_p and "Sceptre" in types and "Talisman" in types
    strict = hand_slots(types)
    loose = hand_slots(types, giants=bool(giants), focus_staff=iop, sceptre_talisman=lotw)
    sets_word = lambda n: {1: "one weapon set holds", 2: "two weapon sets hold", 3: "three weapon sets hold"}[n]
    if loose > 2 * most:
        # (UI8; UIBREAK1 F24) the words follow the count: under Giant's Blood (`loose`) a two-handed axe, mace or sword
        # was counted as one hand, so "each two-hander takes both hands" contradicted the number
        extra = []
        if giants:
            extra.append("even with Giant's Blood, which holds a two-handed axe, mace or sword in one hand")
            if any(t in TWO_HANDED and t not in ONE_HAND_FOR_GIANTS for t in types):
                extra.append("a bow, crossbow, staff or talisman still takes both")
        elif any(t in TWO_HANDED for t in types):
            extra.append("each two-hander takes both hands" + ("; Giant's Blood isn't possible: banned" if
                         any(t in ONE_HAND_FOR_GIANTS for t in types) else ""))
        return [Found("hands", f"{len(hand_items)} weapons and off-hands ({names}) need {loose} hands"
                               f"{' (' + '; '.join(extra) + ')' if extra else ''}, and {sets_word(most)} {2 * most}"
                               f"{THIRD_SET_WITH if third else ''}.")]
    needs = []
    if strict > 2 * base or loose > 2 * base:
        # what the fit leans on, cheapest first: the pairings, then Giant's Blood, then the third set
        fit = lambda **kw: hand_slots(types, **kw)
        if iop and fit(focus_staff=True) < strict:
            needs.append("Instruments of Power (a Focus beside a Staff)")
        if lotw and fit(sceptre_talisman=True) < strict:
            needs.append("Lord of the Wilds (a non-unique Sceptre beside a Talisman)")
        if giants and fit(giants=True, focus_staff=iop, sceptre_talisman=lotw) < fit(focus_staff=iop, sceptre_talisman=lotw) \
                and fit(focus_staff=iop, sceptre_talisman=lotw) > 2 * base:
            needs.append(f"Giant's Blood or The Bringer of Rain for the two-handed axes, maces and swords (possible "
                         f"here: {', '.join(giants)})")
    if loose > 2 * base:
        what = " and ".join(needs + ["Master at Arms' third weapon set"])
        return [Found("hands:warning", f"{len(hand_items)} weapons and off-hands ({names}): needs {what}; {THIRD_SET_NOTE}.")]
    if strict > 2 * base:
        return [Found("two_handed", f"{names}: {strict} hands, and {sets_word(base)} {2 * base}: fits only with "
                                    f"{' and '.join(needs) or 'an exception'}; the search must take it.")]
    return []


def set_one_findings(request, hand_items, req_uniques, forbidden, uniques) -> list[Found]:
    """(SLOTS1; THE USER 11 Dec 2026: a required Benevolence went to weapon swap "instead of the primary") A required hand
    item goes in weapon set 1, where the main skill uses it; only one the user ticked 'may go in weapon swap'
    (request.weapon_swap_items) may go to another set (the search's rule: required_items.swap_ok). So the unticked ones
    must fit one set's two hands: an ERROR (THE USER, 11 Dec 15:16: Check request BLOCKS) when even every exception
    (Giant's Blood, Instruments of Power, Lord of the Wilds) can't make them fit (a fit with an exception: rule
    'two_handed' warns). The tick covers ANY set but set 1 (THE USER: set 2 or Master at Arms' set 3, default off).
    Rule 'hands' counts every set; with weapon swap 'never' it alone judges (one set)."""
    if request.weapon_swap == "never":
        return []
    ticked = set(getattr(request, "weapon_swap_items", None) or [])
    one = [(n, t) for n, t in hand_items if n not in ticked and t not in ticked]
    types = [t for _, t in one]
    if hand_slots(types) <= 2:
        return []
    names = ", ".join(n for n, _ in one)
    banned_p = set(forbidden.get("passives") or [])
    giants = _source_possible("Giant's Blood", GIANTS_LINES, req_uniques, forbidden, uniques) \
        if any(t in ONE_HAND_FOR_GIANTS for t in types) else []
    iop = "Instruments of Power" not in banned_p and "Focus" in types and "Staff" in types
    lotw = "Lord of the Wilds" not in banned_p and "Sceptre" in types and "Talisman" in types
    if hand_slots(types, giants=bool(giants), focus_staff=iop, sceptre_talisman=lotw) > 2:
        return [Found("hands_set1", f"{names} need {hand_slots(types)} hands in weapon set 1, which has 2: a required "
                                    "item goes in weapon set 1, where the main skill uses it. Tick 'may go in weapon "
                                    "swap' on the ones that may sit in weapon set 2 (there they do nothing for the main "
                                    "skill), or require fewer.")]
    return []  # (fits with an exception: rule 'two_handed' warns and names it)


def master_at_arms_possible(request, data, allowed_ascendancies) -> bool:
    """(UI5) Whether Master at Arms (a third weapon set) can be in the build: allowed by the data's own ascendancy list
    when the data has it; else (PoB 0.5) a Duelist or no class, no ascendancy chosen but it, and it not banned."""
    if MASTER_AT_ARMS in (getattr(data, "ascendancies", None) or ()):
        return MASTER_AT_ARMS in (allowed_ascendancies or ())
    if MASTER_AT_ARMS in (request.banned_ascendancies or ()):
        return False
    if request.class_name not in (None, "", DUELIST):
        return False
    return not request.ascendancies or MASTER_AT_ARMS in request.ascendancies


def issues(request, data, required, forbidden, allowed_ascendancies, owned_reads=None) -> list:
    """The findings as compile_request Issues (field 'rules.<id>'; level from the rule, ':warning' findings warn)."""
    from builder.request.constraints import Issue

    found = []
    for f in check(request, data, required, forbidden, allowed_ascendancies, owned_reads):
        rule_id, _, forced = f.rule.partition(":")
        level = WARNING if forced == "warning" else RULES[rule_id].level
        found.append(Issue(level, f"rules.{rule_id}", f.message))
    return found


def table() -> list[dict]:
    """The rule table for the page (/api/rules): id, level, title, evidence, exceptions."""
    return [r.__dict__ for r in RULES.values()]
