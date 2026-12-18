"""PARSE12 (16 Dec 2026): 1.0 unique lines PoB 1.0 can't read, each from the build's own rates.

Readers searched first (git grep of builder / engine / ledger on parse-3 and the mech-r1 gem-10 items-17 roles-1
pbexport-8 tips by the lines' words) and each line screened on real PoB 1.0 with no model of ours (PARSE11's POE2T31129
for Stone of Lazhwar: neither line moved BlockChance or Mana)."""
from __future__ import annotations

import math
import re

# --- Stone of Lazhwar: "+5% to Block chance per 10% of maximum Mana you have" + "Lose 10% of your maximum Mana when you
# Block" --------------------------------------------------------------------------------------------------------------
# Mods UniqueBlockPerMaximumMana1 (stat additional_block_%_per_10%_current_mana: CURRENT Mana, so "you have" is the pool
# now, settling PARSE11's open reading; overlay game-27434897 ModItemExclusive 2055, stat_descriptions 185740) and
# UniqueManaPercentOnBlock1 (mana_%_gained_on_block at -10; ModItemExclusive 2056). Carrier: Stone of Lazhwar's 1.0 text
# (builder/data/tool_uniques.json raw_1_0, ITEMS3; checked: the overlay's ModItemExclusive / ModItem texts for "per 10%
# of maximum Mana you have" and "Mana when you Block": these two mods; poe2db not checked: UNVERIFIED second source).
# PoB 1.0 reads neither (POE2T31129: BlockChance 25 -> 25, Mana 539 -> 539).
# The model: the Block line's whole tens of CURRENT Mana (floor(10 x current / maximum), the game's integer "per X";
# Force of Will's reading, RESEARCH26 R26-7) averaged over the fight, from the build's own drain (the main skill's Mana a
# second, the boss's hits taken from Mana) against its Mana regeneration (assumptions.missing_mana_tens' dip model, here
# on the current pool); each Block is one more drain of 10% of maximum Mana at the boss's blocked hits a second. More
# Block drains more Mana and so gives less Block: solved as a fixed point (bisection), not a round behind.
# Labelled: Mana flasks, leech and recoup refilling faster aren't counted (Mana read LOWER, so Block under); other
# skills' costs not counted (Mana read higher); the Block add taken at face value inside the solver (an "increased Block
# chance" line scales it in PoB, so the blocked-hit rate the loss reads is a little low there); reserved Mana is never
# current Mana (a pool reserved to half tops out at 5 tens).
LAZHWAR_BLOCK = re.compile(r"^\+(\d+(?:\.\d+)?)% to Block chance per 10% of maximum Mana you have$", re.I)
MANA_LOSS_ON_BLOCK = re.compile(r"^Lose (\d+(?:\.\d+)?)% of your maximum Mana when you Block$", re.I)
LAZHWAR_LABEL = "Block chance per 10% of current Mana (Stone of Lazhwar)*"
TENS_STEPS = 400


def current_mana_tens(maximum: float, unreserved: float, regen: float,
                      spends: list[tuple[float, float]]) -> tuple[float, str]:
    """(average whole tens of CURRENT Mana, 0-10, how): `spends` (rate a second, Mana each) drain the unreserved pool,
    refilled at `regen` a second. Dips are taken one at a time (as missing_mana_tens): each spend of x Mana drops the pool
    by x, refilling linearly over x / regen s. At or above regeneration the pool runs dry and stays within one spend of
    empty."""
    if maximum <= 0 or unreserved <= 0:
        return 0.0, "no unreserved Mana pool: 0"
    top = min(unreserved, maximum)
    full = math.floor(10 * top / maximum + 1e-9)
    spends = [(r, s) for r, s in spends if r > 0 and s > 0]
    drain = sum(r * s for r, s in spends)
    if drain <= 0:
        return float(full), f"nothing drains Mana: {top:,.0f} of {maximum:,.0f} kept full, {full} tens"
    if regen <= drain:
        size = min(max(s for _, s in spends), top)
        tens = sum(math.floor(10 * size * (i + 0.5) / TENS_STEPS / maximum) for i in range(TENS_STEPS)) / TENS_STEPS
        return tens, (f"{drain:.1f} Mana/s drained against {regen:.1f} regenerated: the pool runs dry and stays within "
                      f"one spend ({size:,.0f}) of empty, {tens:.2f} tens on average")
    deficit = 0.0
    for rate, size in spends:
        x = min(size, top)
        lost = sum(full - math.floor(10 * (top - x * (i + 0.5) / TENS_STEPS) / maximum + 1e-9)
                   for i in range(TENS_STEPS)) * x / TENS_STEPS  # (tens-short x Mana refilled)
        deficit += rate * lost / regen
    tens = max(full - deficit, 0.0)
    return tens, (f"{drain:.1f} Mana/s drained against {regen:.1f} regenerated, each dip refilling after: {tens:.2f} of "
                  f"{full} tens on average")


