"""SQUIRE2 (25 Dec 2026): a Squire build judged by its real worth (THE USER's find, SQUIRE1's report). MISSING_LIST U140 to U151.

Summon Squire (the Knight's Esteemed Mentor) is a second geared character: his own weapon and armour, melee skills socketed in
his gem, and what reaches him from you. Each section names the game's own lines (game 27643583, patch 1.0.1), what was read
before, the build-side sources that change the number ("Caveats checked") and how sure it is. What holds for any Linked minion
or any minion near a Banner is written for any minion, not for him.
"""
from __future__ import annotations

import re

from builder.search.models import number, with_taken

# ---------------------------------------------------------------------------------------------------------------------
# 1. He lives as long as he should (U141 = U67, U142).
# - U141: "Squire takes 80% less Damage" is SquireCompanionPlayer's own stat active_skill_minion_damage_taken_+%_final -80
#   (poe2db Summon Squire: the same). PoB has no mapping for it, so the boss's hits reached him at full size. The mapping is
#   in the bridge (installSocketCompanions: DamageTaken MORE on the summon's minions), so every reader of a minion's
#   damage taken sees it (useRates minionDefence, minion_boss_kills). Of the 1.0.1 skills in the overlay the Squire alone
#   carries this stat (checked: every file of the overlay's Data/Skills); another skill that did would be read the same way.
# - U142: Holyflame Link (The Hallowed Monarch, "Grants Skill: Level (1-20) Holyflame Link"): "Linked Minions take
#   significantly less damage", flame_link_minions_take_damage_+%_final (-54 at level 20, a quarter point more a quality
#   point). Each cast Links ONE ally ("Targets an Ally to apply a buff which Links you to them") and the Links stand side by side:
#   (FIX1, U334; an UNDERCOUNT) seen in game, 30 Dec 2026: the Squire and a tamed beast Linked at once. LINKS_HELD is the two
#   that were seen; the most at once is UNVERIFIED (KeywordPopups Link: "allow you to link to your Allies to provide them with
#   Buffs", no number). Before: one. With N of the same minion and L of them Linked a minion's own deaths are the mean over the N.
# Which minions you Link is yours to pick: the main skill's first, then wherever a Link covers the largest share of a summon
# (the one with the fewest minions). It has no duration in the 1.0.1 data; it breaks 5 s after you are out of its range
# (link_grace_period_ms_override 5000), so on a boss it is taken as kept up (MEDIUM: SQUIRE1's film shows it dropping in
# crowded maps, not on the boss). A dead minion must be Linked again when it is back: that cast isn't charged (LOW, small:
# it comes once a death).
# Caveats checked: Link lines that change it. PassiveSkills links1 to links11 (Link Skill Buff Effect 10 to 20%, "Link to
# an additional random Ally") are in the game's table but on no tree we hold (checked: "Twinned Tethers", "Strong Links",
# "Link Skill" in data/pob-tree-1_0 and data/ggg-tree; of the Mods rows with a link_skill stat the Monarch's own is the
# one found): not read.
# Gap, said: a Link on a temporary minion (Raise Zombie) isn't read.
LINKED_TAKEN = "flame_link_minions_take_damage_+%_final"
LINK_SKILLS = ("Holyflame Link",)  # (the Links that lower a Linked minion's damage taken in 1.0.1's data)
LINKS_HELD = 2  # (at once: the number seen in game, 30 Dec 2026; more UNVERIFIED)
NO_LINK = "without the Link on it"  # (a labelled row: its own words are its key)


def link_taken(build) -> tuple[float, str]:
    """(the Linked minion's damage-taken multiplier, how) of the build's Link; (1, "") without one."""
    names = {x.get("name") for g in build.groups() if g.get("enabled", True)
             for x in [*(g.get("skills") or []), *(g.get("gems") or [])]}
    held = [n for n in LINK_SKILLS if n in names]
    if not held:
        return 1.0, ""
    best, how = 1.0, ""
    for row in build.call("activeSkills", levelStats=held)["skills"]:
        less = number((row.get("levelStats") or {}).get(LINKED_TAKEN))
        if row.get("name") in held and less < 0 and 1 + less / 100 < best:
            best = max(1 + less / 100, 0.0)
            how = f"{row['name']}: the Linked minion takes {-less:g}% less damage"
    return best, how


def lasting_copies(found: list) -> dict[tuple, float]:
    """{(skill, group): how many minions} of the summons in `found` that stay: Persistent, with no duration."""
    return {(s.name, s.group): number(s.summon.get("limit")) or 1.0 for s in found
            if s.summon and s.summon.get("persistent") and not number(s.summon.get("duration"))}


def linked_copies(build, copies: dict) -> dict[tuple, int]:
    """{(skill, group): how many of its minions you Link} for `copies` ({copy: its minions}), LINKS_HELD in all: the first on
    the main skill's minion, each next where it covers the largest share of a copy (the first of equals)."""
    main = build.main_group() if copies and callable(getattr(build, "main_group", None)) else None
    index = (main or {}).get("index")
    held: dict[tuple, int] = {}
    for _ in range(LINKS_HELD):
        free = [c for c in copies if held.get(c, 0) + 1 <= max(number(copies[c]), 1.0)]
        mine = [c for c in free if index is not None and c[1] == index] if not held else []
        if free:
            on = mine[0] if mine else min(free, key=lambda c: max(number(copies[c]), 1.0))
            held[on] = held.get(on, 0) + 1
    return held


def linked_kills(kills, taken: float, count: float, links: float = 1.0):
    """`kills` (assumptions.boss_kills: defence first) with `links` of `count` minions Linked (their hits x `taken`): the mean
    deaths a second of one of them."""
    if taken >= 1.0:
        return kills
    count = max(number(count), 1.0)
    links = min(max(number(links), 0.0), count)

    def linked(defence, *rest, **kw):
        rate, how = kills(defence, *rest, **kw)
        covered = kills(with_taken(defence, taken), *rest, **kw)[0]
        return (links * covered + (count - links) * rate) / count, how
    return linked


