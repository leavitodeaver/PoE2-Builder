"""The "How to play it" guide (scratch spec of 9 Nov, the user's design): the headline DPS counts the conditions the
build leans on, played as intended; this works out what each one is worth, for the finished build only (never during
the search), so the result can say "X DPS without it" and what the player does to keep it.

Every Configuration condition the resolver can set (conditions.CONDITIONS) is classified here, plus PoB options the
resolver never sets that a fight decides or a player chooses:
- player: the player's choice (distance and Presence, close range, standing still). The headline assumes the player
  does it; the row gives the DPS without it.
- build: applied by the build's own rates (ailments, debuffs, charges, Rage, Withered). They keep their modelled uptime.
  One up for only part of the fight is counted at that share (Search.weigh_uptimes) and gets a row: its uptime, the DPS
  with it always up and never up, and its share of the headline.
- fight: decided by the boss (being hit, its life %). A row gives the range: without it if the headline counts it,
  with it if the headline doesn't. The boss's Low Life is weighted into the headline by its share of the boss's life
  (Search.weigh_life); its row gives DPS above and below 35%.
"""

from __future__ import annotations

import os
from typing import Any

from builder.search.conditions import CONDITIONS, MELEE_DISTANCE, RANGED_DISTANCE
from builder.search.objective import number

PLAYER, BUILD, FIGHT = "player", "build", "fight"
MIN_CHANGE = 0.005  # a row only when the condition moves the DPS by at least 0.5%
# (PERF190 round 3 row 3; the manager 20 Dec 11:21) the guide's trials cost two assumption applies each (the trial, then
# the put-back): THE USER's 19 Dec build read the guide in 60.4 s past its hard end (POE2T35466). GUIDE_CHAIN: one apply
# per trial, the last trial's put-back and the next trial switched together, and one put-back at the end. Each trial
# then starts from the last trial's applied state, not the base's, so a model that reads the state before it (SEARCH54's
# lag) moves the rows' readings a little; the delivered build doesn't move (inner.guide_on_delivered puts the finishing
# check's state back). OFF until the manager rules: POE2_PLAY_GUIDE_CHAIN=1 turns it on.
GUIDE_CHAIN = os.environ.get("POE2_PLAY_GUIDE_CHAIN", "0") == "1"
# (MECHC98; SEARCH65's route 5 Dec 20:33: finalize takes 25-38% of each gate's wall, and the guide's what-ifs, each a
# switch + a re-score (+ a settle), are part of it) POE2_PLAY_GUIDE_WHATIFS=0 skips every row that re-scores the build
# (the per-condition trials and the trial rows: seething_pause, alignment_row, sigil_row, raised_row, orb_near_row,
# curse_lapse_row, bank_rows, last_stand_row, fight_ramp.steady_rows) and keeps the rows read from what the search
# already holds (uptime rows, usage notes, the boss-moving / Heavy Stun / Consecrated / kept-flask / curse-zone / time
# rows). Default 1: today's guide, the same code path. Every trial puts the build back (the restore check row says so
# when it doesn't), so skipping them changes no other part of the result; a gate that doesn't print the guide (gate4
# stores it only) can set 0. The skipped rows are named in one row so a reader knows.
WHATIFS_SWITCH = "POE2_PLAY_GUIDE_WHATIFS"
TRIAL_ROWS = ("seething_pause", "alignment_row", "sigil_row", "raised_row", "orb_near_row", "curse_lapse_row",
              "last_stand_row", "bank_rows", "steady_rows", "minion_counts.guide_rows")


# (FINALIZE4; BUILDTEST6's bt9 (c), POE2T20611: Smith of Kitava, Rolling Slam) THE GUIDE'S HEADLINE ON THE TRIALS' OWN
# BASIS. Each trial reads the build after a recalculation (setConfig: the mod list rebuilt, PoB recalculated) and an
# assumptions pass, but the headline was the stats as finalize handed them over, which that same re-score moved: 5,603
# against 5,644 (the "(restore check)" row said so), so ~8 conditions that move nothing (Been hit, Melee hit, Hit
# recently, close range, Standing still, Low / Full Life) each read +0.7% and passed MIN_CHANGE, and the drift passed
# seething_pause's gate too ("Seething Body: pause" on a build with no Seething Body). Now, before any trial, the build
# is re-scored once the way a trial is (set_config({}) + assumptions.apply()) and the headline read from there: a
# condition that moves nothing reads the headline exactly, and the delivered number (read after the guide) is on the
# same basis. POE2_PLAY_GUIDE_FRESH_BASE=0: as before. Only with the what-ifs on (they are what re-score).
FRESH_BASE_SWITCH = "POE2_PLAY_GUIDE_FRESH_BASE"


def fresh_base_on() -> bool:
    """FRESH_BASE_SWITCH (ON unless set to 0; read at call time)."""
    import os

    return os.environ.get(FRESH_BASE_SWITCH, "1").strip() not in ("0", "false", "off")


def whatifs_on() -> bool:
    """Whether the guide runs its re-scoring what-ifs (WHATIFS_SWITCH; on unless set to 0)."""
    import os

    return os.environ.get(WHATIFS_SWITCH, "1").strip() not in ("0", "false", "off")