def lazhwar_block(texts: list[str], maximum: float, unreserved: float, regen: float, spends: list[tuple[float, float]],
                  block_without: float, block_cap: float, effective: float, blockable: float) -> dict | None:
    """Stone of Lazhwar's pair for `texts` (None without the Block line): {'add' (Block chance points to add),
    'tens', 'blocked' (boss hits Blocked a second), 'lost' (Mana lost a second on Block), 'notes'}.
    `block_without`: the Block chance (uncapped) without this add; `block_cap`: PoB's BlockChanceMax; `effective`: PoB's
    EffectiveBlockChance over BlockChance (1 where it is 0); `blockable`: the boss's blockable hits a second that get
    past evasion (boss_hits: (1 - unblockable shares) x (1 - evade) / enemySkillTime)."""
    per = sum(float(m.group(1)) for t in texts if (m := LAZHWAR_BLOCK.match(t.strip())))
    if per <= 0:
        return None
    loss = sum(float(m.group(1)) for t in texts if (m := MANA_LOSS_ON_BLOCK.match(t.strip())))
    each = loss / 100 * max(maximum, 0.0)

    def at(add: float) -> tuple[float, float, float, str]:
        chance = min(max(min(block_without + add, block_cap), 0.0) * effective / 100, 1.0)
        blocked = max(blockable, 0.0) * chance
        extra = [(blocked, each)] if each > 0 and blocked > 0 else []
        tens, how = current_mana_tens(maximum, unreserved, regen, spends + extra)
        return per * tens, tens, blocked, how

    lo, hi = 0.0, per * 10
    if each > 0:  # (more Block, more Mana lost, fewer tens: g(a) = f(a) - a falls, one root)
        for _ in range(40):
            mid = (lo + hi) / 2
            if at(mid)[0] > mid:
                lo = mid
            else:
                hi = mid
        add = lo
    else:
        add = at(0.0)[0]
    _, tens, blocked, how = at(add)
    lost = blocked * each
    top = min(max(unreserved, 0.0), max(maximum, 0.0))
    sizes = [s for r, s in spends if r > 0 and s > 0] + ([each] if lost > 0 else [])
    if lost > 0 and regen <= sum(r * s for r, s in spends if r > 0 and s > 0) + lost:
        # a dry pool (current_mana_tens: within one spend of empty, current Mana spread evenly over 0-size): a Block
        # loses no more than the Mana there is, min(each, current) on average
        size = min(max(sizes), top)
        lost = blocked * (size / 2 if each >= size else each - each * each / (2 * size))
    capped = block_without + add > block_cap
    notes = [{
        "label": LAZHWAR_LABEL, "value": f"+{add:.1f}% Block chance", "confidence": "MEDIUM-LOW",
        "basis": (f"+{per:g}% per whole 10% of maximum Mana you currently have: {tens:.2f} tens on average ({how})"
                  + (f"; each Block loses {loss:g}% of {maximum:,.0f} maximum Mana ({each:,.0f}) at {blocked:.3f} boss "
                     f"hits Blocked a second: -{lost:,.1f} Mana a second, counted in the drain and the Mana sustain"
                     if each > 0 else "")
                  + (f"; Block capped at {block_cap:g}%" if capped else "")
                  + ". Labelled: Mana flasks / leech / recoup not counted (Mana and Block read low); other skills' costs "
                    "not counted (high)"),
        "play": "Keep your Mana high (cheap skills, Mana regeneration): each 10% of maximum Mana you hold is "
                f"+{per:g}% Block; without Mana spent: the full +{per * 10:g}%"}]
    return {"add": add, "tens": tens, "blocked": blocked, "lost": lost, "notes": notes}


