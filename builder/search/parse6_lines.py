"""(PARSE6, 16 Dec 2026) 1.0 unique lines ITEMS18 routed with no reader (checked: scratch/parse6/readers2.sh over parse-3
and the open lane tips mech-r1, gem-10, items-17, pbexport-8, roles-1, rel-6, ui-14, seedfix-1, quest-1, import-1, t184,
finalize-3, origin/main, builder engine ledger; the no-model real-PoB screens POE2T29751-29754 on Lightning Arrow, Skeletal
Warrior, Raise Zombie and Shield Charge: none of these lines moved the score, a condition or a note, except the Full Life
line's text gate, below).

- Redblade Banner (1.0.0 patch notes line 1908): "Gain Redblade Ferocity for 8 seconds when your Warcry counts at least 20
  Power"; Redblade Ferocity (KeywordPopups RedbladeFerocity): "your Shield Skills always Critically Hit for 8 seconds";
  the patch notes: "cannot be refreshed while active".
- Death's Harp: "Projectile Attacks with this weapon advance Death's Chords" (KeywordPopups DeathsChords).
- The Honoured Dead: "Targets you Fully Armour Break count as on Full Life".
"""
from __future__ import annotations

import math
import re

from builder.search.models import raw_mod
from builder.search.traced import steps as whole_steps

# --- Redblade Ferocity -------------------------------------------------------------------------------------------------
# The trigger: a Warcry use that counts >= 20 Power. A Unique monster "always has 20 Power" (KeywordPopups Power,
# 27404403), so a Warcry that reaches the lone boss meets 20 by itself (more with the Banner's own "Enemies in your
# Presence have double Power", read by models.boss_power). A Warcry whose area falls short of the boss counts no Power
# (MECHB51, models.warcry_range_mods) and gives nothing. The rate is the build's own Warcry uses (their cooldowns, else
# a chosen press rate: conditions.skill_use_rate), none: 0 (CLAUDE.md, no flat rate). The buff lasts N s and can't be
# refreshed while active, so with uses every T s (a Warcry on its cooldown is periodic; several Warcries taken as evenly
# spread: MEDIUM) a new one starts at the first use after it ends: up = N / (T x ceil(N / T)). Its effect: the build's
# Shield Skills (SkillType ShieldSkill) always Critically Hit, given as the crit-chance blend Nebuloch / the Shrines use
# (up x 100 + (1 - up) x PoB's own chance; CritChance OVERRIDE on the main skill).
REDBLADE = re.compile(r"^Gain Redblade Ferocity for (\d+(?:\.\d+)?) seconds when your Warcry counts at least (\d+) Power$",
                      re.I)
SHIELD_SKILL = "ShieldSkill"
# A Shield Skill: 1.0's SkillType ShieldSkill. The tool's gem types still carry 0.5's RequiresShield for some (Shield
# Charge, Shield Wall: scratch/parse6/skilltypes.py), and no 1.0 skill carries RequiresShield; so either type, or one of
# the 14 player skills the 1.0 overlay types ShieldSkill (checked: scratch/parse6/shieldtypes.py over
# data/pob-data-1_0/game-27404403/Data/Skills, every skill with either type).
SHIELD_TYPES = frozenset({SHIELD_SKILL, "RequiresShield"})
SHIELD_SKILLS_10 = frozenset({"Fortifying Cry", "Shield Wave", "Magma Barrier", "Magma Spray", "Resonating Shield",
                              "Shield Charge", "Shield Wall", "Shield Throw", "Arcane Parry", "Arcane Wave", "Parry",
                              "Raise Shield", "Soaring Midnight", "Embrace The Fall"})


def shield_skill(name: str, types: set[str]) -> bool:
    return bool(SHIELD_TYPES & set(types)) or name in SHIELD_SKILLS_10
UNIQUE_POWER = 20.0  # KeywordPopups Power: "Unique monsters always have 20 Power"


