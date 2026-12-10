"""LOWLIFE1 (10 Dec 2026): the PLAYER's Low Life / Low Mana held ALL FIGHT, and PoB's misreadings of it.

THE USER (10 Dec): "there are plenty of builds I've seen previously that rely on reserving a bunch of your health or
increasing the 'low life' floor so the game always counts you as low life, therefore increasing your damage/regen/
whatever". This module is the one place that decides whether a build sits on Low Life / Low Mana for the whole fight,
and corrects what PoB gets wrong about it. The share of a fight spent there by SPENDING a pool down (costs against
regeneration), and "count as on Low Life while not on Full Life", are POBA4's (builder/search/poba4.py, the conditions
box): not read here.

The game (KeywordPopups 26650308): LowLife "A player or monster is on Low Life if it has 35% of its Maximum Life or
less"; LowMana "You are on Low Mana if you have 35% of your Maximum Mana or less". Reserving a pool keeps it from
filling past its unreserved part (KeywordPopups Reservation), so a build whose unreserved Life is at or below the
threshold is on Low Life all fight.

What PoB does (vendor/PathOfBuilding-PoE2/src):
- CalcDefence.lua 338-352: Condition LowLife / LowMana / LowSpirit is set whenever (max - reserved) / max <= the
  modDB's Sum of BASE Low<pool>Percentage, or data.misc.LowPoolThreshold (0.35) when that sum is 0. RIGHT for reserved
  pools under a single threshold line.
- ModCache 9861 / 9862: "You are considered on Low Life (Mana) while at N% of maximum Life (Mana) or below instead" ->
  Low<pool>Percentage BASE N/100. Alone: RIGHT. But PoB SUMS every BASE, so "instead" adds to any other threshold line.
- ModCache 9912 / 9913 (Serpent's Lesson; Mods UniqueLowLifeOnManaThreshold1 / UniqueLowManaOnLifeThreshold1, stats
  unique_you_count_as_on_low_life_while_at_%_of_maximum_mana_or_below / ..._low_mana_while_at_%_of_maximum_health_...):
  "You count as on Low Life while at 35% of maximum MANA or below" -> LowLifePercentage 0.35, a threshold of LIFE: the
  WRONG POOL (POBA4 ranks 950 / 951). Alone it changes nothing (0.35 is the default): the Mana-side Low Life is missed
  (UNDERCOUNT); beside an "instead" line it sums (0.75 + 0.35 = 1.10: Low Life with full Life: OVERCOUNT).
- "You count as on Low Life" with no condition (1.0's Coward's Legacy, 1.0.0 line 396): no ModCache entry and no
  ModParser form (checked: ModParser's only "you count as on low life" form is the Vulnerability one, 4403): unread.
- Beidat's Gaze / Hand / Will reserve 33% of maximum Life each at 1.0 (1.0.0 line 761; 25% in PoB's 0.5 tree and on
  poe2db 10 Dec, pre-1.0): two of them leave 34% unreserved, which is Low Life all fight at 1.0 and not at 0.5.

What this module gives PoB (models.raw_mod, the Assumptions' hand mods):
- ONE correction per pool to Low<pool>Percentage so PoB's sum equals the right threshold: the "instead" lines REPLACE
  the 35% (the highest if several: UNVERIFIED, no build can carry two: one source each, checked below), and the
  cross-pool lines add nothing to it.
- Condition:LowLife / Condition:LowMana FLAG when the build is there all fight by a way PoB can't see: a plain count-as
  line, a cross-pool line whose other pool is reserved down to its N%, or (1.0) the Beidat reservation before PoB holds
  it. Unconditional flags decided here (never a flag tagged on the other condition: the two cross-pool lines would
  make PoB's GetCondition recurse). Only for a build with a line of its own that reads the state.
- (1.0) The Beidat notables' 33%: engine/bridge.lua's node patch (ExtraLifeReserved +8 on the node, PoB's own stat for
  "Reserves N% of Life", CalcDefence 184), so the Life pool, the hit pool (LifeRecoverable = LifeUnreserved,
  CalcDefence 2863), PoB's own Low Life test and every what-if move; this module only names it.

NOT the box conditionLowLife: PoB also caps LifeRecoverable at the threshold under that box (CalcDefence 2864-2869),
right for a build whose Life IS low, wrong for a count-as line (Life full). A reserved build's pool is already
LifeUnreserved.

Sources searched (checked: Stats.json ids / texts with low_life / low_mana / reserv / count_as / considered, every Mods,
PassiveSkills, GrantedEffectStatSets(PerLevel) row using them, game 26650308, scratch/lowlife1/tools/research_lowlife.py;
poe2db 10 Dec: Coward's Legacy, Serpent's Lesson, Idle Hands, Infernalist, Atziri's Communion):
- thresholds: UniqueLowLifeThreshold1 (Coward's Legacy, 75% instead, 0.5 item; 1.0 makes new ones "You count as on Low
  Life"), HandWrapsUniqueFullManaThreshold1 (Idle Hands, Fists of Stone: Low Mana 50% instead). No other carrier of
  low_life_threshold_% / low_mana_threshold_% (override or not).
- cross-pool: Serpent's Lesson's two lines only.
- Life reservation: Beidat's Gaze / Hand / Will (Infernalist, "Reserves N% of Life"), UniqueStatLifeReservation1 (15%,
  "Reserves 15% of Life", the stat named for Midnight Bargain; poe2db's Midnight Bargain page shows no such line:
  carrier UNVERIFIED), Atziri's Communion (Life instead of Spirit, 66% of base Spirit reservation), "Socketed Gems Cost
  and Reserve Life instead of Mana" (3 uniques), Blood Price-style "at least N% reserved" lines are the ENEMY's.
"""