# ---------------------------------------------------------------------------------------------------------------------
# 2. What he does (U143, U145, U140): a companion's own rotation, in place of its first skill once a use.
# - U143: PoB scores a minion's first skill, at will, while "20% more Damage per different Skill used in the past 8
#   seconds" was counted for all of them: the bonus without the time. Now the companion uses every skill socketed in its
#   gem: plain Attacks and Spells in turn (LOW-MEDIUM: how it picks is in no data we found), one with a cooldown or a
#   Combo need as soon as it is ready, a Warcry once per its cooldown, a Mark once per its Duration (every_of; 8 s without
#   either: the bonus's window), each for its own time. Simulated (rotation), so no rate is made up here.
# - U145: HITS_A_USE, the game's own list. Each player melee animation names its damage areas (.atl melee_data
#   damage_patterns, game 27643583, read with tools/datamine/export.mjs); MECHD5 reads the bosses' .ao files the same way
#   (one area, one strike). Whirling Assault (staff_double_spin/whirling_assault.atl) has 17 in all eight of its
#   Quarterstaff animations: shape "Hourglass", 100 degrees wide, each a quarter turn on from the last,
#   "previous_patterns_to_exclude_from" 1 (2 for the third in six of the eight). An hourglass covers both ends of the
#   staff, so an enemy is in every second one: 8 hits a use in whatever direction it stands (9 for some directions in the
#   slowest animation: the lower number is used). Read as one side only it would be 4 to 5: said in the row, not used,
#   because leaving out "the enemies of the 2nd last area" does nothing unless opposite areas cover the same enemies, and
#   because one-sided areas have a shape of their own, "Cone" (963 of them in the 529 player timelines that aren't
#   cosmetics; Whirling Assault alone has "Hourglass" there). A plain one-hit Attack has 1 area there, a dual wield one 2.
#   Second source: patch 0.5.0, "Whirling Assault creates multiple damaging areas around you as you move"; poe2db gives no
#   count. MEDIUM.
#   The others (MISSING6 read them for your own skills, strikes.py; read again here with one weapon, all a Squire holds: his
#   other hand takes a Shield): Rapid Assault, five Normal Strikes and the Final Strike; Bloodied Blade, "two slashing
#   Strikes"; Shadow Extraction, "Hitting targets around you twice"; Rolling Slam, its two Slams (models.MULTI_SET_SKILLS; its
#   times aren't in its file, they matter only beside a Bell). MEDIUM-HIGH: text and animation agree.
#   In steps, one a use: models.COMBO_SEQUENCES (Ice Strike, Tempest Flurry) and strikes.SERIES (Perforate, Haemorrhage),
#   each step its own stat set and pace. Another skill of his between them starts the series again (LOW: how he uses a series
#   is in no data; the lower reading, their last steps being the strong ones).
#   Left at 1 hit, the low side: Charged Slash's Readied Spin (Ready Stance: UNVERIFIED that he takes it), the later parts of
#   other skills (Aftershocks, Shockwaves, Explosions), Crescendo's second Final Strike.
# - U140: his Combo is his own (KeywordPopups Combo: "Skills gain Combo when you Strike Enemies"): a Combo skill in his
#   gem waits for HIS Strikes, one Combo a use of a Strike however many hits it lands (the lower reading, as usage.py's for
#   you), and takes nothing from your skills. Before, YOUR builder's Strikes were spent on it.
# - A Bell of his: its shockwaves come from his Area Attacks' hits on it (as your own Bell's, models.tempest_bell_model):
#   one per 0.3 s, a Bell gone after its Hits or its Duration, the quality's ramp from the Hits before; (MISSING12, U188) his
#   Ignite, Chill and Shock on the Bell: 30% of its Physical damage as each Element.
#   YOUR HITS DON'T RING IT (MISSING12, U187; MEDIUM). Its text is "can be Hit by your skills", and in his gem the skill is his. The
#   game's own data: the Bell keeps who made it (stat is_bell_owner_id); where a skill takes others' hits its text names them ("fired
#   through the wall by you and Allies", Flame Wall; "can be damaged by you and enemies", Frozen Locus); and a minion needs a stat of
#   its own to use its owner's objects as its own, which exists for Windstorms alone (minion_treats_windstorms_as_owned_by_owner, on
#   Mirage Archer; checked: every Stats id with bell or owner in it, and the four skill stat tables, 27643583). A guide says the same
#   ("struck by its user's own skills, so Bell setups for you are out", youtube HTT606gN4j4 6:28, before launch), and in the one clip
#   where a player's own Area Hit goes off at the edge of a standing Bell of his, it stays quiet until his next spin (pRjHckVSGIc,
#   84.35 s; no clip of seven shows a hit squarely on one). The other reading is a row (rotation's `filled`).
# - ANCESTRAL SPIRITS (AUDIT112, an UNDERCOUNT): Ancestral Call I / II in his gem boosts his Strikes and his Tempest Bell. By the
#   support's own data (game 27643583; the same in 27335028 and 27491293) it takes a Strike or SpecialAncestralBoost (the Bell) and
#   leaves out NO_BOOST; its text says "Cannot Support Skills used by Minions", but his skills hold no type it leaves out
#   (checked: SquireCompanionSupport and the Keeper's ChayulaCloneSupport add no skill type, 27643583; the Keeper is in no video
#   we read: MEDIUM), and a player's video of 24 Dec shows it: two see-through figures with his Quarterstaff spin and
#   drop Bells beside him (boss clip at 61.9, 65.0 and 68.0 s; three Bells within 0.3 s at 64.6 s that then stand together), and
#   the player says "he's going to drop three bells". HIGH that it works. Each skill has its own timer (Bell 64.6 s, spin 65.0 s).
#   What a spirit does is MISSING10's (KeywordPopups AncestralBoost, Echo): each repeats the use at 50% less, models.
#   ANCESTOR_HITS_BOSS of the two reach the boss. A spirit's Bell: its landing and its shockwaves at 50% less (the lower
#   reading), his own Bell first within the Bells he may have. Whether the spirits' Hits ring his Bells is in no source we
#   read (UNVERIFIED): they would add shockwaves and use the Bells up faster, so both are simulated and the lower one counts
#   (rotation_model). An Echo is part of the same use: no more Combo; its Hits add no Rage and no Souls here (the low side).
#   How many uses find the timer ready (due_share) is a mean over PACE: three spins take just about 3 s on the video's gear, so at
#   one exact pace a hair's change of speed made every third spin every fourth, and the build's number jumped by 10% between two
#   values (POE2T38424). His speed isn't one number either: his Souls go from 0 to 50 within a fight, 1% Skill Speed each.
#   Also read: Ancestral Crescendo on a series' last step, and the spear's own line on his weapon (one timer for his Strikes).
# - HIS WEAPON'S OWN SWING (FIX1, U328; an UNDERCOUNT). Seen in game, 30 Dec 2026, on his panel: with ONE Attack socketed his damage
#   goes x1.2, then x1.4: his plain slash is a second "different Skill used in the past 8 seconds" (and he is seen using it beside
#   the socketed one). Second source: patch 1.0.1, he should "fall back on default attacks, parry and other inherent skills less
#   often". The bridge gives him the basic attack of the weapon he holds (companionIds, bridge.squireSwing). He swings it
#   - in every gap where no skill of his gem is ready (a gem of a Mark and a skill that needs its Charge; one Combo skill), so it
#     also builds his Combo, being a Strike;
#   - once every BONUS_WINDOW beside an Attack he can use at will: the least that keeps the bonus he was seen to keep. How often he
#     really does it is in no data (LOW), so the note has both ends: never, and every second use (swing_said).
#   With two or more Attacks socketed whether he still does it isn't seen (UNVERIFIED): read the same way, with the same rows.
#   Not counted: its waves and disks from a Stance (Sword Slash), his Parry and Raise Shield, his Command skills (the low side).
# Caveats checked: what changes a use's hits or time is in PoB's own numbers for him (his weapon, supports, the lines PoB
# gives a minion); Durability's extra Hits and "Tempest Bells are destroyed after an additional N Hits" are read; Ako's
# Answer (his Quarterstaff's Hits not counting) is read from his own weapon.
COMPANIONS = ("Summon Squire", "Keeper of the Flame")  # (the two whose companion fights with socketed Attacks)
ROTATION_ENTRY = "model-squire2-rotation"
SWING = "his weapon's own attack"
BONUS_WINDOW = 8.0  # s (dynamic_minion_skills_used_in_8_seconds_damage_+%_final)
# name -> when in a use each hit on one enemy lands (shares of the use's time)
HITS_A_USE = {"Whirling Assault": (0.12, 0.19, 0.32, 0.38, 0.45, 0.54, 0.63, 0.73),
              "Rapid Assault": (0.12, 0.23, 0.32, 0.42, 0.54, 0.76), "Bloodied Blade": (0.12, 0.6),
              "Shadow Extraction": (0.2, 0.51), "Rolling Slam": (0.5, 1.0)}
