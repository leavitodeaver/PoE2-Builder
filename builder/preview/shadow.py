"""The Shadow (1.0's new class) and its two ascendancies, the Assassin and the Infiltrator, as VIRTUAL ascendancies (R10
NEWS2; the manager's go-ahead, 10 Dec 00:37: NEWD1's Master at Arms pattern, 35909c226 / 1096a6bf8, shared through its
registration list master_at_arms.VIRTUAL_CLASSES, not copied). Every line "subject to change": RE-CHECK at the 11 Dec
data.

The class. The Shadow shares the Monk's start (checked: 1.0.0 line 832 "the north-east of the Shadow/Monk starting
location", line 816 "the Shadow and Monk section of the Passive Skill Tree"; PoB 0.5's Monk starts at Str 7 / Dex 11 /
Int 11, R53's Shadow the same (poe2db, 23 Nov): TreeData/0_5 tree.json base_str / base_dex / base_int). PoB 0.5 has no
Shadow, so a Shadow build is a Monk with no ascendancy in PoB (setClass is sent as Monk; facts / summary read back
Shadow / <ascendancy>), and the ascendancy's nodes are applied by the tool:
- lines PoB parses (checked one by one through bridge.parseLines, POE2T15129: the jsons' pob_text, parsed_lines) go
  to PoB as assumption lines (shadow_model);
- every other line is modelled by this lane's own modules from the allocation (assassin.py, infiltrator.py, stealth.py,
  contingency.py read assassin.allocated / infiltrator.allocated, which read the allocation here). Nothing goes to
  sourceLines (unlike the Master at Arms): no general text reader models these lines, and one could misread a line out of
  its condition (Elusive Shade's "Deflect all Hits while in Stealth" read as constant Deflection).
- node-granted skills count as USED from the allocation (no PoB skill group: the 1.0 skills aren't in PoB's gem data):
  the pressed ones (Bloodstalker, Assassin's Mark, Izaro's Prototype) are buttons (granted_buttons, registered on the
  ONE node-granted list master_at_arms.granted_buttons (AUDIT69 A67-71), which Gems.buttons, the result facts'
  "grantedButtons" and constraints.player_buttons read); the triggered / Persistent ones (Into The Shadows, Dart Traps,
  Scapegoat) aren't.

The layouts (RESEARCH103 R103-1 / R103-2, GGG's screenshots, MEDIUM-HIGH for the links; point costs LOW-MEDIUM): each
notable sits behind one small travel node from the start or from its parent notable, so a notable costs 2 points (the
small's text: PATH_SMALLS below; GGG's tree export 73854d1 confirms these links and costs, GGG1); 8 points (tree.ASCENDANCY_POINTS).
- Assassin: Lethal Venom; Reaper's Touch -> Soul Collector; Prospero's Blade; First Blood -> Dark Fortune; Marked for
  Death; the choice node Veil of Night / Elusive Shade (one of the two, MEDIUM) -> Dark Fortune (Dark Fortune after First
  Blood OR the choice node).
- Infiltrator: Expert Planning; Leave No Trace; Stolen Sight -> Perfect Crime; the Targets Maligaro's Workshop, The
  Lord's Labyrinth, Cadigan's Forge; The Grand Heist after any Target, one of its three options.
- (R10 NEWD4) the small travel nodes are GGG's tree export 73854d1's ('1.0.0 preview', 1.0 PREVIEW: subject to change):
  PATH_SMALLS below, one small on each notable's route, its line sent to PoB where PoB parses it (real PoB parseLines
  POE2T15081 / 15082). Dissimulation / Deceptive Coin (+1 Shade Limit each) are NOT Infiltrator nodes
  (checked: every Shadow2 node and option name and text in scratch/ggg1/asc/Shadow2.cards.txt) and are out of LAYOUT;
  (R10 NEWD5, AUDIT75 A67-119) they ARE in the export as MAIN-TREE notables (5207 Dissimulation, 19206 Deceptive
  Coin: "+1 to Shade Limit", ascendancyId null), so the Shade Limit is read by meaning from the build's passives and
  items (stealth.shade_limit: Nightwalker's +2 too), not set to 3.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from builder.preview import ASTERISK

CLASS, HOST_CLASS = "Shadow", "Monk"
ASSASSIN, INFILTRATOR = "Assassin", "Infiltrator"
ASCENDANCIES = (ASSASSIN, INFILTRATOR)
POINTS = 8
CONFIDENCE = ("MEDIUM-HIGH for the notables' text and links (GGG's official screenshots, post 683, RESEARCH103); "
              "the links, point costs and small nodes GGG's tree export 73854d1 (1.0.0 preview)")

# node: (parents (any one allocated suffices; () = from the start), points)
LAYOUT: dict[str, dict[str, tuple[tuple[str, ...], int]]] = {
    ASSASSIN: {
        "Lethal Venom": ((), 2), "Reaper's Touch": ((), 2), "Soul Collector": (("Reaper's Touch",), 2),
        "Prospero's Blade": ((), 2), "First Blood": ((), 2), "Marked for Death": ((), 2),
        "Veil of Night": ((), 2), "Elusive Shade": ((), 2),
        "Dark Fortune": (("First Blood", "Veil of Night", "Elusive Shade"), 2),
    },
    INFILTRATOR: {
        "Expert Planning": ((), 2), "Leave No Trace": ((), 2),
        "Stolen Sight": ((), 2), "Perfect Crime": (("Stolen Sight",), 2),
        "Maligaro's Workshop": ((), 2), "The Lord's Labyrinth": ((), 2), "Cadigan's Forge": ((), 2),
        "The Grand Heist": (("Maligaro's Workshop", "The Lord's Labyrinth", "Cadigan's Forge"), 2),
    },
}
EXCLUSIVE = (frozenset({"Veil of Night", "Elusive Shade"}),)  # (R103-1: one choice node, MEDIUM)
HEIST_OPTIONS = ("Maligaro's Perfection", "Izaro's Prototype", "Cadigan's Masterwork")
# (R10 NEWD4) The small travel node on each notable's route (GGG's tree export 73854d1, scratch/ggg1/asc/Shadow1 /
# Shadow2.cards.txt): notable -> ((the parent it is reached from, None = the start), node id, the game's line, the line
# sent to PoB or None where PoB doesn't parse it: POE2T15081 / 15082). A notable with several routes takes the small of
# its first held parent in this order (best judgment: the player's route isn't known; LOW). First Blood and Into the
# Shadows are taken from the start (their 1-small routes), as LAYOUT does.
PATH_SMALLS: dict[str, tuple[tuple[str | None, int, str, str | None], ...]] = {
    "Reaper's Touch": ((None, 49159, "20% increased Critical Damage Bonus against Unique Enemies",
                        "20% increased Critical Damage Bonus against Unique Enemies"),),
    "Soul Collector": (("Reaper's Touch", 36460, "Recover 1% of maximum Life on Kill; Recover 1% of maximum Mana on Kill",
                        None),),  # (recovery on kill: no kill in a boss fight; not sent)
    "Lethal Venom": ((None, 42596, "12% increased Magnitude of Poison you inflict",
                      "12% increased Magnitude of Poison you inflict"),),
    "Marked for Death": ((None, 33215, "12% increased Effect of your Mark Skills", "12% increased Effect of your Mark Skills"),),
    "Prospero's Blade": ((None, 43404, "20% increased damage with Hits against Unique enemies",
                          "20% increased damage with Hits against Unique enemies"),),
    "First Blood": ((None, 10414, "Skills that consume Darkness count as consuming 8% increased amount of Darkness", None),),
    "Veil of Night": ((None, 25344, "Enemies within 10 metres have 15% reduced Stealth detection range", None),),
    "Elusive Shade": ((None, 25344, "Enemies within 10 metres have 15% reduced Stealth detection range", None),),
    "Dark Fortune": (("First Blood", 30998, "20% increased Damage with Ambushing Skills", None),
                     ("Veil of Night", 40007, "4% increased Movement Speed while in Stealth", None),
                     ("Elusive Shade", 40007, "4% increased Movement Speed while in Stealth", None)),
    "Expert Planning": ((None, 36668, "8% increased Cooldown Recovery Rate", "8% increased Cooldown Recovery Rate"),),
    "Leave No Trace": ((None, 30803, "Detonator skills have 10% increased Area of Effect",
                        "Detonator skills have 10% increased Area of Effect"),),
    "Stolen Sight": ((None, 1894, "15% increased Blind Effect", "15% increased Blind Effect"),),
    "Perfect Crime": (("Stolen Sight", 60377, "Shades have 20% increased maximum Life", None),),  # (infiltrator.SHADE_LIFE_SMALL)
    "Maligaro's Workshop": ((None, 4991, "15% increased Impale Magnitude", "15% increased Impale Effect"),),
    "The Lord's Labyrinth": ((None, 56451, "20% increased Hazard Damage", "20% increased Hazard Damage"),),
    "Cadigan's Forge": ((None, 13317, "5% increased maximum Runic Ward", "5% increased maximum Runic Ward"),),
    "The Grand Heist": (("The Lord's Labyrinth", 43555, "20% increased Hazard Damage", "20% increased Hazard Damage"),
                        ("Maligaro's Workshop", 37563, "15% increased Impale Magnitude", "15% increased Impale Effect"),
                        ("Cadigan's Forge", 49902, "5% increased maximum Runic Ward", "5% increased maximum Runic Ward")),
}


def path_smalls(have: list[str] | tuple[str, ...]) -> list[tuple[str, int, str, str | None]]:
    """(R10 NEWD4) [(notable, small node id, the game's line, PoB's line or None)] of the smalls the held notables' routes
    take (PATH_SMALLS: a several-route notable by its first held parent)."""
    held = set(have)
    out = []
    for name in have:
        routes = PATH_SMALLS.get(name, ())
        route = next((r for r in routes if r[0] is None or r[0] in held), None)
        if route is not None:
            out.append((name, route[1], route[2], route[3]))
    return out
# Lines PoB parses (POE2T15129, real PoB bridge.parseLines, 10 Dec): each node's pob_text in assassin.json /
# infiltrator.json (one source), sent as assumption lines while the node is held. Expert Planning's "+1 Cooldown Use" is
# PoB's wording of "Non-Instant Skills have +1 Cooldown Use", which PoB doesn't parse; as a global line PoB gives it to
# every cooldown skill (ModParser 676, CalcOffence 1840: no Instant filter), so (AUDIT69 A67-73) it goes per skill, only
# to the build's Non-Instant cooldown skills (non_instant_cooldown_skills).
COOLDOWN_USE_LINE = "+1 Cooldown Use"


def parsed_lines() -> dict[str, tuple[str, ...]]:
    from builder.preview import assassin, infiltrator

    return {n["name"]: tuple(n.get("pob_text") or ()) for n in [*assassin.nodes(), *infiltrator.nodes()]}


def non_instant_cooldown_skills(build: Any) -> list[str]:
    """(AUDIT69 A67-73) The build's enabled skills with a cooldown that aren't Instant: PoB's useRates row has a
    cooldown and a cast time above 0, and the gem isn't of the Instant type."""
    from builder.search import models

    try:
        groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False and g.get("index") is not None]
        rows = build.call("useRates", indices=[g["index"] for g in groups])["rates"] if groups else []
    except Exception:  # (a stand-in build without the reads)
        return []
    gems = getattr(getattr(build, "ctx", None), "gems", None) or {}
    out: list[str] = []
    for row in rows:
        name = row.get("name")
        types = set((gems.get(name) or {}).get("skillTypes") or [])
        if (name and name not in out and models.number(row.get("cooldown")) > 0
                and models.number(row.get("castTime")) > 0 and "Instant" not in types):
            out.append(name)
    return out