# var -> (kind, what the player does / what the fight does). Conditions not listed are build-applied.
KINDS: dict[str, tuple[str, str]] = {
    "enemyDistance": (PLAYER, "stand at the distance assumed"),
    "conditionAtCloseRange": (PLAYER, "fight the boss at close range"),
    "conditionStationary": (PLAYER, "stand still while attacking or casting"),
    "conditionHitMeleeRecently": (PLAYER, "land a melee hit at least every 4 s"),
    "conditionHitRecently": (PLAYER, "hit the boss with one of your own skills at least every 4 s"),  # (MECH126)
    "parryActive": (PLAYER, "attack as often as you can and Parry the boss's telegraphed hits (about one "
                            "every 5 s assumed), or cast Refutation on cooldown (how much you parry is up to you)"),
    "conditionBeenHitRecently": (FIGHT, "the boss lands a hit on you at least every 4 s (your evasion and block allow it)"),
    "conditionBlockedRecently": (FIGHT, "you block one of the boss's hits at least every 4 s"),
    "conditionDodgeRolledRecently": (PLAYER, "dodge roll at least every 4 s (a build that leans on rolling rolls about "
                                             "every 2 s, the user's default; MECHC27, LOW)"),
    "conditionFullEnergyShield": (FIGHT, "you're on Full Energy Shield: the boss's landed hits take you off it, your Energy "
                                         "Shield recovery and Recharge bring you back (MECHC27, MEDIUM)"),
    "conditionFullLife": (FIGHT, "you're on Full Life: the boss's landed hits and your Life costs take you off it, your "
                                 "Life recovery brings you back (MECHC27: the share from both, MEDIUM)"),
    "conditionShapeshiftToAnimal": (PLAYER, "shift between Human and animal form at least every 4 s (your presses of "
                                            "skills the form can't use shift you back; MECHC34, MEDIUM)"),
    "conditionShapeshiftToHuman": (PLAYER, "shift back to Human form at least every 4 s (MECHC34, MEDIUM)"),
}
# PoB options the resolver never sets: the guide tries each switched on. (label, kind, play). Low Life: "A player or
# monster is on Low Life if it has 35% of its Maximum Life or less" (game files, KeywordPopups).
OFF_OPTIONS: dict[str, tuple[str, str, str]] = {
    "conditionStationary": ("Standing still", PLAYER, "stand still while attacking or casting (not counted in the headline)"),
    "conditionEnemyLowLife": ("Boss on Low Life (its last 35%)", FIGHT,
                              "the execute range: the last 35% of the boss's life (not weighted into the headline)"),
    "conditionEnemyFullLife": ("Boss on Full Life", FIGHT,
                               "only the opening hit, before the boss takes damage (not weighted into the headline: one "
                               "hit is a negligible share of a boss's life)"),
    # (LOWLIFE1; THE USER 10 Dec: builds reserve Life or raise the Low Life floor to stay there all fight) tried only
    # while the build isn't already there (lowlife.py's flag / PoB's reserved-pool rule hold it on: no change, no row).
    # PoB's box also caps the hit pool at the threshold (CalcDefence 2864): the row's DPS is the payoff; the defence cost
    # is the reservation's.
    "conditionLowLife": ("You on Low Life all fight (not counted: the build doesn't hold it)", PLAYER,
                         "reserve Life down to your Low Life threshold (35%, or 75% with an old Coward's Legacy): "
                         "Infernalist's Beidat notables (33% each at 1.0: two are enough), Atziri's Communion on a "
                         "Persistent skill, or 1.0's Coward's Legacy ('You count as on Low Life'); costs the reserved "
                         "Life from your hit pool"),
    "conditionLowMana": ("You on Low Mana all fight (not counted: the build doesn't hold it)", PLAYER,
                         "hold Mana at or below your Low Mana threshold (35%, 50% with Idle Hands): spend it down, or "
                         "with Serpent's Lesson reserve Life to 35%; your 'while not on Low Mana' lines turn off"),
}
assert all(var in {c.var for c in CONDITIONS} for var in KINDS), "KINDS names a condition the resolver doesn't know"


LOW_OPTIONS = {"conditionLowLife": "OWN_LOW_LIFE", "conditionLowMana": "OWN_LOW_MANA"}


def _own_low_readers(build: Any) -> set[str]:
    """(LOWLIFE1) The Low Life / Low Mana boxes some line of the build's own reads (lowlife.reads)."""
    from builder.search import lowlife

    try:
        lines = [e.get("text") or "" for e in build.call("sourceLines")["lines"]]
    except Exception:  # noqa: BLE001 (a stand-in build without the call: no trial)
        return set()
    return {var for var, name in LOW_OPTIONS.items() if lowlife.reads(lines, getattr(lowlife, name))}


def kind(var: str) -> str:
    return KINDS.get(var, (BUILD, ""))[0]


def _other_distance(value: object) -> float:
    """The other range for the boss distance (10 units a metre): close if the headline stands far, far if close. A ranged
    build the search moved in to the edge of its Presence (conditions.distance_candidates; RESEARCH25 #151) is compared
    with standing back at the ranged distance, its "without it" (MECHC8: before, with close range, which hid the cost of
    stepping out of its Presence)."""
    return RANGED_DISTANCE * 10 if number(value) < RANGED_DISTANCE * 10 else MELEE_DISTANCE * 10


