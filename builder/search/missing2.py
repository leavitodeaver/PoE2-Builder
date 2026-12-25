"""(MISSING2, 24 Dec 2026) Mechanics from scratch/manager/MISSING_LIST.md that nothing read: rows U4 to U7 and U10 to U15.

Every number is the game's own (data/game-27643583, patch 1.0.1; the same in data/game-27491293 unless a line says
otherwise), named by its stat id so the next export can replace it in one place.

U4, CHAYULA'S GRASP (Dreamer's Benediction's granted Spell; an UNDERCOUNT to 0 beside another main skill). The skill has
two stat sets: "Hands" (ChayulasGraspPlayer: the hands' limit, arming time and trigger radius, no damage stat at all) and
"Crushing Vacuum" (ChayulasGraspPlacedPlayer: 133-199 Physical and 465-863 Chaos at level 20, 13% critical hit chance).
Assumptions.damage_sets moves a side skill off a set that deals no damage, but knows such a set by base_deal_no_damage,
which "Hands" does not carry, so the group stayed on it and scored 0. ZERO_SETS names it. As the MAIN skill it was right
before: Gems.choose_active_skill tries every set.
- One hand a cast: no stat gives a number a cast (checked: every Stats id holding "breach_hand", in Mods, PassiveSkills,
  both stat-set tables, the qualities and SoulCoreStats of both builds; poe2db not consulted: UNVERIFIED there), so the
  limit (3 at level 1, 5 at 20) is how many WAIT, not how many a cast makes. A hand laid at the boss goes off after its
  0.15 s arming, so casts never reach the limit there.
- Read elsewhere already: 30% of damage as extra Chaos for each Curse on the boss (the bridge, GEMR30), and 80% less when
  the boss sets a hand off within 0.5 s (models.hazard_early_model, whose play row is laying the hands ahead of the boss).

U6, BONESPEAR FIELD (The Infinite Pursuit's granted Attack; an UNDERCOUNT on a wide boss). Spearfield's twin: one spear per
0.19 m of the field's radius (spear_wall_cm_per_spear 19), at most 60 at once (bonespear_field_maximum_active_spears), each
an Attack hit of its own that Impales at 4 times the size (active_skill_impale_magnitude_+%_final 300, which the bridge
reads). PoB counts ONE spear a use; models.hazards_on_boss counts those under the boss's own circle for the skills in
HAZARD_LAYOUTS, and this one wasn't there. bonespear_layout() is its row. The field's angle is in no data: Spearfield's 90
degrees, LOW. On a 0.3 m boss that is still one a use; on a 1 m boss about three."""

from __future__ import annotations

import math
from typing import Any

from builder.search.traced import Traced

# --- U4: Chayula's Grasp ---------------------------------------------------------------------------------------------
# {skill: labels of its stat sets that hold no damage stat and no base_deal_no_damage either}
# (MISSING5 A67-598, AUDIT112 and MISSING4's search; three UNDERCOUNTS to 0) Fungal Terrain, Volatile Dead and Bitter Dead are
# built the same way. (checked by MISSING4: every granted effect of 27643583 whose id says Player: 13 have such a first part
# before a damaging one; the other nine besides Chayula's Grasp have a model of their own or are marked [DNT-UNUSED]; no second
# source.) What each then counts:
# - Fungal Terrain (Ervig's Cane): one mushroom's Explosion a use, though a use makes several: how close together they stand is
#   in no data found, so one reaches the boss (the lower reading); laid under it, it goes off in its first 0.5 s for 80% less
#   (models.hazard_early_model). Its spore cloud's damage over time is on the same set.
# - Volatile Dead, Bitter Dead: one Explosion a Corpse, at the Corpses the build has (models.corpse_model: its own, the boss's
#   adds, a map's packs); none, none. The core's Ignite / Chill on the way isn't added to it (the lower reading).
ZERO_SETS: dict[str, tuple[str, ...]] = {"Chayula's Grasp": ("Hands",), "Fungal Terrain": ("Mushroom",),
                                         "Volatile Dead": ("Volatile Dead",), "Bitter Dead": ("Bitter Dead",)}


def zero_sets(skill: dict[str, Any]) -> set[int]:
    """The numbers (1 on) of the stat sets of `skill` (a row of build.groups()' skills) that deal no damage: the bridge's
    noDamageSets (base_deal_no_damage) and ZERO_SETS' (no damage stat of their own)."""
    named = ZERO_SETS.get(str(skill.get("name") or ""), ())
    labels = skill.get("statSets") or []
    return set(skill.get("noDamageSets") or []) | {n for n, label in enumerate(labels, start=1) if label in named}


def zero_set_why(skill: dict[str, Any], number: int) -> str:
    """Why stat set `number` of `skill` deals no damage, for the note's basis."""
    if number in set(skill.get("noDamageSets") or []):
        return "whose own stats carry base_deal_no_damage"
    return "which holds no damage stat of its own"


# --- U6: Bonespear Field ---------------------------------------------------------------------------------------------
BONESPEAR = "Bonespear Field"
BONESPEAR_CM_PER_SPEAR = 19.0  # spear_wall_cm_per_spear
BONESPEAR_MAX = 60.0  # bonespear_field_maximum_active_spears
BONESPEAR_REACH = 0.6  # metres: active_skill_base_secondary_area_of_effect_radius 6 (read as Spearfield's is, a row)


def bonespear_layout(cone_degrees: float) -> tuple[float, float, float, float, None, float]:
    """models.HAZARD_LAYOUTS' row: (spears a metre of radius, fixed count, most at once, cone, base radius, reach)."""
    return (100.0 / BONESPEAR_CM_PER_SPEAR, 0.0, BONESPEAR_MAX, cone_degrees, None, 0.0)


# --- U5: Werewolf Pack (Alpha's Howl) --------------------------------------------------------------------------------
# An UNDERCOUNT to 0, twice over: PoB had no monster for it (bridge.installWerewolfPack adds it, with its evidence), and an
# item-granted group joins Full DPS only when the player presses it (Search.include_granted), which nobody does with a
# persistent pack: beside another main skill it stayed 0. GRANTED_MINIONS names the granted minion skills that
# Search.include_in_full_dps now offers as it offers a socketed minion gem (kept only where the score rises).
# Caveats checked (what a build can bring that changes it):
# - the pack's size: its level (2 at level 1, 3 at 6, 4 at 15, 5 at 25) and quality (+0.05 a point), both read as the
#   minion's limit; no Mods, PassiveSkills or SoulCoreStats row holds the stat (checked: those tables of both builds; poe2db
#   not consulted: UNVERIFIED there);
# - Packleader on the same helmet: they attack only within 4 s of a Melee Attack of yours, 6% more each
#   (models.packleader_model, which already names Werewolf Pack);
# - deaths and revival: the Reviving-minion model (is_resummoning_minion), as every Companion's;
# - minion damage / attack speed lines and Spirit: PoB's; the skill's own rows reserve no Spirit;
# - NOT counted, both lower readings, said in the note: the Cold explosion of a wolf that dies, and Lunar Blessing's buff on
#   the wolves ("Werewolves can be Buffed by Lunar Blessing").
WEREWOLF_PACK = "Werewolf Pack"
GRANTED_MINIONS = frozenset({WEREWOLF_PACK})
WEREWOLF_ENTRY = "model-missing2-werewolf-pack"

