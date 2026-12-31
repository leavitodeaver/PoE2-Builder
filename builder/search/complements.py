"""(SYNERGY1; THE USER, 2 Dec 2026 ~19:50: "once a "main skill" is chosen ... look for other skills that can be used to
complement that main skill") Which skills could SET UP the main skill: the STATES the main skill's group reads or consumes
(Primed for Stun, Frozen, Fully Broken Armour, Shocked, ...), read from the game data, and which candidate skills BUILD
each state, read from the same data. A RELEVANCE filter only: it never scores anything. The search's complement step
(inner.Search.complement_candidates) reads the relevant candidates through OUR models (the whole build settled with the
candidate pressed) and trials the best for real; a candidate this table misses can still be found by the own-damage
ranking beside it (SEARCH56's side presses), so a gap here costs search reach, never a dropped mechanic.

Sources, all game data (never popularity):
- each gem's granted effect stat ids, every stat set (GrantedEffects -> GrantedEffectStatSets: Implicit / Constant stats,
  and the first GrantedEffectStatSetsPerLevel row's AdditionalStats / FloatStats), from the newest extracted game tables
  (data/game-*/tables; none in the checkout: the gem's skill types and description only, said in its rows);
- the gem's skill types and description (PoB's gems.json, ctx.gems);
- the build's own lines (sourceLines: passives, items, ...) for the main's reads: a tree line "more Damage against
  Heavy Stunned enemies" is a read whichever group carries it.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from builder.search.models import HAZARD_SKILLS  # (SEARCH72: the Hazard state's builders)
from builder.search.models import SACRIFICE  # (SYNERGY8: a corpse maker by name, models.corpse_supply's)

# A builder whose stats name the state outright counts EXPLICIT; one that builds it as any hit of its kind does (every
# damaging hit builds Heavy Stun but Cold, a Cold hit builds Freeze, ...) counts GENERIC. Weights only order candidates
# before OUR models read them (inner.COMPLEMENT_RANK), never a score.
EXPLICIT, GENERIC = 2, 1


@dataclass(frozen=True)
class State:
    """One state a main skill can read, and how a candidate builds it. Patterns are regexes (case-insensitive)."""
    name: str
    read_stats: str = ""  # over the main group's stat ids (active and supports)
    read_types: frozenset = frozenset()  # the main group's skill types
    read_text: str = ""  # over the main group's descriptions and the build's lines
    build_stats: str = ""  # over a candidate's stat ids
    build_types: frozenset = frozenset()  # a candidate's skill types that build it outright
    build_names: frozenset = frozenset()  # (SEARCH72) candidates that build it outright, by gem name (a model's own list)
    generic_types: frozenset = frozenset()  # a candidate's skill types that build it as any hit of the kind (GENERIC)
    generic_hits: bool = False  # any damaging Attack / Spell hit builds it (GENERIC; Heavy Stun)
    not_stats: str = ""  # a candidate stat that says it can't build it (cannot_break_armour, never_freeze, ...)
    fill: str = ""  # where the build's current share of it is published (filled(): a full state needs no builder)
    note: str = ""


# (checked for the table: every player gem's stat ids holding each state's keywords, game 26650308, all stat sets:
# scratch/SYNERGY1/map/stat_users.json and families.txt; the readers each state's models use are in the SYNERGY1 report's
# MAP table. A state missing here is a search-reach gap, never a dropped mechanic: the own-damage ranking still offers
# every skill)
STATES: tuple[State, ...] = (
    State("Heavy Stun", read_stats=r"crushing_blow|heavy_stun(?!_decay)|against_heavy_stunned|stunned_(?:enem|target)|on_stunned\b",
          read_text=r"heavy stun|primed for stun|\bstunned (?:enem|target)|crushing blow",
          build_stats=r"stun_multiplier|stun_damage", generic_hits=True,
          not_stats=r"cannot_cause_stun(?!_but_allow_stun_buildup)|crushing_blow",
          fill="HeavyStunned", note="every damaging hit builds the Heavy Stun bar but Cold (models.stun_uncold). A Crushing "
          "Blow SPENDS the Primed state (it Heavy Stuns a boss already Primed: Seismic Cry, Boneshatter, Syzygy, ...): a "
          "reader, never a builder (probe POE2T11110: Syzygy on a Leap Slam primer beside Boneshatter, score 7.54 -> 6.96)"),
    State("Freeze", read_stats=r"frozen|consume_enemy_freeze|has_freeze_cull|_on_freeze|per_freeze|freeze_consumed",
          read_text=r"\bfrozen\b|primed for freeze|consumes? (?:a |the )?freeze",
          build_stats=r"freeze_multiplier|can_freeze|freeze_duration|freezing_mark", generic_types=frozenset({"Cold"}),
          not_stats=r"never_freeze", fill="Frozen"),
    State("Chill", read_stats=r"chilled|chill_consumed|consume.*chill", read_text=r"\bchilled\b",
          build_stats=r"chill_effect|chill_as_though|chilled_ground", generic_types=frozenset({"Cold"}),
          not_stats=r"never_freeze_or_chill|cannot_chill"),
    State("Shock", read_stats=r"shocked|consume_enemy_shock|consumed_a_shock|from_shock|_on_shock|consuming_shock",
          read_text=r"\bshocked\b", build_stats=r"shock_chance|chance_to_shock|shocked_ground|can_shock|shock_effect",
          generic_types=frozenset({"Lightning"}), not_stats=r"never_shock|never_freeze_shock_ignite", fill="Shocked"),
    State("Ignite", read_stats=r"ignited|vs_burning|consume_ignite|consuming_aggravated_ignite|_on_ignite|per_ignite",
          read_text=r"\bignited\b|\bburning (?:enem|target)", build_stats=r"ignite_chance|chance_to_ignite|can_ignite|burning_ground",
          generic_types=frozenset({"Fire"}), not_stats=r"never_ignite|never_freeze_shock_ignite", fill="Ignited"),
    State("Electrocute", read_stats=r"electrocuted|freeze_or_electrocute", read_text=r"\belectrocuted\b",
          build_stats=r"can_electrocute|electrocutes_as_though|electrocute_multiplier"),
    State("Pin", read_stats=r"pinned|on_pin\b|when_pinning", read_text=r"\bpinned\b", build_stats=r"can_pin|pin_buildup",
          not_stats=r"cannot_pin", fill="Pinned"),
    State("Daze", read_stats=r"dazed", read_text=r"\bdazed\b", build_stats=r"chance_to_daze|daze_on",
          not_stats=r"cannot_daze"),
    State("Armour Break",
          read_stats=r"fully_broken_armour|consume_armour_break|armour_broken|fully_armour_break|broken_armour_consume",
          read_types=frozenset({"ConsumesFullyBrokenArmour"}), read_text=r"broken armour|armour broken|fully broken",
          build_stats=r"apply_x_armour_break|dealt_as_armour_break|taken_as_armour_break|sunder_armor_break|"
                      r"armour_break_amount|armour_break_for_%",
          not_stats=r"cannot_break_armour", fill="full_break_up"),
    State("Poison", read_stats=r"poisoned|vs_poisoned|per_poison_stack|stored_poison|poison_consumed|active_poison",
          read_text=r"\bpoisoned\b", build_stats=r"chance_to_poison|poison_on_hit|poisons_without_hit",
          not_stats=r"cannot_poison"),
    State("Bleed", read_stats=r"bleeding_(?:enem|target)|vs_bleeding|consume_bleed|blood_loss", read_text=r"\bbleeding (?:enem|target)",
          build_stats=r"chance_to_inflict_bleeding|bleed_on_hit|aggravate_bleeding", not_stats=r"cannot_cause_bleeding"),
    State("Blind", read_stats=r"blinded", read_text=r"\bblinded\b", build_stats=r"chance_to_blind|blind_on_hit",
          not_stats=r"cannot_inflict_blind"),
    State("Exposure", read_stats=r"exposure(?!_for)", read_text=r"\bexposure\b",
          build_stats=r"exposure_on_hit|inflict_exposure|exposure_magnitude|oil_exposure|exposure_compounding"),
    State("Withered", read_stats=r"withered_(?:enem|target)|per_wither", read_text=r"\bwithered\b",
          build_stats=r"wither_on_hit|withered_base_duration|withered_on_hit|withering_presence"),
    State("Impale", read_stats=r"impaled|(?:consume|extract)_impale", read_text=r"\bimpaled?\b",
          build_stats=r"impale_on_hit|impale_chance|can_impale", not_stats=r"cannot_impale"),
    # (SYNERGY8, probe POE2T20404, bt7: Sacrifice, "your Undead Reviving Minions can be used in place of Corpses by your
    # skills" (its 1.0 description; its stats are base_deal_no_damage and a reservation line only, game 27335028), took
    # a Raise Zombie main from 1.27 to 21.0 Full DPS: a corpse maker by name, as models.corpse_supply counts it)
    State("Corpse", read_stats=r"corpse", read_text=r"\bcorpses?\b", build_stats=r"create_corpse|corpse_on|corpses_created",
          build_names=frozenset({SACRIFICE}),
          note="corpses come from kills and from skills that make them; the models' supply: models.corpse_model"),
    # (SYNERGY8, 12 Dec; 1.0's Decay, KeywordPopups / MECH147's models.decay_on_target) Readers: Soul Extraction and
    # Soulrend (base_chaos_damage_to_deal_per_minute_if_target_has_decay, base_decay_to_consume_per_minute), Herald of
    # Chayula (skill_deal_X_chaos_damage_per_decay_consumed). Makers: Contagion, Essence Drain, Profane Ritual and the
    # Decaying Hex support's trigger (base_decay_to_inflict_per_minute / inflict_decay_as_dot_child_buff /
    # curse_triggers_decaying_hex), Herald of Chayula's grant to your other attacks
    # (skill_grants_apply_X_decay_on_hit_with_non_herald_attacks: "Non-Herald Attack Hits inflict {0} Decay", so it needs
    # an attack in the build). Herald's cannot_inflict_decay is its EXPLOSION's: it sits in the HeraldOfChayulaExplosion
    # Player stat set, not the buff's, with "Cannot inflict Decay" in skill_stat_descriptions and no_description in
    # herald_of_chayula_active.csd (the explosion's file): no not_stats. (checked: game 27335028 GrantedEffectStatSets and
    # statdescriptions herald_of_chayula.csd / herald_of_chayula_active.csd / skill_stat_descriptions.csd) Raise Zombie's zombie_base_decay_rate is the Zombie's life span, not the debuff:
    # left out by the read pattern. (checked: every 1.0 Stats id holding 'decay' and its GrantedEffects / Mods
    # carriers, game 27335028; second source: the 1.0 PoB gem descriptions, data/pob-bb52d6b368-d10-0d0dc27a)
    State("Decay", read_stats=r"if_target_has_decay|decay_to_consume|per_decay_consumed",
          read_text=r"\bremoves? decay\b|\bconsumes? decay\b|\bif (?:the )?target has decay\b",
          build_stats=r"decay_to_inflict|inflict_decay_as|apply_x_decay_on_hit|curse_triggers_decaying_hex",
          note="1.0's Decay debuff; the models' supply: models.decay_on_target (MECH147)"),
    # (SYNERGY8, 12 Dec; the manager 11 Dec 08:30, BUILDTEST7 F8a: a Raise Zombie main delivered at 1.3 DPS, no Power
    # Charge and no corpse on a lone boss) ONE state per charge kind: a main that consumes Power Charges is fed by a
    # Power Charge maker, never by an Endurance or Frenzy one (the single "Charges" state offered Boneshatter's Endurance
    # Charges and Cull The Weak's Frenzy Charges to Raise Zombie). And a stat that FORBIDS gaining charges
    # (cannot_gain_power_charges_during_skill: Flicker Strike, Hollow Form, Oil Barrage, game 27335028) built "Charges"
    # through gain_\w*_power_charge: not_stats now. (Rend, the one gem typed ConsumesCharges without a kind, names the
    # kind in its text: "Consumes a Power Charge".)
    *(State(f"{kind.title()} Charges",
            read_stats=rf"{kind}_charges?_consumed|requires_x_{kind}|per_{kind}_charge|consume_x_{kind}",
            read_types=frozenset({f"SkillConsumes{kind.title()}ChargesOnUse"}),
            read_text=rf"consumes? (?:an? |all |\w+ )?{kind} charges?",
            build_stats=rf"gain_?\w*_{kind}_charge|grant_x_{kind}_charges|{kind}_charge_on",
            not_stats=rf"cannot_gain_\w*{kind}_charge")
      for kind in ("power", "frenzy", "endurance")),
    State("Infusion", read_stats=r"consumes_a_\w+_infusion|from_infusion", read_text=r"\binfusions?\b",
          build_stats=r"spawn_\w*infusion", build_types=frozenset({"GeneratesInfusion"})),
    State("Remnant", read_stats=r"remnant", read_text=r"\bremnants?\b", build_stats=r"spawn_remnant|create_\w*remnant",
          build_types=frozenset({"GeneratesRemnants"})),
    State("Glory", read_types=frozenset({"HasUsageCondition"}), read_text=r"\bglory\b", build_stats=r"glory_per|generates_glory"),
    State("Ground", read_stats=r"ground_effect_type|while_on_\w*ground|standing_on", read_text=r"\b(?:jagged|shocked|chilled|"
          r"ignited|burning|consecrated|cursed) ground\b",
          build_stats=r"create_\w*ground|creates_\w*ground|_ground_on_|can_create_jagged_ground",
          build_types=frozenset({"CreatesGroundEffect"}), not_stats=r"cannot_create_jagged_ground"),
    # (SEARCH72; MECHD32's routed question via the manager 10 Dec 01:55: would the gem rounds ADD a side Hazard skill only
    # to feed Escalating Mayhem?) Escalating Mayhem, "10% increased Damage for each Hazard triggered Recently, up to 50%"
    # (the notable hazards3; models.escalating_mayhem_model counts each pressed hazard skill's uses), is a line of the
    # build, read here by its text, so a Hazard skill is ranked as a feeder by the main's gain (memory
    # skill-synergy-complements). Builders: the models' own HAZARD_SKILLS (MECHB31's check: is_hazard or
    # curse_zones_are_hazards, GrantedEffectStatSets -> ActiveSkills), the same two stat ids, and PoB's Hazard type.
    # (Trail of Caltrops (Persistent) and the Caltrops support aren't the complement pool's kinds: this table doesn't
    # rank them; whether their Caltrops count as Hazards here is the model's HAZARD_SKILLS "Caltrops" row)
    State("Hazard", read_stats=r"per_recently_triggered_hazard", read_text=r"for each hazard triggered|hazards? triggered recently",
          build_stats=r"^is_hazard$|curse_zones_are_hazards", build_types=frozenset({"Hazard"}),
          build_names=frozenset(HAZARD_SKILLS)),  # (AUDIT71's nit: the model's own tuple, never a hand copy)
    State("Fissure", read_text=r"\bfissures?\b", build_types=frozenset({"CreatesFissure"})),
    # (GEMR24, row 2: the two-skill feeder chain Parry + Engage for Eviscerate) the builder pattern was any "parry" id, so
    # Engage / Disengage / Frenzied Riposte (consume_parry_debuff_on_hit_to_gain_X_frenzy_charges) and the monsters'
    # base_cannot_be_parried counted as MAKING Parried, and the chain step saw nothing open for Engage. The makers carry
    # base_skill_applies_parry (Parry, Arcane Parry's explosion, Refutation, Perfect Draw, Redirection) or arcane_parry
    # (Arcane Parry); base_cannot_apply_parried (Engage, Disengage, Fangs of Frost, Bloodied Blade, Frenzied Riposte)
    # can't (checked: every 1.0 overlay Skills/*.lua stat id holding 'parr', game-27434897: 29 skills; the rest read it:
    # consume_* / *_vs_parried / *_on_consuming_parried / parried_magnitude / parry_duration / armour break on applying)
    State("Parried", read_stats=r"parry_debuff|parried", read_text=r"\bparried\b",
          build_stats=r"^base_skill_applies_parry$|^arcane_parry$", not_stats=r"cannot_apply_parried"),
    # (SYNERGY6, GENERIC_READS) two debuffs that raise any main's damage by definition (KeywordPopups, game 26650308):
    # Intimidate "inflicts 10% increased damage taken and 10% reduced damage dealt"; Critical Weakness "causes hits
    # against affected targets to have +0.5% to Critical Hit Chance, and can stack up to 20 times". Builders: the player
    # stat ids holding the keyword (Stats.json: 43 'intimidat', 6 'critical_weakness'; the stun-duration line on an
    # Intimidated enemy reads it, never builds it)
    State("Intimidate", read_stats=r"intimidated_(?:enem|target)|vs_intimidated|you_intimidate_have", read_text=r"\bintimidated\b",
          build_stats=r"intimidat(?!e_have_stun)"),
    State("Critical Weakness", read_stats=r"per_critical_weakness|vs_critical_weakness",
          read_text=r"\bcritical weakness\b", build_stats=r"critical_weakness"),
    # (SYNERGY6, TYPE_READS) "Warcries are skills which count enemy Power within their area and Empower your subsequent
    # Melee Attacks"; "Empowered Skills do not have any inherent bonuses, but a number of stats and modifiers specifically
    # apply to Empowered Skills" (KeywordPopups, game 26650308): the bonus is on the builder (Infernal Cry, the Empower
    # support's lines, ...); a main reads it by its own lines or, as a melee attack, by TYPE_READS
    State("Empowered", read_stats=r"when_empowered|if_empowered|support_empowered|combined_empowered",
          read_text=r"\bempowered (?:attacks?|skills?)\b", build_types=frozenset({"Warcry"}),
          build_stats=r"empowers_next_x|empowers_per_strike|empower_barrage",
          not_stats=r"cannot_be_empowered_by_warcries"),
    # (GEMR22; GEMR21's open check: the search never offered a Detonator beside Calculated Traps, whose traps go off ONLY
    # when a Detonator goes off: r10_gemr1.calculated_traps_for reads x0 without one) A main that waits for a DETONATOR:
    # Calculated Traps (support_planned_trap_cannot_be_triggered_by_enemies, hazard_can_be_detonated_by_detonator_skills:
    # "allow them to be Detonated by Detonators"), Planned Fuse (grenade_only_detonate_from_detonators: its grenades burst
    # only when a Detonator sets them off, r10_gem12.planned_fuse_for) and Stormblast Bolts' explosion
    # (active_skill_damage_+%_final_if_detonated_by_detonator). Builders: PoB's Detonator skill type (KeywordPopups
    # Detonator; 1.0 overlay gems: Detonate, Detonate Dead, Detonate Minion, Detonating Arrow, Explosive Grenade, Explosive
    # Spear, Flame Breath, Rolling Magma, Thunderous Leap, and the Persistent Black Powder Blitz / Skeletal Arsonist).
    # (checked: game 27464856, all 71 Stats ids holding "detonat" + planned_trap, and their GrantedEffectStatSets carriers,
    # scratch/gemr22/carriers.py: these four stats on SupportCalculatedTrapsPlayer, SupportPlannedFusePlayer and
    # StormblastBoltsExplosionPlayer are the "waits for a Detonator" ones; grenades_can_be_detonated_by_detonators /
    # non_persistent_area_fire_skills_are_detonators are Leave No Trace's (infiltrator.py) and sit on no gem set.) Not listed: DETONATED_SETS mains whose stats don't name it (Storm Lance,
    # Rapid Assault): their Detonation reads come from models.DETONATED_SETS, a reach gap only, never a dropped mechanic.
    State("Detonation",
          read_stats=r"planned_trap_cannot_be_triggered|hazard_can_be_detonated|if_detonated_by_detonator|"
                     r"grenade_only_detonate_from_detonators",
          read_text=r"\bdetonated by detonators?\b", build_types=frozenset({"Detonator"}),
          note="a Detonator use sets the waiting traps / bolts off (r10_gemr1.calculated_traps_for, models.DETONATED_SETS)"),
)


def _joined(names: tuple[str, ...], attr: str, *more: str) -> str:
    """(SYNERGY8) One regex: the `attr` patterns of the STATES named, plus `more`."""
    return "|".join(f"(?:{p})" for p in [getattr(s, attr) for s in STATES if s.name in names] + list(more) if p)


# (SYNERGY8, 11 Dec) Two states a main reads as a SUM of other states, so their builders are every builder of the parts.
# Found by scanning every player gem's stat ids and descriptions (data/pob-bb52d6b368 gems.json, game 26650308 stat sets)
# for conditions no read pattern above covered: scratch/synergy8/tools/scan_reads.py.
# - Immobilised (KeywordPopups 'Immobilised', game 26650308: "A target is immobilised if it cannot move, for example due
#   to being Frozen, Pinned, Heavy Stunned, or Electrocuted"). Readers: active_skill_damage_+%_final_vs_immobilised_enemies,
#   melee_damage_ / damage_ / critical_strike_chance_+%_vs_immobilised_enemies (Pin II: "Can no longer be obtained" in 1.0,
#   1.0.0 line 1300), the Tactician's Siege Ballista aura (tactician_artillery_ballista_aura_damage_+%_final_vs_immobilised_
#   enemies), the culling threshold vs Immobilised. Builders: those of Freeze / Pin / Heavy Stun / Electrocute and the
#   "immobilisation multiplier" (Immobilisation buildup) stats. models.immobilised_share prices it.
# - Elemental Ailments (KeywordPopups 'ElementalAilments': "Ignite, Chill, Freeze, Shock, and Electrocute"). Readers: per
#   elemental ailment on the target (Elemental Armament III / Elemental Assault; Azmerian Swarms' per DIFFERENT ailment;
#   damage_+%_per_enemy_elemental_ailment). 1.0.0 line 1233: Elemental Armament III becomes Elemental Conflux, whose
#   Supported Skills "Cannot inflict Elemental Ailments" yet "Deal 5% more Attack Damage for each Elemental Ailment on
#   Enemies they Hit": the main can only read them from OTHER skills, a complement's textbook case.
#   (assumptions.py's Elemental Armament reader counts the ailments on the boss from every source.)
STATES = STATES + (
    State("Immobilised", read_stats=r"immobilised_(?:enem|target)|vs_immobilised", read_text=r"\bimmobilised (?:enem|target)",
          build_stats=_joined(("Freeze", "Pin", "Electrocute", "Heavy Stun"), "build_stats",
                              r"immobilisation_multiplier|immobilisation_buildup"),
          generic_types=frozenset({"Cold"}), generic_hits=True,
          not_stats=r"cannot_immobilise_enemies|cannot_cause_stun(?!_but_allow_stun_buildup)",
          note="Frozen, Pinned, Heavy Stunned or Electrocuted (KeywordPopups); any damaging hit fills the Heavy Stun bar "
               "(GENERIC), a Cold one the Freeze bar"),
    State("Elemental Ailments",
          read_stats=r"per_(?:different_)?elemental_ailment|per_enemy_elemental_ailment|elemental_ailment_on_target",
          read_text=r"\b(?:for )?each (?:different )?elemental ailment on\b|elemental ailments? on (?:the )?(?:enem|target)",
          build_stats=_joined(("Ignite", "Chill", "Freeze", "Shock", "Electrocute"), "build_stats"),
          generic_types=frozenset({"Fire", "Cold", "Lightning"}),
          not_stats=r"cannot_inflict_elemental_ailments|never_freeze_shock_ignite",
          note="Ignite, Chill, Freeze, Shock, Electrocute (KeywordPopups); 1.0's Elemental Conflux can't inflict them itself"),
)
STATE_NAMES = tuple(s.name for s in STATES)
FULL_FILL = 0.995  # (conditions.FULL_UPTIME: from 99.5% simply on: a builder adds nothing to a full state)
GAME_TABLES = ("GrantedEffects", "GrantedEffectStatSets", "GrantedEffectStatSetsPerLevel", "Stats")


@lru_cache(maxsize=1)
def _tables() -> dict | None:
    """The live game build's tables (builder/live_build.py; None: none here, the gems' types and descriptions only)."""
    from builder import live_build

    folder = live_build.game_dir(Path(__file__).resolve().parents[2] / "data", *GAME_TABLES)
    if folder is None:
        return None
    return {name: json.loads((folder / "tables" / f"{name}.json").read_text(encoding="utf8")) for name in GAME_TABLES}


@lru_cache(maxsize=1)
def _effect_index() -> dict[str, list[int]]:
    """granted effect id -> its stat set row indices (StatSet first, then AdditionalStatSets)."""
    tables = _tables()
    if tables is None:
        return {}
    out = {}
    for row in tables["GrantedEffects"]:
        sets = [row.get("StatSet"), *(row.get("AdditionalStatSets") or [])]
        out[row["Id"]] = [s for s in sets if isinstance(s, int)]
    return out


@lru_cache(maxsize=1)
def _first_level_rows() -> dict[int, dict]:
    """stat set index -> its first GrantedEffectStatSetsPerLevel row (the per-level stat ids are the same at every level)."""
    tables = _tables()
    out: dict[int, dict] = {}
    for row in tables["GrantedEffectStatSetsPerLevel"] if tables else ():
        out.setdefault(row.get("StatSet"), row)
    return out


@lru_cache(maxsize=4096)
def effect_stat_ids(effect_id: str | None) -> frozenset[str]:
    """Every stat id of a granted effect, all its stat sets: Implicit / Constant stats and the per-level AdditionalStats
    / FloatStats ids (frozenset() when the tables or the effect are missing)."""
    tables = _tables()
    if tables is None or not effect_id:
        return frozenset()
    stats, sets = tables["Stats"], tables["GrantedEffectStatSets"]
    ids: set[str] = set()
    per = _first_level_rows()
    for index in _effect_index().get(effect_id, ()):
        if not 0 <= index < len(sets):
            continue
        for column in ("ImplicitStats", "ConstantStats"):
            ids.update(stats[i]["Id"] for i in sets[index].get(column) or () if isinstance(i, int) and i < len(stats))
        level = per.get(index) or {}
        for column in ("AdditionalStats", "FloatStats"):
            ids.update(stats[i]["Id"] for i in level.get(column) or () if isinstance(i, int) and i < len(stats))
    return frozenset(ids)


def gem_profile(gem: dict) -> tuple[frozenset[str], frozenset[str], str]:
    """(stat ids, skill types, description) of one gems.json gem."""
    return (effect_stat_ids(gem.get("grantedEffectId")), frozenset(gem.get("skillTypes") or ()),
            str(gem.get("description") or ""))


def _match(pattern: str, words) -> list[str]:
    if not pattern:
        return []
    rx = re.compile(pattern, re.I)
    return [w for w in words if rx.search(w)]


def main_reads(gems: list[dict], texts: list[str] = ()) -> dict[str, str]:
    """{state: why} the main skill's group reads or consumes: its gems' (active and supports) stat ids, skill types and
    descriptions, and the build's own lines (`texts`)."""
    out: dict[str, str] = {}
    for state in STATES:
        why = []
        for gem in gems:
            ids, types, text = gem_profile(gem)
            hits = _match(state.read_stats, ids) + sorted(state.read_types & types) + (
                [f"its description"] if state.read_text and re.search(state.read_text, text, re.I) else [])
            if hits:
                why.append(f"{gem.get('name')}: {', '.join(hits[:3])}")
        lines = _match(state.read_text, texts)
        if lines:
            why.append(f"the build's line '{lines[0]}'" + (f" (+{len(lines) - 1} more)" if len(lines) > 1 else ""))
        if why:
            out[state.name] = "; ".join(why)
    return out


