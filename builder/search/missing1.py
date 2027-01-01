"""(MISSING1, 24 Dec 2026) Models for the mechanics of scratch/manager/MISSING_LIST.md that nothing read: its U rows. Each says
what the build must do for it and what a build can bring that changes it; Assumptions.models calls them."""
from __future__ import annotations

import os
import re

from builder import rules10
from builder.search.objective import number

# --- U1: a share of your hits' damage as Corrupted Blood -------------------------------------------------------------
# The game (27643583 stat_descriptions.csd; Mods users checked over the whole table: scratch/missing1/out/cb.py):
# - "Critical Hits with this weapon inflicts Corrupted Blood on Hit equal to N% of Damage Dealt" (100: "... are Corrupting"),
#   local_apply_%_damage_as_corrupted_blood_on_crit: 1.0.1's Vampire essence on a weapon, 21-27;
# - "Empowered Spells inflict Corrupted Blood on Hit equal to N% of Damage Dealt" (100: "are Corrupting"),
#   empowered_spells_inflict_%_of_damage_as_corrupted_blood_on_hit: the same essence's caster form, 20-30;
# - "Hits Inflict Corrupted Blood equal to N% of Damage", inflict_%_of_damage_as_corrupted_blood_on_hit: two uniques
#   (UniqueDomhanTheBeast3 25, UniqueDomhanSevira4 10-20);
# - "Inflicts Corrupted Blood equal to N% of Physical Hit Damage", local_inflict_%_of_physical_damage_as_corrupted_blood_on_
#   hit: the Bloodforged spear suffix ConquerorsSpearCorruptedBlood1, 25-35.
# (The Ambushing pair is mechr1.ambush_corrupted_blood's; Sevira's Malice and Bloodmoon Beams have their own models.)
# What it does (KeywordPopups CorruptedBlood): a pool on the boss, up to half its Life; Life it loses removes as much of the
# pool and is doubled by it; "Hits that inflict Corrupted Blood cannot also remove Corrupted Blood with their damage". So a
# line pays only through the build's OTHER damage: the plain hits beside the Critical ones, damage over time, minions, a
# second skill. A build whose every hit inflicts it and that deals nothing else gets 0 from it, and it takes those hits off
# what drains any other Corrupted Blood of the build (so the gain can be negative: said).
# Read: the main skill's hits at the share of the fight it gets (PoB's TotalDPS, after the boss's mitigation: "Damage Dealt");
# the crits' share of that damage from PoB's crit chance and multiplier; the Physical share from PoB's hit by type; the
# Empowered share from the build's own Empowers (Assumptions.empowered_uses); a "with this weapon" line by its hand
# (mechr1.hand_weight). The "Hits" line rides every hit of the build's Full DPS. Not read (an UNDERCOUNT, said): another
# Attack of the build hitting with the same weapon, or its Empowered Spells, beside the main skill's.
HIT_BLOOD = os.environ.get("POE2_HIT_BLOOD", "1") != "0"  # (0: before, the lines read as nothing)
HIT_BLOOD_ENTRY = "model-missing1-hit-corrupted-blood"
HIT_BLOOD_INPUT = "HitCorruptedBlood"
_BLOOD_END = r"(?:inflicts? Corrupted Blood on Hit equal to (\d+(?:\.\d+)?)% of Damage Dealt|are Corrupting)$"
HIT_BLOOD_LINES = (
    ("crit", re.compile(r"^Critical Hits with this weapon " + _BLOOD_END, re.I)),
    ("empowered", re.compile(r"^Empowered Spells " + _BLOOD_END, re.I)),
    ("hit", re.compile(r"^Hits Inflict Corrupted Blood equal to (\d+(?:\.\d+)?)% of Damage$", re.I)),
    ("physical", re.compile(r"^Inflicts Corrupted Blood equal to (\d+(?:\.\d+)?)% of Physical Hit Damage$", re.I)),
)