# --- A67-597: every permanent minion an item or a passive grants (MISSING5) ------------------------------------------
# An UNDERCOUNT to 0: PoB's Full DPS counts only ticked groups, PoB makes a granted group unticked, and the search ticked
# the Werewolf Pack alone, so a Sceptre's Skeletal Warriors, Portent Amulet's Wolf Pack, granted Raging Spirits and
# Ravenous Swarms, the Infernal Hound, the Manifest Weapon ... dealt nothing beside another main skill. In the game they
# are simply there: nobody presses them. The rule is the game's own skill types, not a list of names: Persistent and
# CreatesMinion, neither Triggered nor Meta (granted_minions). Assumptions.wanted puts each such group with a PoB monster
# into Full DPS at every settle (extra_groups, as an added companion's), so an item tried on shows its minions too;
# Search.include_in_full_dps offers them by the same rule.
# What the rule takes (checked: every skill with CreatesMinion / Minion in game 27491293's overlay skill files against every
# "Grants Skill" line of PoB's item lists and the tool's own item files, and every fromTree skill; no second source for
# the full list: UNVERIFIED there): Skeletal Warrior, Raging Spirits, Ravenous Swarm, Wolf Pack, Cackling Companions,
# Spiralling Conspiracy, Azmerian Swarms, Azmerian Wolf, Werewolf Pack, Rhoa Mount; from the tree Kelari's Malediction,
# Manifest Weapon, Summon Infernal Hound, Supporting Fire, Wild Protector. Mist Raven, Beetle Swarm and Lightless Stalker
# have no monster in PoB, so there is nothing to tick: each has its own model (Mirror Breaker; r10_gemr1's Beetle Swarm
# blasts and Foul Eye, whose note names the Stalker's own hits as rows, not in the headline).
# Left out by the rule, each counted elsewhere or named:
# - the three djinns, though Persistent: Kelari and Navira "will only act when you Command" them and Ruzhan strikes as you use
#   damaging Skills (their descriptions), which models.djinn_commands_model already adds at the Commands' own rates; PoB's
#   entry is the first Command used nonstop, so ticking it would count them twice;
# - Spirit Vessel, Cast on Minion Death (Meta): a socketed skill decides what they do (gems.spirit_vessel_round ticks it);
# - Raise Husk, Ancestral Spirits (Triggered): what triggers them decides the rate (Ancestral Spirits: its own model; Raise
#   Husk's own hits: a GAP, no PoB monster);
# - Dark / Abyssal Pact, His Grave Command: pressed, not Persistent (Search.include_granted, the soul crystal rule);
# Caveats checked (what a build can bring that changes it):
# - Rhoa Mount, granted or socketed: "While you aren't mounted, the Rhoa will attack your enemies" (its description), so its
#   beak counts 0 where Volt or Momentum is read mounted (Assumptions.minion_counts, rhoa_ridden: both counted before, an
#   OVERCOUNT); where riding feeds neither, the play is to fight beside it and the beak counts;
# - how many stand: models.minion_alive_count (the limit with the build's lines), Raging Spirits from the build's own Fire
#   Spells (none: 0), Azmerian Swarms from its hits on an ailing boss (none: 0), Ravenous Swarm, the flock and the beetles
#   by their own models, which scale the same entry;
# - deaths and revival, minion damage and speed lines, the Companion limit (Assumptions.companions drops what it
#   doesn't allow): as every socketed minion's, all read from the group in Full DPS;
# - Commands: charged to the player's time whether the group is ticked or not (models.command_press_time);
# - Spirit: a granted skill that reserves some is still switched off where the build scores higher without it
#   (gems.item_spirit_off), now against its real damage;
# - a hand-written copy of the same granted skill (an imported code) is the same minions: the item's copy stays unticked.
GRANTED_MINION_ENTRY = "model-missing5-granted-minions"
GRANTED_MINION_TYPES = frozenset({"Persistent", "CreatesMinion"})
GRANTED_MINION_NOT = frozenset({"Triggered", "Meta"})


def granted_minions(group: dict[str, Any], ctx: Any = None) -> bool:
    """Whether an item- or tree-granted `group` holds a minion skill that fights beside the main skill with no press (the
    note above). `ctx`: the build's context, for the skills' types (none: the named packs only)."""
    from builder.search import models
    from builder.search.context import skill_types_of

    active = [g.get("name") for g in group.get("gems") or [] if g.get("enabled", True) and not g.get("support")]
    types = {name: set(skill_types_of(ctx, name)) for name in active}
    if any("Meta" in t for t in types.values()) or set(active) & set(models.DJINNS.values()):
        return False
    return any(name in GRANTED_MINIONS or (GRANTED_MINION_TYPES <= types[name] and not GRANTED_MINION_NOT & types[name])
               for name in active)


def granted_minion_groups(groups: list[dict[str, Any]], skills: list[dict[str, Any]], ctx: Any) -> dict[int, str]:
    """{group index: its minion skills' names} of the enabled granted groups granted_minions takes, less the main group,
    those with no PoB monster (`skills`: the bridge's activeSkills rows, `summon` where PoB built one) and those a
    hand-written group already holds (the same granted skill, not one a player can socket)."""
    summons: dict[int, list[str]] = {}
    for row in skills or []:
        if row.get("summon") and not row.get("disabled") and row.get("group") is not None:
            summons.setdefault(row["group"], []).append(str(row.get("name")))
    socketable = set(getattr(ctx, "gems", None) or {})
    live = [g for g in groups if g.get("enabled") is not False]
    written = {x.get("name") for g in live if not g.get("fromItem") for x in g.get("gems") or []
               if x.get("enabled", True) and not x.get("support")} - socketable
    out = {}
    for g in live:
        if g.get("main") or not g.get("fromItem") or g["index"] not in summons or not granted_minions(g, ctx):
            continue
        if any(x.get("name") in written for x in g.get("gems") or [] if not x.get("support")):
            continue
        out[g["index"]] = ", ".join(dict.fromkeys(summons[g["index"]]))
    return out


def granted_minion_note(joined: dict[int, str]) -> list[dict[str, Any]]:
    """The note naming the granted minions counted beside the main skill; none without one."""
    names = list(dict.fromkeys(joined.values()))
    if not names:
        return []
    return [{
        "label": "Minions your items or passives keep out: counted*", "value": ", ".join(names),
        "entry": GRANTED_MINION_ENTRY, "confidence": "HIGH that they fight, MEDIUM that all of them reach the boss",
        "basis": ("a permanent minion skill (Persistent, CreatesMinion) an item or passive grants fights beside the main "
                  "skill with no press, so its damage is in the build's total; PoB leaves such a group out of its Full DPS "
                  "until its box is ticked (0 before). How many stand is in each one's own row"),
        "play": f"Nothing to press: {', '.join(names)} fight(s) on its own as long as you wear or hold what grants it"}]


def werewolf_notes(names: list[str]) -> list[dict[str, Any]]:
    """The note for a build whose kept Companion groups hold these skill names; none without a Werewolf Pack."""
    if WEREWOLF_PACK not in names:
        return []
    return [{
        "label": "Werewolf Pack: its wolves are the tool's own monster*", "value": "one attack every 1.17 s each",
        "entry": WEREWOLF_ENTRY, "confidence": "MEDIUM",
        "basis": ("PoB has no monster for this skill and scored it 0. Added from the game's row \"Werewolf Companion\": "
                  "105% of a minion's normal damage and life, 5% critical hit chance. Not counted (both would add): the "
                  "Cold explosion of a wolf that dies, and Lunar Blessing's buff on the wolves"),
        "play": ("Wear Alpha's Howl and keep using a Melee Attack: without one in the past 4 s the wolves stand idle "
                 "(Packleader's rows give both numbers)")}]


# --- U13: Skittering Stones ------------------------------------------------------------------------------------------
# An UNDERCOUNT to 0 (MECHB52 / MECHB118 / GEMR26 wrote notes: PoB had no monster, so no damage). The bridge now adds it
# (bridge.installSkitteringStone: MonsterVarieties BugbotRockyNoEmergePlayerSummoned "Skittering Stone": 100% damage, 150%
# life, an attack each 0.67 s, 5% crit); PoB already maps its "1% increased Damage per 1 Strength" of yours. PoB's own Full
# DPS entry (one stone, standing whatever the build does) is scaled to 0, and the stones alive are added here:
#   alive = min(limit, formations shattered a second x 1 stone x their seconds), one stone's damage from bridge.minionTypes.
# What shatters a formation (KeywordPopups Earthen: "Warcries performed near the Earthen formations cause them to shatter";
# shield_wall: "your Slams, Warcries, and Shield Charge will instantly shatter them all") is the build's own: the rate is
# the one the Earthshatter and Shield Wall models already use for the explosion. No breaker: 0 stones, said. (MECHB118's
# note took EVERY formation as shattered: an overstated count, of nothing scored.)
# Caveats checked: the limit (8 / 12, 12 on the item copy) with the build's "Temporary Minion Skills have +N to Limit" lines
# (models.temporary_minion_limit, as Skyfall's minions: MEDIUM), the 20 s with its duration lines (useRates' duration); Strength and minion damage / speed lines (PoB's, on the stone); a second formation skill in
# another group (not read: a note, as before); the boss's hits breaking a wall (not counted: whether a stone comes then is
# in no data found, the lower reading); a wall counted as ONE formation whatever its segments (the lower reading);
# the boss killing stones (not counted: the upper side, LOW).
STONE = "Skittering Stone"
STONE_ENTRY = "model-missing2-skittering-stones"
STONE_SUPPORTS = {  # support: (its granted skill's id, stones a formation, seconds, limit)
    "Skittering Stone I": ("TriggeredSkitteringStonePlayer", 1.0, 20.0, 8.0),
    "Skittering Stone II": ("TriggeredSkitteringStonePlayerTwo", 1.0, 20.0, 12.0)}