# Stolen Sight's buff (its popup, R103-2): "20% more Accuracy Rating; 20% more Evasion Rating" while a Blinded enemy is in
# your Presence: both parse (POE2T15129); sent while the boss's Blinded box is on (the build's own Blind: conditions).
# (RECHECK2 P3, 11 Dec) the installed 1.0 KeywordPopups StolenSight (27312575) adds "30% increased Critical Hit Chance" (a
# Buff on you, global, not 'against Blinded Enemies'): left out before, an UNDERCOUNT. "Modifiers to Magnitude of Blind
# you inflict also apply to Stolen Sight": not applied (the build's Blind Effect lines, e.g. the route small's 15%, would
# raise all three: an UNDERCOUNT named in the note).
STOLEN_SIGHT_LINES = ("20% more Accuracy Rating", "20% more Evasion Rating", "30% increased Critical Hit Chance")
# Node-granted skills the player presses (buttons) and the node granting each
PRESSED = {"First Blood": "Bloodstalker", "Marked for Death": "Assassin's Mark"}
HEIST_PRESSED = {"Izaro's Prototype": "Izaro's Prototype"}


def default_allocation(ascendancy: str) -> dict:
    """The allocation a fresh build starts from (choose() improves it), 8 points, no pressed node (no button)."""
    if ascendancy == INFILTRATOR:
        return {"nodes": ["Expert Planning", "Leave No Trace", "The Lord's Labyrinth", "The Grand Heist"],
                "heist": HEIST_OPTIONS[0]}
    return {"nodes": ["Reaper's Touch", "Lethal Venom", "Veil of Night", "Dark Fortune"]}


