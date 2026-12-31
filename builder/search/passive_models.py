"""Passive-tree lines whose worth the build decides (COV-B lane): each is a ledger `model:` entry
(ledger/entries/passives-batch3.yaml) read here, with its value worked out again by the bridge on every
calculation (engine/bridge.lua DERIVED.noMercy / DERIVED.rhythmOfIce), so what-ifs see it.

- No Mercy (Witchhunter): "Deal up to 40% more Damage to Enemies based on their missing Concentration". Only Hits
  break Concentration (Witchbane: 100% of Hit damage dealt, Concentration 30% of Life), so the average over a fight
  from full Life follows the build's Hit share of its damage (scratch research no-mercy-concentration.md, RESEARCH8).
- Rhythm of Ice: "6% increased Cast Speed per Spell Echoed Recently, up to 30%": the main spell's echoed casts in
  the past 4 s (KeywordPopups Recently), from its cast rate and its Echo sources (Spell Echo, Zarokh's Refrain, Now
  and Again's chance), not a flat 30% whenever Spell Echo is in the build (research rhythm-of-ice.md, RESEARCH5).
"""

from __future__ import annotations

import math
import re

from builder.search import bosses
from builder.search.models import UNIT, Inputs, Skill, derived, line, number

# No Mercy -------------------------------------------------------------------------------------------------------------

NO_MERCY = "NoMercy"  # flag (the passive) and, as NoMercyMore, the derived "more Damage" % x UNIT
NO_MERCY_MORE = "NoMercyMore"
WITCHBANE = "Witchbane"  # the condition Witchbane's ledger entry switches on (pob-gaps-boss.yaml witchbane-concentration)
NO_MERCY_LINE = re.compile(r"^Deal up to (\d+)% more Damage to (?:Enemies|Targets) based on their missing Concentration$", re.I)
CONCENTRATION = re.compile(r"^(?:Enemies|Targets) have Maximum Concentration equal to (\d+)% of their Maximum Life$", re.I)
BREAK = re.compile(r"^Break (?:enemy|target) Concentration on Hit equal to (\d+)% of Damage Dealt$", re.I)


def no_mercy_more(maximum: float, hit_share: float, concentration: float = 30.0, broken: float = 100.0) -> float:
    """No Mercy's average "more Damage" (%) over a fight from full Life to death, assuming the bonus grows linearly with
    the missing Concentration (the line's "up to ... based on": MEDIUM) and nothing restores it (no 5 s without Hits).

    In units of the boss's Life: hits break Concentration C = concentration% by broken% of the Hit damage dealt, the bonus
    included, so with total damage D dealt (a share h of it Hits) dD/dt = d (1 + B h b D / C) while it ramps (B = the
    maximum, b = broken%). The ramp ends at D1 = C / (h b): t1 = ln(1 + B) / a, a = B h b / C; then the rest at x(1 + B).
    If D1 >= 1 the boss dies on the ramp: t = ln(1 + a) / a. The average multiplier is 1 / t (vs 1 without it).
    Hits only: research no-mercy-concentration.md (h = 1: x1.329, 82% of 40%; h = 0.5: x1.265; h = 0.2: x1.128)."""
    B, h, C, b = maximum / 100.0, min(max(hit_share, 0.0), 1.0), concentration / 100.0, broken / 100.0
    if B <= 0 or h <= 0 or C <= 0 or b <= 0:
        return 0.0
    a = B * h * b / C
    ramp_end = C / (h * b)
    if ramp_end >= 1.0:
        t = math.log1p(a) / a
    else:
        t = math.log1p(B) / a + (1.0 - ramp_end) / (1.0 + B)
    return (1.0 / t - 1.0) * 100.0


def hit_share(stats: dict) -> float:
    """The Hit part of the main skill's damage: TotalDPS (its Hits) over CombinedDPS (Hits, damage over time and
    ailments). No damage: 0. (engine/bridge.lua DERIVED.noMercy works it out the same way.)"""
    combined, hits = number(stats.get("CombinedDPS")), number(stats.get("TotalDPS"))
    if combined <= 0:
        return 0.0
    return min(max(hits / combined, 0.0), 1.0)


def _first(texts: list[str], pattern: re.Pattern, default: float | None) -> float | None:
    for text in texts:
        if m := pattern.match(text.strip()):
            return float(m.group(1))
    return default


def no_mercy_model(inputs: Inputs, stats: dict, texts: list[str]) -> tuple[list[dict], list[dict]]:
    if not inputs.has(NO_MERCY):
        return [], []
    maximum = _first(texts, NO_MERCY_LINE, 0.0) or 0.0
    concentration = _first(texts, CONCENTRATION, None)
    if concentration is None:  # (only Witchbane gives enemies Concentration (checked: RESEARCH8 uses.py over every stat
        # holding "focus", KeywordPopups Concentration; poe2db Witchbane: research no-mercy-concentration.md)
        return [], [{"label": "No Mercy", "value": "not counted",
                     "basis": "enemies have no Concentration without Witchbane, so none is missing", "confidence": "datamined"}]
    broken = _first(texts, BREAK, 100.0) or 0.0
    share = hit_share(stats)
    more = no_mercy_more(maximum, share, concentration, broken)
    when = [{"var": NO_MERCY}, {"var": WITCHBANE}]
    mods = [line("1% more Damage", 1 / UNIT, when=when, per=NO_MERCY_MORE),
            derived(NO_MERCY_MORE, "noMercy", more * UNIT, maximum=maximum, concentration=concentration, broken=broken)]
    note = {
        "label": "No Mercy: average more Damage over the fight", "value": f"{more:.1f}%",
        "basis": f"{share:.0%} of the main skill's damage is Hits (its Hit DPS over its combined DPS); only Hits break "
                 f"Concentration ({broken:g}% of Hit damage, Concentration {concentration:g}% of Life), and the bonus "
                 f"grows with the missing share up to {maximum:g}%: averaged from full Life to death "
                 f"({more / maximum:.0%} of the maximum)" if maximum else "no bonus",
        "play": "Pauses of 5 s or more without Hits (boss phases) restore Concentration and lower it (not counted); other "
                "skills' Hits also break it (only the main skill's counted).",
        "confidence": "theory"}
    return mods, [note]