# (FIX3, U371; an UNDERCOUNT) A SKILL's own share: Exsanguinate "Inflicts Corrupted Blood on Hit equal to 200% of Damage Dealt" (poe2db
# Exsanguinate, 30 Dec 2026; the stat inflict_%_of_damage_as_corrupted_blood_on_hit, 200 at every level), which nothing read, as the main
# skill or beside it. As the main skill all of its hits inflict it, so it pays through what else the build deals; beside another skill it
# pays through that one: its entry in Full DPS x the presses it gets. Not in Full DPS: its hits count nowhere, and so does this. (checked:
# every player skill and support of the 1.0 overlay with an id holding corrupted_blood, 31 Dec: this stat is also Bloodmoon Beam's
# and Blood Nova's, which have models of their own: r10_gemr1.greatwolfs_bane and blood_nova_flask, whose 100% is still named there.)
SKILL_BLOOD_STAT = "inflict_%_of_damage_as_corrupted_blood_on_hit"
SKILL_BLOOD = {"Exsanguinate": 200.0}  # (where the bridge gives no level stat)


def skill_blood_parts(build, found: list, main) -> list[tuple[str, float, float, str]]:
    """hit_blood_parts' rows for the skills that inflict it themselves: ("own", N%, 1, the skill) for the main skill, ("side", N%, the
    share of its Full DPS entry that its presses get, the skill) for another."""
    names = {s.name for s in found} & set(SKILL_BLOOD)
    if not HIT_BLOOD or not names:
        return []
    levels = {s.get("name"): number((s.get("levelStats") or {}).get(SKILL_BLOOD_STAT))
              for s in build.call("activeSkills", levelStats=sorted(names))["skills"] if not s.get("disabled")}
    objective, out = getattr(build, "objective", None), []
    for name in sorted(names & set(levels)):
        pct = levels[name] or SKILL_BLOOD[name]
        if main is not None and main.name == name:
            out.append(("own", pct, 1.0, name))
            continue
        scale = 1.0
        for scales in ("press_scales", "entry_scales"):
            held = (getattr(objective, scales, None) or {}).get(name)
            scale *= number(held) if held is not None else 1.0
        out.append(("side", pct, scale, name))
    return out


def hit_blood_parts(entries: list[dict], hands: dict | None = None) -> list[tuple[str, float, float, str]]:
    """[(kind, N%, its hand's weight, the line)] of HIT_BLOOD_LINES over sourceLines entries (a two-line item text joined)."""
    from builder.search import mechr1

    found = []
    for e in mechr1.joined_entries(entries):
        for kind, pattern in HIT_BLOOD_LINES:
            if m := pattern.match(e["text"]):
                own = mechr1.hand_weight(e.get("source"), hands) if kind in ("crit", "physical") else 1.0
                found.append((kind, float(m.group(1) or 100.0), own, e["text"]))
    return found


def crit_damage_share(chance: float, multiplier: float) -> float:
    """The Critical Hits' share of a skill's hit damage at `chance` (0-1) and `multiplier` (x a plain hit)."""
    c, m = min(max(chance, 0.0), 1.0), max(multiplier, 1.0)
    return c * m / (1 + c * (m - 1))