def points(ascendancy: str, alloc: dict) -> int:
    layout = LAYOUT[ascendancy]
    return sum(layout[n][1] for n in alloc.get("nodes") or [] if n in layout)


def legal(ascendancy: str, alloc: dict) -> bool:
    """Every node reachable from the start through allocated nodes, one of each choice, within the points."""
    layout = LAYOUT[ascendancy]
    have = set(alloc.get("nodes") or [])
    if len(have) != len(alloc.get("nodes") or []) or not have <= set(layout) or points(ascendancy, alloc) > POINTS:
        return False
    if any(len(have & pair) > 1 for pair in EXCLUSIVE):
        return False
    reached, grew = set(), True
    while grew:
        grew = False
        for name in have - reached:
            parents = layout[name][0]
            if not parents or any(p in reached for p in parents):
                reached.add(name)
                grew = True
    return reached == have


def is_shadow(build: Any) -> bool:
    return getattr(build, "virtual_ascendancy", None) in ASCENDANCIES


def allocation(build: Any) -> dict:
    """The build's allocation for its ascendancy (made on first read)."""
    ascendancy = getattr(build, "virtual_ascendancy", None)
    allocs = getattr(build, "shadow_alloc", None)
    if not isinstance(allocs, dict):
        allocs = build.shadow_alloc = {}
    if ascendancy not in ASCENDANCIES:
        return {"nodes": []}
    if not allocs.get(ascendancy):
        allocs[ascendancy] = default_allocation(ascendancy)
    return allocs[ascendancy]