def cold_only(types: frozenset) -> bool:
    """A Cold spell with no other damage type in its skill types (Cold hits build no Heavy Stun: models.stun_uncold). An
    Attack's weapon damage may be anything, so an Attack is never cold-only here."""
    return "Cold" in types and not types & {"Fire", "Lightning", "Physical", "Chaos", "Attack"}


def builds(gem: dict, states: list[str] | set[str]) -> dict[str, tuple[int, str]]:
    """{state: (weight, why)} of the `states` this candidate gem builds (EXPLICIT: its stats or types name it; GENERIC:
    any hit of its kind builds it). A candidate whose stats say it can't build the state (not_stats) gets nothing."""
    ids, types, _ = gem_profile(gem)
    out: dict[str, tuple[int, str]] = {}
    damaging = bool({"Attack", "Spell", "Damage"} & types) and "base_deal_no_damage" not in ids
    for state in STATES:
        if state.name not in states or _match(state.not_stats, ids):
            continue
        hits = (_match(state.build_stats, ids) + sorted(state.build_types & types)
                + (["named: " + gem["name"]] if gem.get("name") in state.build_names else []))
        if hits:
            out[state.name] = (EXPLICIT, ", ".join(sorted(hits)[:3]))
        elif damaging and (state.generic_types & types):
            out[state.name] = (GENERIC, f"its {'/'.join(sorted(state.generic_types & types))} hits")
        elif damaging and state.generic_hits and not cold_only(types):
            out[state.name] = (GENERIC, "its hits")
    return out