def hit_corrupted_blood(parts: list[tuple[str, float, float, str]], name: str, spell: bool, stats: dict, share: float,
                        empowered: tuple[float, str], other_inflict: float = 0.0, other_hits: float = 0.0,
                        boost: float = 1.0, fever: bool = False) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for HIT_BLOOD's lines on the main skill `name` (`spell`: a Spell). `stats`: TotalDPS, CombinedDPS,
    FullDPS, SkillDPS, CritChance, CritMultiplier, the hit averages by type and the boss; `share`: of the fight the main
    skill gets; `empowered`: (the share of its uses that are Empowered, how); `other_inflict` / `other_hits`: the build's
    other Corrupted Blood a second and the hits that inflict it; `boost`: Anaemia's; `fever`: under Blood Fever only hits
    remove it."""
    from builder.search import bosses, mechr1, models
    from builder.search import conditions as conditions_mod

    if not HIT_BLOOD or not rules10.on() or not parts:
        return [], []
    total = number(stats.get("TotalDPS"))
    if stats.get(models.BLOOD_LOSS):  # (FIX3, U505: every part as the score counts it)
        left = models.blood_scale(stats, None, main=True)
        main = total * (min(max(share, 0.0), 1.0) if left is None else left)
        whole = models.blood_damage(stats)
        hits = mechr1.hit_dps(stats)[0]
    else:
        main = total * min(max(share, 0.0), 1.0)
        whole = max(number(stats.get("FullDPS")), number(stats.get("CombinedDPS")))
        whole = max(whole - (total - main), main)
        hits = max(mechr1.hit_dps(stats)[0] - (total - main), main) if number(stats.get("FullDPS")) > 0 else main
    crit = crit_damage_share(number(stats.get("CritChance")) / 100, number(stats.get("CritMultiplier")))
    typed = models.typed_averages(stats)
    every = sum(number(v[0]) for v in typed.values())
    physical = number(typed.get("Physical", (0.0,))[0]) / every if every > 0 else 0.0
    inflict, plain, words, beside = 0.0, 1.0, [], 0.0  # (`plain`: the share of the main's hit damage that inflicts none)
    sides = 0.0  # (FIX3, U371: the hits of the skills beside the main one that inflict it themselves)
    for kind, pct, weight, text in parts:
        if kind == "side":
            left = models.blood_scale(stats, text)  # (FIX3, U505)
            dealt = (1.0 if left is None else left) * sum(
                number(e.get("dps")) * models.entry_count(e.get("count")) for e in stats.get("SkillDPS") or []
                if e.get("name") == text and not e.get("source"))
            sides += dealt
            inflict += pct / 100 * dealt * weight
            words.append(f"{text}: {pct:g}% of its own {dealt * weight:,.0f} hit DPS" + ("" if dealt > 0 else " (not in Full DPS)"))
            continue
        if kind == "own":
            damage, riding, how = 1.0, 1.0, "its own hits"
        elif kind == "empowered":
            part, how = (empowered[0], empowered[1]) if spell else (0.0, f"{name} isn't a Spell")
            damage, riding = part, part
        elif kind == "crit":
            part = 0.0 if spell else weight
            damage = riding = part * crit
            how = ("a Spell doesn't hit with the weapon" if spell else f"the Critical Hits' {crit:.0%} of its damage"
                   + (f", x{weight:g} by its hand" if weight != 1 else ""))
        elif kind == "physical":
            riding = 0.0 if spell or physical <= 0 else weight
            damage = riding * physical
            how = ("a Spell doesn't hit with the weapon" if spell else f"the Physical {physical:.0%} of its damage"
                   + (f", x{weight:g} by its hand" if weight != 1 else ""))
        else:
            damage = riding = 1.0
            beside = max(beside, 1.0)
            inflict += pct / 100 * max(hits - main, 0.0)
            how = "all of it" + (f", and {hits - main:,.0f} of your other hits" if hits - main > 0.5 else "")
        inflict += pct / 100 * damage * main
        plain *= 1 - min(riding, 1.0)
        words.append(f"{text}: {pct:g}% of {how}" if kind == "own" else f"\"{text}\": {pct:g}% of {how}")
    others = max(hits - main, 0.0)
    own_hits = main * (1 - plain) + (others if beside else min(sides, others))  # (the hits that inflict it can't remove it)
    label = f"{name}: Corrupted Blood from your hits (1.0)*"
    base = f"{'; '.join(words)}, of {main:,.0f} hit DPS"
    play = ("Deal damage beside the hits that inflict it (plain hits, damage over time, minions, a second skill): only that "
            "damage is doubled by the Corrupted Blood")
    if inflict <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": HIT_BLOOD_ENTRY, "basis": base + ": 0",
                     "play": "An Attack with the weapon that carries the line, or an Empowered Spell, inflicts it"}]
    boss = bosses.of(stats)
    pool = conditions_mod.boss_pool(boss.name)
    life = pool * bosses.life_share_of_pool(boss.name)
    before = max((hits if fever else whole) - other_hits, 0.0)
    drain = max(before - own_hits, 0.0)
    both, how = models.corrupted_blood_extra(other_inflict + inflict, drain, life, pool - life, boost)
    alone = models.corrupted_blood_extra(other_inflict, before, life, pool - life, boost)[0] if other_inflict > 0 else 0.0
    added = both - alone
    return ([models.added_input(HIT_BLOOD_INPUT, added)] if abs(added) > 1e-9 else []), [{
        "label": label, "value": f"{added:+,.0f} DPS", "confidence": "MEDIUM", "entry": HIT_BLOOD_ENTRY,
        "cb_inflict": inflict, "cb_hit_dps": own_hits,
        "basis": (f"{base}: {inflict:,.0f} Corrupted Blood a second"
                  + (f" beside the build's other {other_inflict:,.0f} in one pool" if other_inflict > 0 else "")
                  + f". It doubles the Life lost to {drain:,.0f} DPS: "
                  + ("your hits under Blood Fever" if fever else "all your damage")
                  + f" less the {own_hits:,.0f} of hits that inflict it (they can't remove it)"
                  + (f" and {other_hits:,.0f} of the other sources' hits" if other_hits > 0 else "") + f"; {how}"
                  + ". Not counted: another skill of yours hitting with the same weapon"),
        "rows": [["without it", 0.0], ["with it", added]],
        "play": play if drain > 0 else (f"Every hit of {name} inflicts it, so none removes it, and the build deals no other "
                                        f"damage: 0. {play}")}]


# --- U2 Transience, U9 Warmth, U3 Oaksworn Flame: skills an item grants --------------------------------------------------
# Transience (Chronal Sceptre) and Warmth (Igniferis) are auras PoB lists and reads nothing of: bridge.installItemAuras10 maps
# their stats, so PoB counts them at the skill's level, quality and aura magnitude; the notes here only say so.
# Oaksworn Flame (Ashrend; OakswornFlamePlayer, 27491293 and 27643583 alike): "Gain {0}% of Damage as Extra Fire Damage while
# on an Oaksworn Path" (31% at level 1, 50% at 20, + 0.5% a quality), "Oaksworn Paths dissipate after standing over them for
# 4 seconds", "reappear 8 seconds after dissipating" (oaksworn_flame.csd). PoB maps none of it: 0 before, an UNDERCOUNT.
# Read: you stand on a path whenever one is there, so 4 s in every 12 (the manager, 24 Dec 06:35: the item's own numbers,
# NOT the 75% THE USER set for Leylines, whose lines have no such timer). Whether standing on one path dissipates the
# others too isn't in the text: read as all of them (the lower reading; a row says the other).
OAKSWORN = os.environ.get("POE2_OAKSWORN", "1") != "0"  # (0: before, nothing)
OAKSWORN_ENTRY = "model-missing1-oaksworn-flame"
TRANSIENCE, WARMTH, OAKSWORN_FLAME = "Transience", "Warmth", "Oaksworn Flame"
BLOOD_SACRIFICE = "Blood Sacrifice"  # (U8, below)
ITEM_SKILLS = (TRANSIENCE, WARMTH, OAKSWORN_FLAME, BLOOD_SACRIFICE)
OAKSWORN_GAIN = "skill_leylines_all_damage_%_to_gain_as_fire"
OAKSWORN_ON, OAKSWORN_OFF = "skill_leylines_lifetime_ms", "skill_leylines_respawn_time_ms"


def oaksworn_flame(level: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of Oaksworn Flame from its level stats: its extra Fire at the share of the fight on a path."""
    from builder.search import models

    gain = number(level.get(OAKSWORN_GAIN))
    on = number(level.get(OAKSWORN_ON)) / 1000 or 4.0
    off = number(level.get(OAKSWORN_OFF)) / 1000 or 8.0
    if not OAKSWORN or gain <= 0:
        return [], []
    share = on / (on + off)
    return [models.raw_mod("DamageGainAsFire", "BASE", gain * share, tag=OAKSWORN_ENTRY)], [{
        "label": "Oaksworn Flame: extra Fire on its paths (Ashrend)*", "confidence": "MEDIUM-LOW", "entry": OAKSWORN_ENTRY,
        "value": f"+{gain * share:.1f}% of damage as extra Fire on average",
        "basis": (f"{gain:g}% of damage as extra Fire while on an Oaksworn Path; a path goes after {on:g} s of standing on "
                  f"it and comes back {off:g} s later, so {share:.0%} of the fight (the item's own numbers, with you on a "
                  "path whenever one is there; read as all paths going together)"),
        "rows": [["off the paths", 0.0], ["on average", round(gain * share, 1)], ["on a path", gain]],
        "play": (f"Fight on the glowing root paths: +{gain:g}% as extra Fire while you stand on one. Save your biggest hits "
                 f"for the {on:g} s on a path. A fight where you can't choose where to stand gives less; if only the path "
                 "you used goes, stepping to the next one gives more")}]