# ... and the stat set of each, where they differ
HIT_SETS = {"Rapid Assault": ("Normal Strikes",) * 5 + ("Final Strike",), "Rolling Slam": ("First Slam", "Second Slam")}
FIGHT = 240.0  # s simulated (long enough that the start hardly matters: the result is a rate)
# (what Ancestral Call leaves out, beside a Skill with a usage condition that isn't the Bell)
NO_BOOST = ("CannotSpiritStrike", "UsedByProxy", "Triggered", "Persistent")
PACE = 0.15  # (how far his pace strays each way: LOW: 0 to 50 Souls on the video's gear)
SPIRIT_LAG = (0.2, 0.3)  # s after his own Hit that each spirit's lands (the clip's three Bells: 64.6, 64.8, 64.9 s)


def rotation(moves: list[dict], gain: float = 1.0, fight: float = FIGHT, spirits: float | None = None, ring: bool = False,
             shares: dict[str, float] | None = None, filled: bool = False) -> dict:
    """{"dps", "uses": {name: a second}, "hits", "waves": a second} of a companion that uses `moves` as section 2 says.
    A move: name, hit (AverageDamage a hit), time (s a use), cooldown, combo (what it needs), strike, area, every (s
    between uses of a Warcry or Mark), hits (when each lands), lands (the same with each one's own damage), steps (a
    series: each use's time and lands); wave: a Bell's hit, every, limit, lasts, allowed, ramp, free; boost: {timer: the
    seconds between its Ancestral Boosts}; final: a series' last step is one. `spirits`: how many of a boost's two reach the
    boss (models.ANCESTOR_HITS_BOSS); "ends": {name: how often a second a series reaches its last step}; `ring`: their Hits ring his Bells too; `shares`: boost_shares, worked out where not
    given; `filled` (the reading U187 found against): your Hits bring each of his Bells to its last Hit. "boosts": {name: boosted
    uses a second}. (MISSING12, squire_use.py) A move may also hold: blocked (never used), needs / gives (Charges a use), wants, steps_want, leaves, sets_off (squire_use.Ground), each (% more per different skill
    used in the past 8 s), bell_puts (squire_use.bell_puts); first (s before its first use, half its `every`: then whole cycles are
    played), embodies (s that Ancestral Cry boosts his Strikes and Slams), kaom ("strike" / "slam": what that is for him). "later":
    {name: the damage after its own hits, a second}; "kinds": how many different skills count; "lit": what the Ailments on his Bell add to a shockwave."""
    from builder.search import missing10, models, squire_use

    spirits = int(models.ANCESTOR_HITS_BOSS if spirits is None else spirits)
    if shares is None:  # (a boost changes no use's time and gives no Combo: his uses are the same without)
        plain = any(m.get("boost") for m in moves) and rotation(moves, gain, fight, shares={})["uses"]
        shares = boost_shares(moves, plain) if plain else {}

    def waiting(m: dict) -> bool:
        return bool(m.get("combo") or m.get("cooldown") or m.get("every") or m.get("needs"))

    can = [m for m in moves if not m.get("blocked")]
    fillers = [m for m in can if not waiting(m) and (m["hit"] > 0 or m.get("wants") or m.get("leaves"))]
    waits = [m for m in can if waiting(m)]
    each = number(moves[0].get("each")) / 100 if moves else 0.0
    ground, charges, last_used, kinds = squire_use.Ground(models.CONSUME_IMMUNE), {}, {}, 0.0
    most = {k: max(v, squire_use.CHARGES_HELD) for m in can for k, v in (m.get("needs") or {}).items()}
    now = combo = damage = lit = kaom = 0.0
    turn = hits = waves = step = 0
    last = None
    ready = {m["name"]: m.get("first") or 0.0 for m in waits}
    if cycle := max((m["every"] for m in can if m.get("first")), default=0.0):
        fight = cycle * max(round(fight / cycle), 1)
    uses, boosts = {m["name"]: 0 for m in moves}, {m["name"]: 0 for m in moves}
    owed, afters, ends = dict.fromkeys(uses, 0.0), dict.fromkeys(uses, 0.0), {}
    bells: list[dict] = []
    while now < fight:
        move = next((m for m in waits if ready[m["name"]] <= now + 1e-9 and combo + 1e-9 >= (m.get("combo") or 0.0)
                     and all(charges.get(k, 0.0) + 1e-9 >= n for k, n in (m.get("needs") or {}).items())), None)
        if move is None and fillers:
            move, turn = fillers[turn % len(fillers)], turn + 1
        if move is None:
            later = [ready[m["name"]] for m in waits if ready[m["name"]] > now + 1e-9 and not m.get("combo") and not m.get("needs")]
            if not later:
                break  # (nothing it can use: a Combo skill with no Strike to feed it)
            now = min(later)
            continue
        step, last = step + 1 if move is last else 0, move
        took, lands = one_use(move, step)
        uses[move["name"]] += 1
        last_used[move["name"]] = now
        different = sum(at > now - squire_use.WINDOW for at in last_used.values())
        size, kinds = (1 + each * different) / (1 + each * len(moves)), kinds + different * took
        rings = bells if move.get("area") and not move.get("wave") else []
        at_end = bool(move.get("steps")) and (step + 1) % len(move["steps"]) == 0
        if at_end:
            ends[move["name"]] = ends.get(move["name"], 0) + 1
        last_step = bool(move.get("final")) and at_end
        embodied = move.get("kaom") if now < kaom else None  # (U192: Ancestral Cry's)
        boosted = 1.0 if last_step or embodied == "strike" else shares.get(move["name"], 0.0)
        boosts[move["name"]] += boosted
        slam = 1 + squire_use.BOOSTED_SLAM / 100 if embodied == "slam" else 1.0
        damage += sum(dealt for _, dealt in lands) * (1 + boosted * spirits * missing10.ECHO_SIZE) * size * slam
        if move.get("embodies"):
            kaom = now + took + move["embodies"]
        hits += len(lands)
        after, more_hits = ground.after(move, step, now, took)
        damage, hits = damage + after * size, hits + more_hits
        afters[move["name"]] += after * size
        landings = [now + share * took for share, _ in lands]
        owed[move["name"]] += boosted
        if owed[move["name"]] >= 1 - 1e-9:  # (whole uses, for what can't be split: the spirits' Hits on his Bells)
            owed[move["name"]] -= 1
            if ring:
                landings = sorted([*landings, *(at + lag for at in landings for lag in SPIRIT_LAG[:spirits])])
        for at in landings:
            for bell in rings:
                if at > bell["ends"] or bell["taken"] >= bell["limit"]:
                    continue
                if at >= bell["next"] - 1e-9:
                    more = sum(e * (1 - bell["bare"].get(k, 1.0)) for k, e in (bell.get("extra") or {}).items())
                    damage += (bell["hit"] + more) * (1 + bell["ramp"] / 100 * bell["taken"]) * size
                    lit += more
                    waves, hits = waves + 1, hits + 1
                    bell["next"] = at + bell["every"]
                if not bell.get("free"):
                    bell["taken"] += 1
                for k, chance in (move.get("bell_puts") or {}).items():  # (on the Bell from the next Hit on)
                    bell["bare"][k] = bell["bare"].get(k, 1.0) * (1 - chance)
        if move.get("combo"):
            combo = 0.0
        elif move.get("strike"):
            combo += gain
        for k, n in (move.get("needs") or {}).items():
            charges[k] = max(charges.get(k, 0.0) - n, 0.0)
        for k, n in (move.get("gives") or {}).items():
            charges[k] = min(charges.get(k, 0.0) + n, most.get(k, 0.0))
        if waiting(move):
            ready[move["name"]] = now + max(move.get("cooldown") or 0.0, move.get("every") or 0.0, took)
        now += took
        if move.get("wave"):
            alive = [b for b in bells if b["ends"] > now and b["taken"] < b["limit"]]
            allowed = max(int(move["wave"].get("allowed") or 1), 1)
            new = [{**move["wave"], "hit": move["wave"]["hit"] * part, "ends": now + move["wave"]["lasts"], "next": now, "taken": 0,
                    "bare": {}, "extra": {k: e * part for k, e in (move["wave"].get("extra") or {}).items()}}
                   for part in (1.0, *[missing10.ECHO_SIZE * boosted] * (spirits if boosted > 0 else 0))][:allowed]
            for b in new if filled else ():
                rung = min(int(b["limit"]), int(b["lasts"] / b["every"]))
                damage += b["hit"] * sum(1 + b["ramp"] / 100 * k for k in range(rung)) * size
                b["taken"] = b["limit"]
            older = allowed - len(new)
            bells = [*(alive[-older:] if older else []), *new]
    span = max(now, 1e-9)
    return {"dps": damage / span, "uses": {n: k / span for n, k in uses.items()}, "hits": hits / span, "waves": waves / span,
            "boosts": {n: k / span for n, k in boosts.items() if k}, "later": {n: k / span for n, k in afters.items() if k},
            "kinds": kinds / span, "lit": lit / max(waves, 1), "ends": {n: k / span for n, k in ends.items()}}