def filled(build) -> dict[str, float]:
    """{state: the share of the fight the build already holds it} from what the condition resolver publishes on the
    build (build.ailment_uptimes, build.enemy_shares, build.full_break_up); a state not published isn't listed (unknown:
    treated as not full)."""
    out: dict[str, float] = {}
    published = {**(getattr(build, "enemy_shares", None) or {}), **(getattr(build, "ailment_uptimes", None) or {})}
    broken = getattr(build, "full_break_up", None)
    if isinstance(broken, tuple) and broken:
        published["full_break_up"] = broken[0]
    for state in STATES:
        if state.fill and state.fill in published:
            try:
                out[state.name] = float(published[state.fill] or 0.0)
            except (TypeError, ValueError):
                continue
    return out


@dataclass
class Relevance:
    name: str
    score: int
    states: dict[str, tuple[int, str]] = field(default_factory=dict)


def relevance(candidates: dict[str, dict], reads: dict[str, str], full: dict[str, float] | None = None) -> list[Relevance]:
    """The candidates that build at least one of the main's open states (`reads` minus those `full` holds at FULL_FILL),
    each with its summed weight, highest first (ties: by name; the caller orders ties by its own second key)."""
    open_states = {s for s in reads if (full or {}).get(s, 0.0) < FULL_FILL}
    out = []
    for name, gem in candidates.items():
        got = builds(gem, open_states)
        if got:
            out.append(Relevance(name, sum(w for w, _ in got.values()), got))
    return sorted(out, key=lambda r: (-r.score, r.name))


