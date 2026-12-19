"""PARSE11 (16 Dec 2026): the unread 1.0 unique DOWNSIDES (scratch/parse9/unread_10.tsv), each from the build's own rates.

Readers searched first (git grep of builder / engine / ledger on parse-3 and the mech-r1 gem-10 items-17 roles-1
pbexport-8 origin/main tips) and every line screened on real PoB 1.0 with no model (scratch/parse11/probe_down.py,
POE2T31119): nothing read them."""
from __future__ import annotations

import math
import re

# --- Hiltless: "Take Physical Damage equal to 8% of your maximum Life when you use an Attack" ----------------------------
# Mod UniqueTakeDamageEqualToPercentMaxLifeAsBloodLossOnAttack1 (overlay game-27404403 ModItemExclusive 2584), two lines
# on one stat (statOrder 11017 / 11017.1): the self hit, and "Physical damage taken this way causes Blood Loss". Carriers:
# Hiltless (1.0 two-hand sword, builder/preview/uniques.json; checked: the overlay's ModItemExclusive / ModItem texts and
# the tool's unique lists for "of your maximum Life when you use an Attack": that one mod, that one unique; poe2db
# not checked: UNVERIFIED second source). PoB parses
# nothing (POE2T31119: no stat, note or condition moved). An OVERCOUNT of sustain while unread.
# The model: every Attack use takes N% of maximum Life, a second = Attack uses a second x N% x Life, from the build's own
# uses (Assumptions.skill_uses_typed: the main skill at its share of the fight, the other enabled Attack skills at
# conditions.skill_use_rate; no Attack used: 0). Given to PoB as a Physical degen (Hand of Weeping Black's route,
# parse6_lines.weeping_zombies), so the defences, the net recovery and the cost cap's Life pool all carry it.
# READINGS (UNVERIFIED, labelled): the self hit is taken whole (no Armour or damage-taken modifier: it is no enemy Hit;
# PoB's Physical damage-over-time taken multiplier is divided back out); a triggered Attack is not "used" (Event
# Horizon's reading, chaos_skill_uses). Blood Loss (KeywordPopups 445: "All Physical damage over time taken by a target
# ... is accumulated as Blood Loss. A target can never have more Blood Loss than the amount of Life it's missing"): the
# second line makes this damage count too; it feeds Hiltless's own "per 10 Blood Loss on you" line (mech-r1's Blood-Soaked
# area, named there as not read), not the Life budget.
ATTACK_SELF_HIT = re.compile(r"^Take Physical Damage equal to (\d+(?:\.\d+)?)% of your maximum Life when you use an Attack$",
                             re.I)
SELF_HIT_BLOOD_LOSS = re.compile(r"^Physical damage taken this way causes Blood Loss$", re.I)
ATTACK_SELF_HIT_LABEL = "The damage you take on each Attack*"


def attack_self_hit(texts: list[str], uses: float, life: float, how: str) -> tuple[float, list[dict]]:
    """(Life lost a second, notes) for the "Take Physical Damage equal to N% of your maximum Life when you use an Attack"
    lines among `texts`, at `uses` Attack uses a second (`how` says where they come from) and `life` maximum Life."""
    pct = sum(float(m.group(1)) for t in texts if (m := ATTACK_SELF_HIT.match(t.strip())))
    if pct <= 0:
        return 0.0, []
    each = pct / 100 * max(life, 0.0)
    lost = max(uses, 0.0) * each
    blood = any(SELF_HIT_BLOOD_LOSS.match(t.strip()) for t in texts)
    return lost, [{
        "label": ATTACK_SELF_HIT_LABEL, "value": f"{lost:,.0f} Life a second", "confidence": "MEDIUM",
        "basis": (f"each Attack use takes {pct:g}% of your {life:,.0f} maximum Life ({each:,.0f}) as Physical damage: "
                  f"{how}; given to PoB as a Physical degen, so your recovery and the cost cap pay it. READING "
                  "(UNVERIFIED): taken whole, no Armour (it is no enemy Hit); triggered Attacks not counted"
                  + ("; it causes Blood Loss on you (Hiltless's 'per 10 Blood Loss on you' reads it: blood_loss_added"
                     ")" if blood
                     else "")
                  + (". No Attack used: 0" if uses <= 0 else "")),
        "play": "Every Attack hurts you: keep Life recovery (regeneration, leech) above your Attack rate's cost."}]