def item_skill_models(levels: dict[str, dict], forbidden=()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for ITEM_SKILLS on the build, `levels`: {name: its level stats (the bridge's levelStats)}."""
    mods, notes = [], []
    if (got := levels.get(TRANSIENCE)) is not None:
        speed = number(got.get("base_skill_aura_buff_skill_speed_+%_to_apply"))
        cooldown = number(got.get("base_skill_aura_buff_cooldown_recovery_speed_+%_to_apply"))
        notes.append({"label": "Transience: your sceptre's aura (Chronal Sceptre)",
                      "value": f"{speed:g}% increased Skill Speed, {cooldown:g}% increased Cooldown Recovery Rate",
                      "confidence": "HIGH", "basis": "the skill's own numbers at its level and quality, counted in PoB as "
                                                     "an aura on you and your minions, before aura magnitude",
                      "play": "Always on, nothing to press. More levels, quality or aura magnitude raise it"})
    if (got := levels.get(WARMTH)) is not None:
        life = number(got.get("base_skill_buff_damage_taken_goes_to_life_%_to_apply"))
        mana = number(got.get("base_skill_buff_damage_taken_goes_to_mana_%_to_apply"))
        regen = number(got.get("base_skill_buff_life_regeneration_rate_per_minute_to_apply")) / 60
        faster = number(got.get("base_skill_buff_recoup_speed_%_to_apply"))
        notes.append({"label": "Warmth: your amulet's aura (Igniferis)",
                      "value": (f"{life:g}% of damage taken Recouped as Life, {mana:g}% as Mana, "
                                f"{regen:g} Life Regeneration a second"),
                      "confidence": "HIGH", "basis": (
                          "the skill's own numbers at its level and quality, counted in PoB as an aura, before aura "
                          f"magnitude. Its {faster:g}% increased Recoup Speed returns the same amount over "
                          f"{8 / (1 + faster / 100):.1f} s instead of 8 s: no more Life a second in a steady fight, so it "
                          "moves no score; it helps between big hits"),
                      "play": "Always on, nothing to press. It pays back a share of the damage that reaches you"})
    if (got := levels.get(OAKSWORN_FLAME)) is not None and OAKSWORN_ENTRY not in forbidden:
        more, said = oaksworn_flame(got)
        mods, notes = mods + more, notes + said
    return mods, notes


# --- U8 Blood Sacrifice (Viper's Pledge) --------------------------------------------------------------------------------
# The game (BloodSacrificePlayer, 27491293 and 27643583; blood_sacrifice.csd): "Sacrifice a portion of your Life to gain
# Blood Sacrament, causing your Attack Hits to always inflict Bleeding and enemies in your Presence to gain Corrupted
# Blood"; "Enemies in your Presence gain {0}% of your maximum Life as Corrupted Blood per second" (40 to level 11, 130 at 20,
# + 5 a level), "Sacrifices 25% of maximum Life", base 8 s, "Duration is increased by 1 seconds per 100 Life sacrificed";
# cast 1 s, no cooldown in the data. PoB maps none of it: 0 before, an UNDERCOUNT.
# Read: pressed again as it ends (so up all fight for one cast a duration), only when the boss is within your Presence and
# when what it adds beats the damage its cast costs; the Corrupted Blood goes into the boss's one pool beside the build's
# other sources (models.corrupted_blood_extra: at most as much again as the damage you deal to Life). The buff gives it, not
# a hit, so all your damage can remove it (under Blood Fever, hits only). The Life goes to the sustain floors
# (build.sacrifice_life). The duration's +1 s per 100 Life sits on the base before your duration increases (MEDIUM-LOW:
# "increased by" seconds; PoB's duration read already holds the increases on the base 8 s).
BLOOD_SACRIFICE_ON = os.environ.get("POE2_BLOOD_SACRIFICE", "1") != "0"  # (0: before, nothing)
BLOOD_SACRIFICE_ENTRY = "model-missing1-blood-sacrifice"
BLOOD_SACRIFICE_INPUT = "BloodSacrifice"
SACRAMENT_BLOOD = "blood_sacrament_enemies_in_presence_gain_%_of_your_maximum_life_as_corrupted_blood_per_second"
SACRAMENT_LIFE, SACRAMENT_LONGER = "blood_sacrament_life_%_to_sacrifice", "blood_sacrament_duration_ms_+_per_100_life_sacrificed"
SACRAMENT_SECONDS, SACRAMENT_CAST = 8.0, 1.0


def blood_sacrifice_model(level: dict, stats: dict, duration: float, cast: float, main_dps: float, in_presence: bool,
                          presence_how: str, other_inflict: float = 0.0, other_hits: float = 0.0, boost: float = 1.0,
                          fever: bool = False, attack: bool = False) -> tuple[list[dict], list[dict], float, float]:
    """(mods, notes, presses a second, Life sacrificed a second) for Blood Sacrifice. `level`: its level stats; `stats`:
    FullDPS, CombinedDPS, TotalDPS, Life and the boss; `duration` / `cast`: PoB's for the skill (0: the base's);
    `main_dps`: what a second of the main skill's time is worth (0 for minions); the rest as hit_corrupted_blood."""
    from builder.search import bosses, mechr1, models
    from builder.search import conditions as conditions_mod

    pct, life = number(level.get(SACRAMENT_BLOOD)), number(stats.get("Life"))
    if not BLOOD_SACRIFICE_ON or not rules10.on() or pct <= 0 or life <= 0:
        return [], [], 0.0, 0.0
    label = "Blood Sacrifice: Corrupted Blood on the boss (Viper's Pledge)*"
    cost = number(level.get(SACRAMENT_LIFE)) or 25.0
    base = number(level.get("base_skill_effect_duration")) / 1000 or SACRAMENT_SECONDS
    paid = cost / 100 * life
    longer = number(level.get(SACRAMENT_LONGER)) / 1000 * paid / 100
    lasts = (base + longer) * ((duration or base) / base)
    cast = cast or SACRAMENT_CAST
    period = max(lasts, cast)
    share = cast / period
    inflict = pct / 100 * life
    said = (f"{pct:g}% of your {life:,.0f} maximum Life = {inflict:,.0f} Corrupted Blood a second for {lasts:.1f} s a press "
            f"({base:g} s + {longer:.1f} s for the {paid:,.0f} Life sacrificed, with your duration increases)")
    if not in_presence:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": BLOOD_SACRIFICE_ENTRY,
                     "basis": f"{said}, but the boss isn't in your Presence{f' ({presence_how})' if presence_how else ''}: 0, "
                              "not pressed", "play": "Fight inside your Presence, or make it larger, to use it"}], 0.0, 0.0
    whole = (models.blood_damage(stats) if stats.get(models.BLOOD_LOSS) else  # (FIX3, U505)
             max(number(stats.get("FullDPS")), number(stats.get("CombinedDPS"))))
    hits = (mechr1.hit_dps(stats)[0] if stats.get(models.BLOOD_LOSS) or number(stats.get("FullDPS")) > 0
            else number(stats.get("TotalDPS")))
    drain = max((hits if fever else whole) - other_hits, 0.0)
    boss = bosses.of(stats)
    pool = conditions_mod.boss_pool(boss.name)
    on_life = pool * bosses.life_share_of_pool(boss.name)
    both, how = models.corrupted_blood_extra(other_inflict + inflict, drain, on_life, pool - on_life, boost)
    alone = (models.corrupted_blood_extra(other_inflict, drain, on_life, pool - on_life, boost)[0]
             if other_inflict > 0 else 0.0)
    gross = max(both - alone, 0.0)
    net = gross - main_dps * share
    said += (f"{f', beside the other {other_inflict:,.0f} in one pool' if other_inflict > 0 else ''}: {how}: "
             f"+{gross:,.0f} DPS, less its {cast:g} s cast every {period:.1f} s ({share:.1%} of your main skill's time, "
             f"{main_dps * share:,.0f} DPS)")
    bleeds = (" Its Attack Hits always inflict Bleeding while it lasts: counted in PoB as Bleed chance." if attack else "")
    if net <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": BLOOD_SACRIFICE_ENTRY,
                     "basis": f"{said}: a net loss, not pressed in the fight (its always-Bleed not weighed)",
                     "play": f"Press it once just before the fight ({lasts:.0f} s for free); in the fight its cast costs "
                             "more than it gives"}], 0.0, 0.0
    mods = [models.added_input(BLOOD_SACRIFICE_INPUT, net), *models.deducted_time(
        "Blood Sacrifice's presses", share, main_dps > 0, gross)]
    if attack:
        mods.append(models.raw_mod("BleedChance", "BASE", 100.0, tag=BLOOD_SACRIFICE_ENTRY, mod_flags=["Attack"]))
    return mods, [{
        "label": label, "value": round(net, 1), "confidence": "MEDIUM", "entry": BLOOD_SACRIFICE_ENTRY, "cb_inflict": inflict,
        "basis": said + "." + bleeds, "rows": [["without it", 0.0], ["with it", net]],
        "play": (f"Press Blood Sacrifice each time it ends (every {period:.0f} s) with the boss in your Presence: "
                 f"+{net:,.0f} DPS. Each press takes {paid:,.0f} Life ({paid / period:,.0f} a second), so keep Life "
                 "recovery. More maximum Life or duration raises it")}], 1.0 / period, paid / period