def model_order(relevant: list[Relevance], own: dict[str, float], core: set[str], limit: int) -> list[Relevance]:
    """(SYNERGY1, probe POE2T11108) Which relevant candidates our models read, in order: the slots shared ROUND-ROBIN over
    the open states, so no state goes unread because other candidates build two states each (on the stripped
    Boneshatter build, Ball Lightning's generic Heavy Stun + explicit Shock outweighed Leap Slam's explicit Heavy Stun, and
    the six slots went to Shock / Exposure builders). States the main group's own gems read (`core`) take their turn
    first, then those read only from the build's lines; within a state, EXPLICIT builders first, then the bigger own
    what-if Full DPS (`own`: a bigger hit fills a bar faster), then by name. A candidate is read once."""
    per_state: dict[str, list[Relevance]] = {}
    for rel in relevant:
        for state in rel.states:
            per_state.setdefault(state, []).append(rel)
    for state, rels in per_state.items():
        rels.sort(key=lambda r: (-r.states[state][0], -own.get(r.name, 0.0), r.name))
    states = sorted(per_state, key=lambda s: (s not in core, STATE_NAMES.index(s) if s in STATE_NAMES else 99))
    out: list[Relevance] = []
    seen: set[str] = set()
    depth = 0
    while len(out) < limit and any(depth < len(per_state[s]) for s in states):
        for state in states:
            rels = per_state[state]
            while depth < len(rels) and rels[depth].name in seen:
                rels.pop(depth)
            if depth < len(rels) and len(out) < limit:
                out.append(rels[depth])
                seen.add(rels[depth].name)
        depth += 1
    return out