# --- Hiltless: "Attacks that consume Blood-Soaked deal 3 to 6 Added Physical Damage per 10 Blood Loss on you" -------
# (PARSE20, PARSE14's row) Mod UniqueBloodLossAppliesToBloodiedSkillsDamage1 (overlay game-27491293 ModItemExclusive
# 2584, statOrder 10538). Carriers: Hiltless (checked: "Blood Loss on you" in the overlay's Data lua: this mod only, in
# ModItemExclusive; the Stats table's blood_loss ids: _blood_loss_you_have is its stat, no other player-side reader;
# poe2db not checked: UNVERIFIED second source). PoB 1.0 leaves the line unsupported (POE2T31119's parse screen).
# The game's words: Blood Loss (KeywordPopups 445) "All Physical damage over time taken by a target ... is accumulated as
# Blood Loss. A target can never have more Blood Loss than the amount of Life it's missing"; Blood-Soaked (699) "If you
# are not in Blood Stance, Skills that have extra effects when used in Blood Stance will Consume Blood-Soaked to behave
# as if you were". So:
# - the consuming uses: the main skill's uses NOT in Blood Stance that find Blood-Soaked (mechr1.coat_chances' pb over
#   the stance shares before coats: plain + ready + sand; a channel: its time shares, mechr1.channel_shares, MEDIUM-LOW);
#   a Blood Stance use consumes nothing and gets nothing;
# - Blood Loss on you at such a use: the Blood Loss Hiltless's own self hit makes ("Physical damage taken this way
#   causes Blood Loss", attack_self_hit), N% of maximum Life a use, capped by the Life missing, which that same hit
#   makes. READING (UNVERIFIED, RESEARCH PARSE14 (a)): the self hit is taken on use, before the Attack's hit, so each
#   consuming use sees its own N% (the headline); row: taken after: only Life still missing from earlier uses, which
#   the build's recovery refills between uses (0 then). Not read (the lower side, named): Blood Loss left from earlier
#   uses, and any other Physical damage over time you take (a boss's Bleeding);
# - "3 to 6 per 10": floor(Blood Loss / 10) steps (whole steps, as PoB's "per N"), added Physical 3-6 each, given to
#   PoB as the main skill's Added Physical (PhysicalMin / Max BASE) at the consuming share (flat added damage is linear
#   in PoB's hit, so the share scales it: MEDIUM).
BLOOD_LOSS_ADDED = re.compile(r"^Attacks that consume Blood-Soaked deal (\d+) to (\d+) Added Physical Damage per (\d+) "
                              r"Blood Loss on you$", re.I)
BLOOD_LOSS_ADDED_TAG = "HiltlessBloodLoss"
BLOOD_LOSS_ADDED_LABEL = "Hiltless: Added Physical per Blood Loss on you*"


def self_hit_to_life(each: float, pools: dict | None) -> tuple[float, float, str]:
    """(PARSE21; AUDIT106 A67-455) (the part of one self hit of `each` that makes Life missing at a use, the "taken after
    the Attack" row's Blood Loss, how) at the build's steady state. `pools` (PoB outputs; None: all to Life, as before):
    "mom" Mind over Matter % (sharedMindOverMatter + PhysicalMindOverMatter; KeywordPopups 207 "All Damage is taken from
    Mana before Life"), "es" / "es_regen" / "es_recharge" / "es_delay" (EnergyShield, EnergyShieldRegenRecovery,
    EnergyShieldRecharge, EnergyShieldRechargeDelay; KeywordPopups 90 "Energy Shield protects your Life by taking damage
    instead"; the self hit is Physical damage, not Life Loss, KeywordPopups 311, and not Bleeding / Poison, which bypass
    it), "uses" Attack uses a second (every Attack takes the self hit), "life_regen" (LifeRegenRecovery).
    Per use interval dt = 1 / uses: Mana takes the MoM share (the Mana it drains not read: MEDIUM-LOW); Energy Shield
    takes the rest up to what it refills over dt (its regeneration, and its recharge for the part of dt past the delay
    each self hit restarts), at most its pool; the pool at the fight's start, drained over the first uses, not read
    (an OVERCOUNT over those uses, small). Life missing = the rest (Blood Loss is capped by it, KeywordPopups 445). The
    "after" row: that Life missing less the Life regenerated over dt (0 when refilled)."""
    if each <= 0 or not pools:
        return max(each, 0.0), 0.0, ""
    num = lambda k: max(float(pools.get(k) or 0.0), 0.0)
    uses, mom = num("uses"), min(num("mom"), 100.0) / 100
    dt = 1.0 / uses if uses > 0 else 0.0
    to_mana = each * mom
    rest = each - to_mana
    refill = 0.0
    if num("es") > 0 and dt > 0:
        refill = min(num("es"), num("es_regen") * dt + num("es_recharge") * max(dt - num("es_delay"), 0.0))
    to_es = min(rest, refill)
    to_life = rest - to_es
    after = max(to_life - num("life_regen") * dt, 0.0) if dt > 0 else 0.0
    parts = ([f"Mana takes {mom:.0%} (Mind over Matter: {to_mana:,.0f})"] if to_mana > 0 else []) + (
        [f"Energy Shield takes {to_es:,.0f} (what it refills over the {dt:.2f} s between Attack uses: regeneration "
         f"{num('es_regen'):,.0f}/s, recharge {num('es_recharge'):,.0f}/s past its {num('es_delay'):.2f} s delay; "
         f"its pool {num('es'):,.0f} drained over the first uses)"] if num("es") > 0 else [])
    return to_life, after, ("; ".join(parts) + f": {to_life:,.0f} of the {each:,.0f} reaches Life") if parts else ""