def _number(value: Any) -> float:
    if value.__class__ is Traced:  # (MISSING11, U182)
        return value
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def wall_shatters(speed: float, own: float, boss: float, limit: float, seconds: float, how: str) -> tuple[float, str]:
    """(Shield Walls YOUR skills shatter a second, how): models.shield_wall_model's own break rate, your share of it."""
    from builder.search import models

    both = max(own, 0.0) + max(boss, 0.0)
    if speed <= 0 or own <= 0:
        return 0.0, how
    cast = 1.0 / speed
    return (models.locus_explosions(cast, both, seconds) * own / both
            * models.shield_wall_hits(cast, both, limit, seconds)), how


def stones_alive(shatters: float, each: float, seconds: float, limit: float) -> float:
    """Stones standing on average: what the shatters make over their life, held to the limit."""
    return min(max(limit, 0.0), max(shatters, 0.0) * each * max(seconds, 0.0))


def one_stone(build: Any, index: int, spot: int) -> float:
    """One stone's damage a second (PoB's, hits only) for active skill `spot` of group `index`; 0 where PoB has none."""
    types = (build.call("minionTypes", index=index, active=spot) or {}).get("types") or []
    return _number((types[0] if types else {}).get("TotalDPS"))


def skittering_stones(build: Any, main: Any, shatters: tuple[float, str] | None,
                      texts: list[str] | tuple[str, ...] = ()) -> tuple[float, list[dict[str, Any]]]:
    """(added DPS, notes) for Skittering Stone I / II on the main skill; `shatters`: (its formations shattered a second by
    the build, how), None where the main skill makes no formation the tool rates; `texts`: the build's lines (its limit)."""
    from builder.search import models

    group = build.main_group() or {}
    if main is None or not group.get("enabled", True):
        return 0.0, []
    total, notes = 0.0, []
    for gem in group.get("gems") or []:
        if not gem.get("enabled", True) or gem.get("name") not in STONE_SUPPORTS:
            continue
        name = gem["name"]
        skill_id, each, seconds, limit = STONE_SUPPORTS[name]
        spot = next((i for i, s in enumerate(group.get("skills") or [], start=1)
                     if (s.get("id") or s.get("skillId")) == skill_id), None)
        if spot is None or shatters is None:
            notes.append({"label": f"{name}: 0 stones*", "value": "0", "entry": STONE_ENTRY, "confidence": "LOW",
                          "basis": (f"PoB lists no {skill_id} in the main group" if spot is None else
                                    f"how often {main.name}'s formations shatter isn't read (Earthshatter's and Shield "
                                    "Wall's are): 0 counted, an undercount where it makes some")})
            continue
        row = next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
        seconds = _number(row.get("duration")) or seconds
        limit, _, limit_how = models.temporary_minion_limit(list(texts), limit)
        rate, how = shatters
        alive, one = stones_alive(rate, each, seconds, limit), one_stone(build, group["index"], spot)
        total += alive * one
        notes.append({
            "label": f"{name}: {alive:.2f} Skittering Stones fighting*", "value": f"+{alive * one:,.1f} DPS",
            "entry": STONE_ENTRY, "confidence": "MEDIUM-LOW" if rate > 0 else "MEDIUM",
            "basis": (f"{rate:.3f} of {main.name}'s formations shattered a second ({how}) x {each:g} stone x {seconds:g} s, "
                      f"at most {limit:g}{' (' + limit_how + ')' if limit_how else ''}: {alive:.2f} alive x {one:,.1f} DPS each (the game's own monster row, which PoB "
                      "lacks; with your Strength). A wall counts as one formation however many segments it has (lower); "
                      "the boss killing stones isn't counted (upper)"),
            "play": (f"Shatter your formations to make stones: with it +{alive * one:,.0f} DPS, without it 0" if rate > 0
                     else "Nothing in this build shatters its formations: add a Warcry (for Shield Wall a Slam or Shield "
                          "Charge works too)")})
    return total, notes


# --- U7: Empower Medallion (Rondel of Fragility) ---------------------------------------------------------------------
# An UNDERCOUNT to 0: PoB lists the granted skill (EmpoweredMedallionPlayer) and maps nothing of its buff. "Draw out latent
# power from your amulet for a short time, granting you a Buff that increases the bonuses gained from your equipped Amulet.
# Channelling gains stages, making the Buff more powerful and refreshing its duration"; "Buff grants 50% increased bonuses
# gained from Equipped Amulet per Stage" (empowered_medallion_amulet_effect_of_bonuses_+% 50), 8 s, +0.2 s a quality point,
# cast time 0.6 s, no cost; poe2db's page has the same lines and says no maximum.
# THE MOST STAGES: 4, BuffDefinitions empowered_medallion BuffLimit (the same in builds 27491293 and 27643583; that column
# holds the known limits of others: tailwind 10, critical_weakness 10, soul_eater 50): MEDIUM-HIGH. So a full buff is +200%:
# the amulet's lines count three times, its DRAWBACKS too (Rondel's -10% to all Elemental Resistances becomes -30%), so the
# stages kept (0 to 4) are the build's own choice: Objective.choice_key (damage, game limits, floors).
# How it is played: channel to the stages wanted once, then one more stage's channel each time the buff is about to end. A
# stage gained at the most refreshes it, by the text's "refreshing its duration": MEDIUM. Below the most a top-up would
# add a stage, so a smaller buff is channelled from nothing each time (the longer channel, a lower bound). A stage a cast
# time at your cast speed: MEDIUM. The row: the full buff left to run out and rebuilt from nothing.
# PoB's own lever is EffectOfBonusesFromAmulet (INC; CalcSetup adds the amulet's lines that much again), so other sources
# of it add to these, as increases do.
# Caveats checked: duration lines and quality (useRates' duration), cast speed (its castRate); the button cap (one press,
# models.ITEM_PRESSES); the first channel's 2.4 s (once a fight, not counted: LOW); amulet lines the tool scores outside
# PoB (not raised: a lower bound, said); jewellery effect lines such as "25% increased bonuses gained from Equipped Rings
# and Amulets" (PoB's own sum).
MEDALLION = "Empower Medallion"
MEDALLION_ENTRY = "model-missing2-empower-medallion"
MEDALLION_PER_STAGE, MEDALLION_STAGES = 50.0, 4  # %, BuffDefinitions' BuffLimit
MEDALLION_SECONDS, MEDALLION_CAST = 8.0, 0.6


def medallion_time(stages: int, duration: float, stage: float) -> tuple[float, float]:
    """(the main skill's time spent keeping `stages` up, the same with the buff rebuilt from nothing each time) for a buff
    of `duration` s and `stage` s a stage: at the most stages one more channel's stage refreshes it."""
    if stages <= 0 or duration <= 0 or stage <= 0:
        return 0.0, 0.0
    rebuilt = min(1.0, stages * stage / duration)
    return (min(1.0, stage / duration) if stages >= MEDALLION_STAGES else rebuilt), rebuilt


def medallion_mods(stages: int, lost: float, main: str) -> list[dict]:
    """PoB's modifiers for that many stages kept up at that much of the main skill's time."""
    from builder.search import models

    if stages <= 0:
        return []
    return [models.raw_mod("EffectOfBonusesFromAmulet", "INC", MEDALLION_PER_STAGE * stages, tag=MEDALLION_ENTRY),
            {**models.line("1% more Attack and Cast Speed", -100 * lost, skill=main),
             models.PLAYER_TIME_KEY: MEDALLION, "tag": MEDALLION_ENTRY}]