# --- Belmund's Bane: "Extracting Impales causes you to recover 1% of Extracted damage as Life over 4 seconds" -----------
# Mod UniqueRecoverPercentOfExtractedDamageAsLife1 (overlay game-27434897 ModItemExclusive 2773); its twin
# UniqueExtractingImpalePreventsTargetLifeRecovery1 "Targets you have Extracted Impale from cannot ever recover Life"
# (2774). Carrier: Belmund's Bane (builder/preview/uniques.json; checked: the overlay's ModItemExclusive / ModItem texts for
# "Extracted damage" / "Extracted Impale": these two mods; poe2db not checked: UNVERIFIED second source). PoB parses neither
# (it forces Impale to 0, models.impale_model's note). The Extracted damage a second is the build's Impale DPS
# (Assumptions.impale: the main skill's own + the other groups', before the 1.0 Poisoned eruption, which is not Extracted
# damage), so the Life a second is N% of it: over 4 s each, in a steady fight the same rate. Into build.extra_income
# (plain recovery: not Leech, not Regeneration). Labelled: Life recovery rate modifiers not applied (UNVERIFIED whether
# they scale it: an undercount if they do). The second line: only a boss that heals could feel it (the Arbiter of Ash's
# heal to full at 55%, bosses.GATES: 1.45 Life bars); whether a phase heal is "recovering Life" is UNSETTLED (RESEARCH;
# still so after RESEARCH120 B29 and RESEARCH122 W6's video search), so the fight keeps the heal (the lower reading for the player) and a note says what it would take off.
EXTRACT_LIFE = re.compile(r"^Extracting Impales causes you to recover (\d+(?:\.\d+)?)% of Extracted damage as Life over "
                          r"(\d+(?:\.\d+)?) seconds$", re.I)
NO_RECOVER_EXTRACTED = re.compile(r"^Targets you have Extracted Impale from cannot ever recover Life$", re.I)
EXTRACT_LIFE_OWNER = "parse12-extract-life"


def extract_life_income(texts: list[str], extracted: float, how: str) -> tuple[list[dict], list[dict]]:
    """(build.extra_income entries, notes) for Belmund's Bane's lines among `texts`, at `extracted` Extracted Impale
    damage a second (`how`: where it comes from)."""
    pct = sum(float(m.group(1)) for t in texts if (m := EXTRACT_LIFE.match(t.strip())))
    entries, notes = [], []
    if pct > 0:
        life = pct / 100 * max(extracted, 0.0)
        if life > 0:
            entries.append({"pool": "Life", "per_second": life, "uptime": 1.0, "kind": "",
                            "label": f"Life from Extracted Impales ({pct:g}% of {extracted:,.0f} a second)",
                            "owner": EXTRACT_LIFE_OWNER})
        notes.append({"label": "Life recovered from Extracted Impales (Belmund's Bane)*",
                      "value": f"{life:,.1f} Life a second", "confidence": "MEDIUM",
                      "basis": (f"{pct:g}% of the Impale damage Extracted a second ({extracted:,.0f}: {how or 'no Impale'}),"
                                " each over 4 s: in a steady fight the same rate, counted in the Life sustain. Life "
                                "recovery rate modifiers not applied (UNVERIFIED)" + ("" if life > 0 else
                                                                                       ". No Impale Extracted: 0")),
                      "play": "Impale and Extract with Attack hits: the more Impale damage, the more Life"})
    if any(NO_RECOVER_EXTRACTED.match(t.strip()) for t in texts):
        notes.append({"label": "Extracted targets cannot recover Life (Belmund's Bane)*", "value": "not counted",
                      "confidence": "LOW",
                      "basis": "matters only against a boss that heals (the Arbiter of Ash heals to full at 55%: 1.45 Life "
                               "bars); whether a phase heal counts as recovering Life is unsettled, so the fight keeps the "
                               "heal (UNVERIFIED). If it doesn't heal, that fight is 1.0 bars: about 31% less Life to remove",
                      "play": "Extract an Impale before the Arbiter's 55% gate"})
    return entries, notes