# Rhythm of Ice --------------------------------------------------------------------------------------------------------

RHYTHM = "RhythmOfIce"  # flag (the passive); RhythmOfIceSpeed: the derived increased Cast Speed % x UNIT
RHYTHM_SPEED = "RhythmOfIceSpeed"
RHYTHM_LINE = re.compile(r"^(\d+)% increased Cast Speed per Spell Echoed Recently, up to (\d+)%$", re.I)
ECHO_CHANCE = re.compile(r"^Cascadable Spells have (\d+)% chance to Echo$", re.I)  # Now and Again
ECHO_EVERY_CAST = ("Spell Echo", "Zarokh's Refrain")  # supports: "Supported Spells Echo" (thrice for Zarokh's, on a cooldown)
RECENTLY = 4.0  # KeywordPopups Recently: "the past 4 seconds"
# A9-3 (AUDIT9): the gem's own quality. GrantedEffectQualityStats: CometPlayer and SkyfallPlayer give
# base_spell_%_chance_to_echo at 500 permille, 0.5% per quality (PoB act_int.lua Comet, other.lua SkyfallPlayer). (checked:
# every quality stat, skill / support stat set, Mod and passive holding a stat with "echo" in its id, 12 Nov: the quality
# stat is on these two only; the passive is Now and Again; Tul's Avalanche below; poe2db Comet, Skyfall.)
QUALITY_ECHO = {"Comet": 0.5, "Skyfall": 0.5}  # % chance to Echo per quality
# Tul's Avalanche (SupportTulsAvalanche): "Supports Cascadable Spells you cast yourself, Sealing them when you Block. The
# Seals are broken when used, each making the Spell Echo. Cannot support skills with a Cooldown" (GemEffects); a Seal
# every 2 Blocks (skill_gain_seal_every_x_hits_blocked 2), up to 4, 1 Echo per Seal broken. Blocks per second as
# models.py's meta-gem block rate: (1 - Evade chance) x Block chance / the boss's time between hits.
TULS_AVALANCHE = "Tul's Avalanche"
TULS_BLOCKS_PER_SEAL = 2.0
# A13-4 (AUDIT13): "... Cannot support skills with a Cooldown or which already gain Seals" (GemEffects
# TulsAvalancheSupport). The game's rule is a skill type: SupportTulsAvalanche excludes HasSeals (ActiveSkillType 186)
# unless it added it itself. HasSeals is added by Expand, Unleash, Zarokh's Revolt and Salvo (and Tul's), and is native
# to Freezing Salvo, a Bow attack (checked: GrantedEffects.AddedActiveSkillTypes and ActiveSkills.ActiveSkillTypes
# holding 186, game 26476662; PoB Data/Skills addSkillTypes / skillTypes HasSeals agrees, same five supports and
# Freezing Salvo). Those five supports are exactly the game's support family "Seal" (SupportGems.Family 51), which
# PoB's gemFamily carries, so a support "already gives Seals" here when its family is Seal. gems.py's one-per-family
# rule already keeps the search from pairing them; this guards imported or hand-built groups.
SEAL_TYPE = "HasSeals"
SEAL_FAMILY = "Seal"


def echo_chance(main: Skill | None, main_types: set[str], main_supports: set[str], texts: list[str],
                by_totem: bool = False, quality: float = 0.0) -> tuple[float, str]:
    """The chance a use of the main skill Echoes, and from what. A Cascadable spell you use yourself: Spell Echo or
    Zarokh's Refrain on it, every use (their PoB data: Cascadable, not Triggered / by proxy / Persistent); else Now and
    Again's "Cascadable Spells have 20% chance to Echo". Zarokh's three Echoes count as one Spell Echoed (LOW: the lower
    reading; research rhythm-of-ice.md)."""
    if main is None or not main.spell or "Cascadable" not in main_types:
        return 0.0, "the main skill isn't a Cascadable spell"
    # (MECHB35, GEM15's routed item: KeywordPopups Cascadable excludes no Triggered spell from Echoing, while Repeat's own
    # text does ("Trigger skills ... cannot Repeat"); so a triggered Cascadable spell keeps Now and Again's and its gem
    # quality's chance, MEDIUM; the Echo supports skip it by their own skill types. A totem's spell stays 0: whether its
    # Echo is "yours" for these lines is UNVERIFIED.)
    if by_totem or {"Persistent", "UsedByProxy"} & main_types:
        return 0.0, "the main spell isn't one you cast yourself (a totem's or by proxy: UNVERIFIED that its Echo counts)"
    triggered = main.triggered or "Triggered" in main_types
    support = None if triggered else next((s for s in ECHO_EVERY_CAST if s in main_supports), None)
    if support:
        return 1.0, support
    passive = sum(float(m.group(1)) for t in texts if (m := ECHO_CHANCE.match(t.strip())))
    own = QUALITY_ECHO.get(main.name, 0.0) * max(quality, 0.0)
    chance = min((passive + own) / 100.0, 1.0)
    if chance > 0:
        parts = ([f"Now and Again {passive:g}%"] if passive > 0 else []) + \
                ([f"{main.name}'s {quality:g}% quality {own:g}%"] if own > 0 else [])
        return chance, f"a {chance:.0%} chance to Echo ({', '.join(parts)})" + (
            "; triggered: Echo supports don't apply, the chance does (MEDIUM)" if triggered else "")
    return 0.0, ("triggered: Echo supports don't apply and nothing else makes it Echo" if triggered
                 else "nothing makes the main spell Echo")