# --- U39 "Your Strikes are Holyflame Boosted once every 8 seconds" (Lumen Mace) ------------------------------------------
# r10_models10.boosted_share counts how often the boost is on (for the "Boosted Skills ..." lines); what the boost itself
# does had no reader (checked: "Holyflame" over builder / engine / ledger at 52a48073c: that share, the Hallowed Monarch's
# Link and the coverage catalog), an UNDERCOUNT. KeywordPopups HolyflameBoost (27491293 and 27643583 alike): "Holyflame
# Boosted Strikes: Convert 100% of their Physical damage to Fire damage. Create Consecrated Ground in a radius of 2.5
# metres around targets, lasting 4 seconds. Cause targets Ignited by them to take 20% increased damage."
# Read, for a Strike main skill, boosted strikes a second r = min(its uses, 1 / T), a share s of its uses:
# - PhysicalDamageConvertToFire BASE 100 s on it (as mechr1.lunaris_ambush: close, not exact, past 100% conversion);
# - the boss takes 20% increased damage (all of it: minions, damage over time) while an Ignite of a boosted strike is on it:
#   each boosted hit Ignites with chance c and lasts PoB's Ignite duration I; c = PoB's own chance a hit x (Fire + Physical)
#   / Fire of its average hit, since the boosted one is all Fire (PoB's chance goes with the Fire damage, CalcOffence
#   5614-5633; no Fire read yet: 0 this round, the conversion gives some the next). MEDIUM-LOW: the debuff's length isn't
#   in the text: taken as the Ignite's;
# - the Consecrated Ground: Assumptions.consecrated_ground's sources, 4 s a hit (build.holyflame_strikes).
HOLYFLAME_BOOST = os.environ.get("POE2_HOLYFLAME_BOOST", "1") != "0"  # (0: before)
HOLYFLAME_ENTRY = "model-missing1-holyflame-boost"
HOLYFLAME_LINE = re.compile(r"^Your Strikes are Holyflame Boosted once every (\d+(?:\.\d+)?) seconds$", re.I)
HOLYFLAME_TAKEN, HOLYFLAME_GROUND_SECONDS = 20.0, 4.0