# (SYNERGY2; THE USER, 2 Dec ~20:10: "I think the utility shouldn't pigeonhole itself into thinking the "main" skill has to
# be the highest damage source. say 'armour breaker' is chosen as the primary skill ... a side skill can be used to consume
# fully broken armour and do a ton more damage") PHASE 2, the reverse direction: the states the main skill's group BUILDS
# (builds() on each of its gems), and the candidates whose own gem READS or CONSUMES one of them (main_reads() on the
# candidate alone): a PAYOFF beside a SETUP main. Ordering only, as above; OUR models score each pair (the setup's buildup
# on the boss from the boss's thresholds and the build's stats, the payoff's presses from the player-time ledger, a
# consume that the models end and re-time: Freeze (conditions.CONSUME_STATS, side_consumed), Primed for Stun (a Crushing
# Blow: Conditions._primed_stun -> models.primed_refill; a Heavy Stun restarts the bar), Fully Broken Armour for
# Battershout / Runeforged Blades (_battershout_cycle)).
# A consume the models do NOT end (the state read as up for its whole duration while the payoff spends it on its first
# hit): an OVERCOUNT of the payoff, so the payoff ranking never KEEPS a pair resting on one (the row says why). Checked
# 3 Dec (SYNERGY2): every Stats.json id (game 26650308) holding "consum" with armour / broken / break (19 ids) and their
# carriers in GrantedEffectStatSets, Mods and PassiveSkills (Mods / PassiveSkills: none); the ConsumesFullyBrokenArmour
# skill type (Leap Slam, Sunder, High Velocity Rounds: Sunder's and HVR's descriptions now APPLY a debuff instead,
# conditions' RIVEN / Sundered notes); the models' Full Break consumers: conditions.py 15394-15397 (Battershout,
# Runeforged Blades only; grep of conditions / models / assumptions for these two stat ids: none). Second source: patch
# 0.2.0 "Exploit Weakness now causes Supported Skills to Consume Enemy Fully Broken Armour to deal 40% more Damage"
# (grep_notes --history, the newest entry); PoB applies both as plain "while ArmourFullyBroken" mods (sup_str.lua 3267,
# act_str.lua 8229). A GAP for the mechanics lane that owns the Full Break cycle.
# (SYNERGY4, 4 Dec: CLOSED on main since TRAIN 166 (MECH131, conditions.FBA_CONSUME_SKILLS / FBA_CONSUME_SUPPORTS under
# POE2_FBA_CONSUME, ON): each hit of Leap Slam or of a skill supported by Exploit Weakness on the Fully Broken boss ends
# the Full Break in the Armour Broken cycle (conditions._battershout_cycle with Conditions.fba_consumer_uses: the main's
# hits, each other group's use rate), so these two are modelled consumes now and no longer block a keep; the table stays
# for the switch's OFF arm and for any carrier conditions doesn't list. (checked: conditions.py FBA_CONSUME_* and
# fba_consumer_uses on 2e28ed3c; MECH132's report 4 Dec 03:21 reads Leap Slam's +500% only vs Fully Broken)
UNMODELLED_CONSUMES = {
    "support_gem_consume_enemy_fully_broken_armour_to_gain_damage_+%_final": "Armour Break",  # Exploit Weakness
    "active_skill_consume_enemy_fully_broken_armour_to_gain_hit_damage_stun_multiplier_+%": "Armour Break",  # Leap Slam
}
CONSUME_CARRIERS = {  # (SYNERGY4) the gem carrying each consume, as conditions names its modelled consumers
    "support_gem_consume_enemy_fully_broken_armour_to_gain_damage_+%_final": "Exploit Weakness",
    "active_skill_consume_enemy_fully_broken_armour_to_gain_hit_damage_stun_multiplier_+%": "Leap Slam",
}


