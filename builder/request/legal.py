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
THIRD_SET_NOTE = ("a third weapon set needs Master at Arms' Manifold Master; the tool can't fill a third set yet (PoB 0.5 "
                  "has two), so weapons beyond two sets won't be used until 1.0's PoB")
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
    Rule("hands", ERROR, "More required weapons and off-hands than two hands per weapon set",
         "Each weapon set holds a main hand and an off hand; there are two sets (the swap), one when Weapon swap is "
         "'never'. (UI5) Master at Arms' Manifold Master: 'Gain an additional Weapon Set' (1.0; GGG's screenshots, "
         "research master-at-arms-nodes-1-0.md line 192): while Master at Arms can be in the build (a Duelist or no class, "
         "no other ascendancy chosen, Master at Arms not banned) a third set's worth is only a WARNING.",
         "No source adds a hand (checked: the slot search above; 'Can Attack as though ... both of your hand slots are "
         "empty' (Facebreaker, Hollow Palm Technique) frees hands, never adds one). Pairing a two-hander with an off hand "
         "is only a WARNING (rule 'two_handed'): Giant's Blood and The Bringer of Rain hold two-handed axes, maces and "
         "swords in one hand, Instruments of Power a Focus beside a Staff, a Bow takes a Quiver."),
    Rule("two_handed", WARNING, "A two-handed weapon beside another hand item in one weapon set",
         "A two-handed weapon fills both hands of its set (game rule).",
         "Exceptions found: Giant's Blood (keystone) and The Bringer of Rain (helmet) for two-handed axes / maces / "
         "swords; Instruments of Power (Focus with a Staff); Bow + Quiver; Lord of the Wilds (a NON-unique Sceptre with "
         "a Talisman). Too many to block safely: shown as a warning."),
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
         "requirement lines only: Giant's Blood, Jarngreipr, Treefingers, Adaptive Capability)."),
    Rule("banned_class", ERROR, "A required unique of a banned item class",
         "A unique's item class is fixed by its base (PoB's unique data).",
         "None: a unique can't change class."),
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
    Rule("buttons", WARNING, "More required skills you press than the button cap",
         "Counted with the search's own button rule (constraints.presses).",
         "A required skill may end up socketed in a meta or triggered (not pressed): a warning."),
)}


@dataclass
class Found:
    rule: str
    message: str


def unique_info(data) -> dict[str, dict]:
    """name -> {type, level (lowest LevelReq over the text, 0 when none), lines}."""
    info = {}
    for u in data.uniques:
        raw = u.get("raw") or ""
        levels = [int(m) for m in re.findall(r"^LevelReq: (\d+)", raw, re.M)]
        info.setdefault(u["name"], {"type": u.get("type"), "level": min(levels) if levels else 0,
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
    sets = 1 if request.weapon_swap == "never" else 2
    if sets == 2 and len(hand_items) > 4 and len(hand_items) <= 6 and master_at_arms_possible(request, data, allowed_ascendancies):
        out.append(Found("hands:warning", f"{len(hand_items)} weapons and off-hands ({', '.join(n for n, _ in hand_items)}): "
                                          f"{THIRD_SET_NOTE}."))
    elif len(hand_items) > 2 * sets:
        add("hands", f"{len(hand_items)} weapons and off-hands ({', '.join(n for n, _ in hand_items)}), and "
                     f"{'one weapon set holds' if sets == 1 else 'two weapon sets hold'} {2 * sets}.")
    else:
        hands = sum(2 if t in TWO_HANDED else 1 for _, t in hand_items)
        if hands > 2 * sets:
            two = [n for n, t in hand_items if t in TWO_HANDED]
            out.append(Found("two_handed", f"{', '.join(two)} {'is' if len(two) == 1 else 'are'} two-handed: with "
                                           f"{', '.join(n for n, t in hand_items if t not in TWO_HANDED) or 'another'} "
                             f"that's more than {2 * sets} hands, unless an exception applies (Giant's Blood, The Bringer "
                             "of Rain, Instruments of Power, Bow + Quiver)."))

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
            add("unique_level", f"{name} needs level {u['level']}; the request's level is {request.level}.")
        if u.get("type") and u["type"] in (forbidden.get("item_classes") or []):
            add("banned_class", f"{name} is a {u['type']}, and {u['type']} is banned.")

    # buttons
    if request.max_buttons:
        gems = {g["name"]: g for g in data.gems}
        pressed = [n for n in dict.fromkeys(([request.main_skill] if request.main_skill else []) + list(required.get("skills") or []))
                   if n in gems and presses(gems[n])]
        if len(pressed) > request.max_buttons:
            out.append(Found("buttons", f"{len(pressed)} required skills you press ({', '.join(pressed)}) and a cap of "
                                        f"{request.max_buttons} buttons: some must be triggered or socketed in a meta."))
    return out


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