def nodes_of(build: Any, ascendancy: str) -> frozenset[str] | None:
    """The build's nodes of `ascendancy` (and The Grand Heist's option by name) when it is that virtual ascendancy;
    None when the build isn't a virtual Shadow (the callers then read PoB's facts, as before)."""
    if getattr(build, "virtual_ascendancy", None) != ascendancy:
        return None if not is_shadow(build) else frozenset()
    alloc = allocation(build)
    have = set(alloc.get("nodes") or [])
    if "The Grand Heist" in have and alloc.get("heist"):
        have.add(alloc["heist"])
    return frozenset(have)


def granted_buttons(build: Any) -> list[str]:
    """The node-granted skills the build presses (buttons), from the allocation: Bloodstalker (First Blood), Assassin's
    Mark (Marked for Death), Izaro's Prototype (The Grand Heist's option). Each counts as used while its node is held
    (the models press it: assassin.bloodstalker_use, assassin.mark_use, infiltrator.izaro_use)."""
    if not is_shadow(build):
        return []
    alloc = allocation(build)
    have = alloc.get("nodes") or []
    out = [skill for node, skill in PRESSED.items() if node in have]
    if "The Grand Heist" in have and alloc.get("heist") in HEIST_PRESSED:
        out.append(HEIST_PRESSED[alloc["heist"]])
    return out


# The class in the game data and the build's identity (through master_at_arms.VIRTUAL_CLASSES) ---------------------