def due_share(uses: float) -> float:
    """The share of a skill's uses that find a boost's timer ready, where the timer lasts `uses` of them: one in each whole number
    of uses it takes (every use where it is ready before the next), as a mean over his pace straying by PACE each way."""
    def area(y: float) -> float:  # (of 1 / the whole uses, from 0 to y)
        whole = int(y)
        return sum(1 / k for k in range(1, whole + 1)) + (y - whole) / (whole + 1)

    low, high = uses * (1 - PACE), uses * (1 + PACE)
    return (area(high) - area(low)) / (high - low) if high > low else 1.0


def boost_shares(moves: list[dict], uses: dict[str, float]) -> dict[str, float]:
    """{name: the share of its uses Ancestrally Boosted by a timer}; one timer shared by several skills goes by all their uses."""
    out = {}
    for m in moves:
        left = 1.0
        for timer, every in (m.get("boost") or {}).items():
            left *= 1 - due_share(every * sum(uses[x["name"]] for x in moves if timer in (x.get("boost") or {})))
        if left < 1:
            out[m["name"]] = 1 - left
    return out


def embodied_as(ctx, name: str, types: set[str]) -> str | None:
    """What Ancestral Cry's Boost is for a companion's skill `name`: two spirits ("strike"), 30% more ("slam"), or nothing."""
    from builder.search.context import is_strike, skill_types_of

    if set(skill_types_of(ctx, name)) & set(NO_BOOST):
        return None
    return "slam" if "Slam" in types else "strike" if is_strike(ctx, name) and "HasUsageCondition" not in types else None


def boosts_of(ctx, name: str, gems: set[str], texts: list[str] = ()) -> dict:
    """{"boost": {timer: seconds}, "final"} of a companion's skill `name`: what makes its uses Ancestrally Boosted, by the
    supports in its gem (`gems`) and the lines on its own weapon; {} for a skill the boost leaves out."""
    from builder.search import live_stats, missing10, models
    from builder.search.context import is_strike, skill_types_of

    types, bell = set(skill_types_of(ctx, name)), name == models.TEMPEST_BELL
    if not (bell or is_strike(ctx, name)) or types & set(NO_BOOST) or ("HasUsageCondition" in types and not bell):
        return {}
    boost = {f"{call} on {name}": live_stats.value(at, "ancestral_call_spirit_strike_interval_ms", every * 1000) / 1000
             for call, (at, every) in missing10.CALLS.items() if call in gems}
    if not bell and (every := missing10.weapon_timer(list(texts))) > 0:
        boost[missing10.WEAPON_LINE] = every
    final = missing10.CRESCENDO in gems
    return {"boost": boost, "final": final} if boost or final else {}


def spirits_said(moves: list[dict], got: dict, counted: float) -> str:
    """The note's words on the ancestral spirits, with the rows without them and with one of the two on the boss."""
    from builder.search import missing10

    if not got["boosts"]:
        return ""
    without, one = (min(rotation(moves, spirits=n, ring=ring)["dps"] for ring in (False, True)) / counted for n in (0, 1))
    by = sorted({t.split(" on ")[0] for m in moves for t in m.get("boost") or ()}
                | ({missing10.CRESCENDO} if any(m.get("final") and m.get("steps") for m in moves) else set())
                | {m["name"] for m in moves if m.get("embodies") and got["uses"][m["name"]] > 0})
    each = ", ".join(f"{n} {rate:.2f} times a second ({rate / got['uses'][n]:.0%} of its uses)" for n, rate in got["boosts"].items())
    return (f" {' and '.join(by)}: two ancestral spirits repeat {each} at 50% less, a Bell's shockwaves too. Without them "
            f"x{without:.3f}; with one of the two reaching the boss x{one:.3f}.")


def spirit_scouts(group: dict | None) -> set[str]:
    """The supports whose worth on a companion no what-if of PoB's shows (the spirits): GemSearch.discover tries them for real."""
    from builder.search import missing10

    return {*missing10.CALLS, missing10.CRESCENDO} if group and companion_groups([group]) else set()


def one_use(move: dict, step: int = 0) -> tuple[float, list]:
    """(its seconds, [(when in them a hit lands, its damage)]) of one use of `move`; `step`: the uses of it right before."""
    if steps := move.get("steps"):
        now = steps[step % len(steps)]
        return max(now["time"], 0.01), now["lands"]
    if move["hit"] <= 0:
        return max(move["time"], 0.01), []
    return max(move["time"], 0.01), move.get("lands") or [(share, move["hit"]) for share in move.get("hits") or (1.0,)]


def parts_of(name: str, sets: list[dict]) -> dict:
    """{"hits": when each hit of a use lands, "lands": with each one's own damage, "steps": a series' uses} of a companion's
    skill, from the bridge's stat sets (section 2's U145); what a set doesn't give is left out (one hit a use)."""
    from builder.search import models, strikes

    def damage(row: dict) -> float:
        return number(row.get("AverageDamage"))

    def pace(row: dict) -> float:
        return number(row.get("CastRate")) or number(row.get("Speed"))

    by_label = {str(s.get("label")): s for s in reversed(sets)}  # (the first of a name)
    out: dict = {"hits": HITS_A_USE.get(name)}
    if own := HIT_SETS.get(name):
        lands = [(at, damage(by_label.get(label) or {})) for at, label in zip(HITS_A_USE[name], own)]
        return {"hits": None, "lands": lands} if all(d > 0 for _, d in lands) else {"hits": None}
    if name in models.COMBO_SEQUENCES:
        series = [[by_label.get(label) or {}] for label in models.COMBO_SEQUENCES[name]]
    elif name in strikes.SERIES and tuple(str(s.get("label")) for s in sets[:len(strikes.SERIES_SETS[name])]) == strikes.SERIES_SETS[name]:
        series = [[sets[at - 1]] for at, _, _ in strikes.SERIES[name]]
        if adds := strikes.SERIES_ADDS.get(name):
            series[-1].append(sets[adds - 1])
    else:
        return out
    if all(pace(rows[0]) > 0 and all(damage(r) > 0 for r in rows) for rows in series):
        out["steps"] = [{"time": 1 / pace(rows[0]), "lands": [(1.0, damage(r)) for r in rows]} for rows in series]
    return out