def empower_medallion(build: Any, main: Any, installed: list[dict], forbidden: Any = ()
                      ) -> tuple[list[dict], list[dict[str, Any]], dict[str, tuple[float, str]]]:
    """(mods, notes, {skill: (presses a second, how)}) for a worn Rondel of Fragility's button kept up beside the main skill,
    at the stages the objective's play-choice key scores best on the previous pass's mods (`installed`, less this model's)."""
    from builder import rules10

    objective = getattr(build, "objective", None)
    if main is None or main.name == MEDALLION or objective is None or not rules10.on() or MEDALLION_ENTRY in forbidden:
        return [], [], {}
    spot = next(((g["index"], i) for g in build.groups() if g.get("enabled") is not False
                 for i, s in enumerate(g.get("skills") or [], start=1) if s.get("name") == MEDALLION), None)
    if spot is None:
        return [], [], {}
    row = next(iter(build.call("useRates", indices=[spot[0]], actives=[spot[1]])["rates"] or []), None) or {}
    duration = _number(row.get("duration")) or MEDALLION_SECONDS
    stage = 1.0 / _number(row.get("castRate")) if _number(row.get("castRate")) > 0 else MEDALLION_CAST
    base = [m for m in installed if m.get("tag") != MEDALLION_ENTRY]
    keys: dict[int, tuple] = {}
    dps: dict[int, float] = {}
    short: dict[int, float] = {}

    def trial(stages: int) -> None:
        got = build.call("setAssumptions", fields=objective.fields,
                         mods=base + medallion_mods(stages, medallion_time(stages, duration, stage)[0], main.name))["stats"]
        keys[stages], dps[stages] = objective.choice_key(got), _number(objective.dps(got))
        short[stages] = sum(_number(amount) for _, amount, _ in objective.deficits(got))

    try:
        trial(0)
        trial(MEDALLION_STAGES)
        if short[MEDALLION_STAGES] > short[0] + 1e-9:  # (the drawbacks cost a floor: fewer stages may keep it)
            for stages in range(1, MEDALLION_STAGES):
                trial(stages)
    finally:
        build.call("setAssumptions", mods=installed, fields=[])
    best = max(sorted(keys), key=lambda n: keys[n])  # (ties to fewer stages)
    lost, rebuilt = medallion_time(best, duration, stage)
    tried = best or MEDALLION_STAGES
    rows = f"without it {dps[0]:,.0f} DPS, with {tried} stage{'s' if tried > 1 else ''} {dps[tried]:,.0f}"
    if not best:
        return [], [{"label": f"{MEDALLION}: not pressed*", "value": "0 stages", "entry": MEDALLION_ENTRY,
                     "confidence": "MEDIUM", "basis": (
                         f"its Buff raises your amulet's bonuses, drawbacks too, and costs channel time: {rows}; the build "
                         "scores better without it (damage, game limits and your floors)")}], {}
    more = MEDALLION_PER_STAGE * best
    kept = (f"one more stage ({stage:.2f} s) before each {duration:.1f} s ends" if best >= MEDALLION_STAGES else
            f"again each time its {duration:.1f} s end")
    play = (f"Channel {MEDALLION} to {best} stage{'s' if best > 1 else ''} ({best * stage:.1f} s) before the fight, then "
            f"{kept}: your amulet's bonuses count x{1 + more / 100:g}, its drawbacks too ({rows})")
    return (medallion_mods(best, lost, main.name),
            [{"label": f"{MEDALLION}: {best} stage{'s' if best > 1 else ''} kept up*",
              "value": f"+{more:g}% bonuses from your amulet", "entry": MEDALLION_ENTRY,
              "confidence": "MEDIUM (at most 4 stages: the game's buff table; how they're kept: its text)",
              "basis": (f"{MEDALLION_PER_STAGE:g}% increased bonuses gained from the Equipped Amulet a Stage, at most "
                        f"{MEDALLION_STAGES} (the game's buff limit), for {duration:.1f} s; {stage:.2f} s of channelling a "
                        f"stage: {lost:.1%} of the main skill's time. {rows}. PoB reads none of it. Row, the buff left to "
                        f"run out and rebuilt from nothing each time: {rebuilt:.1%} of its time. Amulet lines the tool "
                        "scores outside Path of Building aren't raised (lower)"),
              "play": play}],
            {MEDALLION: (1.0 / duration, play)})


# --- U12: Atmospheric Mana --------------------------------------------------------------------------------------------
# An UNDERCOUNT: the support (30 Spirit, on a Persistent Buff) was offered by the search and nothing read it. The game's
# text: "causing reaching Low Mana to cause insufficient Mana to not prevent your Spell casts or Triggers for a short
# duration"; support_atmospheric_mana_spells_usable_without_mana_cost_for_X_ms_on_reaching_low_mana 4000 (the same in builds
# 27491293 and 27643583); poe2db: "Insufficient Mana doesn't prevent casting or Triggering Spells if you reached Low Mana
# Recently while a Supported Skill is active".
# THE CYCLE (MEDIUM): you cast at your full pace until Mana reaches Low Mana (35%, or your own threshold line), then 4 s
# more whatever Mana is left (a cast still takes the Mana there is: the text's "insufficient Mana"), then you stop until
# Mana is back above Low Mana (or one cast's cost, if that is more) and reach it again. The full pace runs
#     4 s / (4 s + the Mana to climb back / the Mana income without your own hits, which stop while you wait)
# of the time, against the paid share income / cost. So it pays where 4 s of casts cost more than that climb: dear Spells on
# a small Mana pool. The better of the two is played. The row: the 4 s cost no Mana at all (the stat's own name): then Mana
# climbs in every window, and the full pace never stops.
# Caveats checked: the threshold lines (poba4.MANA_AT), regeneration / leech / flask / Mind over Matter / the other skills'
# costs (the cap's own income), the cost lines (the cap's own spend), fights that start on a full pool (cost_pace's start).
# Attacks aren't covered: an Attack main, or an Attack feeding a triggered main, gets 0 and says so.
ATMOSPHERIC = "Atmospheric Mana"
ATMOSPHERIC_ENTRY = "model-missing2-atmospheric-mana"
ATMOSPHERIC_SECONDS = 4.0


def atmospheric_on(build: Any) -> str | None:
    """The Persistent Buff an enabled Atmospheric Mana supports, or None."""
    for group in getattr(build, "groups", list)():  # (a stand-in build without groups wears none)
        if group.get("enabled") is False:
            continue
        gems = [g for g in group.get("gems") or [] if g.get("enabled", True)]
        if any(g.get("name") == ATMOSPHERIC for g in gems):
            return next((g.get("name") for g in gems if not g.get("support") and g.get("name") != ATMOSPHERIC), None)
    return None


def atmospheric_pace(income: float, spend: float, hit: float, mana: float, cost: float, low: float) -> float:
    """The share of the time the full pace runs on the cycle above: `income` a second (`hit` of it from the main's own hits),
    `spend` a second at the full pace, `mana` the pool, `cost` one use's, `low` the Low Mana threshold as a share."""
    if spend <= 0:
        return 1.0
    waiting = income - min(max(hit, 0.0), max(income, 0.0))
    if waiting <= 0 or mana <= 0 or cost > mana:
        return 0.0
    line = low * mana
    left = max(line - ATMOSPHERIC_SECONDS * max(spend - income, 0.0), 0.0)
    return ATMOSPHERIC_SECONDS / (ATMOSPHERIC_SECONDS + max(max(line, cost) - left, 0.0) / waiting)