from __future__ import annotations

import re

LOW_SHARE = 0.35  # KeywordPopups LowLife / LowMana (game 26650308)
BEIDAT_RESERVE_10 = 33.0  # 1.0.0 line 761: "each now reserve 33% of Maximum Life (previously 25%)"
BEIDAT_RESERVE_05 = 25.0  # PoB's tree / poe2db 10 Dec (pre-1.0)
BEIDAT_NODES = ("Beidat's Gaze", "Beidat's Hand", "Beidat's Will")
BEIDAT_TAG = "LowLife10Beidat"
FIX_TAG = "LowLifeThreshold"
FLAG_TAG = "LowLifeAllFight"
FIELDS = ("Life", "LifeUnreserved", "Mana", "ManaUnreserved")

LIFE_AT = re.compile(r"^You are considered on Low Life while at (\d+(?:\.\d+)?)% of maximum Life or below instead$", re.I)
MANA_AT = re.compile(r"^You are considered on Low Mana while at (\d+(?:\.\d+)?)% of maximum Mana or below instead$", re.I)
LIFE_FROM_MANA = re.compile(r"^You count as on Low Life while at (\d+(?:\.\d+)?)% of maximum Mana or below$", re.I)
MANA_FROM_LIFE = re.compile(r"^You count as on Low Mana while at (\d+(?:\.\d+)?)% of maximum Life or below$", re.I)
COUNT_LOW_LIFE = re.compile(r"^You count as (?:being )?on Low Life$", re.I)  # (1.0 Coward's Legacy, line 396)
COUNT_LOW_MANA = re.compile(r"^You count as (?:being )?on Low Mana$", re.I)  # (no carrier found; read for symmetry)
RESERVES_LIFE = re.compile(r"^Reserves (\d+(?:\.\d+)?)% of Life$", re.I)
# A line of yours that reads your own Low Life / Low Mana (a payoff or a downside); the enemy's are not.
OWN_LOW_LIFE = re.compile(r"\b(?:on|reaching) low life\b", re.I)
OWN_LOW_MANA = re.compile(r"\b(?:on|reaching) low mana\b", re.I)
ENEMY_SIDE = re.compile(r"\b(?:enemies|enemy|targets?|monsters?|minions?|totems?)\b[^.;]*\blow (?:life|mana)\b", re.I)
# (AUDIT69 A67-69) "... while YOU are on Low Life" is yours whatever the line's subject ("Minions deal N% increased
# Damage while you are on Low Life"); a minion's / totem's / enemy's own Low Life is not.
YOURS = re.compile(r"\byou(?:'re| are)? (?:on|reach(?:ing)?) low (?:life|mana)\b", re.I)
SOURCE_LINES = (LIFE_AT, MANA_AT, LIFE_FROM_MANA, MANA_FROM_LIFE, COUNT_LOW_LIFE, COUNT_LOW_MANA)