def blood_loss_added(texts: list[str], main: str | None, consumed: float, life: float, how: str,
                     pools: dict | None = None) -> tuple[list[tuple[str, float, float]], list[dict]]:
    """([(main skill, added min, added max)], notes) for BLOOD_LOSS_ADDED among `texts`: `consumed` the main skill's
    share of uses that consume Blood-Soaked (0-1; `how` its basis), `life` maximum Life (the self hit's base), `pools`
    self_hit_to_life's (PARSE21, A67-455: the self hit's part that reaches Life; None: all of it)."""
    found = [m for t in texts if (m := BLOOD_LOSS_ADDED.match(str(t).strip()))]
    if not found:
        return [], []
    pct = sum(float(m.group(1)) for t in texts if (m := ATTACK_SELF_HIT.match(str(t).strip())))
    blood = any(SELF_HIT_BLOOD_LOSS.match(str(t).strip()) for t in texts)
    c = min(max(float(consumed or 0.0), 0.0), 1.0)
    each = min(pct / 100 * max(life, 0.0), max(life, 0.0)) if blood else 0.0
    loss, after, shield_how = self_hit_to_life(each, pools)
    lo = sum(float(m.group(1)) * math.floor(loss / float(m.group(3))) for m in found)
    hi = sum(float(m.group(2)) * math.floor(loss / float(m.group(3))) for m in found)
    lo_after = sum(float(m.group(1)) * math.floor(after / float(m.group(3))) for m in found)
    hi_after = sum(float(m.group(2)) * math.floor(after / float(m.group(3))) for m in found)
    if main is None or c <= 0 or lo + hi <= 0:
        why = ("no main skill" if main is None else
               f"no use of {main} consumes Blood-Soaked ({how or 'it is no Blood-Soaked consumer'})" if c <= 0 else
               (f"no Life missing at a use: {shield_how}" if shield_how and each > 0 else
                "no Blood Loss on you read (Hiltless's self hit with its Blood Loss line is the read source)"))
        return [], [{"label": BLOOD_LOSS_ADDED_LABEL, "value": "0", "confidence": "MEDIUM",
                     "basis": f"{why}: 0. Other Physical damage over time you take (a boss's Bleeding) not read",
                     "play": "Use a Blood-Soaked consumer (Sword Slash, Perforate, Blade Plunge, ...) outside Blood "
                             "Stance with Hiltless"}]
    return [(main, lo * c, hi * c)], [{
        "label": BLOOD_LOSS_ADDED_LABEL, "value": f"+{lo * c:,.1f} to {hi * c:,.1f} Physical to {main}",
        "confidence": "LOW-MEDIUM",
        "basis": (f"Blood Loss on you {loss:,.0f} at each consuming use (the self hit's {pct:g}% of {life:,.0f} Life, "
                  f"taken on use, before the hit: READING, UNVERIFIED; capped by the Life it makes missing"
                  + (f"; {shield_how}" if shield_how else "") + "): "
                  f"{math.floor(loss / float(found[0].group(3))):d} steps of {found[0].group(3)} -> {lo:,.0f} to "
                  f"{hi:,.0f} added, at the {c:.0%} of uses that consume Blood-Soaked ({how}). Row, the self hit "
                  f"taken after the Attack: only Life still missing from earlier uses after the Life regenerated "
                  f"between them: {after:,.0f} Blood Loss, +{lo_after * c:,.1f} to {hi_after * c:,.1f}. Blood Loss "
                  "left from earlier uses and other Physical damage over time you take not read (the lower side)"),
        "play": (f"Attack outside Blood Stance so {main} consumes Blood-Soaked: without it +0; with it +{lo * c:,.1f} "
                 f"to {hi * c:,.1f} Physical")}]