def add_class(data: Any) -> Any:
    """Put the Shadow (on the Monk's start) and its two ascendancies into a GameData's tree classes (in place; once).
    They have no tree nodes (startNode None): this module applies them."""
    tree = data.tree
    if any(c["name"] == CLASS for c in tree["classes"]):
        return data
    host = next(c for c in tree["classes"] if c["name"] == HOST_CLASS)
    shadow = {"id": f"preview-{CLASS}", "name": CLASS, "startNode": host["startNode"], "preview": True,
              "ascendancies": [{"id": f"preview-{name}", "name": name, "startNode": None, "preview": True}
                               for name in ASCENDANCIES]}
    data.__dict__["tree"] = {**tree, "classes": [*tree["classes"], shadow]}
    for cached in ("classes", "ascendancies"):
        data.__dict__.pop(cached, None)
    return data


def before_call(build: Any, kwargs: dict) -> dict:
    """setClass Shadow goes to PoB as a Monk with no ascendancy; the build remembers its ascendancy."""
    build.virtual_ascendancy = kwargs.get("ascendancy") if kwargs.get("ascendancy") in ASCENDANCIES else ASSASSIN
    allocation(build)
    return {**kwargs, "className": HOST_CLASS, "ascendancy": None}


def after_call(build: Any, method: str, result: Any) -> Any:
    """Facts / summaries read back the Shadow and its ascendancy (sourceLines unchanged: see the module note)."""
    if not isinstance(result, dict) or method == "sourceLines":
        return result
    if result.get("className") == HOST_CLASS:
        result = {**result, "className": CLASS, "ascendClassName": build.virtual_ascendancy,
                  "ascendancyAllocated": points(build.virtual_ascendancy, allocation(build))}
    return result


# The model: the lines PoB parses, and the allocation's note ---------------------------------------------------------

def _small_unparsed_note(line: str) -> str:
    """(MECHR35) What happens to a route small's line PoB doesn't parse: a ledger `mult:` stand-in (news4-tree10:
    Darkness consumed, Ambush damage, Shade life) is read by stealth.ambush_inputs from stealth.tree_lines, which adds
    the held smalls on this path (the old note called them all "not scored"); anything else isn't scored."""
    from builder import ledger

    got = [ledger.translate(part, tree=True) for part in line.split("; ")]  # (tree_lines splits them the same way)
    if any(g is not None and any(x.startswith("mult:") for x in g[1]) for g in got):
        return " (read by the tool's Ambush / Stealth model)"
    return " (not scored: PoB doesn't parse it; an UNDERCOUNT where it pays)"