def _num(value) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _strip(lines) -> list[str]:
    return [str(t).strip() for t in lines or ()]


def thresholds(lines) -> tuple[float, float]:
    """(Life, Mana) thresholds as shares of the maximum: an "instead" line REPLACES the 35% (the highest if several,
    UNVERIFIED: no build carries two, one source each); the cross-pool lines are not thresholds of the pool itself."""
    lines = _strip(lines)
    life = max((float(m.group(1)) / 100 for t in lines if (m := LIFE_AT.match(t))), default=LOW_SHARE)
    mana = max((float(m.group(1)) / 100 for t in lines if (m := MANA_AT.match(t))), default=LOW_SHARE)
    return life, mana


def pob_threshold_sums(lines) -> tuple[float, float]:
    """What PoB's modDB Sum of BASE LowLifePercentage / LowManaPercentage holds for these lines (ModCache 9861-9862,
    9912-9913: every line adds, the cross-pool ones to the wrong pool)."""
    lines = _strip(lines)
    life = sum(float(m.group(1)) / 100 for t in lines for m in [LIFE_AT.match(t) or LIFE_FROM_MANA.match(t)] if m)
    mana = sum(float(m.group(1)) / 100 for t in lines for m in [MANA_AT.match(t) or MANA_FROM_LIFE.match(t)] if m)
    return life, mana


def threshold_fix(lines) -> list[dict]:
    """The Low<pool>Percentage BASE corrections that make PoB's sum the right threshold (module note); [] when right."""
    from builder.search import models

    want_life, want_mana = thresholds(lines)
    have_life, have_mana = pob_threshold_sums(lines)
    mods = []
    for name, want, have in (("LowLifePercentage", want_life, have_life), ("LowManaPercentage", want_mana, have_mana)):
        pob = have if have > 0 else LOW_SHARE  # (CalcDefence 350: the 0.35 default only when the sum is 0)
        if have > 0 and abs(pob - want) > 1e-9:
            mods.append(models.raw_mod(name, "BASE", want - have, tag=FIX_TAG))
    return mods


def beidat_pending(entries) -> int:
    """How many allocated Beidat notables still read 25% (the 0.5 tree) under the 1.0 rules: each takes +8%."""
    from builder import rules10

    if not rules10.on():
        return 0
    count = 0
    for e in entries or ():
        source, text = str(e.get("source") or ""), str(e.get("text") or "").strip()
        m = RESERVES_LIFE.match(text)
        if m and source.startswith("passive:") and source[len("passive:"):] in BEIDAT_NODES \
                and abs(float(m.group(1)) - BEIDAT_RESERVE_05) < 1e-9:
            count += 1
    return count


# (1.0.0 line 761) The +8% per Beidat notable is PoB's own since LOWLIFE1's bridge patch (engine/bridge.lua, the
# buildModListForNode wrapper: ExtraLifeReserved +8 on the node under rules10_on()), so every what-if (the ascendancy
# round's node_deltas) and PoB's reserved-pool Low Life rule see 33%; this module only names it in a row.


def _pool(stats: dict, pool: str, extra_reserved_pct: float = 0.0) -> tuple[float, float]:
    """(maximum, unreserved) of `pool`; `extra_reserved_pct`: % of the maximum reserved that PoB doesn't hold yet."""
    top = _num(stats.get(pool))
    free = stats.get(f"{pool}Unreserved")
    free = _num(free) if free is not None else top
    return top, free - top * extra_reserved_pct / 100