def periodic_up(rate: float, chance: float, seconds: float) -> float:
    """The share of the time at least one of the last events holds: one every 1 / `rate` s, each taking with `chance` for
    `seconds` (evenly spaced, independent)."""
    c, x = min(max(chance, 0.0), 1.0), max(rate, 0.0) * max(seconds, 0.0)
    whole, part = int(x), x - int(x)
    return part * (1 - (1 - c) ** (whole + 1)) + (1 - part) * (1 - (1 - c) ** whole)


def holyflame_boost(texts, name: str, strike: bool, uses: float, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, boosted hits a second) for HOLYFLAME_LINE on the main skill `name` at `uses` a second (its share of
    the fight in). `stats`: HitChance, IgniteChancePerHit, IgniteDuration and the hit averages by type."""
    from builder.search import conditions as conditions_mod
    from builder.search import models

    every = [float(m.group(1)) for t in texts or () if (m := HOLYFLAME_LINE.match(str(t or "").strip()))]
    if not HOLYFLAME_BOOST or not every:
        return [], [], 0.0
    label = f"{name}: Holyflame Boosted Strikes*"
    if not strike or uses <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": HOLYFLAME_ENTRY,
                     "basis": f"{name} isn't a Strike: 0" if not strike else "no uses a second: 0",
                     "play": "Hit with a Strike to be Holyflame Boosted"}], 0.0
    rate = min(uses, sum(1 / t for t in every if t > 0))
    s = rate / uses
    typed = models.typed_averages(stats)
    fire, physical = number(typed["Fire"][0]), number(typed["Physical"][0])
    own = min(number(stats.get("IgniteChancePerHit")), 100.0) / 100
    chance = min(own * (fire + physical) / fire, 1.0) if fire > 0 else 0.0
    land = (number(stats.get("HitChance")) or 100.0) / 100
    seconds = number(stats.get("IgniteDuration")) or conditions_mod.AILMENT_DURATION["Ignite"]
    up = periodic_up(rate, chance * land, seconds)
    mods = [models.raw_mod("PhysicalDamageConvertToFire", "BASE", 100.0 * s, name, tag=HOLYFLAME_ENTRY)]
    if up > 0:
        mods.append(models.raw_mod("DamageTaken", "INC", HOLYFLAME_TAKEN * up, tag=HOLYFLAME_ENTRY, enemy=True))
    return mods, [{
        "label": label, "value": f"the boss takes {HOLYFLAME_TAKEN * up:.1f}% increased damage on average",
        "confidence": "MEDIUM-LOW", "entry": HOLYFLAME_ENTRY,
        "basis": (f"one Strike every {1 / rate:.1f} s is Holyflame Boosted ({s:.0%} of {uses:.2f} uses/s): its Physical "
                  f"damage becomes Fire, and a boss it Ignites takes {HOLYFLAME_TAKEN:g}% increased damage; it hits "
                  f"{land:.0%} and Ignites {chance:.0%} of the time (PoB's {own:.0%} a hit, more with all its damage as "
                  f"Fire), for {seconds:.1f} s: up {up:.0%} (the debuff taken to last as long as the Ignite). Its "
                  "Consecrated Ground has its own row"),
        "rows": [["never Ignites", 0.0], ["as built", round(HOLYFLAME_TAKEN * up, 1)],
                 ["every boosted Strike Ignites", round(HOLYFLAME_TAKEN * periodic_up(rate, land, seconds), 1)]],
        "play": ("Keep hitting with a Strike; more chance to Ignite or Ignite duration keeps the 20% up longer")}], rate * land


# --- U28 Rime (support) -------------------------------------------------------------------------------------------------
# The game (SupportRimePlayer, 27491293; gem_stat_descriptions.csd): chilled_ground_applies_%_freeze_multiplier_taken -20,
# whose negative branch reads "Hits against Enemies in Chilled Ground created by Supported Skills build up Freeze as though
# dealing 20% more Damage", and support_winterblast_chill_effect_+%_final -30 ("30% less effect of Chill"). PoB maps the
# cost (EnemyChillMagnitude MORE) and not the gain: an UNDERCOUNT. Read: every hit on the boss (the text says "Hits", not
# the supported skill's) builds 20% more Freeze for the share of the fight it stands on that ground
# (build.chilled_ground_up, conditions.chilled_ground: Frost Nexus, Creeping Chill, Quench, a round behind). The grounds
# of makers outside Rime's group don't count: the share is split by maker (LOW where a build has several).
RIME, RIME_FREEZE_MORE = "Rime", 20.0
RIME_ENTRY = "model-missing1-rime-freeze"
CHILLED_GROUND_MAKERS = frozenset({"Frost Nexus", "Creeping Chill", "Quench"})


def rime(groups: list[list[str]], ground: tuple[float, str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Rime: `groups` the enabled gems' names by socket group, `ground` (the share of the fight the boss
    stands on your Chilled Ground, how)."""
    from builder.search import models

    if not any(RIME in g for g in groups):
        return [], []
    mine = sum(len(CHILLED_GROUND_MAKERS & set(g)) for g in groups if RIME in g)
    every = sum(len(CHILLED_GROUND_MAKERS & set(g)) for g in groups)
    share = min(max(number(ground[0]), 0.0), 1.0) * (mine / every if every else 0.0)
    more = RIME_FREEZE_MORE * share
    note = {"label": "Rime: hits on its Chilled Ground build up more Freeze*", "value": f"{more:.1f}% more Freeze Buildup",
            "confidence": "MEDIUM", "entry": RIME_ENTRY,
            "basis": (f"{RIME_FREEZE_MORE:g}% more while the boss stands on Chilled Ground the supported skill makes: "
                      + (f"{share:.0%} of the fight ({ground[1]})" if mine else
                         "none that the tool reads on Rime's skill (Frost Nexus, Creeping Chill, Quench): 0")
                      + ". Its 30% less Chill effect is PoB's own"),
            "play": "Support a skill that lays Chilled Ground under the boss; without the ground Rime only weakens the Chill"}
    return ([models.raw_mod("EnemyFreezeBuildup", "MORE", more, tag=RIME_ENTRY)] if more > 0 else []), [note]