def redblade_uptime(texts: list[str], uses: float, boss_power: float, how: str) -> tuple[float, str]:
    """(share of the fight Redblade Ferocity is up, how) from `uses` Warcry uses a second that reach the boss and its
    counted `boss_power`."""
    got = [(float(m.group(1)), float(m.group(2))) for t in texts if (m := REDBLADE.match(t.strip()))]
    if not got:
        return 0.0, ""
    seconds, need = max(got)
    if boss_power < need:
        return 0.0, f"your Warcries count {boss_power:g} Power from the boss, below {need:g}: 0"
    if uses <= 0:
        return 0.0, f"no Warcry use reaches the boss ({how}): 0"
    gap = 1.0 / uses
    up = min(1.0, seconds / (gap * whole_steps(seconds / gap)))
    return up, (f"{uses:.3g} Warcry uses a second reaching the boss ({how}), {boss_power:g} Power counted (a Unique has "
                f"20, KeywordPopups Power): each {seconds:g} s buff, not refreshed while active, starts at the first use "
                f"after the last ends: up {up:.0%} of the fight")


def crit_blend(crit_now: float, *shares: float) -> float:
    """The mean critical chance (%) when each share of the uses always Critically Hits (independent sources)."""
    miss = 1.0 - min(max(crit_now, 0.0), 100.0) / 100
    for s in shares:
        miss *= 1.0 - min(max(s, 0.0), 1.0)
    return 100.0 * (1.0 - miss)


# --- Death's Chords ----------------------------------------------------------------------------------------------------
# KeywordPopups DeathsChords (27404403): "Using Projectile Attacks while wielding Death's Harp advances Death's Chords.
# Each Chord provides a different benefit: 1st Hits with this Attack inflict Bleeding; 2nd ... Impale targets; 3rd ... are
# always Critical Hits; 4th This Attack Leeches 100% of Hit Damage as Life; 5th Arrows from this Attack Pierce all
# targets; 6th You gain 2 Reaper's Touch; 7th Grants all previous Chord effects". READING (MEDIUM-LOW, UNVERIFIED): after
# the 7th the cycle starts again at the 1st, so each effect is on 2 uses in 7 (its own Chord and the 7th). Every use of
# the build's Projectile Attacks advances it; uses mixed between skills keep 2 in 7 a use on average. On the main skill
# (a Projectile Attack): Bleed, Impale and crit as chance blends over PoB's own chance; Leech as a mean 2/7 x 100% of Hit
# damage (DamageLifeLeech BASE; PoB's leech rate caps still apply). Pierce: the lone boss is the one target, nothing to
# pass through (a Chain / Fork interaction not counted: LOW). Reaper's Touch: spent only on Normal / Magic targets
# (PARSE5's check, KeywordPopups ReapersTouch), so it counts on maps: missing8 section 26.
DEATHS_CHORDS = re.compile(r"^Projectile Attacks with this weapon advance Death's Chords$", re.I)
CHORDS = 7
CHORD_SHARE = 2.0 / CHORDS


def chords_on(texts: list[str], main_types: set[str]) -> bool:
    return (any(DEATHS_CHORDS.match(t.strip()) for t in texts)
            and "Attack" in main_types and "Projectile" in main_types)


def chord_chance(now: float) -> float:
    """The BASE to add so a chance `now` (%) becomes 1 - (1 - now)(1 - 2/7)."""
    now = min(max(now, 0.0), 100.0)
    return CHORD_SHARE * (100.0 - now)