def all_fight(lines, stats: dict, pending_pct: float = 0.0) -> dict:
    """{"Life": (bool, how), "Mana": (bool, how)}: on Low Life / Low Mana for the WHOLE fight by reservation or a line
    (module note). `stats`: FIELDS (PoB's, under the mods last installed); `pending_pct`: Life % reserved by our 1.0
    Beidat mod that those stats don't hold yet."""
    lines = _strip(lines)
    life_at, mana_at = thresholds(lines)
    life, free_life = _pool(stats, "Life", pending_pct)
    mana, free_mana = _pool(stats, "Mana")

    def held(top: float, free: float, at: float) -> bool:
        return top > 0 and free <= at * top + 1e-9

    out = {}
    ways = []
    if held(life, free_life, life_at):
        ways.append(f"unreserved Life {max(free_life, 0):,.0f} of {life:,.0f} is at or below {life_at:.0%} (reserved)")
    if any(COUNT_LOW_LIFE.match(t) for t in lines):
        ways.append("a 'You count as on Low Life' line")
    for t in lines:
        if (m := LIFE_FROM_MANA.match(t)) and held(mana, free_mana, float(m.group(1)) / 100):
            ways.append(f"Mana reserved to {max(free_mana, 0):,.0f} of {mana:,.0f}, at or below {m.group(1)}% "
                        "(your 'count as on Low Life' line)")
    out["Life"] = (bool(ways), "; ".join(ways) if ways else
                   f"not all fight: unreserved Life {free_life:,.0f} of {life:,.0f} is above {life_at:.0%}")
    ways = []
    if held(mana, free_mana, mana_at):
        ways.append(f"unreserved Mana {max(free_mana, 0):,.0f} of {mana:,.0f} is at or below {mana_at:.0%} (reserved)")
    if any(COUNT_LOW_MANA.match(t) for t in lines):
        ways.append("a 'You count as on Low Mana' line")
    for t in lines:
        if (m := MANA_FROM_LIFE.match(t)) and held(life, free_life, float(m.group(1)) / 100):
            ways.append(f"Life reserved to {max(free_life, 0):,.0f} of {life:,.0f}, at or below {m.group(1)}% "
                        "(your 'count as on Low Mana' line)")
    out["Mana"] = (bool(ways), "; ".join(ways) if ways else
                   f"not all fight: unreserved Mana {free_mana:,.0f} of {mana:,.0f} is above {mana_at:.0%}")
    return out


def reads(lines, use: re.Pattern) -> bool:
    """A line of the build's own that reads its Low Life (Low Mana) state, not the enemy's."""
    return any(use.search(t) and (YOURS.search(t) or not ENEMY_SIDE.search(t))
               and not any(p.match(t) for p in SOURCE_LINES)
               for t in _strip(lines))


def model(entries, stats: dict, installed_beidat: bool = False) -> tuple[list[dict], list[dict], dict]:
    """(PoB mods, rows, state) for the build. `entries`: sourceLines' {source, text}; `stats`: FIELDS read under the
    mods last installed; `installed_beidat`: whether those mods held this module's Beidat mod (then PoB's numbers
    already carry it)."""
    from builder.search import models

    lines = [str(e.get("text") or "") for e in entries or ()]
    beidat = beidat_pending(entries)  # (counted by the bridge: installed_beidat kept for the caller, unused)
    state = all_fight(lines, stats)
    mods = threshold_fix(lines)
    rows = []
    for pool, use in (("Life", OWN_LOW_LIFE), ("Mana", OWN_LOW_MANA)):
        on, how = state[pool]
        if not reads(lines, use):
            continue
        if on:
            mods.append(models.raw_mod(f"Condition:Low{pool}", "FLAG", 1, tag=FLAG_TAG))
        rows.append({"label": f"On Low {pool} all fight*" if on else f"Not on Low {pool} all fight*",
                     "value": "yes" if on else "no",
                     "basis": (f"{how}. With it: your 'on Low {pool}' lines count all fight (their upsides and "
                               f"downsides); without it: they count only where POBA4's spending-down share puts you "
                               f"there" + (f"; the 1.0 Beidat notables reserve {BEIDAT_RESERVE_10:g}% each (1.0.0 line "
                                          "761), counted" if beidat else "")),
                     "confidence": "HIGH (reservation)" if on and "reserved" in how else "MEDIUM (RE-CHECK at 1.0)",
                     "play": (f"Keep Life / Mana reserved so you stay on Low {pool}" if on else "")})
    if beidat and not rows:
        rows.append({"label": "Beidat notables reserve 33% of Life (1.0)*", "value": f"+{8 * beidat:g}%",
                     "basis": "1.0.0 line 761: each now reserves 33% (PoB's tree: 25%); your Life pool counted lower",
                     "confidence": "HIGH (patch note; RE-CHECK at 1.0)", "play": ""})
    return mods, rows, state