# --- Dreadroar: "Recover 1% of maximum Life per maximum Rage over 4 seconds when you Warcry while at maximum Rage" -------
# Mod UniqueRecoverXPercentMaxLifePerRageWarcryMaxRage1 (overlay game-27434897 ModItemExclusive 5601); carrier Dreadroar
# (tool_uniques raw_1_0, beside "Lose all Rage when you use a Warcry to empower 1 additional Attack per 15 Rage Lost";
# checked: the overlay's ModItemExclusive / ModItem texts for "when you Warcry while at maximum Rage": this one mod; poe2db
# not checked: UNVERIFIED second source). PoB parses nothing of it (UNVERIFIED: screened in POE2T31135).
# Read from ITEMS8's Dreadroar model (conditions' build.dreadroar: (Rage lost a Warcry, Warcries a second, ...)): each
# Warcry loses all Rage and Rage builds from 0 again, so a Warcry is at maximum Rage when the Rage it loses is the
# maximum (the build refills to the top between cries); then each cry recovers N% x maximum Rage of maximum Life over 4 s
# (steady: the same rate). Below the maximum: 0, said. MEDIUM-LOW: the cries are taken evenly spaced (all at the
# top or none); at the top: DREADROAR_TOP_SLACK.
DREADROAR_LIFE = re.compile(r"^Recover (\d+(?:\.\d+)?)% of maximum Life per maximum Rage over (\d+(?:\.\d+)?) seconds "
                            r"when you Warcry while at maximum Rage$", re.I)
DREADROAR_LIFE_OWNER = "parse12-dreadroar-life"
# A cry finds maximum Rage when the Rage it loses is within one whole Rage of the maximum: ITEMS8's model caps the climb
# between cries at the steady average (conditions.rage_on_shift), whose fraction below the maximum is the decay between
# hits, and Rage is a whole count (MEDIUM-LOW reading; the build's own climb and decay, no flat rate).
DREADROAR_TOP_SLACK = 1.0


def dreadroar_life_income(texts: list[str], dread: tuple | None, most: float, life: float
                          ) -> tuple[list[dict], list[dict]]:
    """(build.extra_income entries, notes) for the Dreadroar Life line among `texts`; `dread`: build.dreadroar (Rage
    lost a Warcry, Warcries a second, ..., how) or None; `most`: maximum Rage; `life`: maximum Life."""
    pct = sum(float(m.group(1)) for t in texts if (m := DREADROAR_LIFE.match(t.strip())))
    if pct <= 0:
        return [], []
    each, cries = (float(dread[0] or 0.0), float(dread[1] or 0.0)) if dread else (0.0, 0.0)
    how = str(dread[4]) if dread and len(dread) > 4 else "no Warcry read"
    at_max = cries > 0 and most > 0 and each >= most - DREADROAR_TOP_SLACK
    per_cry = pct / 100 * most * max(life, 0.0)
    rate = cries * per_cry if at_max else 0.0
    entries = ([{"pool": "Life", "per_second": rate, "uptime": 1.0, "kind": "",
                 "label": f"Life from Warcries at maximum Rage ({cries:.3f}/s x {per_cry:,.0f})",
                 "owner": DREADROAR_LIFE_OWNER}] if rate > 0 else [])
    why = (f"each Warcry ({cries:.3f}/s: {how}) finds the full {most:g} Rage: {pct:g}% x {most:g} of {life:,.0f} Life = "
           f"{per_cry:,.0f} over 4 s, counted in the Life sustain" if at_max else
           f"no Warcry is used ({how}): 0" if cries <= 0 else
           f"Rage refills only to {each:.1f} of {most:g} between Warcries (each loses all Rage): never at maximum, 0")
    return entries, [{"label": "Life on Warcry at maximum Rage (Dreadroar)*", "value": f"{rate:,.1f} Life a second",
                      "confidence": "MEDIUM-LOW", "basis": why + " (cries taken evenly spaced; at maximum: within 1 Rage of it)",
                      "play": "Warcry only once Rage is full: each full-Rage cry recovers "
                              f"{pct:g}% of Life per maximum Rage"}]