def atmospheric_mana(build: Any, main: Any, pools: dict, hits: dict, feeders: list[dict], stats: dict,
                     low: float) -> tuple[float, float, list[dict[str, Any]]]:
    """(the Mana income a second its cycle is worth to the cap, the share of the uses' Mana really paid, notes); (0, 1, ...)
    where the support isn't worn or adds nothing. `pools` / `hits`: Assumptions.mana_cap's, `feeders`: its meta feeders."""
    from builder.search import models
    from builder.search.context import skill_types_of

    buff = atmospheric_on(build) if main is not None and "Mana" in pools else None
    if buff is None:
        return 0.0, 1.0, []
    income, _how, own = pools["Mana"]
    mana = _number(stats.get("Mana"))
    cost = _number((stats if "ManaCost" in stats else build.call("stats", fields=["ManaCost"])).get("ManaCost"))
    label = f"{ATMOSPHERIC} (on {buff})"
    spells = [main.name] + [str(f.get("name")) for f in feeders
                            if _number((f.get("row") or {}).get(models.COST_FEED_FIELDS["Mana"])) > 0]
    attacks = [n for n in dict.fromkeys(spells) if "Attack" in (types := set(skill_types_of(build.ctx, n) or ()))
               and "Spell" not in types]
    if attacks:
        return 0.0, 1.0, [{"label": f"{label}: 0*", "value": "0", "entry": ATMOSPHERIC_ENTRY, "confidence": "MEDIUM",
                           "basis": f"its free casts are for Spells: {', '.join(attacks)} still needs its Mana"}]
    spend = max(own, 0.0)
    for f in feeders:
        each = _number((f.get("row") or {}).get(models.COST_FEED_FIELDS["Mana"]))
        used, speed = _number(f.get("used")), _number(f.get("speed"))
        spend += each * min(1.0, used / speed) if each > 0 and used > 0 and speed > 0 else 0.0
    hit = _number(hits.get("Mana"))
    paid = models.cost_pace(income, spend, hit=hit)
    pace = atmospheric_pace(income, spend, hit, mana, cost, low)
    numbers = (f"your Mana income is {income:,.0f} a second against {spend:,.0f} at the full pace; the pool {mana:,.0f}, "
               f"Low Mana {low:.0%} of it")
    if pace <= paid + 1e-9:
        return 0.0, 1.0, [{"label": f"{label}: 0*", "value": "0", "entry": ATMOSPHERIC_ENTRY, "confidence": "MEDIUM",
                           "basis": (f"{numbers}: " + ("your Mana pays every use" if paid >= 1.0 else
                                     f"casting only what the Mana pays keeps up x{paid:.3f} of the full pace, the 4 s "
                                     f"windows with their waits x{pace:.3f}") + ", so it adds nothing here")}]
    return spend * pace, min(1.0, max(income, 0.0) / (spend * pace)), [{
        "label": f"{label}: Spells at x{pace:.3f} of their full pace*", "value": f"x{paid:.3f} -> x{pace:.3f}",
        "entry": ATMOSPHERIC_ENTRY,
        "confidence": "MEDIUM (the text; that a cast still takes the Mana there is: UNVERIFIED)",
        "basis": (f"{numbers}. For {ATMOSPHERIC_SECONDS:g} s after reaching Low Mana a lack of Mana doesn't stop your Spells; "
                  f"then you wait until Mana is back above Low Mana: x{pace:.3f} of the full pace over the whole cycle, "
                  f"against x{paid:.3f} casting only what the Mana pays (steady state, before the starting pool). Row, "
                  "those 4 s costing no Mana at all: x1.000"),
        "play": (f"Cast until your Mana runs dry, keep casting for the {ATMOSPHERIC_SECONDS:g} s after it dropped to Low Mana, "
                 f"then wait until it is back above {low:.0%} and go again: with it x{pace:.2f} of your full pace, without "
                 f"it x{paid:.2f}")}]


# --- U10: Self Sacrifice (Ligurium Talisman) -------------------------------------------------------------------------
# An UNDERCOUNT to 0: PoB lists the granted skill (SelfSacrificePlayer) and maps nothing of it. The game (the same in builds
# 27491293 and 27643583): self_sacrifice_%_of_maximum_life_to_sacrifice 20; self_sacrifice_recover_%_of_sacrificed_life_as_
# energy_shield 300 at gem level 1, 345 at 10, 395 at 20 (+1.5 a quality point); self_sacrifice_energy_shield_recovery_
# duration_ms 4000; can_perform_skill_while_moving; cast time 1 s, no cost, no cooldown listed. So one use turns 20% of
# maximum Life into 79% of it as Energy Shield (level 20) over 4 s.
# How it is played: the uses that pay for the build, 0 / one every 8 s / one every 4 s, by Objective.choice_key (damage, game
# limits, floors): a use takes its cast from the main skill and 20% of your Life, so it is pressed where your recovery floor
# needs it. A use inside another's 4 s is taken to restart it, not to add (LOW, UNVERIFIED: no buff row of its own in
# BuffDefinitions, both builds): at most one every 4 s; the row: uses that add up, back to back.
# (MISSING5, AUDIT112 A67-596, an OVERCOUNT) What counts of it is what the build can HOLD: a full pool takes nothing in, so
# objective.es_offered lets it count up to what the enemy's hits and your own damage over time take off Energy Shield, 0
# without Energy Shield; the Life it takes past your Life recovery is a loss in the same share (objective.boss_recovery).
# Before, a build with 40 maximum Energy Shield was credited 494 a second and pressed it to meet a recovery floor.
# Caveats checked: maximum Life (PoB's; 1 under Chaos Inoculation, so nothing), the level and quality (its own stats), cast
# speed (useRates' castRate), Energy Shield recovery rate (PoB's EnergyShieldRecoveryRateMod), maximum Energy Shield, its
# bypass, the boss preset's hits (a mapping request: its packs' hits), your other Energy Shield recovery; lines that pay on
# a Sacrifice aren't read here (0: lower).
SELF_SACRIFICE = "Self Sacrifice"
SELF_SACRIFICE_ENTRY = "model-missing2-self-sacrifice"
SACRIFICE_LIFE_STAT = "self_sacrifice_%_of_maximum_life_to_sacrifice"
SACRIFICE_BACK_STAT = "self_sacrifice_recover_%_of_sacrificed_life_as_energy_shield"
SACRIFICE_LIFE, SACRIFICE_BACK, SACRIFICE_SECONDS, SACRIFICE_CAST = 20.0, 395.0, 4.0, 1.0
SACRIFICE_PACES = (0.0, 1 / 8, 1 / 4)  # uses a second tried


def level_stats(build: Any, name: str) -> dict[str, Any]:
    """The build's own stats (level and quality in) of its enabled skill `name`; {} where PoB gives none."""
    rows = build.call("activeSkills", levelStats=[name]).get("skills") or []
    return next((r.get("levelStats") or {} for r in rows if r.get("name") == name and r.get("levelStats")
                 and not r.get("disabled")), {})


def skill_spot(build: Any, name: str) -> tuple[int, int] | None:
    """(group index, active position) of the enabled skill `name`, or None."""
    return next(((g["index"], i) for g in build.groups() if g.get("enabled") is not False
                 for i, s in enumerate(g.get("skills") or [], start=1) if s.get("name") == name), None)


def sacrifice_flows(uses: float, life: float, taken: float, back: float, rate_mod: float = 1.0) -> tuple[float, float]:
    """(Life lost a second, Energy Shield recovered a second) at `uses` a second: `taken`% of `life` a use, `back`% of that
    back as Energy Shield."""
    lost = max(uses, 0.0) * max(life, 0.0) * taken / 100
    return lost, lost * back / 100 * rate_mod