def low_life_threshold(stats: dict) -> float:
    """The build's Low Life threshold as a share of maximum Life, from PoB's output.LowLifePercentage (CalcDefence 81,
    a percent, right once threshold_fix is installed), else 35%."""
    pct = _num(stats.get("LowLifePercentage"))
    return pct / 100 if pct > 0 else LOW_SHARE


# (LOWLIFE1, the manager's 01:35 item 2) PART-OF-FIGHT Low Life from the boss's hits, for POBA4's share (its conditions
# box, which also caps the hit pool at the threshold: right here, Life really sits there). No flat rate: the time to get
# down is the Life (and Energy Shield, taken first) above the threshold over the boss's damage per second after
# mitigation (objective.boss_taken: PoB's {Type}TakenHit x the preset's type shares x landed hits); the fight's length
# is flasks.fight_length's (the boss preset's pool over the build's DPS).
# - Cat O' Nine Tails ("Life Recovery other than Flasks cannot Recover Life to above Low Life", the bridge's
#   LowLifeRecoveryCap): no recovery lifts Life once below, and none works above it either (any recovery there would
#   be "to above Low Life"), so from full Life the boss's damage takes it down once and it stays: share =
#   max(0, 1 - t0 / fight). A Life flask lifts it back for its recovery / damage rate each drink: NOT counted (a Low Life
#   build drinks to survive, not on a timer; the upper reading, MEDIUM-LOW).
# - "Life that would be lost by taking Damage is instead Reserved until you take no Damage to Life for W seconds"
#   (PoB DamageInsteadReservesLife; ModCache 8499 / 8500, body armour variants 3 / 5 s): the reservation grows with the
#   damage taken and clears after a W-second gap in the boss's landed hits (Poisson at boss_hits.landing_hits' rate
#   lam: a gap clears with chance e^(-lam W) per hit, so clears come every Tc = e^(lam W) / lam seconds on average); within
#   a stretch between clears the build is on Low Life after t0, so (Tc exponential) share = e^(-t0 / Tc), and never more
#   than the once-down reading over the fight (LOW-MEDIUM: Poisson hits; ES recharge between hits not counted).
CAT_LINE = re.compile(r"^Life Recovery other than Flasks cannot Recover Life to above Low Life$", re.I)
DISSOLVE_LINE = re.compile(r"^Life that would be lost by taking Damage is instead Reserved(?: until you take no Damage "
                           r"to Life for (\d+(?:\.\d+)?) seconds?)?$", re.I)
DISSOLVE_DEFAULT_SECONDS = 3.0  # (Mods UniqueLifeLossReservesLife1: reserve_life_instead_of_loss_from_damage_for_x_ms 3000)


def _down_seconds(stats: dict) -> tuple[float, float, str]:
    """(seconds from full to Low Life under the boss's hits, its damage per second, how)."""
    from builder.search import objective

    life = _num(stats.get("Life"))
    free = _num(stats.get("LifeUnreserved")) if stats.get("LifeUnreserved") is not None else life
    above = max(free - low_life_threshold(stats) * life, 0.0) + max(_num(stats.get("EnergyShield")), 0.0)
    taken, _, _ = objective.boss_taken(stats)
    rate = sum(taken.values())
    if rate <= 0:
        return float("inf"), 0.0, "no boss damage reaches you (after mitigation)"
    return above / rate, rate, (f"{above:,.0f} Life + Energy Shield above Low Life at {rate:,.0f} of the boss's damage "
                                f"a second after mitigation: {above / rate:.1f} s down")