def modelled_consumers() -> frozenset[str]:
    """(SYNERGY4) The gems whose Full Break consume the Armour Broken cycle ends (conditions.FBA_CONSUME_SKILLS /
    FBA_CONSUME_SUPPORTS while conditions.FBA_CONSUME_ON); empty when that model is off or absent."""
    try:
        from builder.search import conditions
    except ImportError:
        return frozenset()
    if not getattr(conditions, "FBA_CONSUME_ON", False):
        return frozenset()
    return frozenset(getattr(conditions, "FBA_CONSUME_SKILLS", ())) | frozenset(
        getattr(conditions, "FBA_CONSUME_SUPPORTS", ()))


def main_builds(gems: list[dict]) -> dict[str, tuple[int, str]]:
    """{state: (weight, why)} the main skill's group BUILDS: each of its gems' builds() over every state (an active's
    hits and its own stats; a support's stats), the strongest kept."""
    out: dict[str, tuple[int, str]] = {}
    for gem in gems:
        for state, (weight, why) in builds(gem, set(STATE_NAMES)).items():
            if state not in out or weight > out[state][0]:
                out[state] = (weight, f"{gem.get('name')}: {why}")
    return out


# (probe POE2T11132: Lightning Warp read as a Ground / Shock / Infusion payoff from "the explosion also creates Shocked
# Ground" and "Creates a Lightning Infusion": a description names what a skill MAKES as well as what it reads) A
# description read skips the clauses that make something, from the verb to the clause's end
MAKER_CLAUSE = re.compile(r"\b(?:creat|leav|apply|applies|applied|inflict|generat|grant|spawn|summon|lay)\w*\b[^.,;:]*", re.I)