def other_seals(main: Skill | None, main_types: set[str], main_supports: set[str], families=None) -> str:
    """What else gives the main skill Seals (its own HasSeals type, or a Seal-family support other than Tul's
    Avalanche), or "" (A13-4: Tul's Avalanche can't support it then). `families(name)` gives a gem's families."""
    if main is not None and SEAL_TYPE in main_types:
        return main.name
    return next((s for s in sorted(main_supports) if s != TULS_AVALANCHE and families
                 and SEAL_FAMILY in families(s)), "")


def seal_rate(main: Skill | None, main_types: set[str], main_supports: set[str], stats: dict,
              by_totem: bool = False, families=None) -> float:
    """Seals per second Tul's Avalanche gives the main spell (0 without it, or where it can't support the spell)."""
    if TULS_AVALANCHE not in main_supports or main is None or not main.spell or "Cascadable" not in main_types:
        return 0.0
    if main.triggered or by_totem or {"Triggered", "Persistent", "UsedByProxy"} & main_types:
        return 0.0
    if other_seals(main, main_types, main_supports, families):
        return 0.0
    if number(stats.get("Cooldown")) > 0:
        return 0.0
    every = bosses.benefit_skill_time(stats)  # (a "when hit" benefit: one hit per boss skill use, MECHD4 / MECHC11)
    land = 1 - min(number(stats.get("EvadeChance")), 100) / 100
    block = min(number(stats.get("EffectiveBlockChance")), 100) / 100
    return land * block / every / TULS_BLOCKS_PER_SEAL


def echoed_per_second(uses: float, chance: float, seals: float = 0.0) -> float:
    """Spells Echoed per second: the uses that Echo by chance, and of the rest, one per Seal (a use breaks every Seal
    held; several Seals on one use count as one Spell Echoed, the lower reading as for Zarokh's Refrain: LOW)."""
    uses = max(uses, 0.0)
    return uses * chance + (1 - chance) * min(uses, max(seals, 0.0))


def rhythm_speed(per: float, cap: float, rate: float, chance: float, cooldown: float = 0.0, seals: float = 0.0) -> float:
    """Increased Cast Speed (%) from echoed casts per second: per x the spells Echoed in the past 4 s, up to cap. A
    cooldown (Zarokh's Refrain gives one) caps the uses at one per cooldown; Tul's Avalanche's Seals add Echoes."""
    if cooldown > 0:
        rate = min(rate, 1.0 / cooldown)
    return min(cap, per * RECENTLY * echoed_per_second(rate, chance, seals))


def rhythm_model(inputs: Inputs, stats: dict, texts: list[str], main: Skill | None, main_types: set[str],
                 main_supports: set[str], by_totem: bool = False, quality: float = 0.0,
                 families=None) -> tuple[list[dict], list[dict]]:
    if not inputs.has(RHYTHM):
        return [], []
    m = next((m for t in texts if (m := RHYTHM_LINE.match(t.strip()))), None)
    per, cap = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)
    chance, source = echo_chance(main, main_types, main_supports, texts, by_totem, quality)
    seals = seal_rate(main, main_types, main_supports, stats, by_totem, families)
    if seals > 0 and chance < 1:
        source = f"{source if chance > 0 else 'no chance to Echo'}; Tul's Avalanche: {seals:.2f} Seals/s from Blocks"
    elif TULS_AVALANCHE in main_supports and (sealed := other_seals(main, main_types, main_supports, families)):
        source += (f"; Tul's Avalanche gives no Seals: the spell already gains Seals from {sealed}, and Tul's "
                   "Avalanche can't support it then")
    rate, cooldown = number(stats.get("Speed")), number(stats.get("Cooldown"))
    gain = rhythm_speed(per, cap, rate, chance, cooldown, seals)
    when = [{"var": RHYTHM}]
    mods = [line("1% increased Cast Speed", 1 / UNIT, when=when, per=RHYTHM_SPEED),
            derived(RHYTHM_SPEED, "rhythmOfIce", gain * UNIT, per=per, cap=cap, chance=chance, seals=seals)]
    if chance <= 0 and seals <= 0:
        return mods, [{"label": "Rhythm of Ice", "value": "not counted", "confidence": "datamined",
                       "basis": f"{source}; only the main spell's Echoes are counted (an Echo-supported spell you press "
                                "beside it is not: a small undercount when you do)"}]
    uses = min(rate, 1 / cooldown) if cooldown > 0 else rate
    echoed = echoed_per_second(uses, chance, seals)
    return mods, [{
        "label": "Rhythm of Ice: increased Cast Speed", "value": f"{gain:.1f}%",
        "basis": f"the main spell Echoes {echoed:.2f} of its {uses:.2f} uses/s ({source}"
                 f"{f', one use per its {cooldown:.2f} s cooldown' if cooldown > 0 else ''}): "
                 f"{RECENTLY * echoed:.1f} Spells Echoed in the past 4 s x {per:g}%, up to {cap:g}%",
        "play": "Without Echoes on your main spell (or casting it under 1.25 times a second) it gives less.",
        "confidence": "theory"}]