def shadow_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) the lines PoB parses for the held nodes (assumption lines), Stolen Sight's buff while the boss is
    Blinded by the build, and a note naming the allocation. The rest: assassin.py / infiltrator.py / stealth.py."""
    from builder.search import models

    if main is None or not is_shadow(build):
        return [], []
    ascendancy = build.virtual_ascendancy
    alloc = allocation(build)
    have = alloc.get("nodes") or []
    parsed = parsed_lines()
    from builder.preview.master_at_arms import virtual_line_mods

    # (MECHR35) each line as tree 1_0 treats the node line: a `pob_wrong` entry's stand-in where one covers it (the
    # Marked for Death small's "12% increased Effect of your Mark Skills", which PoB reads as a flask's own effect), else
    # PoB's parse
    mods = [m for node in have for text in parsed.get(node, ()) if text != COOLDOWN_USE_LINE
            for m in virtual_line_mods(text, True, tag=ascendancy)]
    smalls = path_smalls(have)  # (R10 NEWD4: the export's small travel nodes on the held notables' routes)
    mods += [m for _, _, _, pob in smalls if pob for m in virtual_line_mods(pob, True, tag=ascendancy)]
    if any(COOLDOWN_USE_LINE in parsed.get(node, ()) for node in have):  # (A67-73: Non-Instant cooldown skills only)
        mods += [models.line(COOLDOWN_USE_LINE, 1.0, skill=name, tag=ascendancy)
                 for name in non_instant_cooldown_skills(build)]
    notes = [{"label": f"{ascendancy}{ASTERISK}", "value": "allocated", "confidence": CONFIDENCE,
              "basis": (f"{ascendancy} (1.0 preview, GGG's screenshots): {', '.join(have)}"
                        + (f"; The Grand Heist: {alloc.get('heist')}" if "The Grand Heist" in have else "")
                        + f"; {points(ascendancy, alloc)} of {POINTS} points. Small nodes on the way (GGG's tree "
                        f"export 73854d1): " + ("; ".join(f"{line}" + ("" if pob else _small_unparsed_note(line))
                                                         for _, _, line, pob in smalls) or "none")
                        + f". A Shadow is scored as a Monk (the same "
                        f"start, 1.0.0 line 832) with these nodes applied by the tool; buttons from its nodes: "
                        f"{', '.join(granted_buttons(build)) or 'none'}. RE-CHECK at the 11 Dec data{ASTERISK}")}]
    if "Stolen Sight" in have:
        try:
            blinded = bool(((build.call("getConfig") or {}).get("input") or {}).get("conditionEnemyBlinded"))
        except Exception:  # (a stand-in build without the read)
            blinded = False
        if blinded:
            mods += [models.line(text, 1.0, tag=ascendancy) for text in STOLEN_SIGHT_LINES]
        notes.append({"label": f"Stolen Sight{ASTERISK}", "value": "on" if blinded else 0, "confidence": "MEDIUM",
                      "basis": ("20% more Accuracy and Evasion Rating while a Blinded enemy is in your Presence: "
                                + ("the boss is Blinded by the build (its Blinded box): applied" if blinded else
                                   "the build doesn't Blind the boss (its Blinded box off): 0")
                                + f"; 'Enemies Blinded by you have 30% reduced Critical Hit Chance' PoB's{ASTERISK}"),
                      "play": f"Blind the boss to keep Stolen Sight{ASTERISK}"})
    return mods, notes


# The choice round (Tree.ascendancy_round) ------------------------------------------------------------------------

def options(ascendancy: str, alloc: dict) -> list[dict]:
    """Every legal allocation one change away: a node added, removed, or swapped for another; The Grand Heist's
    option."""
    layout = LAYOUT[ascendancy]
    have = list(alloc.get("nodes") or [])
    out = []
    for name in layout:
        if name in have:
            fewer = [n for n in have if n != name]
            out.append({**alloc, "nodes": fewer})
            out += [{**alloc, "nodes": fewer + [other]} for other in layout if other not in have]
        else:
            out.append({**alloc, "nodes": have + [name]})
    if "The Grand Heist" in have:
        out += [{**alloc, "heist": h} for h in HEIST_OPTIONS if h != alloc.get("heist")]
    seen, kept = set(), []
    current = (frozenset(have), alloc.get("heist"))
    for o in out:
        key = (frozenset(o["nodes"]), o.get("heist"))
        if legal(ascendancy, o) and key != current and key not in seen:
            seen.add(key)
            kept.append(o)
    return kept


def choose(tree: Any, passes: int = 3) -> bool:
    """master_at_arms.choose's rule: each option scored on the build through resolve, steepest ascent from the current
    allocation, up to `passes` times; once per main skill; ties keep the current one. Within the request's button cap
    (tree.buttons, the search's count, node-granted presses in it): an option over the cap is skipped unless the
    current one is already over it and the option isn't further over. True when it changed."""
    build = tree.build
    if not is_shadow(build):
        return False
    main = (build.call("summary") or {}).get("mainSkill")
    if getattr(build, "shadow_chosen_for", None) == (build.virtual_ascendancy, main):
        return False
    from builder.search.tree import EPSILON

    ascendancy = build.virtual_ascendancy
    cap = getattr(getattr(getattr(build, "ctx", None), "request", None), "max_buttons", None)
    count = getattr(tree, "buttons", None)
    start = deepcopy(allocation(build))

    def score(alloc: dict) -> tuple[float, int]:
        build.shadow_alloc[ascendancy] = deepcopy(alloc)
        if tree.resolve is not None:
            tree.resolve()
        build.refresh()
        return build.score, (len(count()) if callable(count) else 0)

    best_score, best_buttons = score(start)
    best = start
    for _ in range(passes):
        scored = []
        for option in options(ascendancy, best):
            value, buttons = score(option)
            if cap is not None and buttons > cap and buttons > best_buttons:
                continue
            scored.append((value, buttons, option))
        top = max(scored, key=lambda row: row[0], default=None)
        if top is None or top[0] <= best_score + EPSILON:
            break
        best_score, best_buttons, best = top
    score(best)
    build.shadow_chosen_for = (ascendancy, main)
    return best != start