# (U265, OLD1: an UNDERCOUNT in what the search tries) A skill that pays when YOU cause a state words it as the event, which the
# states' read_text ("shocked", "ignited") misses: Galvanic Field "Shocking an enemy consumes the Buff", Jagged Edge "extracting
# Impales coats your Melee Weapons", Starborn Onslaught "Glory by Freezing or Chilling enemies" (found by reading each description
# of the 1.0 catalog, 27643583, that names one of 17 states as a verb). A gerund that says what the skill itself does ("Igniting
# enemies in front of you"; "Igniting any enemy with the Explosion") makes the state and stays out: read are "enemies you <verb>",
# a sentence that opens with the event, "by <verb>ing" and "extracting". GENERIC, as every reading of a text.
# POE2_PAYOFF_EVENTS=0: as before.
PAYOFF_EVENTS = os.environ.get("POE2_PAYOFF_EVENTS", "1") != "0"
_EVENT_VERBS = {"Freeze": ("Freeze", "Freezing"), "Chill": ("Chill", "Chilling"), "Shock": ("Shock", "Shocking"),
                "Ignite": ("Ignite", "Igniting"), "Electrocute": ("Electrocute", "Electrocuting"), "Pin": ("Pin", "Pinning"),
                "Poison": ("Poison", "Poisoning"), "Daze": ("Daze", "Dazing"), "Blind": ("Blind", "Blinding"),
                "Impale": ("Impale", "Impaling")}
EVENT_READS = {state: re.compile(
    rf"\b(?:enem(?:y|ies)|targets?) you {verb}\b|(?:^|[.!] +)(?:\w+ing or )?{gerund}(?: or \w+ing)? (?:an?|any) (?:enemy|target)\b(?! with\b)"
    rf"|\bby (?:\w+ing or )?{gerund}\b|\bextracting {verb}s\b", re.I) for state, (verb, gerund) in _EVENT_VERBS.items()}


def payoff_reads(gem: dict) -> dict[str, tuple[int, str]]:
    """{state: (weight, why)} a candidate reads or consumes, from its OWN gem: EXPLICIT when its stat ids or skill types
    name the state, GENERIC when only its description does (its clauses that MAKE something left out: MAKER_CLAUSE)."""
    ids, types, text = gem_profile(gem)
    events = {s for s, rx in EVENT_READS.items() if rx.search(text)} if PAYOFF_EVENTS else set()
    text = MAKER_CLAUSE.sub(" ", text)
    out: dict[str, tuple[int, str]] = {}
    for state in STATES:
        hits = _match(state.read_stats, ids) + sorted(state.read_types & types)
        if hits:
            out[state.name] = (EXPLICIT, ", ".join(sorted(hits)[:3]))
        elif state.name in events or state.read_text and re.search(state.read_text, text, re.I):
            out[state.name] = (GENERIC, "its description")
    return out


def unmodelled_consumes(stat_ids) -> dict[str, str]:
    """{stat id: state} of the stats in `stat_ids` that consume a state our models never end (UNMODELLED_CONSUMES, less
    those whose carrier the Armour Broken cycle ends: modelled_consumers)."""
    modelled = modelled_consumers()
    return {s: UNMODELLED_CONSUMES[s] for s in stat_ids
            if s in UNMODELLED_CONSUMES and CONSUME_CARRIERS.get(s) not in modelled}


def payoff_relevance(candidates: dict[str, dict], built: dict[str, tuple[int, str]]) -> list[Relevance]:
    """The candidates that read or consume at least one state the main BUILDS (`built`), each with its summed weight
    (its read weight, +1 where the main builds the state EXPLICITLY), highest first (ties: by name). A full state is no
    reason to skip a payoff (it gains most there)."""
    out = []
    for name, gem in candidates.items():
        got = {s: (w + (built[s][0] == EXPLICIT), why) for s, (w, why) in payoff_reads(gem).items() if s in built}
        if got:
            out.append(Relevance(name, sum(w for w, _ in got.values()), got))
    return sorted(out, key=lambda r: (-r.score, r.name))


# THE USER, 4 Dec 2026 ~10:14 (card, set-2 keep bar): a weapon-set-2 change (a weapon to buy and a swap in the play
# guide) is KEPT only at "At least +3%" Full DPS (the manager had recommended +1%; THE USER chose higher). The keep test
# of every set-2 step (the set-2 complements / payoffs and the swap boost): it replaces EPSILON there. A switch-free
# rule, not a tuning default.
SET2_KEEP_BAR = 0.03