def self_sacrifice(build: Any, main: Any, installed: list[dict], forbidden: Any = ()
                   ) -> tuple[list[dict], list[dict[str, Any]], dict[str, tuple[float, str]]]:
    """(mods, notes, {skill: (presses a second, how)}) for a worn Ligurium Talisman's button, at the uses the objective's
    play-choice key scores best on the previous pass's mods; build.self_sacrifice holds (Life lost, Energy Shield gained) a
    second for self_sacrifice_income (the full amount: objective.es_offered counts what the build can hold of it)."""
    from builder import rules10
    from builder.search import models
    from builder.search import objective as objective_module

    before = getattr(build, "self_sacrifice", None) or (0.0, 0.0)
    objective = getattr(build, "objective", None)
    spot = skill_spot(build, SELF_SACRIFICE) if rules10.on() else None
    if main is None or main.name == SELF_SACRIFICE or objective is None or SELF_SACRIFICE_ENTRY in forbidden or spot is None:
        if before != (0.0, 0.0):
            build.self_sacrifice = (0.0, 0.0)
        return [], [], {}
    own = level_stats(build, SELF_SACRIFICE)
    taken, back = _number(own.get(SACRIFICE_LIFE_STAT)) or SACRIFICE_LIFE, _number(own.get(SACRIFICE_BACK_STAT)) or SACRIFICE_BACK
    row = next(iter(build.call("useRates", indices=[spot[0]], actives=[spot[1]])["rates"] or []), None) or {}
    cast = 1.0 / _number(row.get("castRate")) if _number(row.get("castRate")) > 0 else SACRIFICE_CAST
    pools = build.call("stats", fields=["Life", "EnergyShieldRecoveryRateMod"])
    life, rate_mod = _number(pools.get("Life")), _number(pools.get("EnergyShieldRecoveryRateMod")) or 1.0
    base = [m for m in installed if m.get("tag") != SELF_SACRIFICE_ENTRY]
    held = getattr(build, "self_sacrifice_in", None) or (0.0, 0.0)  # (what the build's added recovery holds of it now)
    added = dict(build.added_stats())
    keys: dict[float, tuple] = {}
    dps: dict[float, float] = {}
    kept: dict[float, float] = {}  # (the Energy Shield a second that counts)

    def mods_at(uses: float) -> list[dict]:
        lost = min(1.0, uses * cast)
        return [] if uses <= 0 else [{**models.line("1% more Attack and Cast Speed", -100 * lost, skill=main.name),
                                      models.PLAYER_TIME_KEY: SELF_SACRIFICE, "tag": SELF_SACRIFICE_ENTRY}]

    try:
        for uses in SACRIFICE_PACES:
            got = dict(build.call("setAssumptions", mods=base + mods_at(uses), fields=objective.fields)["stats"])
            lost, gained = sacrifice_flows(uses, life, taken, back, rate_mod)
            seen = {**got, **added}
            seen["LifeSacrificed"] = _number(seen.get("LifeSacrificed")) + held[0] - lost
            seen[objective_module.ES_OFFERED] = gained
            seen = objective.prepare(seen)
            kept[uses] = objective_module.es_offered_counted(seen)
            keys[uses], dps[uses] = objective.choice_key(seen), _number(objective.dps(seen))
    finally:
        build.call("setAssumptions", mods=installed, fields=[])
    best = max(SACRIFICE_PACES, key=lambda u: (keys[u], -u))  # (ties to fewer uses)
    lost, gained = sacrifice_flows(best, life, taken, back, rate_mod)
    build.self_sacrifice = (lost, gained)
    most_lost, most_gained = sacrifice_flows(SACRIFICE_PACES[-1], life, taken, back, rate_mod)
    rows = (f"without it {dps[0.0]:,.0f} DPS; one every 4 s {dps[SACRIFICE_PACES[-1]]:,.0f} DPS with "
            f"+{kept[SACRIFICE_PACES[-1]]:,.0f} Energy Shield and -{most_lost:,.0f} Life a second")
    how = (f"a use Sacrifices {taken:g}% of your {life:,.0f} maximum Life and recovers {back:g}% of it as Energy Shield over "
           f"{SACRIFICE_SECONDS:g} s; its cast takes {cast:.2f} s of the main skill's time. Counted: only what your Energy "
           f"Shield can take in, i.e. what enemy hits and your own losses take off it (one every 4 s hands out "
           f"{most_gained:,.0f} a second, {kept[SACRIFICE_PACES[-1]]:,.0f} of it counts). {rows}. Row, uses in a row adding "
           f"up instead of restarting (UNVERIFIED): +{sacrifice_flows(1 / max(cast, 0.05), life, taken, back, rate_mod)[1]:,.0f} "
           "Energy Shield a second pressed nonstop")
    if best <= 0:
        return [], [{"label": f"{SELF_SACRIFICE}: not pressed*", "value": "0 a second", "entry": SELF_SACRIFICE_ENTRY,
                     "confidence": "MEDIUM", "basis": how + ". The build scores better without it (damage, game limits and "
                                                            "your floors): keep it for an emergency"}], {}
    play = (f"Press {SELF_SACRIFICE} every {1 / best:g} s (you can keep moving): +{kept[best]:,.0f} Energy Shield a second for "
            f"{lost:,.0f} Life a second; without it 0")
    return (mods_at(best),
            [{"label": f"{SELF_SACRIFICE}: one every {1 / best:g} s*", "value": f"+{kept[best]:,.0f} Energy Shield a second",
              "entry": SELF_SACRIFICE_ENTRY, "confidence": "MEDIUM (a use inside another's 4 s restarting it: LOW)",
              "basis": how, "play": play}], {SELF_SACRIFICE: (best, play)})


def self_sacrifice_income(build: Any, income: Any) -> None:
    """The chosen uses' Life lost a second into recovery's Income. The Energy Shield goes into the stats by itself
    (Build.added_stats, from build.self_sacrifice_in): objective.es_offered counts what the build can hold of it."""
    lost, gained = getattr(build, "self_sacrifice", None) or (0.0, 0.0)
    build.self_sacrifice_in = (lost, gained)
    if lost <= 0 and gained <= 0:
        return
    income.rates["LifeSacrificed"] -= lost
    income.parts.append(f"{SELF_SACRIFICE}: -{lost:,.1f} Life/s for up to {gained:,.1f} Energy Shield/s (what counts of it: "
                        "what your Energy Shield can take in)")


# --- U11: Arctic Tomb (Icetomb) --------------------------------------------------------------------------------------
# An UNDERCOUNT to 0: "While active, periodically grants stages of an icy barrier that gives you more Armour per stage. Being
# Hit by an Enemy while you have this buff consumes all stages to Trigger Arctic Force, releasing a burst of Cold ...". The
# game (the same in builds 27491293 and 27643583): arctic_tomb_armour_+%_final_per_stage 10 (+0.1 a quality point),
# arctic_tomb_maximum_number_of_stages 10, arctic_tomb_stages_gained_every_x_ms 1250 / 1070 / 870 at gem levels 1 / 10 / 20;
# Arctic Force (TriggeredArcticTombPlayer): 68-102 Cold a stage at level 20, 11% critical hit chance, 1.6 m with 50% more
# area a stage, 0.25 s cooldown, 100% chance when Hit. PoB maps neither the Armour nor the per-stage damage (the bridge maps
# the damage as the skill's base Cold damage: installArcticTombBurst).
# THE STAGES A HIT FINDS come from the boss's own hits: they reset the barrier, so the mean at a hit is the sum over
# k = 1..10 of exp(-k x the seconds a stage x the hits a second) for hits at random times; the row: hits like a clock. Landed
# and Blocked hits are Hits (RESEARCH48 R48-2, as Arctic Armour's); evaded ones aren't. The Armour at the faster of the
# boss's two paces (the lower reading), the bursts at the pace a benefit from hits is read at (bosses.benefit_skill_time).
# Caveats checked: level and quality (its own stats), evasion and Block (the hits that reach you), the main skill's distance
# (the burst's area from you must reach the boss), the build's Spell / Cold modifiers (PoB's hit); no Armour: 10% more of 0.
ARCTIC_TOMB, ARCTIC_FORCE = "Arctic Tomb", "Arctic Force"
ARCTIC_TOMB_ENTRY = "model-missing2-arctic-tomb"
TOMB_ARMOUR_STAT = "arctic_tomb_armour_+%_final_per_stage"
TOMB_STAGES_STAT = "arctic_tomb_maximum_number_of_stages"
TOMB_EVERY_STAT = "arctic_tomb_stages_gained_every_x_ms"
TOMB_ARMOUR, TOMB_STAGES, TOMB_EVERY = 10.0, 10, 0.87
TOMB_RADIUS, TOMB_AREA_A_STAGE, TOMB_COOLDOWN = 1.6, 0.5, 0.25


def tomb_stages(hits: float, every: float, most: int) -> tuple[float, float]:
    """(mean stages a hit finds for `hits` a second at random times, the same for hits like a clock); no hits: all."""
    if hits <= 0:
        return float(most), float(most)
    return (sum(math.exp(-k * every * hits) for k in range(1, int(most) + 1)),
            float(min(int(most), math.floor(1.0 / (hits * every) + 1e-9))))