def guide(search: Any, fresh_base: bool | None = None) -> list[dict]:
    """One row per player- or fight-decided condition that moves the finished build's DPS: switch it (one
    recalculation, the assumptions re-applied), read the DPS on the headline's basis, put it back. The trials read the DPS
    before the Low Life weighting (objective.life_factor), which is then applied to every row but the Low Life one: that
    row gives the range (above 35% of the boss's life, and below it)."""
    build, active = search.build, search.conditions.active
    labels = {c.var: c.label for c in CONDITIONS}
    # (FINALIZE4: the headline re-scored as each trial is, FRESH_BASE_SWITCH; FINALIZE6: `fresh_base` False, finalize's
    # second guide on the delivered state when the first one's re-score moved it, inner.guide_on_delivered)
    light = getattr(search, "guide_light", False)  # (PERF192 row 5: past the time promise: the rows that re-score nothing)
    if whatifs_on() and not light and (fresh_base_on() if fresh_base is None else fresh_base):
        build.set_config({})
        search.assumptions.apply()
    headline = build.objective.dps(build.stats)
    factor = getattr(build.objective, "life_factor", 1.0)
    build.objective.life_factor = 1.0
    base = build.objective.dps(build.stats)
    if base <= 0:
        build.objective.life_factor = factor
        return []
    whatifs = whatifs_on() and not light  # (MECHC98: WHATIFS_SWITCH's note)
    trials: list[tuple[str, str, str, object, object, bool]] = []  # var, label, kind, trial value, restore value, counted
    weighed = {row["var"] for row in getattr(search, "uptime_rows", [])}  # (their row below: Parried)
    for var, info in (active.items() if whatifs else ()):
        k = kind(var)
        if k == BUILD or var in weighed:
            continue
        trial = _other_distance(info["value"]) if var == "enemyDistance" else False
        trials.append((var, labels.get(var, var), k, trial, info["value"], True))
    config = build.call("getConfig")["input"]
    readers = _own_low_readers(build) if whatifs else set()
    for var, (label, k, _) in (OFF_OPTIONS.items() if whatifs else ()):
        if var in LOW_OPTIONS and var not in readers:  # (LOWLIFE1: no line of yours reads it: no trial)
            continue
        if config.get(var) in (None, False, 0):
            trials.append((var, label, k, True, False, False))
    rows = []
    pending: dict = {}  # (GUIDE_CHAIN: the last trial's put-back, not applied yet)
    for var, label, k, trial, restore, counted in trials:
        build.set_config({**pending, var: trial})
        search.assumptions.apply()
        dps = build.objective.dps(build.stats)
        if GUIDE_CHAIN:
            pending = {var: restore}
        else:
            build.set_config({var: restore})
            search.assumptions.apply()
        if abs(dps - base) < MIN_CHANGE * base:
            continue
        play = KINDS[var][1] if var in KINDS else OFF_OPTIONS[var][2]
        if var == "conditionEnemyLowLife":
            weighted = factor != 1.0
            rows.append({"var": var, "label": label, "kind": k, "counted": weighted,
                         "play": ("the execute range: the last 35% of the boss's life, weighted 35% into the headline "
                                  f"(x{factor:.3f})" if weighted else play),
                         "dps_with": dps, "dps_without": base, "change": (dps - base) / base, "confidence": "theory"})
            continue
        dps, scaled = dps * factor, base * factor
        if var == "enemyDistance":
            label = f"Boss at {number(restore) / 10:g} m (at {number(trial) / 10:g} m instead)"
            play = (f"stay within {number(restore) / 10:g} m of the boss" if number(restore) < number(trial)
                    else f"keep about {number(restore) / 10:g} m from the boss")
        rows.append({
            "var": var, "label": label, "kind": k, "counted": counted, "play": play,
            "dps_with": dps if not counted else scaled, "dps_without": scaled if not counted else dps,
            "change": (dps - scaled) / scaled,
            "confidence": "modelled" if k == PLAYER else "theory",
        })
    if pending:  # (GUIDE_CHAIN: the last trial put back)
        build.set_config(pending)
        search.assumptions.apply()
    build.objective.life_factor = factor
    for row in getattr(search, "uptime_rows", []):  # effects counted at their share of the fight (Search.weigh_uptimes)
        never = headline / row["factor"] * row["ratio"] if row["factor"] > 0 else 0.0
        always = headline / row["factor"] if row["factor"] > 0 else 0.0
        if never <= 0 or abs(headline - never) < MIN_CHANGE * never:
            continue
        if row["var"] == "onLeyline":  # (MECHC26; the user, 15 Nov: "a note in the build result showing dps for both")
            rows.append({"var": "onLeyline", "label": f"Leylines: on a Leyline {row['uptime']:.0%} of the fight*",
                         "kind": PLAYER, "counted": True, "uptime": row["uptime"],
                         "dps_share": (headline - never) / headline,
                         "play": (f"stand in the Leylines: {always:,.0f} DPS inside them, {never:,.0f} outside; the headline "
                                  f"counts {row['uptime']:.0%} inside (the user, 15 Nov: a player who takes it stands in them)"),
                         "dps_with": always, "dps_without": never, "change": (always - never) / never,
                         "confidence": "the user's share (LOW: where leylines appear is the game's)"})
            continue
        if row["var"] == "parryActive":  # the user (11 Nov): "X dps when boss is parried, Y dps when not"
            plan = getattr(search.conditions, "parry_plan", None)
            lost = plan.lost if plan is not None else 0.0
            rows.append({"var": "parryActive", "label": f"{row['label']} (up {row['uptime']:.0%} of the main skill's hits)",
                         "kind": PLAYER, "counted": True, "uptime": row["uptime"],
                         "dps_share": (headline - never) / headline,
                         "play": (f"{KINDS['parryActive'][1]}: {always / (1 - lost):,.0f} DPS while the boss is Parried, "
                                  f"{never / (1 - lost):,.0f} while it isn't (the main skill attacking; the parries take "
                                  f"{lost:.0%} of its time, counted in the headline, and scaling the DPS by attack time "
                                  "is exact for hits, approximate for damage over time)"),
                         "dps_with": headline, "dps_without": never, "change": (headline - never) / never,
                         "confidence": "modelled"})
            continue
        rows.append({"var": row["var"], "label": f"{row['label']} (up {row['uptime']:.0%} of the fight)", "kind": BUILD,
                     "counted": True, "uptime": row["uptime"], "dps_share": (headline - never) / headline,
                     "play": (f"kept up by the build's own rates {row['uptime']:.0%} of the fight, counted at that share "
                              f"({always:,.0f} DPS were it always up)" + (f"; {row['defence']}" if row["defence"] else "")),
                     "dps_with": headline, "dps_without": never, "change": (headline - never) / never,
                     "confidence": "theory"})
        # Another reading of an unsettled rule (conditions.alt_uptimes; the Arcane Surge support's counter, MECHC1): this
        # row gives the DPS at the other uptime, not counted. Shown whichever way it differs (MECHC71; MECH117 via the
        # manager 27 Nov 14:38: R69-5's "no Bleed" reading is LOWER than the counted uptime, and a higher-only test hid it).
        alt = getattr(search.conditions, "alt_uptimes", {}).get(row["var"])
        if alt is not None and alt[0] != row["uptime"]:
            ratio = row["ratio"]
            other = always * (alt[0] + (1 - alt[0]) * ratio)
            rows.append({"var": row["var"], "label": f"{row['label']} up {alt[0]:.0%} instead of {row['uptime']:.0%}",
                         "kind": BUILD, "counted": False, "alt_uptime": alt[0],
                         "play": f"{alt[1]}: {other:,.0f} DPS (not counted in the headline, {headline:,.0f})",
                         "dps_with": other, "dps_without": headline, "change": (other - headline) / headline,
                         "confidence": "theory"})
    # How the build feeds its Combo and walking gems (Usage.play_note: the press hook's rate in plain English, with its
    # "without it / with it" figures in the text; COVC10-11, MECHC7: before, never shown). Counted in the headline at that
    # rate, so the row moves nothing here.
    usage = getattr(search, "usage", None)
    if usage is not None:
        names = sorted({g["name"] for group in build.call("groups")["groups"] if group.get("enabled") is not False
                        for g in group.get("gems") or [] if g.get("enabled", True) and not g.get("support")})
        for name in names:
            if note := usage.play_note(name):
                rows.append({"var": f"usage:{name}", "label": f"{name}: how the build feeds it", "kind": PLAYER,
                             "counted": True, "play": note, "dps_with": headline, "dps_without": headline,
                             "change": 0.0, "confidence": "modelled"})
    if whatifs and (row := seething_pause(search, headline)):
        rows.append(row)
    if whatifs and (row := alignment_row(search, headline)):
        rows.append(row)
    if whatifs and (row := sigil_row(search, headline)):
        rows.append(row)
    from builder.search import fight_ramp  # (RAMP1: the real fight's steady row, on loan from MECH-C)
    if whatifs:
        rows += fight_ramp.steady_rows(search, headline)
    if row := boss_moving_row(search, headline):
        rows.append(row)
    if whatifs and (row := raised_row(search, headline)):
        rows.append(row)
    if getattr(search, "gems", None) is not None:  # (a stand-in search in a test has none)
        from builder.search import minion_counts  # (MECHR62, A67-540)
        rows += minion_counts.guide_rows(search, headline, whatifs)
    if row := heavy_stunned_row(search, headline):
        rows.append(row)
    if row := consecrated_row(search, headline):
        rows.append(row)
    if whatifs and (row := orb_near_row(search, headline)):
        rows.append(row)
    if whatifs and (row := curse_lapse_row(search, headline)):
        rows.append(row)
    if whatifs and (row := last_stand_row(search, headline)):
        rows.append(row)
    rows += kept_flask_rows(search, headline)
    rows += curse_zone_rows(search, headline)
    if whatifs:
        rows += bank_rows(search, headline)
    rows += time_rows(search, headline)
    if not whatifs:
        rows.append({"var": "", "label": "(what-if rows skipped)", "kind": BUILD, "counted": False, "play": "",
                     "dps_with": headline, "dps_without": headline, "change": 0.0,
                     "confidence": (("the run's time limit" if light else f"{WHATIFS_SWITCH}=0") + ": the per-condition trials "
                                    f"and the rows that re-score the build ({', '.join(TRIAL_ROWS)}) weren't run")})
    after, base = build.objective.dps(build.stats), headline
    if abs(after - base) > 1e-6 * base:  # the switches must leave the build as it was; say so if they didn't
        rows.append({"var": "", "label": "(restore check)", "kind": BUILD, "counted": False, "play": "",
                     "dps_with": base, "dps_without": after, "change": (after - base) / base,
                     "confidence": f"the build's DPS read {after:,.0f} after the trials, {base:,.0f} before"})
    return sorted(rows, key=lambda r: -abs(r["change"]))