def chords_model(main_name: str, bleed_now: float, impale_now: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Death's Chords on the main skill; the crit share is blended by the caller (crit_blend)."""
    share = CHORD_SHARE
    mods = [raw_mod("BleedChance", "BASE", round(chord_chance(bleed_now), 3), skill=main_name, tag="DeathsChords"),
            raw_mod("ImpaleChance", "BASE", round(chord_chance(impale_now), 3), skill=main_name, tag="DeathsChords"),
            raw_mod("DamageLifeLeech", "BASE", round(100.0 * share, 3), skill=main_name, tag="DeathsChords")]
    return mods, [{
        "label": "Death's Harp: Death's Chords*",
        "value": (f"{share:.0%} of uses each: Bleed (chance {bleed_now:.0f}% -> {bleed_now + chord_chance(bleed_now):.0f}%), "
                  f"Impale ({impale_now:.0f}% -> {impale_now + chord_chance(impale_now):.0f}%), always Critical, "
                  f"Leech 100% of Hit damage"),
        "confidence": "MEDIUM-LOW",
        "basis": ("each use of a Projectile Attack advances the 7 Chords (KeywordPopups DeathsChords); each effect is on "
                  "its own Chord and the 7th, so 2 uses in 7 (READING: the cycle restarts after the 7th, UNVERIFIED). "
                  "Pierce: one target, nothing to pass through; Reaper's Touch: its own row (maps). PoB doesn't read "
                  "the line (0 before)"),
        "play": f"without it none of these; with it {share:.0%} of your Projectile Attacks Bleed, Impale, crit and Leech"}]


# --- Spinehail: Bow Attacks Sacrifice a random Reviving Minion -----------------------------------------------------------
# Spinehail (1.0 quiver, tool_uniques): "Bow Attacks Sacrifice a random Reviving Minion to fire (2-3) additional Arrows",
# "Bow Attacks that Sacrifice a Minion are Pinning", "Bow Attacks that Sacrifice a Minion Gain (30-40)% of Damage as Extra
# Physical Damage". Each use of the main Bow Attack Sacrifices one of your Reviving minions if one is alive (KeywordPopups
# Sacrifice: Sacrificing minion Life can kill it; Reviving: it revives after the shared timer). The Sacrifices are a kill
# source in models.minion_deaths (BOW_SACRIFICE_STAT), so the minions' alive share (minion_alive_model) and other
# Revive readers (the Unholy Might lines) see them; the share of Bow uses that find a living minion is minion_deaths'
# revival cap factor (the same N r / (N + T r) form, all kill sources together). No Reviving minion: 0. Those uses fire
# the extra Arrows (PoB's own "Bow Attacks fire an additional Arrow", ProjectileCount, scaled by count x share: a mean,
# MEDIUM) and gain the extra Physical (DamageGainAsPhysical BASE x share). "are Pinning": not scored (what it adds on a
# boss is UNVERIFIED: KeywordPopups Pinned is a buildup; a control effect; LOW, named in the note).
SPINEHAIL_ARROWS = re.compile(r"^Bow Attacks Sacrifice a random Reviving Minion to fire (\d+) additional Arrows$", re.I)
SPINEHAIL_GAIN = re.compile(r"^Bow Attacks that Sacrifice a Minion Gain (\d+(?:\.\d+)?)% of Damage as Extra Physical Damage$",
                            re.I)
SPINEHAIL_PIN = re.compile(r"^Bow Attacks that Sacrifice a Minion are Pinning$", re.I)


def spinehail_model(texts: list[str], main_name: str, bow: tuple[float, str], found: float,
                    how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `bow` the main Bow Attack's (uses a second, how) (BOW_SACRIFICE_STAT; (0, "") if the main isn't a
    Bow Attack), `found` the share of kill attempts that find a living Reviving minion (minion_deaths' `out`)."""
    from builder.search.models import line

    arrows = sum(int(m.group(1)) for t in texts if (m := SPINEHAIL_ARROWS.match(t.strip())))
    gain = sum(float(m.group(1)) for t in texts if (m := SPINEHAIL_GAIN.match(t.strip())))
    if arrows <= 0:
        return [], []
    label = "Spinehail: Bow Attacks Sacrifice a Reviving Minion*"
    uses = bow[0] if bow else 0.0
    if uses <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"{main_name} isn't a Bow Attack with a use rate: no Sacrifice, nothing gained",
                     "play": "Use a Bow Attack as the main skill with Reviving minions out"}]
    share = min(max(found, 0.0), 1.0)
    if share <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"no Reviving minion to Sacrifice ({how}): 0",
                     "play": "Keep Reviving minions (Skeletal Warriors, ...) for Spinehail to Sacrifice"}]
    mods = [line("Bow Attacks fire an additional Arrow", arrows * share, skill=main_name, tag="Spinehail")]
    if gain > 0:
        mods.append(raw_mod("DamageGainAsPhysical", "BASE", round(gain * share, 3), skill=main_name, tag="Spinehail"))
    pin = any(SPINEHAIL_PIN.match(t.strip()) for t in texts)
    return mods, [{
        "label": label, "value": f"{share:.0%} of {main_name}'s uses: +{arrows} Arrows" + (f", {gain:g}% as Physical" if gain else ""),
        "confidence": "MEDIUM",
        "basis": (f"{uses:.2f} uses/s ({bow[1]}) each Sacrifice a living Reviving minion; {share:.0%} find one, the rest "
                  f"wait on the shared revive timer ({how}); their deaths also cut the minions' alive share "
                  "(minion_alive_model)" + ("; 'are Pinning' not scored (UNVERIFIED on a boss, LOW)" if pin else "")
                  + "; PoB doesn't read the lines (0 before)"),
        "play": (f"without minions nothing; with Reviving minions out {share:.0%} of your Bow uses fire +{arrows} Arrows "
                 "(each Sacrifices a minion: they spend more time reviving)")}]