def arctic_tomb(build: Any, seen: dict, metres: float, forbidden: Any = ()) -> tuple[list[dict], float, list[dict[str, Any]]]:
    """(mods, Arctic Force's added DPS, notes) for a worn Icetomb. `seen`: PoB's models.THORNS_FIELDS (with "_boss");
    `metres`: the boss's distance."""
    from builder import rules10
    from builder.search import boss_hits, bosses, models

    if not rules10.on() or ARCTIC_TOMB_ENTRY in forbidden or skill_spot(build, ARCTIC_TOMB) is None:
        return [], 0.0, []
    own = level_stats(build, ARCTIC_TOMB)
    per = _number(own.get(TOMB_ARMOUR_STAT)) or TOMB_ARMOUR
    most = int(_number(own.get(TOMB_STAGES_STAT)) or TOMB_STAGES)
    every = _number(own.get(TOMB_EVERY_STAT)) / 1000 or TOMB_EVERY
    reach_share = boss_hits.land_share(seen) + boss_hits.block_share(seen)
    slow = bosses.benefit_skill_time(seen)
    paces = [t for t in (slow, _number(seen.get("enemySkillTime"))) if t > 0]
    armour_hits = reach_share / min(paces) if paces else 0.0
    burst_hits = reach_share / slow if slow > 0 else 0.0
    stages, clock = tomb_stages(armour_hits, every, most)
    more = per * stages
    mods = [models.raw_mod("Armour", "MORE", more, tag=ARCTIC_TOMB_ENTRY)] if more > 0 else []
    # Arctic Force: one burst a hit that finds a stage, that many stages' damage
    dps, burst_how = 0.0, "no hit of the boss's reaches you: no burst"
    spot = skill_spot(build, ARCTIC_FORCE)
    if burst_hits > 0 and spot is None:
        burst_how = f"PoB lists no {ARCTIC_FORCE}: its burst not counted (lower)"
    elif burst_hits > 0:
        found = tomb_stages(burst_hits, every, most)[0]
        full = found / math.exp(-every * burst_hits)  # (the mean of the hits that find a stage)
        rate = min(burst_hits * math.exp(-every * burst_hits), 1.0 / TOMB_COOLDOWN)
        radius = TOMB_RADIUS * math.sqrt(1 + TOMB_AREA_A_STAGE * full)
        boss = bosses.hit_radius(seen)[0]
        sets = build.call("setRates", index=spot[0], active=spot[1]).get("sets") or []
        hit = max((_number(s.get("AverageDamage")) for s in sets), default=0.0)
        burst_how = (f"{ARCTIC_FORCE}: {rate:.2f} bursts a second of {full:.2f} stages x {hit:,.0f} damage each, {radius:.1f} m "
                     f"around you")
        if metres > radius + boss:
            burst_how += f": the boss stands {metres:.1f} m away, so 0 (it hits from up close)"
        else:
            dps = rate * full * hit
    return mods, dps, [{
        "label": f"{ARCTIC_TOMB}: {stages:.2f} stages when a hit comes*", "value": f"{more:.1f}% more Armour, +{dps:,.0f} DPS",
        "entry": ARCTIC_TOMB_ENTRY, "confidence": "MEDIUM (the stages from the boss's own hits)",
        "basis": (f"a stage every {every:g} s, at most {most}, each {per:g}% more Armour; {armour_hits:.2f} hits a second reach "
                  f"you (landed and Blocked) and each uses up every stage: {stages:.2f} on the mean at random times. Rows: "
                  f"hits like a clock {clock:g} stages; the first hit after {most * every:.1f} s of quiet {per * most:g}% more. "
                  + burst_how),
        "play": (f"Icetomb's barrier fills in {most * every:.1f} s: with it {more:.0f}% more Armour against this boss's hits "
                 f"({per * most:g}% on the first), without it 0")}]


# --- U14: Eclipse -----------------------------------------------------------------------------------------------------
# An UNDERCOUNT to 0: usage.py barred the gem ("active skill requires X glory 100": never) and the Ambush model said it has
# no published rate. The game (EclipsePlayer, the same in builds 27491293 and 27643583; poe2db's Eclipse page says the same):
# - active_skill_requires_X_glory 100, active_skill_generates_%_of_darkness_gained_as_glory 100: its Glory is the Darkness
#   you gain, so its rate is the build's own (stealth.ambush_model's Darkness a second: Conceal, "gain N Darkness when you
#   enter Stealth", Engulf in Darkness, Grim Bargain, Dark Fortune). No Darkness: never;
# - buff "eclipse": base_skills_count_as_used_from_stealth, ambushing_skills_count_as_consuming_maximum_darkness_instead,
#   shades_do_not_expire, eclipse_cannot_gain_glory; darkness_gained_+%_final -80: while it lasts EVERY Attack is an Ambush
#   at your maximum Darkness, your Shades stay, no Glory comes and 80% less Darkness;
# - darkness_loss_per_minute_from_eclipse: eclipse_base_darkness_drain_per_minute 552 / 498 / 438 at gem level 1 / 10 / 20
#   (9.2 / 8.3 / 7.3 a second) after 3 s, "increasing by 100% each time" each 1 s; it ends when the Darkness runs out: 30
#   Darkness at level 20 last 5.3 s;
# - cast 0.75 s; quality: 1.25% a point to retain 40% of the Glory.
# So the fight is a cycle: 100 Glory of Ambushes from Stealth, one cast, the seconds the Darkness lasts. It is pressed only
# where that beats the same time without it.
# Readings: Darkness gained while already at the maximum gives no Glory (RESEARCH117 A26, MEDIUM-LOW: the lower one); the
# drain starts at 3 s, not 4 (A27, the lower one); "increasing by 100% each time" doubles it (the lower one: x1, x2, x4, not
# x1, x2, x3; at 30 Darkness 5.28 s against 5.37 s).
# Caveats checked: maximum Darkness, "count as consuming N% increased amount of Darkness", Dark Torture, "increased Damage with
# Ambushing Skills", the Shade limit, damage and duration lines, Prospero's Due's extra Shades (all the Ambush model's own);
# Glory generation, "generate N Glory every 2 seconds", chance not to consume / retain Glory (models.glory_lines); gem level
# and quality (its own stats); cast speed (useRates' castRate); its Mana (press_charge: at its own uses). Not read here (0:
# lower): Glory when hit, on kill, for a Rare or Unique in your Presence; the lines paid by Darkness spent
# (stealth.darkness_spent_lines) while it is up.
ECLIPSE = "Eclipse"
ECLIPSE_ENTRY = "model-missing2-eclipse"
ECLIPSE_LABEL = "Eclipse: every Attack an Ambush at maximum Darkness while it lasts"
ECLIPSE_GLORY, ECLIPSE_CAST, ECLIPSE_GRACE, ECLIPSE_LESS = 100.0, 0.75, 3.0, 0.8
ECLIPSE_DRAIN_STAT, ECLIPSE_DRAIN = "eclipse_base_darkness_drain_per_minute", 552.0  # (level 1's: the fastest)
ECLIPSE_RETAIN_STAT = "chance_to_retain_40%_of_glory_on_use_%"
GLORY_FROM_DARKNESS = "active_skill_generates_%_of_darkness_gained_as_glory"


def eclipse_seconds(held: float, drain: float, gained: float = 0.0, most: float = 30.0,
                    grace: float = ECLIPSE_GRACE) -> float:
    """How long Eclipse lasts from `held` Darkness: nothing drains for `grace` seconds, then `drain` a second, doubling each
    second, against `gained` a second (at most `most` held), until none is left."""
    left = min(most, held + max(gained, 0.0) * grace)
    if held <= 0 or drain <= 0:
        return 0.0
    seconds, loss = grace, drain
    for _ in range(60):
        net = loss - max(gained, 0.0)
        if net > 0 and left <= net:
            return seconds + left / net
        left = min(most, left - net)
        seconds, loss = seconds + 1.0, loss * 2
    return seconds