def seething_pause(search: Any, headline: float) -> dict | None:
    """Seething Body managed (MECHC8; FIX_QUEUE "Seething Body"): the headline counts the bar left to fill and reset
    (models.flame_uptime); pausing near the top holds Elemental Archon all fight at the cost of the pauses
    (models.flame_pause_share). One trial with Archon held, scaled by the casting share; a row only when it moves the
    DPS. Not counted in the headline (a play strategy the player chooses; scaling by casting time is exact for hits,
    approximate for damage over time, which goes on during the pauses)."""
    from builder.search import models

    build = search.build
    models.FLAME_MANAGED = True
    try:
        search.assumptions.apply()
        held = build.objective.dps(build.stats)
    finally:
        models.FLAME_MANAGED = False
        search.assumptions.apply()
    if abs(held - headline) < MIN_CHANGE * headline:
        return None  # (no Seething Body Archon, or it's already up all fight)
    stats = build.call("stats", fields=["Mana", "ManaPerSecondCost"])
    rules = models.flame_rules([str(e.get("text", "")) for e in build.call("sourceLines").get("lines") or []])
    share = models.flame_pause_share(number(stats.get("Mana")), number(stats.get("ManaPerSecondCost")), rules)
    if share <= 0:
        return None  # (MECHC72: no decay line: a pause never brings the bar back to High)
    idle, decay = (rules.idle, rules.decay) if rules is not None else (models.FLAME_IDLE, models.FLAME_DECAY)
    paused = held * share
    better = paused > headline
    return {"var": "seething:pause", "label": "Seething Body: pause near the top of Infernal Flame", "kind": PLAYER,
            "counted": False,
            "play": (f"cast until Infernal Flame is nearly full, then stop for about "
                     f"{models.flame_pause_seconds(rules):.1f}s ({idle:g} s before it decays, "
                     f"then {decay:.0%} of its maximum per second back to High): Elemental Archon stays up (it doesn't expire on High "
                     f"Flame) and the bar doesn't reset (no Fire hit of your maximum Life and Energy Shield), but you cast {share:.0%} of the time: "
                     f"{paused:,.0f} DPS with pausing, {headline:,.0f} without (the headline: fill and reset)"
                     + ("; pausing is the stronger way to play it" if better else "; not worth it for this build")),
            "dps_with": paused, "dps_without": headline, "change": (paused - headline) / headline,
            "confidence": "theory (decay rate and its basis MEDIUM; the player's timing LOW)"}


# The ledger entries counted at Alignment's matched share (models.alignment_match_share, COVE5; share: alignment)
ALIGNMENT_ENTRIES = ("support-alignment-damage", "support-alignment-projectiles")


def alignment_row(search: Any, headline: float) -> dict | None:
    """Alignment's "without it / with it" row (MECHC10; FIX_QUEUE ~09:52, COVE3/COVE5): the headline counts the matched
    share of attacks (stepping round the boss after each match); without it (standing still) only the first attack
    matches, so the bonus is ~0: one recalculation with the Alignment lines left out. The play text is the entry's own
    (models.alignment_match_share). Counted in the headline, so the row moves nothing there."""
    build = search.build
    mods = list(getattr(search.assumptions, "mods", None) or [])
    kept = [m for m in mods if m.get("entry") not in ALIGNMENT_ENTRIES]
    if len(kept) == len(mods):
        return None
    try:
        build._committed(build.call("setAssumptions", mods=kept, fields=build.objective.fields))
        still = build.objective.dps(build.stats)
    finally:
        build._committed(build.call("setAssumptions", mods=mods, fields=build.objective.fields))
    if abs(headline - still) < MIN_CHANGE * max(headline, 1e-9):
        return None
    play = next((n.get("play") for n in getattr(search.assumptions, "active", None) or []
                 if n.get("entry") in ALIGNMENT_ENTRIES and n.get("play")), "")
    return {"var": "alignment:match", "label": "Alignment: step round the boss to match the indicated direction",
            "kind": PLAYER, "counted": True,
            "play": (play + " " if play else "") + f"{headline:,.0f} DPS stepping round the boss (the headline), "
                                                  f"{still:,.0f} standing still",
            "dps_with": headline, "dps_without": still, "change": (headline - still) / still if still else 0.0,
            "confidence": "theory (the match interval LOW)"}


def sigil_row(search: Any, headline: float) -> dict | None:
    """Sigil of Power's inside / outside row (MECHC29; the manager 16:11, by the user's Leylines reasoning, 15 Nov:
    "assume you're trying to stand in them if you take the ability, so 75% with a note in the build result showing dps
    for both inside and outside"): the headline counts conditions.sigil_stages (its stages x 75% of the fight in it, LOW);
    inside = the stages while standing in it, outside = 0 stages. Two recalculations, put back after."""
    from builder.search.conditions import LEYLINE_UPTIME, SIGIL

    info = search.conditions.active.get("sigilOfPowerStages")
    if not info or number(info.get("value")) <= 0:
        return None
    build, held = search.build, number(info["value"])
    inside_stages = number(info.get("mean", held)) / LEYLINE_UPTIME  # (PARSE4: the box's mean, not its ceil share)
    dps = {}
    try:
        for name, value in (("inside", inside_stages), ("outside", 0)):
            build.set_config({"sigilOfPowerStages": value})
            search.assumptions.apply()
            dps[name] = build.objective.dps(build.stats)
    finally:
        build.set_config({"sigilOfPowerStages": held})
        search.assumptions.apply()
    inside, outside = dps["inside"], dps["outside"]
    if outside <= 0 or abs(inside - outside) < MIN_CHANGE * outside:
        return None
    return {"var": "sigilOfPowerStages", "label": f"{SIGIL}: standing in it {LEYLINE_UPTIME:.0%} of the fight*",
            "kind": PLAYER, "counted": True,
            "play": (f"stand in your {SIGIL} while you cast: {inside:,.0f} DPS inside it ({inside_stages:.2f} stages on "
                     f"average), {outside:,.0f} outside; the headline counts {LEYLINE_UPTIME:.0%} inside (the user's "
                     "Leylines reasoning, applied by the manager, 15 Nov 16:11: LOW)"),
            "dps_with": inside, "dps_without": outside, "change": (inside - outside) / outside,
            "confidence": "the user's share (LOW: where you stand is the fight's)"}