def set2_keep(score: float, before: float, dps: float, before_dps: float, epsilon: float = 1e-6) -> tuple[bool, str]:
    """(SYNERGY6) Whether a set-2 change is kept, and why: the build's score must rise (by over `epsilon`, as every keep
    test) AND its Full DPS by at least SET2_KEEP_BAR of the build without it. A rise under the bar is 'not kept (under
    THE USER's +3% bar)' with its size."""
    rise = dps / before_dps - 1.0 if before_dps > 0 else (float("inf") if dps > 0 else 0.0)
    size = f"Full DPS {rise:+.1%}" if rise != float("inf") else "Full DPS from 0"
    if not score > before + epsilon:
        return False, f"not kept (score not higher; {size})"
    if rise < SET2_KEEP_BAR - 1e-9:  # (a float's rounding at exactly +3.0% is kept)
        return False, f"not kept (under THE USER's +{SET2_KEEP_BAR:.0%} bar: {size})"
    return True, f"kept ({size})"


# (SYNERGY6; THE USER's synergy priority, the manager 5 Dec 18:19: "find MORE complements that feed a main") GENERIC
# READS: a few states raise the damage the boss takes from ANY main of the right damage type, so a main gains from them
# without naming them (main_reads finds only the states a main's stats, text or the build's lines name: a Fire main
# never names Exposure, a Physical slam never names Fully Broken Armour). By the game's definitions (KeywordPopups, game
# 26650308): Shock "causes targets to take 20% increased damage" (every type, hits and damage over time); Exposure
# "lowers the affected enemy's Total Elemental Resistances" (Fire / Cold / Lightning, hits and their ailments); Withered
# "applies 5% increased Chaos damage Taken, and can be inflicted up to 10 times" (Chaos, hits and Poison); Fully Broken
# Armour: "not benefitting from Armour ... take 20% increased Physical damage from Hits" (Physical HITS only: armour
# never reduces damage over time). {state: (damage types, damage over time counts)}. Ordering only (relevance /
# model_order, after the main's own states): OUR models score each trial, so a state they don't price simply reads no
# gain, and a main that inverts resistances (Rakiata's Flow, PoB's HitsInvertEleResChance: Exposure costs it damage,
# models.py GEM48's note) gets its Exposure trial priced as a loss, never kept.
GENERIC_READS: dict[str, tuple[frozenset, bool]] = {
    "Shock": (frozenset({"Physical", "Fire", "Cold", "Lightning", "Chaos"}), True),
    "Exposure": (frozenset({"Fire", "Cold", "Lightning"}), True),
    "Withered": (frozenset({"Chaos"}), True),
    "Armour Break": (frozenset({"Physical"}), False),
    "Intimidate": (frozenset({"Physical", "Fire", "Cold", "Lightning", "Chaos"}), True),  # (10% increased damage taken)
    "Critical Weakness": (frozenset({"Physical", "Fire", "Cold", "Lightning", "Chaos"}), False),  # (hits' crit chance)
}
DAMAGE_TYPES = ("Physical", "Fire", "Cold", "Lightning", "Chaos")
DOT_FIELDS = {"IgniteDPS": "Fire", "PoisonDPS": "Chaos", "BleedDPS": "Physical"}  # (PoB's ailment DPS, by damage type)
# PoB's main-skill output fields main_damage reads
DAMAGE_FIELDS = ["TotalDPS", *(f"{t}HitAverage" for t in DAMAGE_TYPES), *(f"MainHand.{t}HitAverage" for t in DAMAGE_TYPES),
                 *DOT_FIELDS]
# (SYNERGY6) a state any main of a kind gains from by its SKILL TYPES, unless one of its own stats says it can't:
# {state: (the main's skill types all required, its blocking stat pattern)}. Warcries Empower subsequent MELEE Attacks
# (KeywordPopups 'Warcry'); a main with cannot_be_empowered_by_warcries can't read it
TYPE_READS: dict[str, tuple[frozenset, str]] = {
    "Empowered": (frozenset({"Attack", "Melee"}), r"cannot_be_empowered_by_warcries"),
}
GENERIC_SHARE = 0.05  # (a damage type under this share of the main's DPS raises no generic read: ordering only, LOW)


def _num(value) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return 0.0
    return out if out == out and out > 0 else 0.0


def main_damage(stats: dict) -> dict[str, tuple[float, float]]:
    """{damage type: (its hits' DPS, its damage-over-time DPS)} of the main skill from PoB's output `stats`
    (DAMAGE_FIELDS): TotalDPS split by each type's share of the average hit (the main hand's when the skill's own field
    is empty), plus Ignite / Poison / Bleed DPS by their type."""
    hits = {t: _num(stats.get(f"{t}HitAverage")) or _num(stats.get(f"MainHand.{t}HitAverage")) for t in DAMAGE_TYPES}
    total_hit = sum(hits.values())
    hit_dps = _num(stats.get("TotalDPS"))
    out = {t: (hit_dps * hits[t] / total_hit if total_hit else 0.0, 0.0) for t in DAMAGE_TYPES}
    for field_, t in DOT_FIELDS.items():
        out[t] = (out[t][0], out[t][1] + _num(stats.get(field_)))
    return out


def damage_reads(stats: dict) -> dict[str, str]:
    """{state: why} of the GENERIC_READS the main's damage gains from: a state whose damage types hold at least
    GENERIC_SHARE of the main's DPS (hits, and damage over time where the state raises it)."""
    damage = main_damage(stats)
    total = sum(h + d for h, d in damage.values())
    if total <= 0:
        return {}
    out = {}
    for state, (types, dots) in GENERIC_READS.items():
        share = sum(damage[t][0] + (damage[t][1] if dots else 0.0) for t in types) / total
        if share >= GENERIC_SHARE:
            kinds = "/".join(t for t in DAMAGE_TYPES if t in types and (damage[t][0] or (dots and damage[t][1])))
            out[state] = f"raises the main's {kinds} damage ({share:.0%} of its DPS; generic)"
    return out


def type_reads(gems: list[dict]) -> dict[str, str]:
    """(SYNERGY6) {state: why} of the TYPE_READS the main skill (the group's first active gem, `gems[0]`) gains from by
    its skill types, none of the group's stats blocking it."""
    if not gems:
        return {}
    ids, types, _ = gem_profile(gems[0])
    blocked = set()
    for gem in gems:
        blocked |= set(gem_profile(gem)[0])
    out = {}
    for state, (needed, block) in TYPE_READS.items():
        if needed <= types and not _match(block, blocked):
            out[state] = f"its {'/'.join(sorted(needed))} skill types (generic)"
    return out