def shades_kept(shades: float, made: float, limit: float, seconds: float) -> float:
    """The Shades standing on average over `seconds` in which none expires: `shades` at the start, `made` more a second."""
    room = max(limit - shades, 0.0)
    if made <= 0 or seconds <= 0 or room <= 0:
        return min(shades, limit) if room <= 0 else shades
    full = room / made  # (seconds until the limit)
    if full >= seconds:
        return shades + made * seconds / 2
    return limit - room * full / (2 * seconds)


def eclipse_cycle(held: float, gained: float, drain: float, cast: float, cost: float = ECLIPSE_GLORY, inc: float = 0.0,
                  flat: float = 0.0, most: float = 30.0) -> tuple[float, float, float, float]:
    """(share of the fight Eclipse is up, share its cast takes, its seconds, uses a second) with `gained` Darkness a second
    outside it, each a Glory (x `inc`% increased Glory generation, + `flat` Glory a second), `cost` Glory a use."""
    glory = max(gained, 0.0) * max(0.0, 1 + inc / 100) + max(flat, 0.0)
    seconds = eclipse_seconds(held, drain, max(gained, 0.0) * (1 - ECLIPSE_LESS), most)
    if glory <= 0 or seconds <= 0:
        return 0.0, 0.0, 0.0, 0.0
    every = max(cost, 0.0) / glory + cast + seconds
    return seconds / every, cast / every, seconds, 1 / every


def eclipse(build: Any, main: Any, group: dict[str, Any], texts: list[str], held: float, gained: float, most: float,
            average: float, each_at: Any, shades: float, made: float, limit: float, forbidden: Any = ()
            ) -> dict[str, Any] | None:
    """What the build's Eclipse (`group`) gives the main Attack, from stealth.ambush_model's own numbers: `held` Darkness
    an Ambush spends, `gained` a second, `average` damage a use without Eclipse, `each_at(shades)` a use's with it. {'share':
    the main skill's uses in Eclipse, 'up', 'lost' (its casts' time), 'uses', 'seconds', 'shades', 'each', 'mods',
    'notes'}; share 0 where it isn't
    worth its cast. None: switched off."""
    from builder.search import models, press_charge

    if ECLIPSE_ENTRY in forbidden:
        return None
    own = level_stats(build, ECLIPSE)
    drain = (_number(own.get(ECLIPSE_DRAIN_STAT)) or ECLIPSE_DRAIN) / 60
    row = next((r for r in build.call("useRates", indices=[group["index"]])["rates"] or [] if r.get("name") == ECLIPSE), {})
    cast = 1.0 / _number(row.get("castRate")) if _number(row.get("castRate")) > 0 else ECLIPSE_CAST
    lines = models.glory_lines(texts)
    retain = min(1.0, _number(lines.get("retain")) + _number(own.get(ECLIPSE_RETAIN_STAT)) / 100)
    cost = ECLIPSE_GLORY * (1 - _number(lines.get("not_consume"))) * (1 - 0.4 * retain)
    up, lost, seconds, uses = eclipse_cycle(held, gained, drain, cast, cost, _number(lines.get("inc")),
                                            _number(lines.get("flat")), most)
    out = {"share": 0.0, "up": 0.0, "uses": 0.0, "lost": 0.0, "seconds": seconds, "shades": shades, "each": 0.0,
           "mods": [], "notes": []}
    name = f"{ECLIPSE_LABEL}*"
    if uses <= 0:
        press_charge.note(build, ECLIPSE, 0.0, "no Darkness gained for its Glory", late=True)
        out["notes"] = [{"label": name, "value": 0, "entry": ECLIPSE_ENTRY, "confidence": "MEDIUM",
                         "basis": ("Eclipse needs 100 Glory, 1 for each Darkness you gain, and lasts until your Darkness runs "
                                   "out: this build gains none (no Conceal, Engulf in Darkness, Grim Bargain or Dark "
                                   "Fortune read), so it is never up: 0")}]
        return out
    standing = shades_kept(shades, made, limit, seconds)
    each = each_at(standing)
    share = min(1.0, up / (1 - lost)) if lost < 1 else 0.0
    total = (1 - share) * average + share * each
    numbers = (f"{gained:.2f} Darkness gained a second gives {ECLIPSE}'s {cost:.0f} Glory every "
               f"{1 / uses - seconds - cast:.0f} s; from {held:.3g} Darkness it lasts {seconds:.1f} s (3 s free, then "
               f"{drain:.1f} a second, doubling each second): up {up:.0%} of the fight. There every use of {main.name} is an "
               f"Ambush at {most:g} Darkness with {standing:.2g} Shade(s): x{each:.2f}, against x{average:.2f} on average "
               f"without it (each counts as consuming your maximum Darkness whatever you hold, so beside Rage too, which "
               f"takes the same space; the Rage Inner Rage and the Guard Cloak of Darkness would make of these Ambushes "
               f"isn't counted)")
    if total * (1 - lost) <= average + 1e-9:
        press_charge.note(build, ECLIPSE, 0.0, "it gives less than its cast takes", late=True)
        out["notes"] = [{"label": name, "value": 0, "entry": ECLIPSE_ENTRY, "confidence": "MEDIUM",
                         "basis": f"{numbers}: less than its {cast:.2f} s cast takes, so it isn't pressed: 0"}]
        return out
    press_charge.note(build, ECLIPSE, uses, "each time its Glory is full, by the Ambush model", late=True)
    gain = total * (1 - lost) / average - 1
    out.update({
        "share": share, "up": up, "lost": lost, "uses": uses, "shades": standing, "each": each,
        "mods": [{**models.line("1% more Attack and Cast Speed", -100 * lost, skill=main.name),
                  models.PLAYER_TIME_KEY: ECLIPSE, "tag": ECLIPSE_ENTRY}],
        "notes": [{"label": name, "value": round(gain, 3), "entry": ECLIPSE_ENTRY,
                   "confidence": "MEDIUM (that Darkness gained at the maximum gives no Glory: MEDIUM-LOW)",
                   "basis": (f"{numbers}. Its {cast:.2f} s cast takes {lost:.1%} of your time. {gain:+.1%} DPS on top of the "
                             f"Ambushes from Stealth"),
                   "play": (f"Press Eclipse whenever its Glory is full, with your Darkness built up (about every "
                            f"{1 / uses:.0f} s), then attack with {main.name} without a break until it ends: "
                            f"x{average:.2f} damage a use without it, x{total:.2f} on average with it")}]})
    return out


def eclipse_round(gems: Any, deadline: float) -> bool:
    """A search step: Eclipse added as a skill of its own where the build Ambushes with Darkness (stealth's
    build.ambush_hit), kept if the build scores higher and its button fits the cap (as gems.roar_round adds Ferocious
    Roar). True if it was kept."""
    from builder import clock, rules10
    from builder.search.gems import GEM_QUALITY, gem_group_limit
    from builder.search.state import EPSILON

    build = getattr(gems, "build", None)
    hit = getattr(build, "ambush_hit", None)
    if (not rules10.on() or not isinstance(hit, dict) or _number(hit.get("darkness")) <= 0 or clock.now() > deadline
            or build.main_group() is None):
        return False
    groups = build.groups()
    if any(g["name"] == ECLIPSE for grp in groups for g in grp["gems"]):
        return False
    if len([g for g in groups if not g["fromItem"]]) >= gem_group_limit(build):
        return False
    level = gems.usable_level(ECLIPSE)
    if level is None or not gems._offered(ECLIPSE, gems.budget_left(), gems.usage_stats()):
        gems.left_out[ECLIPSE] = ("not usable: not affordable, its attributes aren't met, or no weapon for it (it needs a Martial "
                                  "Weapon or empty hands)")
        return False
    before = build.score
    place = {"gems": [{"name": ECLIPSE, "level": level, "quality": GEM_QUALITY}], "label": "auto: Eclipse"}
    score = gems.trial_mark(place, gems.ctx.request.max_buttons)
    if score is None or score <= before + EPSILON:
        gems.left_out[ECLIPSE] = ("tried: its button doesn't fit the cap" if score is None
                                  else "tried: no gain (its Glory comes too slowly for the cast it takes)")
        return False
    build.set_group(gems=place["gems"], label=place["label"])
    if gems.resolve is not None:
        gems.resolve()
    gems.left_out.pop(ECLIPSE, None)
    return build.score > before + EPSILON