def boss_moving_row(search: Any, headline: float) -> dict | None:
    """"Boss moving" (MECHC11; MECH-D's bosses.moving_ceiling, MECHD3 / RESEARCH22 #122): the headline counts the boss
    standing in reach; the chosen boss spends up to that share of the fight in its own dashes, leaps and charges (an
    UPPER BOUND, LOW). A Melee main skill can't reach it while it travels, so its DPS at the ceiling is the headline x (1 -
    share): a "with it" row, never counted. Other main skills (projectiles, targeted spells, minions, totems) are taken as
    still hitting a moving boss, so no row here: a part placed on the ground that the boss walks out of loses its share
    at its own reader instead (MECHD9's reader rule, bosses.stay_share / still_there in the headline, with the
    standing-still row in that site's note: Twister's roam space, MECHC68; GEM47's set-off spikes and clouds); a placed
    part with no reader yet is still taken as hit all its life (UNVERIFIED, MECHD9's survey lists them)."""
    from builder.search import bosses

    build = search.build
    request = getattr(getattr(build, "ctx", None), "request", None)
    stats = {"_boss": getattr(request, "boss", None) or bosses.DEFAULT}
    share, basis = bosses.moving_ceiling(stats)
    types = getattr(getattr(search, "conditions", None), "main_types", None) or set()
    if share < MIN_CHANGE or "Melee" not in types:
        return None
    moving = headline * (1 - share)
    return {"var": "boss:moving", "label": f"Boss moving: {bosses.of(stats).name}'s dashes, leaps and charges",
            "kind": FIGHT, "counted": False,
            "play": (f"{basis}; a melee skill can't reach it while it travels: {moving:,.0f} DPS at that ceiling, "
                     f"{headline:,.0f} with the boss in reach (the headline). Close the gap at once after each dash"),
            "dps_with": headline, "dps_without": moving, "change": (headline - moving) / moving if moving else 0.0,
            "confidence": "theory (an upper bound on the loss; the travel time UNVERIFIED, MECH-D's LOW)"}


# (as models.CURSE_ZONE_SUPPORTS, MECH73: the supports holding curse_apply_as_curse_zone; kept here so the row's precheck
# runs before MECH73's commit lands)
CURSE_ZONE_SUPPORTS = ("Cursed Ground", "Doedre's Undoing", "Hayoxi's Fulmination")
CURSE_ZONE_PLAY = ("Lay {curse} as {zone}'s cursed area under the boss and fight it there: the numbers assume the boss "
                   "stays inside the area the whole time; whenever it walks out, the curse (and what it gives) is off.")


def curse_zone_rows(search: Any, headline: float) -> list[dict]:
    """A curse the build lays as an area on the ground (Cursed Ground, Doedre's Undoing, Hayoxi's Fulmination: MECH73's
    CurseUse.zone, models.CURSE_ZONE_SUPPORTS; the manager, 14 Nov 20:03, MECH73's wording): one row per such curse,
    saying the headline keeps the boss in the area all fight (MEDIUM, an OVERCOUNT wherever it walks out). No trial: the
    headline counts the curse as on (counted)."""
    from builder.search import conditions

    build = search.build
    if not callable(getattr(build, "groups", None)) or getattr(build, "ctx", None) is None:
        return []  # (a stand-in build without gem groups: no curses to read)
    if not any(g.get("support") and g.get("name") in CURSE_ZONE_SUPPORTS and g.get("enabled", True)
               for group in build.groups() if group.get("enabled") is not False for g in group.get("gems") or []):
        return []  # (no curse-zone support socketed: nothing to read, no extra PoB calls)
    texts = [line["text"] for line in build.call("sourceLines")["lines"]]
    rows, seen = [], set()
    for use in conditions.curse_uses(build, dict(getattr(build, "stats", None) or {}), texts):
        zone = getattr(use, "zone", "")
        if not zone or use.name in seen:
            continue
        seen.add(use.name)
        rows.append({"var": f"curse-zone:{use.name}", "label": f"{use.name}: laid as {zone}'s cursed area*",
                     "kind": PLAYER, "counted": True, "play": CURSE_ZONE_PLAY.format(curse=use.name, zone=zone),
                     "dps_with": headline, "dps_without": headline, "change": 0.0,
                     "confidence": "MEDIUM (no boss-movement data: an OVERCOUNT wherever the boss leaves the area)"})
    return rows


def kept_flask_rows(search: Any, headline: float) -> list[dict]:
    """A flask PoB counts kept at full (a Life flask under Enduring Elixirs; a Mana flask with its own kept line) up only
    part of the fight (MECHC25; the manager, 14 Nov 16:45): PoB's stats with its slot on hold the flask's whole recovery
    (no charge limit) and ours its charge-limited average, so "with it" mixes both. The rows the user reads: while it's
    up, PoB's rate alone; while it's down, 0 from the flask; time-weighted, ours alone (flasks.pob_part_time_share,
    recovery_per_second). Defence numbers only: the DPS doesn't move."""
    from builder.search import flasks
    from builder.search.conditions import FULL_UPTIME, SWITCH_ON

    build = search.build
    equipped = getattr(build, "equipped", None) or {}
    if not any(equipped.get(slot) is not None for slot in flasks.FLASK_SLOTS):
        return []
    gain = flasks.Charges.of(build)
    rows = []
    for slot in flasks.FLASK_SLOTS:
        option = equipped.get(slot)
        if option is None:
            continue
        pool = flasks.slot_pool(slot, option.raw)  # (MECHC96: the flask's base's pool, Waistgate)
        info = build.call("flaskData", raws=[option.raw])["results"][0] or {}
        up = flasks.uptime(info, gain, pool)
        if not SWITCH_ON <= up < FULL_UPTIME:
            continue
        parts = []
        if (more := flasks.low_mana_more(option.raw, pool, gain)) > 1:  # (MECHC34, K5-3; POBA4: only where Mana gets there)
            parts.append(f"drink it only at Low Mana (35% of maximum or less): x{more:g} recovery a use, counted; "
                         "without waiting for Low Mana: x1")
        targets = [(pool, f"{pool}RegenRecovery", flasks.recovery_per_second(info, gain, pool, option.raw, own=True))]
        if pool == "Life" and gain.life_flask_to_es:
            targets.append(("Energy Shield", "EnergyShieldRegenRecovery", flasks.es_recovery_per_second(info, gain, option.raw)))
        for name, field, ours in targets:
            pob = flasks.pob_part_time_share(build, gain, field, pool)[0]
            if pob > 0:
                parts.append(f"{name}: {pob:,.1f}/s while it's up (PoB's rate, the flask's whole recovery over its "
                             f"duration), 0 while it's down, {ours:,.1f}/s time-weighted (the rate its charges allow, "
                             "counted in the floors)")
        if parts:
            rows.append({"var": f"flask:{slot}", "label": f"{option.name}: kept at full {pool}, up {up:.0%} of the fight",
                         "kind": BUILD, "counted": True, "uptime": up, "play": "; ".join(parts),
                         "dps_with": headline, "dps_without": headline, "change": 0.0, "confidence": "modelled"})
    return rows