# --- Zerphi's Serape: "Lose 1% of Life per second while you have a Soul", "(2-4)% increased Life Regeneration Rate per Soul"
# Mods UniqueLifeLossPercentWhileSoulEater1 "Lose 1% of maximum Life per second while you have a Soul" (overlay
# ModItemExclusive 2378) and the per-Soul regeneration line (the tool's 1.0 text, from the 1.0.0 patch note line 365).
# PoB parses neither ("while you have a Soul" / "per Soul" left over; POE2T31119 moved nothing). Carriers: Zerphi's Serape
# (checked: the overlay's ModItemExclusive / ModItem texts for "while you have a Soul" / "per Soul": these mods only; poe2db not checked: UNVERIFIED second source).
# Read from the existing Soul Eater model (Assumptions.soul_eater: the build's own hits, add kills in its Presence and
# the souls carried in from the map, simulated over the fight): the loss at the share of the fight holding at least one
# Soul (soul_eater_average's `held`), the regeneration at the average souls (one "increased" line, linear in souls). Both
# in the headline by the carried-in reading the souls themselves use (bank.CARRY_IN), the other reading a row.
SOUL_LIFE_LOSS = re.compile(r"^Lose (\d+(?:\.\d+)?)% of (?:maximum )?Life per second while you have a Soul$", re.I)
SOUL_REGEN_PER = re.compile(r"^(\d+(?:\.\d+)?)% increased Life Regeneration Rate per Soul$", re.I)
SOUL_LIFE_LABEL = "Zerphi's Serape: Life lost / regenerated with your Souls*"


def soul_life(texts: list[str], souls: float, held: float, row_souls: float = 0.0,
              row_held: float = 0.0) -> tuple[list[tuple[str, float]], list[dict]]:
    """([(line written at magnitude 1, scale)], notes) for the per-Soul Life lines among `texts`: `souls` the average
    Souls over the fight and `held` the share of it with at least one (Assumptions.soul_eater, the headline's reading);
    `row_souls` / `row_held` the other reading (a row)."""
    loss = sum(float(m.group(1)) for t in texts if (m := SOUL_LIFE_LOSS.match(t.strip())))
    regen = sum(float(m.group(1)) for t in texts if (m := SOUL_REGEN_PER.match(t.strip())))
    if loss <= 0 and regen <= 0:
        return [], []
    lines = ([("Lose 1% of Life per second", loss * held)] if loss > 0 and held > 0 else []) \
        + ([("1% increased Life Regeneration Rate", regen * souls)] if regen > 0 and souls > 0 else [])
    parts = ([f"lose {loss:g}% of maximum Life a second while you hold a Soul, {held:.0%} of the fight: "
              f"{loss * held:.2f}% a second"] if loss > 0 else []) \
        + ([f"{regen:g}% increased Life Regeneration Rate per Soul x {souls:.1f} average Souls = {regen * souls:.1f}%"]
           if regen > 0 else [])
    return lines, [{
        "label": SOUL_LIFE_LABEL, "value": "; ".join(parts), "confidence": "MEDIUM",
        "basis": ("from the Soul Eater model's souls (your hits, the adds you kill in your Presence, the souls carried "
                  "in from the map; its own note): " + "; ".join(parts)
                  + f". Row, the other carry-in reading: {row_held:.0%} holding a Soul, {row_souls:.1f} average"
                  + (". No Soul held: no loss" if held <= 0 else "")),
        "play": "The Life loss runs while you hold any Soul: bring Life regeneration to cover it."}]