def bell_wave(sets: dict, level: dict, texts: list[str], durability: float) -> dict | None:
    """A companion's Tempest Bell as `rotation` reads it, from the bridge's sets and the gem's own numbers (`level`)."""
    from builder.search import models, squire_use

    wave = number((sets.get("Shockwave") or {}).get("AverageDamage"))
    if wave <= 0:
        return None
    extra = sum(float(m.group(1)) for t in texts if (m := models.BELL_EXTRA_HITS.match(t.strip())))
    return {"hit": wave, "every": models.BELL_WAVE_EVERY,
            "limit": (number(level.get(models.BELL_LIMIT_STAT)) or models.BELL_LIMIT_BASE) + durability + extra,
            "lasts": next((number(s.get("Duration")) for s in sets.values() if number(s.get("Duration")) > 0), 6.0),
            "allowed": number(level.get("base_number_of_tempest_bells_allowed")) or 1.0,
            "ramp": number(level.get(models.BELL_RAMP_STAT)),
            "extra": squire_use.bell_extra(sets.get("Shockwave") or {}, wave),
            "free": any(models.BELL_WEAPON_UNCOUNTED.match(t.strip()) for t in texts)}


def moves_of(build, index: int, his_texts: list[str] = (), boss: bool = False, stretch: float = 0.0) -> list[dict]:
    """The skills the companion of group `index` uses (bridge companionSkills), as `rotation` reads them; "counted": what
    PoB scores for it (its first damage set at will). `boss`: also read what your build keeps on the boss (it moves damage,
    never a use), where a skill of his asks. `stretch`: the seconds he fights in a row, for his Glory (0: not known)."""
    from builder.search import bosses, models, squire_use
    from builder.search.usage import requirements, usage_rules

    told = build.call("companionSkills", index=index)
    rows = told["skills"]
    names = [r["name"] for r in rows]
    if not names:
        return []
    levels = {x["name"]: x for x in build.call("activeSkills", levelStats=names)["skills"]
              if x.get("group") == index and x["name"] in names}
    rules, moves = usage_rules(build), []
    threshold = number(((levels.get(models.TEMPEST_BELL) or {}).get("levelStats") or {}).get(models.BELL_THRESHOLD_STAT))
    group = next((g for g in build.groups() if g.get("index") == index), None) or {}
    gems = {g["name"] for g in group.get("gems") or [] if g.get("enabled", True)}
    seen = {"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT}
    each = number(told.get("more")) if told.get("perUse") else 0.0
    twice = any(re.fullmatch(r"Crescendo( I+)?", g) for g in gems) or models.final_twice_line(list(his_texts))
    for r in rows:
        types, sets = set(r.get("types") or []), r.get("sets") or []
        own = levels.get(r["name"]) or {}
        wave, first = None, sets[0] if sets else {}
        if r["name"] == models.TEMPEST_BELL:
            by_label = {str(s.get("label")): s for s in sets}
            wave = bell_wave(by_label, own.get("levelStats") or {}, list(his_texts),
                             number((own.get("supportStats") or {}).get(models.DURABILITY_STAT)))
            used = by_label.get("Impact") or {}
        else:
            used = next((s for s in sets if number(s.get("AverageDamage")) > 0 and not s.get("noDamage")), first)
        rate = number(used.get("CastRate")) or number(used.get("Speed"))
        cooldown = number(used.get("Cooldown"))
        asked = requirements(r["name"], rules.get(r["name"]) or {})
        need = squire_use.needs(r["name"], asked)
        parts = parts_of(r["name"], sets)
        stay = bosses.still_there(seen, number((sets[-1] if sets else {}).get("AreaOfEffectRadius")) / 10, 1.0)[0]
        moves.append({
            "name": r["name"], "hit": 0.0 if used.get("noDamage") else number(used.get("AverageDamage")),
            "time": max(1 / rate if rate > 0 else 1.0, number(used.get("HitTime"))),  # (A67-647: its shortest channel)
            "cooldown": cooldown, "wave": wave, **parts,
            **boosts_of(getattr(build, "ctx", None), r["name"], gems, his_texts),
            **squire_use.later(r["name"], sets, own.get("levelStats") or {}, stay, seen, number(told.get("movement")), gems), **need,
            **(squire_use.charged(r["name"], sets, rate) if need.get("needs") else {}),
            "sets_off": squire_use.sets_off(r["name"], types), "each": each, "twice": bool(twice and parts.get("steps")),
            "crit": number(used.get("CritChance")) / 100, "bell_puts": squire_use.bell_puts(used, threshold),
            "puts": {k: min(number(used.get(f"{k}ChancePerHit")) / 100, 1.0) for k in squire_use.AILMENT_LASTS},
            "combo": next((q.amount for q in asked if q.kind == "combo"), 0.0),
            "every": every_of(types, cooldown, number(used.get("Duration"))),
            "strike": {"Attack", "Melee"} <= types and "Slam" not in types, "area": "Area" in types, "attack": "Attack" in types,
            "stun": number(used.get("HeavyStunBuildupAvg")), "sure": number(used.get("HitChance", 100.0)) / 100,
            "kaom": embodied_as(getattr(build, "ctx", None), r["name"], types),
            "counted": squire_use.pob_counts(r["name"], first), "swing": bool(r.get("swing"))})
    if any(at_will(m) and not m["swing"] for m in moves):  # (FIX1, U328: beside an Attack at will, no more than the bonus asks)
        moves = [{**m, "every": BONUS_WINDOW} if m["swing"] else m for m in moves]
    if any(m["name"] == squire_use.BAIT for m in moves):  # (A67-650; asked only then)
        on_him = squire_use.hits_on_him(build, index, told.get("position"), seen["_boss"])
        moves = [squire_use.baited(m, on_him) if m["name"] == squire_use.BAIT else m for m in moves]
    return squire_use.settled(moves, rotation, squire_use.boss_state(build) if boss and squire_use.wants_boss(moves) else {},
                              seen, stretch)


def at_will(move: dict) -> bool:
    """Whether he can use `move` whenever he likes, for damage: what fills his time."""
    return not (move.get("blocked") or move.get("combo") or move.get("cooldown") or move.get("every") or move.get("needs")
                or move.get("glory")) and bool(move["hit"] > 0 or move.get("wants") or move.get("leaves"))


def swing_said(moves: list[dict], got: dict, counted: float) -> str:
    """The note's words on his weapon's own swing, with what the number would be if he never used it, or in every second use."""
    swing = next((m for m in moves if m.get("swing")), None)
    if swing is None or got["uses"].get(swing["name"], 0.0) <= 0:
        return ""
    never = rotation([{**m, "blocked": "never"} if m is swing else m for m in moves])["dps"] / counted
    out = (f" {swing['name']} is his weapon's own attack: he uses it beside his gem's skills, and it counts for the 20% more a "
           "different skill (seen in game, 30 Dec 2026).")
    if not swing.get("every"):
        return out + f" It fills every gap in which none of them is ready. If he never did: x{never:.3f}."
    often = rotation([{**m, "every": 0.0} if m is swing else m for m in moves])["dps"] / counted
    return out + (f" How often is in no data (LOW): here once every {BONUS_WINDOW:g} s, the least that keeps that bonus. If he never "
                  f"did: x{never:.3f}; in turn with his other Attacks: x{often:.3f}.")


def every_of(types: set[str], cooldown: float, duration: float) -> float:
    """Seconds between a companion's uses of a Warcry (its cooldown) or a Mark (as long as it lasts, or its cooldown where
    that is longer: A67-635, at a Mark's 0.5 s cooldown he cast it between all his Attacks, x0.88 there); 0 for another skill."""
    if "Mark" in types:
        return max(cooldown, duration or BONUS_WINDOW)
    return (cooldown or duration or BONUS_WINDOW) if "Warcry" in types else 0.0


def rotation_model(name: str, group: int | None, moves: list[dict]) -> tuple[list[dict], list[dict], dict]:
    """(mods, notes, the rotation) of companion `name` in socket group `group`: its damage as PoB counts it (its first
    skill, one hit a use, at will) brought to its whole rotation's."""
    from builder.search import models, squire_use

    counted = number(moves[0].get("counted")) if moves else 0.0
    if counted <= 0:
        return [], [], {}
    # (MISSING12: a second Final Strike too, both ways; the lowest counts. Nothing he can use: held at 1%, as the tool's other
    # skills with nothing to feed them; before, PoB's number at will stayed)
    got, moves = min(((rotation(ms, ring=ring), ms) for ms in squire_use.ways(moves) for ring in (False, True)),
                     key=lambda r: r[0]["dps"])
    factor = max(got["dps"] / counted, models.AILMENT_FLOOR)
    once = rotation([{**m, "hits": None, "lands": None, "steps": None, "wants": None, "steps_want": None,
                      "leaves": None} for m in moves])["dps"] / counted
    yours = ""
    if got["waves"] > 0 and not any((m.get("wave") or {}).get("free") for m in moves):
        most = max(rotation(moves, filled=True)["dps"], got["dps"]) / counted
        yours = (f" (only his own hits ring his Bell, by the game's data and a guide: MEDIUM; if yours did too, x{most:.3f} at most)")
    said = "; ".join(f"{m['name']} {got['uses'][m['name']]:.2f} uses a second"
                     + (" in a series of " + ", ".join(f"{sum(d for _, d in s['lands']):,.0f}" for s in m["steps"])
                        if m.get("steps") else
                        f" x {len(m['lands'])} hits, {sum(d for _, d in m['lands']):,.0f} in all" if m.get("lands") else
                        f" x {len(m['hits'])} hits of {m['hit']:,.0f}" if m.get("hits") else
                        f", {m['hit']:,.0f} a hit" if m["hit"] > 0 else "")
                     + (f" and {got['later'][m['name']] / got['uses'][m['name']]:,.0f} after it" if got["later"].get(m["name"]) else "")
                     + (f" (after {m['combo']:g} of its own Strikes)" if m.get("combo") else "")
                     + (f" and {got['waves']:.2f} shockwaves of {m['wave']['hit']:,.0f}" if m.get("wave") else "")
                     + (f" (+{got['lit']:,.0f} each from his Ignite, Chill and Shock on the Bell)" if m.get("wave") and got["lit"] > 0 else "")
                     for m in moves)
    note = {
        "label": f"{name}: every skill in its gem, at its own pace*", "value": f"x{factor:.3f}", "confidence": "LOW-MEDIUM",
        "entry": ROTATION_ENTRY,
        "basis": (f"PoB counts {moves[0]['name']} alone, one hit a use, at will. Here it uses all it has: {said}. "
                  f"{got['hits']:.1f} hits a second. The hits a use are the game's own (Whirling Assault: 17 damage areas a "
                  f"use, an enemy in every second one); at one hit a use x{once:.3f}. It builds its own Combo, one a use "
                  "of a Strike, and takes none of yours. How it picks between its skills is in no data: in turn, each "
                  f"waiting one as soon as it is ready.{swing_said(moves, got, counted)}{spirits_said(moves, got, counted)}"
                  f"{squire_use.said(moves, got, rotation, counted)} "
                  f"Not counted: your hits on its Bell{yours}"),
        "play": f"{name} fights on its own: {said}."}
    # (minion=True: PoB reads a minion's DPS from HIS mods; on yours the factor reached nothing, POE2T38409)
    return models.in_group([models.raw_mod("DPS", "MORE", 100 * (factor - 1), name, minion=True)], group, {name}), [note], got


def companion_groups(groups: list[dict]) -> dict[int, str]:
    """{group index: the companion} of the enabled groups that hold one of COMPANIONS (1.0's rules)."""
    from builder import rules10

    if not rules10.on():
        return {}
    found = {}
    for g in groups:
        name = next((x["name"] for x in g.get("gems") or [] if x.get("enabled", True) and x.get("name") in COMPANIONS), None)
        if name and g.get("enabled") is not False:
            found[g["index"]] = name
    return found


def own_skill(group: dict, gem: str, gems: dict[str, dict]) -> bool:
    """Whether `gem` in `group` is a skill the group's companion uses (its needs are the companion's to meet, not yours)."""
    from builder.search import models

    owner = companion_groups([group]).get(group.get("index"))
    row = gems.get(gem) or {}
    return bool(owner and gem != owner and not row.get("support") and models.companion_uses(owner, row))


def own_strikes(group: dict, name: str, gem) -> list[str]:
    """The other Strikes a companion uses in `group`, which build the Combo of its own skill `name`. gem(name): a gem's row.
    (FIX1, U328) The Squire's weapon has a Strike of its own."""
    out = [SWING] if companion_groups([group]).get(group.get("index")) == "Summon Squire" else []
    for x in group.get("gems") or []:
        row = gem(x["name"]) or {}
        if x["name"] != name and x.get("enabled", True) and own_skill(group, x["name"], {x["name"]: row}):
            types = set(row.get("skillTypes") or [])
            if {"Attack", "Melee"} <= types and not types & {"Slam", "HasUsageCondition"}:
                out.append(x["name"])
    return out


def with_uses(build, rows: list[dict]) -> list[dict]:
    """`rows` (the bridge's useRates) with "companionUses" ({skill: uses a second}, its rotation's) on a companion's."""
    held = companion_groups(build.groups()) if rows else {}
    return [{**r, "companionUses": rotation(moves_of(build, r["index"], his_lines(build)))["uses"]}
            if r.get("index") in held else r for r in rows]


# (MISSING13, U210) A skill that Consumes with its series' last Strike alone: "The first two attacks conjure a charging Wildwood spirit
# if they Hit a Shocked enemy and refresh Shock duration. The third attack ... can Consume Shock" (ActiveSkills primal_strikes, 27643583).
CONSUMES_LAST = ("Primal Strikes",)


def consumes_in_fight(build, index: int, name: str) -> dict[str, float]:
    """(MISSING13, U210) {skill: how often a second it could Consume} of the companion `name` of group `index`, over the whole fight: its
    rotation's uses (CONSUMES_LAST: the series it ends), in the share of the fight it is alive (Build.minion_alive, the pass before's;
    not worked out yet: all of it)."""
    from builder.search import models

    alive = number(models.copy_get(getattr(build, "minion_alive", None) or {}, name, index, 1.0))
    moves = moves_of(build, index, his_lines(build) if name == "Summon Squire" else [])
    got = rotation(moves)
    out = {k: v * alive for k, v in got["uses"].items()}
    for m in moves:
        if m["name"] in CONSUMES_LAST:  # (no steps, because PoB gave no number for one: a third of its uses)
            out[m["name"]] = alive * got["ends"].get(m["name"], 0.0) if m.get("steps") else out[m["name"]] / len(models.COMBO_SEQUENCES[m["name"]])
    return out


def his_item(raw: str | None) -> str | None:
    """(U148) An item of his as Path of Building should read it: the lines PoB parses wrongly replaced by the ledger's right
    ones, as on your own items (COV83: Iron Grip is Projectile Attack damage and Iron Will Spell damage per 2 Strength;
    PoB has them the other way round). A stand-in that needs the tool's own conditions (Ledger...) is left as it was."""
    from builder import ledger

    if not raw:
        return raw
    out = []
    for text in raw.split("\n"):
        got = ledger.wrong(text.strip())
        new = got[1] if got else None
        out.append(new if new and "Ledger" not in new else text)
    return "\n".join(out)


def his_lines(build) -> list[str]:
    """The lines on the Squire's own items (Build.squire_gear) as Path of Building reads them, his runes' lines with them
    (bridge.squireLines; A67-631), [] without any."""
    if not getattr(build, "squire_gear", None):
        return []
    return [str(line).strip() for line in build.call("squireLines")["lines"]]


# ---------------------------------------------------------------------------------------------------------------------
# 3. His own Rage and Souls (U149): lines on HIS items work on him.
# - Rage (KeywordPopups Rage: "1% more Attack Damage" each, 30 at most by default, lost 4 s after the last gain; one Hit
#   every 0.5 s can give it): "Gain N Rage on Melee Hit" on his gear. He hits all the time, so it climbs to its maximum and
#   stays: the average over one life of his (it starts at 0 again when he comes back: READING, the lower one).
# - Souls (KeywordPopups SoulEater: 1% increased Skill Speed each, 50 at most, one lost each 0.5 s after 4 s without
#   eating): "Eat a Soul when you Hit an enemy with an Open Weakness" on his gear, with "Reveal Weaknesses against Rare and
#   Unique enemies" (his, or yours: Build.open_weakness_up): assumptions.soul_eater_average, the reader of your own Souls, at
#   his hits a second, while a Weakness is open.
# - HOW LONG ONE IS OPEN (MISSING12, U190; HIGH): not for a time but while the boss's LIFE is inside a marked piece of its bar,
#   45% of it in all (KeywordPopups RevealWeakness). Timed on the bar in three players' clips: Xesht (youtube o3aPJFx4dM8: the
#   pieces 14-23, 35-62 and 65-74% of Life = 45.0%, open three times for 9 to 10 s of a 48 s fight; jo8DoVRLFX8: the same
#   three places) and Olroth (cKEbtoItkh0: 10-28, 34-43 and 64-82%). So its share of the TIME is 45% of the Life at 20% more
#   damage: conditions.open_weakness_share, 41%, the least it can be (as if he dealt all the damage; the more is yours, the
#   nearer 45%). Before: 45% of the time. WEAK_PLACES are those two bosses' pieces, the only ones measured; another boss's may
#   stand elsewhere (MEDIUM), so his Souls are the mean over the two (evenly spread pieces gave 5 to 15% more Souls).
# - The Weakness itself: "Enemies with an Open Weakness you can see take 20% more damage from you" (KeywordPopups Weakness):
#   for that share of the time his own gloves reveal, on his hits (MEDIUM-LOW: "you" read as the one who reveals it).
# On a map a Rare has the Weakness, not the pack: missing4.map_facts' share of the time on Rares.
# Caveats checked: "maximum Rage" / "eaten souls" lines on his items are read.
# - RAGE I TO III IN A COMPANION'S GEM (FIX1, U327; an UNDERCOUNT: Path of Building let them reach nothing of his): their Rage a
#   melee Hit joins his items', from the Hits of his whole rotation, and Rage III's speed counts while he is below the maximum.
#   Seen in game, 30 Dec 2026: the Rage goes to the Squire; 5 a Hit with Rage III, 30 at most, 1% more Attack damage each. With the
#   Idol line "Companions in your Presence gain N Rage on hit" models.companion_runes_model holds all of a companion's Rage.
HIS_RAGE = re.compile(r"^Gain (\d+(?:\.\d+)?) Rage on (?:Melee |Attack )?Hit$", re.I)
HIS_RAGE_MAX = re.compile(r"^([+-]\d+) to maximum Rage$", re.I)
RAGE_CAP, RAGE_GAP, REVIVE = 30.0, 0.5, 8.0  # Rage; s between two gains; s he is dead at least (KeywordPopups Reviving)
OPEN_SHARE, OPEN_MORE = 0.45, 20.0  # (KeywordPopups RevealWeakness: of the boss's Life; Weakness)
# (from, to) in % of the boss's Life, each clip's pieces: Xesht, Olroth
WEAK_PLACES = (((14.3, 23.3), (34.7, 61.7), (65.4, 74.4)), ((10.2, 28.2), (33.6, 42.6), (63.8, 81.8)))
RAGE_ENTRY, SOULS_ENTRY = "model-squire2-his-rage", "model-squire2-his-souls"


def life_stretch(alive: float, fight: float) -> float:
    """Seconds he fights between two deaths at `alive` share of the fight (dead REVIVE s each time), at most the fight."""
    return fight if alive >= 1.0 else min(fight, REVIVE * max(alive, 0.0) / (1.0 - alive))


def rage_held(gain: float, hits: float, cap: float, stretch: float) -> float:
    """The average Rage over `stretch` s from 0, `gain` a Hit, one Hit every RAGE_GAP s at most."""
    a_second = gain * min(hits, 1 / RAGE_GAP)
    if a_second <= 0 or cap <= 0 or stretch <= 0:
        return 0.0
    full = cap / a_second
    return cap * (1 - full / (2 * stretch)) if stretch >= full else a_second * stretch / 2


def own_rage(name: str, group: int | None, texts: list[str], hits: float, stretch: float, support: float = 0.0,
             quick: float = 0.0) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the Rage his items and (`support` a melee Hit) the Rage support in his gem give him; `quick`: Rage III's
    increased Attack Speed while he is not at maximum Rage, which PoB counts all the time."""
    from builder.search import models

    items = sum(float(m.group(1)) for t in texts if (m := HIS_RAGE.match(t)))
    gain = items + support
    if gain <= 0:
        return [], []
    cap = RAGE_CAP + sum(float(m.group(1)) for t in texts if (m := HIS_RAGE_MAX.match(t)))
    held = rage_held(gain, hits, cap, stretch)
    a_second = gain * min(hits, 1 / RAGE_GAP)
    top = max(0.0, 1 - cap / a_second / stretch) if a_second > 0 and stretch > 0 else 0.0
    mods = [models.raw_mod("Damage", "MORE", held, name, minion=True, mod_flags=["Attack"])]
    if quick * top > 0:
        mods.append(models.raw_mod("Speed", "INC", -quick * top, name, minion=True, mod_flags=["Attack"]))
    source = " and ".join([x for x, n in (("his own items", items), ("the Rage support in his gem", support)) if n > 0])
    return (models.in_group(mods, group, {name}),
            [{"label": f"{name}: the Rage from {source}*", "value": f"{held:.1f} Rage on average", "entry": RAGE_ENTRY,
              "confidence": "MEDIUM",
              "basis": (f"{gain:g} Rage a Hit, one Hit every {RAGE_GAP:g} s ({hits:.1f} hits a second), {cap:g} at most, 1% more "
                        f"Attack damage each; from 0 again after each death ({stretch:.0f} s of fighting in a row)"
                        + (f"; Rage III's {quick:g}% increased Attack Speed counts for the {1 - top:.0%} of it he is below the "
                           "maximum" if quick > 0 else "")),
              "play": f"{name} builds Rage by hitting: about {held:.0f} on average, {held:.0f}% more Attack damage."}])


def open_stretches(stretch: float, share: float) -> list[list[tuple[float, float]]]:
    """For each boss of WEAK_PLACES, [(from, to)] in seconds of `stretch` when a Weakness of its is open: `share` of the time in
    all, as its Life falls evenly through the pieces and evenly through the rest."""
    out = []
    for pieces in WEAK_PLACES:
        inside = sum(high - low for low, high in pieces)
        now, life, spans = 0.0, 100.0, []
        for low, high in sorted(pieces, reverse=True):
            now += (life - high) / (100 - inside) * (1 - share) * stretch
            spans.append((now, now + (high - low) / inside * share * stretch))
            now, life = spans[-1][1], low
        out.append(spans)
    return out


def own_souls(name: str, group: int | None, texts: list[str], hits: float, stretch: float, yours: float = 0.0,
              rares: float = 1.0) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the Souls his items let him eat; `yours`: the share of the fight your own build shows the boss's
    Weakness; `rares`: the share of the time his target can have one (1 on a boss)."""
    from builder.search import assumptions as a, conditions, models

    if not any(a.SOUL_OPEN_WEAKNESS.match(t) for t in texts):
        return [], []
    his = conditions.open_weakness_share(1 / (1 + OPEN_MORE / 100), OPEN_SHARE) if any(a.SOUL_REVEAL.match(t) for t in texts) else 0.0
    share = max(his, yours) * rares
    if share <= 0 or stretch <= 0:
        return [], []
    cap = max([int(m.group(1)) for t in texts if (m := a.SOUL_MAX_SET.match(t))] or [a.SOUL_MAX]) \
        + sum(int(m.group(1)) for t in texts if (m := a.SOUL_MAX_PLUS.match(t)))
    runs = [a.soul_eater_average(stretch, spans, hits, 0.0, cap) for spans in open_stretches(stretch, share)]
    souls = sum(runs) / len(runs)
    mods = [models.raw_mod("Speed", "INC", souls, name, minion=True)]
    if his:
        mods.append(models.raw_mod("Damage", "MORE", OPEN_MORE * his * rares, name, minion=True))
    return models.in_group(mods, group, {name}), [{
        "label": f"{name}: the Souls he eats*", "value": f"{souls:.1f} Souls on average", "confidence": "MEDIUM",
        "entry": SOULS_ENTRY,
        "basis": (f"each of his {hits:.1f} hits a second eats a Soul while the boss has an Open Weakness, {share:.0%} of the "
                  f"fight in 3 stretches, {cap} at most, 1% increased Skill Speed each"
                  + (f"; and {OPEN_MORE:g}% more damage to the boss while it is open, {his * rares:.0%} of the time: "
                     f"+{OPEN_MORE * his * rares:.0f}%" if his else "")
                  + f"; from 0 again after each death ({stretch:.0f} s of fighting in a row). A Weakness is open while the boss's "
                  f"Life is in a marked piece of its bar, {OPEN_SHARE:.0%} of it in all (timed in three boss clips), not for a time"),
        "play": f"{name} speeds up as he hits the boss's Open Weakness: about {souls:.0f} Souls on average."}]


# ---------------------------------------------------------------------------------------------------------------------
# 4. What reaches him from you (U150). For any minion, not only for him.
# - Your Banners ("you and nearby Allies", their own text): Path of Building hands every aura of yours to your minions, but
#   it keeps "a Banner stands" on you alone, so their lines gave a minion nothing. bridge.installMinionBanners sets the
#   same condition on the minions, for the same share of the fight. That they stand in the Banner's area is ASSUMED (MEDIUM:
#   a melee minion fights at the boss; you may stand further off).
# - Transience ("you and Allies in your Presence"): an aura too, mapped by MISSING1 U2, and handed over the same way.
# - Holyflame Link (flame_link_minimum / maximum_fire_attack_damage and flame_link_added_fire_attack_damage_from_life_%):
#   Fire damage on each Linked minion's Attacks, with that share of YOUR maximum Life on top: linked_copies says which (two at
#   once, FIX1 U334); a group of N with L Linked gets L / N of it.
# - Vorana's Siege in his gem reads the boss's Isolated box (conditions._enemy_isolated), the same as on a skill of yours.
LINK_FIRE = ("flame_link_minimum_fire_attack_damage", "flame_link_maximum_fire_attack_damage",
             "flame_link_added_fire_attack_damage_from_life_%")
LINK_FIRE_ENTRY = "model-squire2-link-fire"


def link_fire(build, copies: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes): your Links' Fire damage on the Attacks of the minions you Link, of `copies` ({(skill, group): how many}).
    The note's `links`: how many you keep up (missing8.holyflame_link takes their Mana)."""
    from builder.search import models

    held = {x.get("name") for g in build.groups() if g.get("enabled", True)
            for x in [*(g.get("skills") or []), *(g.get("gems") or [])]} & set(LINK_SKILLS)
    linked = linked_copies(build, copies) if held else {}
    if not linked:
        return [], []
    level = next((r.get("levelStats") or {} for r in build.call("activeSkills", levelStats=sorted(held))["skills"]
                  if r.get("name") in held and (r.get("levelStats") or {}).get(LINK_FIRE[1])), {})
    life = number(build.call("stats", fields=["Life"]).get("Life")) * number(level.get(LINK_FIRE[2])) / 100
    low, high = number(level.get(LINK_FIRE[0])) + life, number(level.get(LINK_FIRE[1])) + life
    if high <= 0:
        return [], []
    mods, on = [], []
    for (name, group), links in linked.items():
        count = max(number(copies[(name, group)]), 1.0)
        mods += models.in_group([models.raw_mod(field, "BASE", value * links / count, name, minion=True, mod_flags=["Attack"])
                                 for field, value in (("FireMin", low), ("FireMax", high))], group, {name})
        on.append(name + (f" ({links} of its {count:g}: {links}/{count:g} of it each)" if links < count else ""))
    names = " and ".join(dict.fromkeys(name for name, _ in linked))
    return mods, [{
        "label": f"{sorted(held)[0]}: Fire damage on the Linked minions' Attacks*", "value": f"{low:,.0f} to {high:,.0f} Fire",
        "confidence": "MEDIUM", "entry": LINK_FIRE_ENTRY, "links": sum(linked.values()),
        "basis": (f"on {' and '.join(on)}; {life:,.0f} of it is {number(level.get(LINK_FIRE[2])):g}% of your maximum Life. "
                  f"{LINKS_HELD} at once were seen in game; more is UNVERIFIED"),
        "play": f"Keep {names} Linked: Attacks gain {low:,.0f} to {high:,.0f} Fire damage."}]


def in_the_fight(build, found: list, alive: dict | None = None, raging: dict | None = None,
                 idol: bool = False) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook for sections 2 to 4: (mods, notes). `found`: the build's Skills; `alive`: Build.minion_alive;
    `raging`: Assumptions.minion_rage_supports; `idol`: an Idol line gives every Companion Rage on hit, so
    models.companion_runes_model holds it all."""
    from builder.search import assumptions as a, bosses, conditions, missing4, models

    mods, notes = link_fire(build, lasting_copies(found))
    held = companion_groups(build.groups())
    if not held:
        return mods, notes
    texts = his_lines(build)
    stats = build.call("stats", fields=["FullDPS", "CombinedDPS"])
    dps = number(stats.get("FullDPS")) or number(stats.get("CombinedDPS"))
    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    fight = min(bosses.PRESETS.get(boss, bosses.PRESETS[bosses.DEFAULT]).life / dps, 1800.0) if dps > 0 else 0.0
    on_map = missing4.map_facts(build)
    if on_map is not None:
        fight = 1800.0
    for index, name in held.items():
        stretch = life_stretch(number(models.copy_get(alive or {}, name, index, 1.0)), fight)
        got = rotation_model(name, index, moves_of(build, index, texts if name == "Summon Squire" else [], boss=True, stretch=stretch))
        mods, notes = mods + got[0], notes + got[1]
        if not got[2]:
            continue
        hits, (gain, _, quick) = got[2]["hits"], (raging or {}).get((name, index), (0.0, 0.0, 0.0))
        fury = ([], []) if idol else own_rage(name, index, texts if name == "Summon Squire" else [], hits, stretch, gain, quick)
        mods, notes = mods + fury[0], notes + fury[1]
        if name != "Summon Squire" or not texts:
            continue
        souls = own_souls(name, index, texts, hits, stretch, conditions.open_weakness_up(build)[0],
                          1.0 if on_map is None else number(on_map.get("rare_time")))
        mods, notes = mods + souls[0], notes + souls[1]
    return mods, notes