def raised_row(search: Any, headline: float) -> dict | None:
    """Bastion of Light's shield taps (MECHC21; THE USER, 14 Nov: an item-granted skill the build presses is a button):
    "with the taps / without the taps". The headline counts the taps (models.raised_plan) when the build makes them
    (build.item_presses names Raise Shield); one trial with them off (models.RAISED_TAPS: the Blind and the taps' time
    both go), conditions and assumptions re-read, then put back. Counted in the headline; a build at its button cap can
    drop the taps (the search's switch) for the "without" figure."""
    from builder.search import models

    build = search.build
    presses = getattr(build, models.ITEM_PRESSES, None) or {}
    if models.RAISE_SHIELD not in presses or not models.raised_taps_on(build):
        return None
    rate, how = presses[models.RAISE_SHIELD]
    setattr(build.objective, models.RAISED_TAPS, False)
    try:
        search.settle()
        without = build.objective.dps(build.stats)
    finally:
        setattr(build.objective, models.RAISED_TAPS, True)
        search.settle()
    return {"var": "press:Raise Shield", "label": f"Raise Shield: tapped {rate:.2f} times a second for Bastion of Light's "
                                                  "Blind (a button)*", "kind": PLAYER, "counted": True,
            "play": (f"{how}: {headline:,.0f} DPS with the taps (the headline), {without:,.0f} without them. Raise Shield "
                     "counts as a button while you tap it; at the button cap, leave the taps (and Bastion's Blind) out"),
            "dps_with": headline, "dps_without": without,
            "change": (headline - without) / without if without > 0 else 0.0, "confidence": "theory (the tap's length LOW)"}


HEAVY_STUNNED_SELF = "heavy_stunned_self"  # (assumptions.heavy_stunned_self sets it: (share, Heavy Stuns/s, how))


def heavy_stunned_row(search: Any, headline: float) -> dict | None:
    """Heavy Stuns on you while channelling with the shield raised (MECHC30, assumptions.heavy_stunned_self): the headline
    counts the stunned share off the main skill's time; the row gives the DPS if no blocked hit ever stunned you (the
    line is "more Attack and Cast Speed" x -100 x share, so DPS / (1 - share)), and what raises the threshold."""
    share, rate, how = getattr(search.build, HEAVY_STUNNED_SELF, None) or (0.0, 0.0, "")
    if share <= 0 or share >= 1:
        return None
    without = headline / (1 - share)
    return {"var": "heavyStunnedSelf", "label": f"Heavily Stunned {share:.0%} of the fight while channelling with your "
                                                "shield raised*", "kind": PLAYER, "counted": True,
            "play": (f"{how}. {headline:,.0f} DPS with the Heavy Stuns (the headline), {without:,.0f} if none landed. "
                     "A higher Stun Threshold (Life; Unbreakable, Steadfast; Dionadair's double while raised) or more "
                     "Evasion (an equal chance to avoid the buildup) cuts them"),
            "dps_with": headline, "dps_without": without, "change": (headline - without) / without,
            "confidence": "MEDIUM (the buildup factor is the game's constant; its formula PoB's for monsters)"}


def consecrated_row(search: Any, headline: float) -> dict | None:
    """Your Consecrated Ground, inside / outside (MECHC30; the manager, 15 Nov 20:55, the user's Leylines ruling: "75% with
    a note in the build result showing dps for both inside and outside"): it moves no DPS (no player source makes your
    ground hurt enemies), so the row gives the Life regenerated and the Curse effect on you inside it and outside it; the
    headline's recovery counts 75% of the time it's laid (assumptions.consecrated_ground)."""
    found = getattr(search.build, "consecrated_ground", None)
    if not found:
        return None
    up, laid, effect, how = found
    life = float((search.build.stats or {}).get("Life") or 0.0)
    regen = 5.0 * effect
    return {"var": "consecratedGround", "label": "Consecrated Ground: standing inside it / outside it*", "kind": PLAYER,
            "counted": True,
            "play": (f"{how}: laid {laid:.0%} of the fight. Inside it: {regen:.1f}% of maximum Life regenerated a second "
                     f"({regen / 100 * life:,.0f} Life/s) and {50 * effect:.0f}% reduced Curse effect on you; outside it: "
                     f"neither. The recovery counts you inside {up:.0%} of the fight (75% of the time it's laid: the "
                     f"user's Leylines ruling). DPS is the same inside and outside ({headline:,.0f})"),
            "dps_with": headline, "dps_without": headline, "change": 0.0,
            "confidence": "LOW (standing in it 75% of the time it's laid)"}


# MECH-B's side-Orb note (models.orb_cycle, MECHB28) and the words its basis carries when the main Spell feeds the Orb
ORB_NOTE_LABEL = "Orb of Storms: bolts per second beside the main skill*"
# (MAINRULE5, FIX FOR TRAIN188 (e)) models.orb_cycle puts "and the other pressed Spells' x casts/s (...)" between "casts/s"
# and "near the Orb" when another pressed Spell casts near it (Mana Tempest beside Spark, POE2T35920), so the row was
# lost on such builds; the words after it are in both texts (the not-casting text reads "near the Orb (the play-guide")
ORB_NEAR_WORDS = " near the Orb (a play strategy"


def settle_to_rest(search: Any, target: float | None = None, most: int = 8) -> float:
    """(ROLES18) The DPS once settling moves it no more (or, putting a build back, once it reads `target` again): where Mana is
    short the pay order shares it a step a settle (press_charge.first_share; 1 to 8 settles, POE2T37502), so one settle read
    a trial, and left the build, part of the way. At rest already: two settles for a trial, one to put a build back."""
    dps = search.build.objective.dps
    last = None
    for _ in range(most):
        search.settle()
        now = dps(search.build.stats)
        if any(x is not None and abs(now - x) <= 1e-6 * abs(x) for x in (last, target)):
            break
        last = now
    return now