def hit_shares(lines, stats: dict, fight: float) -> list[tuple[float, str]]:
    """[(share of the fight on Low Life, how)] for each part-of-fight source above the build carries (module note)."""
    import math

    from builder.search import boss_hits

    lines = _strip(lines)
    cat = any(CAT_LINE.match(t) for t in lines)
    dissolve = [m for t in lines if (m := DISSOLVE_LINE.match(t))]
    if not (cat or dissolve) or fight <= 0:
        return []
    life = _num(stats.get("Life"))
    if life > 0 and stats.get("LifeUnreserved") is not None \
            and _num(stats.get("LifeUnreserved")) <= low_life_threshold(stats) * life:
        # (LOWLIFE2, A67-75: Life reserved to the threshold is on Low Life all fight by PoB's own rule, CalcDefence
        # 338-352, LOWLIFE's side of the split; no share for POBA4's box, so the two never both count it)
        return []
    t0, rate, how = _down_seconds(stats)
    once = max(0.0, 1.0 - t0 / fight) if math.isfinite(t0) else 0.0
    found = []
    if cat:
        found.append((once, f"Cat O' Nine Tails: {how}, then held there for the rest of a {fight:,.0f} s fight "
                            "(Life flasks lifting it not counted: upper, MEDIUM-LOW)"))
    if dissolve:
        window = float(dissolve[0].group(1)) if dissolve[0].group(1) else DISSOLVE_DEFAULT_SECONDS
        lam = boss_hits.landing_hits(stats)
        if lam <= 0 or not math.isfinite(t0):
            found.append((0.0, f"damage reserved instead of lost: {how}; no landed hits: 0"))
        else:
            clears = math.exp(lam * window) / lam
            share = min(math.exp(-t0 / clears), once)
            found.append((share, f"damage reserved instead of lost (cleared after {window:g} s without a hit): {how}; "
                                 f"{lam:.2f} landed hits/s clear it every {clears:,.0f} s on average (Poisson): "
                                 f"{share:.0%} of the fight on Low Life (LOW-MEDIUM)"))
    return found


# (LOWLIFE2, the manager's 10 Dec 02:05 ruling on A67-75) The bundle round's "as if on Low Life" trial
# (lowlife_bundle.py) no longer ticks PoB's conditionLowLife box: that box caps the hit pool at the threshold even where
# Life isn't low (a count-as source), and after POBA4's merge its resolver writes that box (and its flag input
# bridgeConditionLowLife) on every settle, so a tick there would be overwritten mid-trial. The trial now installs its
# own mods through Assumptions.wanted (Build.lowlife_trial; snapshots carry Assumptions.mods, so restores stay
# consistent): Condition:LowLife (the payoffs) and, when every source in reach is a reservation, the Life reserved down
# to the build's threshold (PoB's own reserved-pool rule, CalcDefence 338-352: the hit pool is LifeUnreserved, the
# defence cost those sources really carry). A count-as source in reach (1.0 Coward's Legacy): the flag alone (Life
# full: no cost); each source is then scored for real with the trial removed.
TRIAL_ATTR = "lowlife_trial"
TRIAL_TAG = "LowLifeTrial"
TRIAL_FIELDS = ("Life", "LifeUnreserved", "LowLifePercentage")


def trial_reserve_pct(stats: dict) -> float:
    """The % of maximum Life still to reserve so the unreserved part sits at the build's Low Life threshold."""
    life = _num(stats.get("Life"))
    if life <= 0:
        return 0.0
    free = _num(stats.get("LifeUnreserved")) if stats.get("LifeUnreserved") is not None else life
    reserved_pct = (life - free) / life * 100
    return max(0.0, round((1.0 - low_life_threshold(stats)) * 100 - reserved_pct, 2))


def trial_mods(trial: dict | None) -> list[dict]:
    """The trial's PoB mods (note above): {} or None -> none."""
    from builder.search import models

    if not trial:
        return []
    mods = [models.raw_mod("Condition:LowLife", "FLAG", 1, tag=TRIAL_TAG)]
    if _num(trial.get("reserve_pct")) > 0:
        mods.append(models.raw_mod("ExtraLifeReserved", "BASE", _num(trial["reserve_pct"]), tag=TRIAL_TAG))
    return mods