# --- Hand of Weeping Black: Raised Zombies --------------------------------------------------------------------------------
# Hand of Weeping Black (1.0 sceptre, tool_uniques): "Raise Zombie does not Consume a Corpse or Power Charge", "Raised
# Zombies are always empowered", "Raised Zombies have infinite Duration", "Take Physical Damage equal to 20% of your
# maximum Life plus maximum Energy Shield when you Raise a Zombie". Raise Zombie (1.0 ActiveSkills / PoB act_int.lua):
# "Consume a Corpse or Power Charge to create a short-lived Zombie. Zombies created from Power Charges are Empowered and
# also create two additional non-empowered Zombies"; limit 10 (base_number_of_zombies_allowed). With the unique, every
# raise is paid for by nothing: one zombie a raise (READING: nothing is consumed, so not the Power Charge's extra two;
# UNVERIFIED), Empowered by the "always" line (its % more hits, power_charged_zombie_hit_damage_+%_final, and the boss's
# kill rate on an Empowered one, MECHB109's). With infinite Duration a zombie stands until the boss kills it: alive =
# min(limit, raises a second x its life 1 / k); none killed (k = 0): the full limit, raised once (MEDIUM). Raises: the
# build's own (Assumptions.zombies_alive: its cast rate as the main, else skill_use_rate's press choice); none with
# zombies dying: 0 kept (no flat rate). Without the infinite line the Duration stays PoB's (zombie_life_span). The self
# damage per raise: the raises needed to hold them (min(raises, limit / life): at the limit a raise makes nothing) x N%
# of Life + ES, a second, given to PoB as PhysicalDegen (as Runic Reprieve's: CalcDefence's degen, over the Physical
# damage-over-time taken multiplier), so the defences and recovery carry it (a round behind: build.weeping_selfhit).
WEEPING_FREE = re.compile(r"^Raise Zombie does not Consume a Corpse or Power Charge$", re.I)
WEEPING_EMPOWERED = re.compile(r"^Raised Zombies are always empowered$", re.I)
WEEPING_INFINITE = re.compile(r"^Raised Zombies have infinite Duration$", re.I)
WEEPING_SELF_HIT = re.compile(r"^Take Physical Damage equal to (\d+)% of your maximum Life plus maximum Energy Shield when "
                              r"you Raise a Zombie$", re.I)


def weeping_on(texts: list[str]) -> bool:
    return any(p.match(t.strip()) for t in texts for p in (WEEPING_FREE, WEEPING_EMPOWERED, WEEPING_INFINITE))