def orb_near_row(search: Any, headline: float) -> dict | None:
    """A side Orb of Storms fed by the main Spell's casts (MECHC26; MECHC25's Handover 2): the headline takes every
    main-Spell cast as near the Orb (models.orb_cycle: each fires a bolt, so the Orb ends at its maximum bolts sooner and
    is recast); one trial with no cast near it (its timer bolts only, the Orb lasting its whole duration), conditions and
    assumptions re-read, then put back. Counted in the headline. The trial hands orb_cycle the main skill's row at 0
    casts a second (the switch MECH-B's code has none of yet: asked for in MECHC26's report); nothing else in
    press_model reads that copy. Lightning Infusion Remnants follow the Orb's presses only once build.orb_presses lands
    (MECHB29): until then both figures carry the same Remnants."""
    from builder.search import models

    note = next((n for n in getattr(getattr(search, "assumptions", None), "active", None) or []
                 if n.get("label") == ORB_NOTE_LABEL and ORB_NEAR_WORDS in (n.get("basis") or "")), None)
    if note is None:
        return None  # (no side Orb, or the main skill isn't a hand-cast Spell: timer bolts only, nothing to choose)
    build, cycle = search.build, models.orb_cycle
    if not getattr(build.objective, "full", True):
        return None  # (the headline scores the main skill alone: the Orb's bolts and recasts aren't in it)
    main = note["basis"].split("'s ", 1)[0]

    def away(orb: dict, main_rate: dict | None, *args: Any, **kwargs: Any) -> tuple[float, float, dict]:
        return cycle(orb, {**main_rate, "speed": 0.0} if main_rate else main_rate, *args, **kwargs)

    models.orb_cycle = away
    try:
        without = settle_to_rest(search)
    finally:
        models.orb_cycle = cycle
        settle_to_rest(search, headline)
    return {"var": "orb:near", "label": f"Orb of Storms: cast {main} near the Orb*", "kind": PLAYER, "counted": True,
            "play": (f"Cast {main} where your Orb of Storms is: each cast fires a bolt from it, so an Orb ends at its "
                     f"most bolts sooner and you recast it. {headline:,.0f} DPS casting near it (the headline), "
                     f"{without:,.0f} away from it (its timer bolts only). Bolts: {note['value']}. Every cast is taken "
                     "as near (what 'near' covers: UNVERIFIED)"
                     + ("" if without <= headline else "; for this build casting away from it is stronger (the recasts "
                        "cost the main Spell more than the bolts give): the headline is the lower figure")),
            "dps_with": headline, "dps_without": without,
            "change": (headline - without) / without if without > 0 else 0.0,
            "confidence": "MEDIUM (what 'near' covers UNVERIFIED; the player stays by the Orb)"}


def curse_lapse_row(search: Any, headline: float) -> dict | None:
    """Letting a hand-cast curse run out for Withering Hex (MECHC26; MECH75's models.CURSE_LAPSE, the search's choice:
    a curse cast just after the last ran out finds the boss uncursed, so Withering Hex inflicts its Withered stacks; the
    curse is up D / (D + 0.5 s) of the fight, the gap the player's timing, LOW). One trial with the other choice
    (the curses the build may play so if the headline keeps them up, none if it lets them lapse), then put back."""
    from builder.search import conditions, models

    build = search.build
    if not callable(getattr(build, "call", None)) or getattr(build, "ctx", None) is None:
        return None
    texts = [line["text"] for line in build.call("sourceLines")["lines"]]
    candidates = conditions.curse_lapse_candidates(build, texts)
    if not candidates:
        return None  # (no Withering Hex, or no curse cast by hand)
    objective = build.objective
    current = set(getattr(objective, models.CURSE_LAPSE, None) or ())
    other = set() if current else set(candidates)
    setattr(objective, models.CURSE_LAPSE, other)
    try:
        search.settle()
        trial = objective.dps(build.stats)
    finally:
        setattr(objective, models.CURSE_LAPSE, current)
        search.settle()
    lapsing, kept = (headline, trial) if current else (trial, headline)
    names = ", ".join(sorted(current or other))
    return {"var": "curse-lapse", "label": f"Let {names} run out for Withering Hex*", "kind": PLAYER,
            "counted": bool(current),
            "play": (f"let {names} run out and recast it about {models.CURSE_LAPSE_GAP:g} s later, so each cast lands on an "
                     f"uncursed boss and Withering Hex inflicts its Withered stacks: {lapsing:,.0f} DPS letting it lapse, "
                     f"{kept:,.0f} keeping it up; the headline "
                     + ("lets it lapse (the search chose it)" if current else "keeps it up (the search's choice)")),
            "dps_with": lapsing, "dps_without": kept,
            "change": (lapsing - kept) / kept if kept > 0 else 0.0,
            "confidence": "theory (the recast's timing LOW)"}


def _bank_trial(search: Any, switch: str, recorded: bool = False) -> tuple[float, list]:
    """(the DPS with bank.<switch> off, what fight_start recorded in that trial if `recorded`): conditions and
    assumptions re-read (search.settle: never conditions_round, which re-runs the distance choice), then put back."""
    from builder.search import bank

    build, was = search.build, getattr(bank, switch)
    setattr(bank, switch, False)
    bank.RECORD = [] if recorded else None
    try:
        search.settle()
        dps, seen = build.objective.dps(build.stats), list(bank.RECORD or [])
    finally:
        bank.RECORD = None
        setattr(bank, switch, was)
        search.settle()
    return dps, seen


def bank_rows(search: Any, headline: float) -> list[dict]:
    """Ruling 3's play-guide rows for banked resources (BANK3; the manager's 30 Nov rulings 1 and 3, bank.py's note): the
    headline counts what the build CARRIES into the boss's area from the map (Rage, charges, Glory, Mountain's Teachings,
    Souls: each bank's own decay through the load and the boss's arrival gap) and its presses at the boss's first
    targetable moment (a Raging Cry, a Rage-on-flask drink). One trial each with that switched off (bank.CARRY_IN,
    bank.PRESS_AT_START), then put back; a row only where it moves the DPS. Counted in the headline. (Walk-in plays whose
    start value goes to the real-fight average only, a Sigil of Power staged or Demon Form entered in the gap, don't move
    this headline: their rows are the real-fight lane's, RAMP's.)"""
    from builder.search import bank

    rows: list[dict] = []
    build = search.build
    if not callable(getattr(build, "call", None)) or not callable(getattr(search, "settle", None)) or headline <= 0:
        return rows  # (a stand-in search with no settle, as test_play_guide's: no trial possible, no row)
    seen: list = []  # (what fight_start read with the presses on: the carry trial's record)
    if bank.CARRY_IN:
        empty, seen = _bank_trial(search, "CARRY_IN", recorded=True)
        moved = sorted({name for name, carried, nothing, _p, _w in seen if carried > nothing + 1e-9})
        if moved and abs(headline - empty) >= MIN_CHANGE * max(empty, 1e-9):
            names = ", ".join(moved)
            rows.append({"var": "bank:carried", "label": f"Banked resources carried into the boss's area ({names})*",
                         "kind": PLAYER, "counted": True,
                         "play": (f"enter the boss's area with {names} still up from the map (kept up by your own gains "
                                  "while mapping; each decays by its own rule through the load and the boss's arrival "
                                  f"before it can be hit): {headline:,.0f} DPS carried in (the headline), {empty:,.0f} "
                                  "arriving with nothing banked (RESEARCH75 R75-6: charges survive the zone change, "
                                  "MEDIUM; the other banks by analogy, MEDIUM; the load 5 s, LOW)"),
                         "dps_with": headline, "dps_without": empty,
                         "change": (headline - empty) / empty if empty > 0 else 0.0,
                         "confidence": "MEDIUM (R75-6; the load time LOW)"})
    if bank.PRESS_AT_START:
        unpressed, _ = _bank_trial(search, "PRESS_AT_START")
        if abs(headline - unpressed) >= MIN_CHANGE * max(unpressed, 1e-9):
            names = ", ".join(sorted({name for name, _c, _n, press, _w in seen if press > 0})) or "the banks"
            rows.append({"var": "bank:press", "label": f"Press for {names} as the boss becomes targetable*",
                         "kind": PLAYER, "counted": True,
                         "play": (f"use the skills and flasks that grant {names} at the boss's first targetable moment "
                                  f"(within your buttons): {headline:,.0f} DPS with the presses (the headline), "
                                  f"{unpressed:,.0f} without them"),
                         "dps_with": headline, "dps_without": unpressed,
                         "change": (headline - unpressed) / unpressed if unpressed > 0 else 0.0,
                         "confidence": "theory (the press's timing the player's)"})
    return rows