# The hook (builder/search/assumptions.py Assumptions.models) ----------------------------------------------------------

FIELDS = ["TotalDPS", "CombinedDPS", "Speed", "Cooldown", "enemySkillTime", "EvadeChance", "EffectiveBlockChance"]


def main_quality(build, main: Skill | None) -> float:
    """The main skill gem's quality (0 for a skill an item or passive grants)."""
    if main is None or main.group is None:
        return 0.0
    for group in build.groups():
        if group.get("index") == main.group:
            return float(next((g.get("quality") or 0 for g in group["gems"] if g["name"] == main.name), 0))
    return 0.0


def build_models(build, inputs: Inputs, texts: list[str], skills: list[Skill], main: Skill | None,
                 supports: dict[int, list[str]]) -> tuple[list[dict], list[dict]]:
    """The lane's models for the current build: their lines (with derived inputs) and notes."""
    different = different_skills_model(inputs, texts)
    if any(pattern.match(t.strip()) for t in texts for pattern in flask_used_patterns()):
        tree = [e["text"] for e in build.call("sourceLines")["lines"]]  # (tree and items: COV11)
        flask = flask_used_model(tree, flask_uses(build) if any(
            pattern.match(t.strip()) for t in tree for pattern in flask_used_patterns()) else {})
        different = (different[0] + flask[0], different[1] + flask[1])
    if inputs.has(CATEGORY):
        from builder.search.boss_hits import boss_name

        # (the boss the request names, as inner.boss_config passes to resetConfig; else the presets' default)
        boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or boss_name({})
        category = monster_category_model(inputs, texts, boss)
        different = (different[0] + category[0], different[1] + category[1])
    if not (inputs.has(NO_MERCY) or inputs.has(RHYTHM)):
        return different
    from builder.search.models import cast_by_totem

    stats = build.call("stats", fields=FIELDS)
    # (the request's boss: "when hit" benefits read its own cadence, bosses.benefit_skill_time; MECHC11)
    stats = {**stats, "_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT}
    mods, notes = no_mercy_model(inputs, stats, texts)
    if inputs.has(RHYTHM):
        from builder.search.context import skill_types_of

        main_types = set(skill_types_of(build.ctx, main.name)) if main else set()
        main_supports = set(supports.get(main.group, [])) if main and main.group is not None else set()
        more, more_notes = rhythm_model(inputs, stats, texts, main, main_types, main_supports,
                                        bool(main and cast_by_totem(skills, main)), main_quality(build, main),
                                        families=lambda name: set((build.ctx.gems.get(name) or {}).get("families")
                                                                  or []))
        mods, notes = mods + more, notes + more_notes
    return mods + different[0], notes + different[1]


# Emboldening Casts / Enhancing Attacks (AUDIT7 A7-2) ------------------------------------------------------------------
# "12% increased Attack Damage for each different Non-Instant Spell you've used in the past 8 seconds" and its mirror
# for Spell Damage per different Non-Instant Attack. PoB parses both only in part (ModCache leftover text), so never
# applies them. The count of different skills used per 8 s is MECH-B's (MECHB4: models.different_skills_counts, set
# in Assumptions.models as the PoB multipliers Ledger<COUNT_NAME>: the main skill and every other non-instant one the
# build has whose cooldown allows a use per 8 s; triggered, Persistent, totem and instant skills not counted). Read here
# through those multipliers, so the value follows the count (COVB7: the "0 until the count lands" label dropped).
DIFFERENT_LINES = {
    "EmboldeningCasts": (re.compile(r"^(\d+)% increased Attack Damage for each different Non-Instant Spell you've used "
                                    r"in the past 8 seconds$", re.I),
                         "1% increased Attack Damage", "DifferentNonInstantSpells8s", "different Non-Instant Spells"),
    "EnhancingAttacks": (re.compile(r"^(\d+)% increased Spell Damage for each different Non-Instant Attack you've used "
                                    r"in the past 8 seconds$", re.I),
                         "1% increased Spell Damage", "DifferentNonInstantAttacks8s", "different Non-Instant Attacks"),
}


def different_skills_model(inputs: Inputs, texts: list[str]) -> tuple[list[dict], list[dict]]:
    mods, notes = [], []
    for flag, (pattern, text, count, what) in DIFFERENT_LINES.items():
        if not inputs.has(flag):
            continue
        each = sum(float(m.group(1)) for t in texts if (m := pattern.match(t.strip())))
        if each <= 0:
            continue
        # (RAMP5: the count is a real-fight mean x models.UNIT: models.different_skills_counts)
        mods.append(line(text, each / UNIT, when=[{"var": flag}], per=count))
        notes.append({
            "label": f"{'Emboldening Casts' if flag == 'EmboldeningCasts' else 'Enhancing Attacks'}: "
                     f"{each:g}% per {what[10:]} used in 8 s",
            "value": f"{each:g}% x the count",
            "basis": f"{each:g}% per {what[:-1]} used in the past 8 s, times the count of {what} the build uses (the "
                     f"note \"Different Non-Instant {what.split()[-1]} used per 8 s\", PoB multiplier Ledger{count})",
            "play": f"Use each of your {what} at least once every 8 s to keep the count up.",
            "confidence": "theory"})
    return mods, notes


# Tree lines PoB parses but counts wrongly (COVB5) ---------------------------------------------------------------------
# A `pob_wrong` ledger entry whose match hits a passive tree line: the bridge (applyPassiveCorrections, `drop`) removes
# the modifiers PoB parsed from that line on the node and adds the entry's replacement lines instead (none for an empty
# `replace`: a model reads the line). Example: "N% chance to Gain Arcane Surge when you deal a Critical Hit", which PoB
# turns into Arcane Surge held whenever you've crit recently (chance and duration dropped); conditions.py
# arcane_surge_uptime rates it from the build's crits instead (MECHC3).

def wrong_tree_lines(nodes: list[dict]) -> list[dict]:
    """[{id, entry, lines, drop}] for the bridge: each tree line a `pob_wrong` entry covers, with its replacement."""
    from builder.ledger import entries

    wrongs = [e for e in entries() if e.kind == "pob_wrong" and e.pattern is not None]
    found = []
    for node in nodes:
        for stat in node.get("stats") or []:
            for text in stat.split("\n"):
                entry = next((e for e in wrongs if e.pattern.search(text)), None)
                if entry is not None:
                    found.append({"id": node["id"], "entry": entry.id, "lines": entry.translate(text) or [], "drop": text})
    return found


# "If you've used a Life / Mana Flask" tree lines (COVB7; MECHC3's find) ---------------------------------------------
# PoB maps "if you've used a Life Flask in the past 10 seconds" and "if you've used a Mana Flask Recently" to the
# flask-EFFECT conditions UsingLifeFlask / UsingManaFlask (ModParser 1884 / 1886), which CalcPerform (1724-1733) sets
# whenever a Life / Mana flask's slot is active. So the line is on whenever the flask's effect is counted, whether or not
# a flask is used: with Reverie ("Non-Unique Life Flasks apply their Effects constantly", "Cannot use Life Flasks") always
# on and never earned (an OVERCOUNT), and off for a flask used every few seconds whose effect is up under 90% of the fight
# (flasks.ACTIVE_UPTIME; an undercount). A `pob_wrong` entry (passives-batch4.yaml) drops PoB's parse from the node; here
# the line counts for the share of the fight a flask was used within its window: min(1, uses/s x window), the uses being
# MECH-C's flasks.uses_per_second (what the build's generated charges pay for; 0 for Reverie's Life Flask, a constant
# flask, a Mana Flask a Concoction throws, or none equipped), the same count conditions.py gives "when you use a Flask"
# lines. Windows: 10 s as written; Recently is the past 4 s (KeywordPopups Recently). Tree lines (checked: every
# Stats.json id holding "flask" with used / recent / past, and their PassiveSkills and Mods users, game 26476662; PoB's
# ModCache keys holding "used a ... Flask"): Reinvigoration (life_flasks6, 35809: Regenerate 1% of maximum Life per
# Second, 10 s) and Arcane Mixtures (energy_shield_recovery25, 46972: 10% increased Cast Speed, Mana Flask Recently).
# The same life-regen stat is also a unique's mod (UniqueHeartPrefixFlaskLifeRegenForXSeconds, Heart of the Well's
# desecrated variant): since COV11 its pob_wrong entry says item_off, so PoB's parse is switched off on the item too and
# the item's line is read here with the tree's (bridge.sourceLines lists switched-off item lines, rolls applied).
FLASK_USED_LINES = {
    "Life": (re.compile(r"^Regenerate ([\d.]+)% of maximum Life per Second if you've used a Life Flask in the past 10 "
                        r"seconds$", re.I), "Regenerate 1% of maximum Life per second", 10.0, "% of maximum Life regenerated per second"),
    "Mana": (re.compile(r"^([\d.]+)% increased Cast Speed if you've used a Mana Flask Recently$", re.I),
             "1% increased Cast Speed", RECENTLY, "% increased Cast Speed"),
}
# (R10 TREAD2, 1.0 PREVIEW tree GGG 73854d1) The 1.0 tree's "if you've used a Life / Mana Flask in the past 8 seconds"
# lines, which PoB's parser reads not at all (GGG1's tree10_unparsed.tsv): the same reading, an 8 s window. A key's pool
# is its part before ":" (the flask whose uses count). Only the 1.0 tree carries these texts, so no rules10 switch is
# needed (0.5's tree has none of them: checked, GGG1's 0_5 unparsed rows and the 0.5.5h export hold no "in the past 8
# seconds" flask line). Potent Port / Spell Damage and Mana Flask Recovery (Spell Damage), Distilled Power / Lavianga's
# Brew (Mana Cost Efficiency of Attacks: one game line PoB splits after "if you've", so the first half is matched alone
# too), Weary Traveller (Deflection), Hale Traveller (Evasion), Succour (Life Regeneration rate), Altered Brain
# Chemistry (Mana Recovery rate).
FLASK_PAST_8 = r" in the past 8 seconds"
FLASK_USED_LINES.update({
    "Mana:Spell Damage": (re.compile(r"^([\d.]+)% increased Spell Damage if you've used a Mana Flask" + FLASK_PAST_8 + "$", re.I),
                          "1% increased Spell Damage", 8.0, "% increased Spell Damage"),
    "Mana:Attack cost": (re.compile(r"^([\d.]+)% increased Mana Cost Efficiency of Attacks if you've(?: used a Mana Flask"
                                    + FLASK_PAST_8 + ")?$", re.I),
                         "1% increased Mana Cost Efficiency of Attacks", 8.0, "% increased Mana Cost Efficiency of Attacks"),
    "Mana:Recovery": (re.compile(r"^([\d.]+)% increased Mana Recovery Rate if you've used a Mana Flask" + FLASK_PAST_8 + "$", re.I),
                      "1% increased Mana Recovery rate", 8.0, "% increased Mana Recovery rate"),
    "Life:Deflection": (re.compile(r"^([\d.]+)% increased Deflection Rating if you've used a Life Flask" + FLASK_PAST_8 + "$", re.I),
                        "1% increased Deflection Rating", 8.0, "% increased Deflection Rating"),
    "Life:Evasion": (re.compile(r"^([\d.]+)% increased Evasion Rating if you've used a Life Flask" + FLASK_PAST_8 + "$", re.I),
                     "1% increased Evasion Rating", 8.0, "% increased Evasion Rating"),
    "Life:Regeneration": (re.compile(r"^([\d.]+)% increased Life Regeneration rate if you've used a Life Flask" + FLASK_PAST_8
                                     + "$", re.I), "1% increased Life Regeneration rate", 8.0,
                          "% increased Life Regeneration rate"),
})


# (TREAD3, 1.0 PREVIEW (GGG 73854d1) tree lines PoB can't read) the 1.0 tree's "if you've used a (Life / Mana) Flask in the
# past 8 seconds" lines (GGG1: "in the past 8 seconds" is 60 lines on 1.0's tree, 5 on 0.5's), each at the share of the
# fight the build's own flask uses keep it on, as FLASK_USED_LINES. "a Flask" (no kind): a Life or a Mana Flask (Charms
# aren't Flasks: KeywordPopups); its share is 1 - (1 - Life's) x (1 - Mana's) (the two kinds' windows taken as
# independent: between their sum, if they never overlap, and the larger one, MEDIUM).
# (TREADM1 merge: ONE table. TREAD3's rows join FLASK_USED_LINES under "<pool>:<what>" keys, pool "Any" = either flask;
# a line two lanes read (TREAD3's and TREAD4's "Attack Speed if you've used a Flask") is one key, so read once. The guard
# test tests/test_treadm1_overlap.py fails if any 1.0 tree line is matched by two of these patterns.)
FLASK_USED_LINES.update({
    "Life:Accuracy": (re.compile(r"^(\d+(?:\.\d+)?)% increased Accuracy Rating if you've used a Life Flask in the past 8 "
                                 r"seconds$", re.I), "1% increased Accuracy Rating", 8.0, "% increased Accuracy Rating"),
    "Mana:Cast Speed": (re.compile(r"^(\d+(?:\.\d+)?)% increased Cast Speed if you've used a Mana Flask in the past 8 "
                                   r"seconds$", re.I), "1% increased Cast Speed", 8.0, "% increased Cast Speed"),
    "Any:Attack Speed": (re.compile(r"^(\d+(?:\.\d+)?)% increased Attack Speed if you've used a Flask in the past 8 "
                                    r"seconds$", re.I), "1% increased Attack Speed", 8.0, "% increased Attack Speed"),
    "Any:Elemental Attack Damage": (re.compile(r"^(\d+(?:\.\d+)?)% increased Elemental Damage with Attack Skills if "
                                               r"you've used a Flask in the past 8 seconds$", re.I),
                                    "1% increased Elemental Damage with Attack Skills", 8.0,
                                    "% increased Elemental Damage with Attack Skills"),
})


def flask_used_patterns() -> list:
    """Every "if you've used a Flask" line pattern the flask-used model reads (0.5's and the 1.0 tree's)."""
    return [pattern for pattern, *_ in FLASK_USED_LINES.values()]


def flask_uses(build) -> dict[str, tuple[float, str]]:
    """{"Life" / "Mana": (uses per second, how)} of the build's Life and Mana flask (flasks.uses_per_second)."""
    from builder.search.flasks import FLASK_SLOTS, Charges, uses_per_second

    gain = Charges.of(build)  # (with the request's boss preset's add kills: flasks gain half a charge per add, MECHC9)
    found = {}
    for slot, pool in FLASK_SLOTS.items():
        item = build.equipped.get(slot)
        if item is None:
            found[pool] = (0.0, f"no {pool} Flask equipped")
            continue
        info = build.call("flaskData", raws=[item.raw])["results"][0]
        found[pool] = uses_per_second(info, gain, item.raw, pool)
    return found


def flask_used_share(uses: float, window: float) -> float:
    """The share of the fight a flask was used within the past `window` s, uses evenly spaced."""
    return max(0.0, min(1.0, uses * window))


def flask_used_model(tree_texts: list[str], uses: dict[str, tuple[float, str]]) -> tuple[list[dict], list[dict]]:
    """The tree's "if you've used a Life / Mana Flask" lines at the share of the fight the build's flask uses keep them
    on (PoB's parse of them is dropped by the pob_wrong entry)."""
    mods, notes = [], []
    for key, (pattern, text, window, what) in FLASK_USED_LINES.items():
        pool = key.split(":")[0]  # (TREAD2: "Life:Evasion" is a Life Flask line; "Any:..." either flask)
        value = sum(float(m.group(1)) for t in tree_texts if (m := pattern.match(t.strip())))
        if value <= 0:
            continue
        if pool == "Any":  # (TREAD3) a Life or a Mana Flask: either kind's uses (the note above TREAD3's rows)
            life, life_how = uses.get("Life", (0.0, "no Life Flask equipped"))
            mana, mana_how = uses.get("Mana", (0.0, "no Mana Flask equipped"))
            rate, how = life + mana, f"Life {life:.3f}/s ({life_how}) + Mana {mana:.3f}/s ({mana_how})"
            share = 1 - (1 - flask_used_share(life, window)) * (1 - flask_used_share(mana, window))
        else:
            rate, how = uses.get(pool, (0.0, f"no {pool} Flask equipped"))
            share = flask_used_share(rate, window)
        kind = "Life or Mana" if pool == "Any" else pool
        if share > 0:
            mods.append(line(text, value * share))
        notes.append({
            "label": f"{value:g}{what} if you've used a {'' if pool == 'Any' else pool + ' '}Flask in the past {window:g} s",
            "value": f"{value * share:.2f}% on average ({share:.0%} of the fight)",
            "basis": f"{kind} Flask uses {rate:.3f}/s ({how}) x {window:g} s, up to 1: on {share:.0%} of the fight "
                     f"(PoB: on whenever the {kind} Flask's effect is counted, used or not)",
            "play": f"Use your {kind} Flask at least once every {window:g} s (it needs charges for that) to keep it on: "
                    f"without it 0, with it {value:g}{what}.",
            "confidence": "theory"})
    return mods, notes



# (R10 TREAD4, 1.0 PREVIEW tree GGG 73854d1) More of the 1.0 tree's "if you've used a [Life / Mana] Flask in the past 8
# seconds" lines PoB reads not at all (GGG1's tree10_unparsed.tsv; CLAIMS part D), read as TREAD2's block reads its own:
# the line's value x the share of the fight the flask was used within 8 s (flask_used_share at flasks.uses_per_second; 0
# with no such flask). "Any:" is "a Flask", either one (flask_used_model's "Any" share: the two windows' union). (TREADM1 merge: TREAD4's
# own "Any:Attack Speed" row and its with_either() are dropped: TREAD3's identical row above and the model's one "Any"
# share read that line once; the numbers are the same, 1 - (1 - Life's) x (1 - Mana's).) Only the 1.0 tree
# carries these texts. Nodes (1_0 tree): Hale Heart / Lifelong Leech (Life Leeched), Liquid Courage (6% Attack Speed with
# any Flask, 25% Damage with a Life Flask), the 20% Damage notable, Blood Price (Mana costs as Life), the Recover on Kill
# notable, and the three "2% / 20% of Damage is taken from Mana before Life if you've" nodes (PoB splits the line after
# "if you've": the first half carries the number and is matched alone, as TREAD2's Mana Cost Efficiency line). A cost
# conversion and Life on Kill scaled by the share are averages over the fight (MEDIUM). Probe POE2T19953: each PoB text
# below parses whole.
FLASK_USED_LINES.update({
    "Life:Damage": (re.compile(r"^([\d.]+)% increased Damage if you've used a Life Flask in the past 8 seconds$", re.I),
                    "1% increased Damage", 8.0, "% increased Damage"),
    "Life:Leech": (re.compile(r"^([\d.]+)% increased amount of Life Leeched if you've used a Life Flask in the past 8 "
                              r"seconds$", re.I), "1% increased amount of Life Leeched", 8.0,
                   "% increased amount of Life Leeched"),
    "Life:Cost": (re.compile(r"^([\d.]+)% of Skill Mana costs Converted to Life Costs if you've used a Life Flask in the "
                             r"past 8 seconds$", re.I), "1% of Skill Mana Costs Converted to Life Costs", 8.0,
                  "% of Skill Mana costs Converted to Life Costs"),
    "Life:Kill": (re.compile(r"^Recover ([\d.]+)% of maximum Life on Kill if you(?:'ve| have) used a Life Flask in the "
                             r"past 8 seconds$", re.I), "Recover 1% of maximum Life on Kill", 8.0,
                  "% of maximum Life recovered on Kill"),
    "Mana:Before Life": (re.compile(r"^([\d.]+)% of Damage is taken from Mana before Life if you've(?: used a Mana Flask "
                                    r"in the past 8 seconds)?$", re.I), "1% of Damage is taken from Mana before Life", 8.0,
                         "% of Damage taken from Mana before Life"),
})

# "against Demons / Humanoids / ..." tree lines against the boss's one Monster Category (COVB7) -------------------------
# KeywordPopups MonsterCategory: "Every Monster has exactly one Monster Category. These are Humanoid, Beast, Undead,
# Construct, Demon and Eldritch." PoB parses each line only in part (ModCache leftover " against Demons " and so on), so
# never applies it. Here a line counts as its plain form ("N% increased Damage") for the share of the fight the boss is
# of that category: the boss preset's `category` (MECH-A's builder/search/bosses.py: a category name, or {category: share
# of the fight} for a boss whose forms differ, as the King in the Mists' 43% Humanoid / 57% Demon by Life, RESEARCH23
# #147), else the manager's ruling on RESEARCH23 #138 below (poe2db's category field, HIGH; the earlier ("Demon",
# "Humanoid") tags are not what the lines test: never both). A boss with no known category: 0, labelled (UNVERIFIED).
# Tree lines (checked: every PassiveSkills stat id holding demon / humanoid / construct / undead / beast / monster_categ,
# game 26476662, and ModCache's keys ending in those words): the Hunter notable (mercenary5) and the smalls mercenary1-4,
# Necromantic Ward's damage against Undead (mercenary9). Not here: Hunting Companion's Culling Strike against Beasts and
# Zealous Inquisition's explosion chance doubled against Undead and Demons (a kill effect). Item mods with the same
# wording: none (checked: Mods' stats with _vs_ / against_ a category: only physical damage taken from Beasts, COV-A's).
CATEGORY = "MonsterCategoryLines"  # the ledger flag (passives-batch4.yaml passives-model-monster-category)
CATEGORY_LINE = re.compile(r"^(\d+)% increased (Damage|Critical Hit Chance|Duration of Ailments|Immobilisation buildup) "
                           r"(?:against|on) (Demons|Humanoids|Beasts|Constructs|Undead (?:Enemies|Targets))$", re.I)
CATEGORY_TEXT = {"damage": "1% increased Damage", "critical hit chance": "1% increased Critical Hit Chance",
                 "duration of ailments": "1% increased Duration of Ailments on Enemies",
                 "immobilisation buildup": "1% increased Immobilisation buildup"}
CATEGORY_NAME = {"demons": "Demon", "humanoids": "Humanoid", "beasts": "Beast", "constructs": "Construct",
                 "undead enemies": "Undead", "undead targets": "Undead"}
# The manager's ruling on RESEARCH23 #138 (monster-category-one-per-boss.md) and #147 (the King's split), until the
# presets carry `category` themselves (asked of MECH-A).
BOSS_CATEGORY = {
    "Arbiter of Ash": "Demon", "Xesht, We That Are One": "Demon", "The Bodach": "Demon", "Vessel of Kulemak": "Demon",
    "Atziri, the Red Queen": "Demon", "Atziri, the Fell Serpent": "Demon", "The Raven Trickster": "Humanoid",
    "Olroth, Origin of the Fall": "Undead", "Zarokh, the Temporal": "Construct",
    "The King in the Mists": {"Humanoid": 0.43, "Demon": 0.57},
}


def boss_categories(name: str) -> tuple[dict[str, float], str]:
    """({Monster Category: share of the fight}, where from) for the boss preset `name`."""
    try:
        from builder.search import bosses
        boss = bosses.PRESETS.get(name)
    except ImportError:
        boss = None
    found, source = getattr(boss, "category", None), "the boss preset's category"
    if not found:
        found, source = BOSS_CATEGORY.get(name), "RESEARCH23 #138 / #147 (poe2db's category field)"
    if isinstance(found, str):
        return {found: 1.0}, source
    return (dict(found), source) if found else ({}, "no Monster Category known for this boss (UNVERIFIED)")


def monster_category_model(inputs: Inputs, texts: list[str], boss: str) -> tuple[list[dict], list[dict]]:
    if not inputs.has(CATEGORY):
        return [], []
    shares, source = boss_categories(boss)
    totals: dict[tuple[str, str], float] = {}
    for t in texts:
        if m := CATEGORY_LINE.match(t.strip()):
            key = (m.group(2).lower(), CATEGORY_NAME[m.group(3).lower()])
            totals[key] = totals.get(key, 0.0) + float(m.group(1))
    mods, notes = [], []
    for (what, category), value in totals.items():
        share = shares.get(category, 0.0)
        if share > 0:
            mods.append(line(CATEGORY_TEXT[what], value * share))
        on = ("on all fight" if share >= 1 else f"on {share:.0%} of the fight" if share > 0 else "off")
        notes.append({
            "label": f"{value:g}% increased {CATEGORY_TEXT[what][13:]} against "
                     f"{next(k for k, v in CATEGORY_NAME.items() if v == category).title()}",
            "value": f"{value * share:g}%" + ("" if share in (0, 1) else " on average"),
            "basis": f"{boss} is {', '.join(f'{c} ({s:.0%})' for c, s in shares.items()) or 'of no known category'} "
                     f"({source}; one Monster Category per monster, KeywordPopups MonsterCategory): {on}",
            "confidence": "MEDIUM-HIGH" if shares else "UNVERIFIED"})
    return mods, notes