def weeping_zombies(texts: list[str], raises: float, limit: float, duration: float, empowered_more: float,
                    killed: tuple[float, float] | None, pool: float = 0.0,
                    fight: float = 0.0) -> tuple[float, str, float] | None:
    """(zombies alive, hit-weighted; how; your self damage a second) under Hand of Weeping Black's lines, or None without
    them (the plain model). `killed` (plain, Empowered) kills a second on one zombie (MECHB109); `pool` Life + ES;
    `fight` the fight's seconds (flasks.fight_length): with none killed, min(limit, raises x fight) stand, and the raises
    that build them up are charged over it (A67-369)."""
    import math as _m

    if not weeping_on(texts):
        return None
    free = any(WEEPING_FREE.match(t.strip()) for t in texts)
    empowered = any(WEEPING_EMPOWERED.match(t.strip()) for t in texts)
    infinite = any(WEEPING_INFINITE.match(t.strip()) for t in texts)
    if not free:
        return None  # (without the free raise the supply still pays: the plain model, the other lines as PoB reads them)
    limit = max(limit, 0.0) or 10.0
    k = max((killed or (0.0, 0.0))[1 if empowered else 0], 0.0)
    life = _m.inf if infinite else max(duration, 0.0)
    span = (1.0 / k if k > 1e-12 else _m.inf) if infinite else (life if k <= 1e-12 else (1 - _m.exp(-k * life)) / k)
    if raises <= 0:  # (A67-369, AUDIT98 404z: no raise, no zombie, even when none would die)
        count, made = 0.0, "no raise rate: no zombie raised, 0 (no flat rate)"
    elif span == _m.inf:
        # (A67-369 residual, AUDIT99 405c / 405g NIT) none killed: they build up at the raise rate to the limit; the
        # fight's average count (made = min(limit, raises x fight) raises, each charged once below)
        made_n = min(limit, raises * fight) if fight > 0 else limit
        if fight <= 0:
            count = limit
        elif raises * fight <= limit:
            count = raises * fight / 2
        else:
            count = limit - limit * limit / (2 * raises * fight)
        made = (f"none killed and none expire: {count:.2f} on average over a {fight:.0f} s fight ({raises:.3f} "
                f"raises/s, {made_n:g} raised, at most {limit:g}; MEDIUM)" if fight > 0 else
                f"none killed and none expire: all {limit:g} stand once raised (no fight length read; MEDIUM)")
    else:
        count = min(limit, raises * span)
        made = f"{raises:.3f} raises/s x {span:.2f} s each = {raises * span:.2f}, at most {limit:g}"
    weight = 1.0 + (max(empowered_more, 0.0) / 100 if empowered else 0.0)
    selfhit = sum(float(m.group(1)) for t in texts if (m := WEEPING_SELF_HIT.match(t.strip())))
    cost, lost = "", 0.0
    if selfhit and raises > 0 and pool > 0 and span == _m.inf and fight > 0:
        # (A67-369) none killed: the `limit` raises that build them up, once a fight, still cost their self damage
        lost = made_n / fight * selfhit / 100 * pool
        cost = (f"; each raise costs {selfhit:g}% of Life + ES as Physical damage ({made_n:g} raises to build them up over "
                f"a {fight:.0f} s fight: {lost:,.0f} a second, taken as a Physical degen in the defences)")
    elif selfhit and raises > 0 and pool > 0 and span != _m.inf:
        needed = min(raises, limit / span)  # (at the limit a raise makes nothing: the player raises only to replace)
        lost = needed * selfhit / 100 * pool
        cost = (f"; each raise costs {selfhit:g}% of Life + ES as Physical damage ({needed:.3f} raises/s to hold them: "
                f"{lost:,.0f} a second, taken as a Physical degen in the defences)")
    return count * weight, ("Hand of Weeping Black: every raise free (no corpse or Power Charge: one zombie each, READING), "
                            + ("each Empowered (hits x%.2f), " % weight if empowered else "")
                            + ("infinite Duration, " if infinite else f"{duration:g} s Duration, ")
                            + (f"the boss kills one at {k:.4f}/s; " if k > 0 else "")
                            + made + cost), lost


# --- The Honoured Dead: Fully Broken targets count as on Full Life -----------------------------------------------------
# The boss is on Full Life in its own window (MECH97: Conditions._enemy_full_life, while its Energy Shield is stripped)
# and, with this line, whenever it is Fully Armour Broken (the Armour Broken box's share: conditions._armour_broken, a
# round behind). The two as independent in time (MEDIUM): 1 - (1 - window)(1 - broken). The line alone reads nothing
# (only the build's "on Full Life" lines and supports gain from the box; the box's own DPS probe weighs them).
HONOURED_FULL_LIFE = re.compile(r"^Targets you Fully Armour Break count as on Full Life$", re.I)


def honoured_full_life(found: tuple[float, str], texts: list[str], broken: float) -> tuple[float, str]:
    """The boss's Full Life (share, how) from Conditions._enemy_full_life's `found`, widened by the Fully Broken share."""
    share, how = found
    if not any(HONOURED_FULL_LIFE.match(t.strip()) for t in texts):
        return found
    broken = min(max(float(broken or 0.0), 0.0), 1.0)
    if broken <= 0:
        return share, how + "; Fully Broken targets count as on Full Life, but the boss is never Fully Broken: nothing added"
    both = 1.0 - (1.0 - min(max(share, 0.0), 1.0)) * (1.0 - broken)
    return both, (f"{how}; and Fully Armour Broken {broken:.0%} of the fight, which counts as on Full Life (The Honoured "
                  f"Dead; the two taken as independent, MEDIUM): {both:.1%}")