__all__ = ["guide", "kind", "KINDS", "OFF_OPTIONS", "PLAYER", "BUILD", "FIGHT"]


PLAYER_TIME_LABEL = "The player's time, shared out*"  # (models.player_time_ledger's note)


def time_rows(search: Any, headline: float) -> list[dict]:
    """(TIME2, on loan from MECH-C; the brief: "each consumer's share is shown in the play guide's rows") Two rows read,
    no trial: (1) the player-time ledger's shares of the fight (models.player_time_ledger's note: the main skill, each
    pressed side skill, the main skill's own extra casts, the other presses, the Commands / Pacts paid from their own
    DPS), counted in the headline, so it moves nothing here; (2) where the build bypasses cooldowns with spare charges
    (Search.bypass_round), the spam's "with it / without it" DPS and the share the score chose, each read when the round
    tried it (settled to rest)."""
    rows: list[dict] = []
    note = next((n for n in getattr(search.assumptions, "active", None) or [] if n.get("label") == PLAYER_TIME_LABEL),
                None)
    if note and note.get("play"):
        rows.append({"var": "time:ledger", "label": "Your time in the fight, shared out", "kind": PLAYER,
                     "counted": True,
                     # (MECHC86's (4): where the cap is) models.player_time_ledger holds the shares to one fight
                     "play": (f"{note['play']} (one budget, held to the whole fight by the player-time ledger: see "
                              f"'{PLAYER_TIME_LABEL}' for how each share was set)"),
                     "shares": note.get("shares"), "dps_with": headline, "dps_without": headline, "change": 0.0,
                     "confidence": note.get("confidence") or "modelled"})
    bypass = getattr(search, "bypass_rows", None) or {}
    trials = bypass.get("trials") or {}
    if 0.0 in trials and 1.0 in trials:
        cut = number(bypass.get("cut"))
        spam, none, chosen = (number(trials[c]["dps"]) for c in (0.0, 1.0, cut))
        names = sorted(getattr(search.build, "bypass_inc", None) or {})
        what = ", ".join(names) or "the skills"
        top = 0.0 if spam >= none else 1.0  # (the share with the most DPS of the two ends)
        why = ""
        if chosen < max(spam, none) - 1e-6:
            # (MECHC86's (2)) name the score's terms that differ between the chosen share and the higher-DPS one: the
            # floors it is short of there and not here (Search.bypass_round's per-share Objective.deficits)
            mine, other = trials[cut].get("short") or {}, trials[top].get("short") or {}
            worse = [f"{label} short by {amount:g}" + (f" (vs {mine[label]:g})" if label in mine else "")
                     for label, amount in sorted(other.items()) if amount > mine.get(label, 0.0) + 1e-9]
            why = (". The choice isn't the highest DPS: " + (
                f"with {1 - top:.0%} of the extra casts the build falls short of {'; '.join(worse)}, which the score "
                "weighs above the DPS" if worse else
                "no floor the score checks differs between them, so another term of the score decides (UNVERIFIED "
                "which: the life / uptime factors are not recorded per share)"))
        rows.append({"var": "time:bypass", "label": f"Using spare charges to recast {what} past their cooldowns",
                     "kind": PLAYER, "counted": True,
                     "play": (f"use {1 - cut:.0%} of the extra casts your spare charges allow (the score's choice): "
                              f"{chosen:,.0f} DPS; with every extra cast {spam:,.0f} DPS; without them (each on its "
                              f"cooldown only) {none:,.0f} DPS (each read when the search tried that share, settled "
                              "to rest, before the build's final passes). Every extra cast takes your time from the "
                              "damage skills" + why),
                     # (MECHC86's (1): the chosen share against none, not the two ends)
                     "dps_with": chosen, "dps_without": none,
                     "change": (chosen - none) / none if none > 0 else 0.0,
                     "confidence": "modelled (each share settled to rest when the search tried it; the DPS shown is "
                                   "that trial's, not the headline)"})
    return rows


def last_stand_row(search: Any, headline: float) -> dict | None:
    """Last Stand with no Life Flask equipped (MECHC43; RESEARCH33 R33-3, the manager's 11:30 ruling: the headline keeps
    the literal reading, "no Life Flask, so no use left", MEDIUM-LOW; the row gives "X DPS without it, Y with it"). One
    trial with the reading off (flasks.FLASKLESS_READING False on build.objective: the line at 0), conditions and
    assumptions re-read, then put back: the route raised_row takes. Only when the build has the line and no Life Flask
    (flasks.no_life_uses_model's play line says so)."""
    from builder.search import flasks

    note = next((n for n in getattr(getattr(search, "assumptions", None), "active", None) or []
                 if (n.get("play") or "").startswith(flasks.FLASKLESS_PLAY)), None)
    if note is None:
        return None
    build = search.build
    setattr(build.objective, flasks.FLASKLESS_READING, False)
    try:
        search.settle()
        without = build.objective.dps(build.stats)
    finally:
        setattr(build.objective, flasks.FLASKLESS_READING, True)
        search.settle()
    return {"var": "flask:no-life-flask", "label": "Last Stand's Attack Damage with no Life Flask equipped*",
            "kind": PLAYER, "counted": True,
            "play": (f"No Life Flask equipped: {headline:,.0f} DPS with the line on (the headline: no Life Flask, so no "
                     f"use left, the literal reading), {without:,.0f} without it (if the line needs an equipped Life "
                     "Flask; RESEARCH33 R33-3: unsettled, a 2025 forum report says the node isn't working). With a Life "
                     "Flask the line is on under either reading only while you drink each use as it fills, which needs "
                     "you below full Life then"),
            "dps_with": headline, "dps_without": without,
            "change": (headline - without) / without if without > 0 else 0.0,
            "confidence": "MEDIUM-LOW (R33-3: the no-flask reading UNSETTLED)"}
