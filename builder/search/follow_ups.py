"""(MECHR64 row 6) The second part of a skill, which PoB's Full DPS counts as if you used it nonstop.

PoB builds a gem's or item's hidden skill as an active skill of its group and, the group being in Full DPS, counts it at
its own attack or cast rate. Found by ticking every 1.0 gem that brings a hidden damage skill into Full DPS on real PoB
(POE2T37153 / POE2T37154, 91 gems beside a main that holds their weapon). The ones no model of ours read:

- Embrace The Fall (NightfallEmbraceTheFallPlayer; Nightfall's Soaring Midnight). ActiveSkills: "Hurl your Shield as a
  Projectile which Returns to you ... While the Shield is in flight, this skill is replaced with Embrace the Fall": one
  slam a throw at most, and a throw has a 4 s cooldown (NightfallSoaringMidnightPlayer, every level). PoB slams each
  1.5 s: 326.9 DPS beside a 55.9 DPS main (POE2T37154), an OVERCOUNT x2.7 that the finish's include_granted could tick.
  Now: at the throws made, and each press takes the throw's time and the slam's. The throw's cooldown skipped by breaking an
  Ice Crystal with the slam: throw_skipped below (FIX5, U447); skipped by catching the Shield: its row (an UNDERCOUNT, named).
- Sand Dash (CloneSiegeOfSandsDashPlayer / CloneSiegeOfTimeDashPlayer) of a Siege of Sands / Time that is NOT the main
  skill. r10_gemr1.siege_for (GEMR27) reads the main only; beside another main PoB counted the Sand Mirages' dash as yours,
  nonstop (133.7 DPS, POE2T37153), and a use as one attack a cooldown, though it is a channel. Now: a Sand Dash for each
  Stage of each use, a use taking its channel (siege_use_time), the cooldown from the release (GEMR28's reading). The
  Stages: the count worth the most once the main skill's lost time is taken off.
- Ancestral Flame (SpiritOfNgamahuSpell; Ashcaller's Spirits of Ngamahu): "You cannot cast this Spell yourself". One
  Spirit when you Hit with an Ancestrally Boosted Fire Spell, for 12 s. PoB: one caster always up (114.5 DPS beside a main
  with no Fire Spell, POE2T37153). Now as its sister, Spirits of Solerai (GEMR16): at most PoB's one caster, less while
  under one Spirit is up. The search never ticks it (Persistent); a loaded build may.
- Black Powder Blitz's blast (BlackPowderBlitzPlayer; Shankgonne): it "Replaces your dodge roll with an explosive-assisted
  leap", so it comes when you dodge, not each cooldown (542.3 DPS ticked, POE2T37154). Now: at the build's own dodge rolls
  (assumptions.roll_rate), at most one a cooldown, and only where the boss stands in the blast you leave behind. A build
  that holds it unticked gets the same number (an UNDERCOUNT before: 0). (A67-549, an OVERCOUNT) The cooldown is the skill's own,
  4.5 s at level 1 and 3.5 s at 20 (blitz_rate): PoB's rate here is its 0.7 s cast, 1.43 a second, which capped nothing.
  (MECHR66, an OVERCOUNT where it is ticked: 62.3 DPS, MECHR65's named gap) Its Ignite is PoB's Best Ignite at that nonstop rate;
  now it burns only from a blast to its end (blitz_ignite), else the build's next best Ignite.
  (U381) As the MAIN skill you roll for it on purpose: from beside the boss (conditions.natural_distance), one each cooldown, which
  is what the main skill's own number counts. The note said 0 at 5 m beside that number (known build 1517, POE2T40305).

POE2_FOLLOW_UPS=0: none of it.

(U305, an OVERCOUNT of about x2.3 on a finished build: 123,868 DPS where the strike's whole time makes 53,740) Freezing Explosion
(ShatteringPalmExplosionPlayer), the second part of Shattering Palm. PoB rates it as an attack you use nonstop, and the search
could make it the calculated skill: triggered, so it cost no Mana and none of your time, and models.shattering_palm_model then
counted every strike's damage and explosions beside a Quarterstaff Strike pressed 1.68 times a second (POE2T39646 / POE2T39647).
A coat comes from a strike and shatters by damage (GEM49 / MECHD27), so the explosions need the strikes. Now: the strike is the
calculated skill, never the explosion (Gems.never_sets); the main's explosions are in the strike's own number (GEM49's note), its
own Full DPS entry 0; a side group's come at the strikes made x the share that shatters a coat (palm_share).
POE2_PALM_STRIKE=0: the old reading.
"""

from __future__ import annotations

import os

from builder.search import models
from builder.search.models import entry_count, number

FOLLOW_UPS = os.environ.get("POE2_FOLLOW_UPS", "1") != "0"

EMBRACE, SOARING = "Embrace The Fall", "Soaring Midnight"
PALM_STRIKE = os.environ.get("POE2_PALM_STRIKE", "1") != "0"  # (U305: the note above)
FOLLOWS = {EMBRACE: SOARING, **({models.SHATTERING_PALM_EXPLOSION: models.SHATTERING_PALM} if PALM_STRIKE else {})}  # ({hidden second part: the skill that opens it}; Gems.never_sets: never the calculated skill)

FLAME_ID, FLAME = "SpiritOfNgamahuSpell", "Ancestral Flame"
FLAME_ENTRY = "model-mechr64-ngamahu-flame"
BLITZ_ID, BLITZ = "BlackPowderBlitzPlayer", "Black Powder Blitz"
BLITZ_RADIUS = 2.4  # (m: active_skill_base_area_of_effect_radius 24, 1.0 overlay act_str.lua BlackPowderBlitzPlayer)
BLITZ_ENTRY = "model-mechr64-black-powder-blitz"
SIEGE_PLANS = "siege_side_plans"  # (the build attribute: {group: siege_side's plan}, set by mark_rows each pass)


# (U407; AUD1, real-search build 0108: 26,191 DPS, all of it Arcane Wave) A gem whose damage is a hidden skill of its own, set off by
# something else you do (a parry, a Fire Spell, a Slam), can have that hidden skill as the build's scored one. Its rule cut PoB's flat rate
# with cut_entries(side=True), which never reaches the main skill's own entry: the whole cut was lost, PoB's 1.55 waves a second stayed.
# Now PoB scores such a main skill at its own rate (at_rate; its Ignites and what else its Hits do follow), or, where only a share of PoB's
# rate is known, at that share (at_share). POE2_MAIN_HALF=0: as before.
MAIN_HALF = os.environ.get("POE2_MAIN_HALF", "1") != "0"


def scored(build, *ids: str) -> bool:
    """(U407) Whether the build's scored (main) skill is one of `ids` (the skills' data ids): its rule's cut is then the main's own."""
    if not MAIN_HALF:
        return False
    main = build.main_group() if callable(getattr(build, "main_group", None)) else None
    skills = (main or {}).get("skills") or []
    at = max(int(number((main or {}).get("mainActiveSkill")) or 1), 1)
    return at <= len(skills) and skills[at - 1].get("id") in ids


def at_rate(name: str, rate: float, group: int | None = None) -> list[dict]:
    """(U407) Mods: the main skill `name` (of socket group `group`) is set off `rate` times a second; 0: no damage at all (glory_main's
    rule: a rate of 0 alone leaves PoB's ailments of one use)."""
    rate = max(number(rate), 0.0)
    mods = models.trigger_rate(name, rate)
    if rate <= 0:
        mods.append(models.with_hit_cut(models.raw_mod("DPS", "MORE", -100, name), 0.0))
    return models.in_group(mods, group, {name})


def at_share(name: str, share: float, group: int | None = None) -> list[dict]:
    """(U407) Mods: the main skill `name` acts for `share` of PoB's uses (0 to 1); [] at 1."""
    share = min(max(number(share), 0.0), 1.0)
    if share >= 1.0:
        return []
    return models.in_group([models.with_hit_cut(models.raw_mod("DPS", "MORE", round((share - 1) * 100, 4), name), share)], group, {name})


def beside(build, ids) -> tuple[list[dict], list[str]]:
    """(U406 / U409; build 6.5: the throw's own 38 DPS beside 6,890 of its Ice Burst, an OVERCOUNT) (mods, names): PoB's own Full DPS entry of
    every skill of `ids` that is NOT the scored one goes to 0. PoB counts each skill of a ticked group, these at its nonstop rate; the
    caller's own row counts what really comes of them."""
    if not MAIN_HALF or not callable(getattr(build, "groups", None)):
        return [], []
    main = (build.main_group() if callable(getattr(build, "main_group", None)) else None) or {}
    at, skills = max(int(number(main.get("mainActiveSkill")) or 1), 1), main.get("skills") or []
    own = (main.get("index"), skills[at - 1].get("name")) if at <= len(skills) else None  # (the scored one's name in its group: left)
    mods, names = [], []
    for g in build.groups():
        for s in g.get("skills") or []:
            if (s.get("id") in ids and (g["index"], s["name"]) != own and g.get("fullDPS") and g.get("enabled") is not False
                    and not s.get("disabled")):
                mods += at_rate(s["name"], 0.0, g["index"])
                names.append(s["name"])
    return mods, names


def beside_note(names: list[str], asterisk: str = "*") -> list[dict]:
    """The row of `beside`'s names; [] without one."""
    if not names:
        return []
    said = ", ".join(dict.fromkeys(names))
    return [{"label": f"{said}: Path of Building's own count{asterisk}", "value": "taken out", "confidence": "MEDIUM",
             "basis": (f"{said} comes only when something else sets it off, and Path of Building counts it as an attack you use all the "
                       f"time; what comes of it here has its own row{asterisk}")}]


def fed_by(build, main, takes) -> tuple[float, float, str, str]:
    """(U410, U411) (uses a second, those that Hit, how, the best one's name) of the build's other skills that set the main skill `main`
    off: `takes(skill)` says which (a bridge group's skill entry). What the build presses anyway (Full DPS) at its pressed rate, and the
    best of the rest used in the time that is left (you play for the main skill, so you use it for that)."""
    from builder.search import assumptions

    group = build.main_group() or {}
    at = max(int(number(group.get("mainActiveSkill")) or 1), 1)
    spots = [(g, n, s["name"]) for g in build.groups() if g.get("enabled") is not False for n, s in enumerate(g.get("skills") or [], start=1)
             if not (g["index"] == group.get("index") and n == at) and not s.get("disabled") and takes(s)]
    rows = (build.call("useRates", indices=[g["index"] for g, _, _ in spots], actives=[n for _, n, _ in spots])["rates"] or []) if spots else []
    scales = getattr(getattr(build, "objective", None), "press_scales", None) or {}
    ctx = getattr(build, "ctx", None)
    counted, spare = [], []
    for row, (g, _, name) in zip(rows, spots):
        speed = number(row.get("speed"))
        if row.get("triggered") or speed <= 0:
            continue
        if g["index"] != group.get("index") and assumptions.pressed_group(g, getattr(ctx, "gems", None) or {}, getattr(ctx, "all_gems", None)):
            uses = speed * number(scales.get(name, 1.0))
            counted.append((uses, uses * models.hit_fraction(row), f"{name} {uses:.2f}/s as you use it", name))
        else:
            spare.append((speed, speed * models.hit_fraction(row), name))
    if spare:
        free = assumptions.main_time_share(build, main, hits=False)
        uses, hits, name = max(spare, key=lambda f: (f[1], f[0]))
        counted.append((uses * free, hits * free, f"{name} {uses * free:.2f}/s in the {free:.0%} of the fight that is left", name))
    if not counted:
        return 0.0, 0.0, "nothing else in the build does", ""
    return sum(c[0] for c in counted), sum(c[1] for c in counted), ", ".join(c[2] for c in counted), max(counted)[3]


def second_part(name: str) -> bool:
    """Whether `name` is a second part child_keep may rate."""
    from builder.search.r10_gemr1 import SIEGE_DASH

    return FOLLOW_UPS and (name in FOLLOWS or name == SIEGE_DASH)


def _spot(group: dict, name: str) -> int:
    """The 1-based place of the skill `name` in a bridge group; 0 without one."""
    return next((i for i, s in enumerate(group.get("skills") or [], start=1) if s.get("name") == name), 0)


def _rows(build, index: int, spots: list[int]) -> list[dict]:
    got = build.call("useRates", indices=[index] * len(spots), actives=spots)["rates"] or []
    return got if len(got) == len(spots) else []


# (FIX5, U447; LOOP1's card N80, an UNDERCOUNT: one slam each 4 s and more where a build that breaks a crystal with every slam
# does one each 1.3 to 2.5 s) Soaring Midnight: "This skill's cooldown is skipped if you catch the Shield as it Returns, or
# destroy an Ice Crystal with the Embrace the Fall"; Embrace The Fall: "Destroying an Ice Crystal with this skill skips the
# cooldown of Soaring Midnight" (27643583, both skills' own texts in PoB's 1.0 act file other.lua; poe2db's page and two guides of
# the shield say the same). A slam is 3.7 m wide and destroys every crystal in it (BREAK_SEGMENTS: the whole wall), so one slam
# uses up one GROUP of crystals: a Frost Wall, a Frozen Locus, a use of Grim Pillars, the walls of a Glacial Bolt or the five
# crystals of Midnight Zenith. The share of slams that find one, f = min(1, groups a second x seconds from throw to throw), and a throw whose
# slam found one comes back after the throw's and the slam's own time (the Shield is back by then: MEDIUM), the others after
# the cooldown: cycle = f x short + (1 - f) x long, solved for f. Groups come at the makers' own rates (no maker: nothing,
# cards and supports decide, never a flat rate); Hoarfrost's groups make none. To PoB as Soaring Midnight's own Cooldown
# Recovery MORE (models.cooldown_skip_more's form, as Hinekora's Will's), which its rate, its slam's (child_keep) and its
# presses all read. Not counted: crystals another breaker of yours takes first, Fangs of Agnar's (its own Slam breaks
# them), the main skill's hits with the slam for Midnight Zenith's petals (the throw's alone).
# A row: every throw caught. POE2_NIGHTFALL_SKIP=0: the cooldown each time, as before.
NIGHTFALL_SKIP = os.environ.get("POE2_NIGHTFALL_SKIP", "1") != "0"
NIGHTFALL_ENTRY, NIGHTFALL_TAG = "model-fix5-nightfall-skip", "NightfallSkip"
CRYSTAL_MAKERS = (models.FROST_WALL, models.FROZEN_LOCUS, models.GLACIAL_BOLT, models.GRIM_PILLARS)


def found_share(groups: float, short: float, long: float) -> float:
    """(U447) The share of slams that find a group of Ice Crystals: f = min(1, groups x cycle), cycle = f short + (1 - f) long."""
    if groups <= 0 or long <= 0:
        return 0.0
    return min(groups * long / (1 + groups * max(long - short, 0.0)), 1.0)


def crystal_groups(assumptions, found, main, main_index: int, stats: dict) -> tuple[float, str]:
    """(U447) (groups of Ice Crystals the build makes a second beside the boss, how): each maker at its own use rate."""
    from builder.search import assumptions as assumptions_mod, missing8

    build, total, parts = assumptions.build, 0.0, []
    holds = lambda g, name: any(x.get("name") == name and x.get("enabled", True) for x in g.get("gems") or [])
    for name in CRYSTAL_MAKERS:
        uses = [(u, why) for row, u, why in assumptions._side_rows(main_index, lambda g, name=name: holds(g, name), {name})
                if not missing8.has_hoarfrost(build, row.get("index"))]
        if main is not None and main.name == name and not missing8.has_hoarfrost(build, main_index):
            own = number(build.call("stats", fields=["Speed"]).get("Speed")) * assumptions_mod.main_time_share(build, main, hits=False)
            uses.append((own, "the main skill"))
        rate = sum(u for u, _ in uses)
        if uses:
            parts.append(f"{name} {rate:.2f} a second ({'; '.join(why for _, why in uses)})")
        total += rate
    zenith = next((s for s in found if s.name == models.MIDNIGHT_ZENITH and s.group is not None), None)
    if zenith is not None and main is not None and main.name != models.MIDNIGHT_ZENITH:
        level = next((s.get("levelStats") or {} for s in build.call("activeSkills", levelStats=[models.MIDNIGHT_ZENITH])["skills"]
                      if s.get("name") == models.MIDNIGHT_ZENITH and s.get("levelStats")), {})
        read = lambda k: number(level.get(k)) or models.MIDNIGHT_DEFAULTS[k]
        per_use = getattr(build, "main_hits_per_use", None)
        crits = (models.hits_per_second(stats) * assumptions_mod.main_time_share(build, main)
                 * (number(per_use) if per_use is not None else 1.0) * min(max(number(stats.get("CritChance")), 0.0), 100.0) / 100)
        rate = crits * read(models.MIDNIGHT_PETALS_STAT) / read(models.MIDNIGHT_NEED_STAT)
        parts.append(f"Midnight Zenith {rate:.2f} a second ({main.name}'s {crits:.2f} Critical Hits a second on the boss)")
        total += rate
    return total, "; ".join(parts)


def throw_skipped(assumptions, found, main, main_index: int | None, stats: dict, forbidden: set[str]) -> tuple[list[dict], list[dict]]:
    """(U447) (mods, notes): each Soaring Midnight's Cooldown Recovery for the slams that destroy an Ice Crystal (the note above)."""
    build = assumptions.build
    if not NIGHTFALL_SKIP or not FOLLOW_UPS or NIGHTFALL_ENTRY in forbidden or main_index is None:
        return [], []
    throws = [s for s in found if s.name == SOARING and s.group is not None]
    if not throws:
        return [], []
    by_index = {g["index"]: g for g in build.groups()}
    groups, how = crystal_groups(assumptions, found, main, main_index, stats)
    mods, notes = [], []
    for throw in throws:
        group = by_index.get(throw.group) or {}
        spots = [_spot(group, SOARING), _spot(group, EMBRACE)]
        rows = _rows(build, throw.group, spots) if all(spots) else []
        if not rows or min(number(rows[0].get("cooldown")), number(rows[0].get("castRate")), number(rows[1].get("speed"))) <= 0:
            continue
        left = models.time_left_for(assumptions.mods, SOARING) or 1.0
        slam_left = models.time_left_for(assumptions.mods, EMBRACE) or 1.0
        short = left / number(rows[0]["castRate"]) + slam_left / number(rows[1]["speed"])
        prior = 1.0
        for m in assumptions.mods or []:
            if m.get("tag") == NIGHTFALL_TAG and m.get("group") in (None, throw.group):
                prior *= 1 + number(m.get("value")) / 100
        added = number(rows[0].get("cooldownAdded10")) / (number(rows[0].get("cooldownRecoveryMod")) or 1.0)
        own = max(number(rows[0]["cooldown"]) - added, 0.0) * prior
        share = found_share(groups, short, max(own + added, short))
        more = models.cooldown_skip_more(share, own, added, short)
        cycle = added + own / (1 + more / 100)
        if more > 0:
            mods += models.in_group([models.raw_mod("CooldownRecovery", "MORE", more, SOARING, tag=NIGHTFALL_TAG)], throw.group, {SOARING})
        notes.append({
            "label": "Nightfall: the throw's cooldown skipped by an Ice Crystal*", "entry": NIGHTFALL_ENTRY, "confidence": "MEDIUM-LOW",
            "value": f"a throw every {max(cycle, short):.2f} s (without crystals {max(own + added, short):.2f} s)",
            "basis": (f"{how or 'nothing in the build makes Ice Crystals'}: {share:.0%} of the slams find a group of them (one slam breaks all in "
                      f"its 3.7 m), and destroying one skips Soaring Midnight's cooldown, so the next throw comes after the throw's and the "
                      f"slam's own {short:.2f} s, the others after {max(own + added, short):.2f} s. Row, every Shield caught as it returns "
                      f"(the same skip; how often you can isn't known: not counted): a throw every {short:.2f} s"),
            "play": ("throw the Shield through the boss beside your Ice Crystals and slam down on them: the next throw is ready at once"
                     if share > 0 else "make Ice Crystals at the boss (Frost Wall) and slam on them to throw again at once")})
    return mods, notes


def _hit(row: dict) -> float:
    """The damage of one use in a useRates row."""
    speed = number(row.get("speed"))
    return number(row.get("TotalDPS")) / speed if speed > 0 else 0.0


def siege_side(build, group: dict, main_dps: float) -> dict | None:
    """The plan of a Siege of Sands / Time used beside the main skill: {"stages", "use" (s a use), "dash" (Sand Dash uses a
    second in PoB), "maker" (its own)}; None where the group isn't one or PoB gives no rate."""
    from builder.search import r10_gemr1 as g1

    name = next((s.get("name") for s in group.get("skills") or [] if s.get("name") in g1.SIEGES), None)
    if name is None or not _spot(group, g1.SIEGE_DASH):
        return None
    rows = _rows(build, group["index"], [_spot(group, name), _spot(group, g1.SIEGE_DASH)])
    if not rows or min(number(r.get("speed")) for r in rows) <= 0 or _hit(rows[0]) <= 0:
        return None
    own = next((s.get("levelStats") or {} for s in build.call("activeSkills", levelStats=[name])["skills"]
                if s.get("name") == name and s.get("group") == group["index"]), {})
    d_top, d_start, d_end, d_cooldown = g1.SIEGE_DEFAULTS[name]
    top = int(number(own.get(g1.SIEGE_STAGES_STAT)) or d_top)
    start = (number(own.get(g1.SIEGE_START_STAT)) or d_start) / 100
    end = (number(own.get(g1.SIEGE_END_STAT)) or d_end) / 100
    cooldown = number(rows[0].get("cooldown")) or d_cooldown
    attack, hit, mirage = 1 / number(rows[1].get("speed")), _hit(rows[0]), _hit(rows[1])
    top = g1.siege_top(name, top, attack, start)[0]  # (MISSING3: 1.0.1's 3.5 s channel limit)

    def worth(n: int) -> float:  # (the DPS a use of n Stages adds, the main skill's lost time off)
        use = g1.siege_use_time(n, attack, start, end)
        return (hit + n * mirage - use * max(main_dps, 0.0)) / (cooldown + use)

    stages = max(range(0, max(top, 0) + 1), key=lambda n: (worth(n), n))
    return {"stages": stages, "use": g1.siege_use_time(stages, attack, start, end), "dash": number(rows[1].get("speed")),
            "maker": number(rows[0].get("speed")), "name": name}


def mark_rows(build, rows: list[dict], main_index: int | None) -> None:
    """Write on the pressed side groups' useRates `rows` what a press really takes (models.FOLLOW_SECONDS: seconds more a
    press; models.FOLLOW_WAIT: seconds its cooldown waits for the use to end). Assumptions.rate_presses, before press_model."""
    plans: dict[int, dict] = {}
    setattr(build, SIEGE_PLANS, plans)
    from builder.search import r10_gemr1 as g1

    for row in rows:  # (MECHR65, an OVERCOUNT of the main's time: models.RELEASE_ENDS) a side release's end after its channel
        end, rate = models.RELEASE_ENDS.get(row.get("name"), 0.0), number(row.get("castRate"))
        if end > 0 and rate > 0 and row.get("index") != main_index and not row.get("triggered"):
            row[models.FOLLOW_SECONDS] = end / rate
    if not FOLLOW_UPS or not any(r.get("name") == SOARING or r.get("name") in g1.SIEGES for r in rows):
        return
    by_index = {g["index"]: g for g in build.groups()}
    main_dps = next((number(r.get("TotalDPS")) for r in rows if r.get("index") == main_index), 0.0)
    for row in rows:
        group = by_index.get(row.get("index"))
        if group is None or row.get("index") == main_index or row.get("triggered"):
            continue
        if row.get("name") == SOARING and _spot(group, EMBRACE):
            slam = _rows(build, group["index"], [_spot(group, EMBRACE)])
            if slam and number(slam[0].get("speed")) > 0:
                row[models.FOLLOW_SECONDS] = 1 / number(slam[0].get("speed"))
        elif row.get("name") in g1.SIEGES and (plan := siege_side(build, group, main_dps)):
            plans[group["index"]] = plan
            row[models.FOLLOW_SECONDS] = max(plan["use"] - models.press_action(row), 0.0)
            row[models.FOLLOW_WAIT] = plan["use"]


# (MECHR65, two UNDERCOUNTS MECHR64 named) The Strikes / Slams you use BESIDE the main skill. Honourbound's Waves of Justice (one
# a Strike) and its Valour's defence, and Blades of the Blackguard ("Triggered when you use a Slam") read the main skill's
# uses alone. Each side group's own skill at its use rate (its cooldown, once a duration, or the rate the search chose; no
# source: 0); not a triggered one ("Triggering a Skill does not count as using it", KeywordPopups Trigger), nor a
# companion's (conditions.companion_firsts). POE2_SIDE_PRESSES=0: the main's alone, as before.
SIDE_PRESSES = os.environ.get("POE2_SIDE_PRESSES", "1") != "0"


def side_presses(build, want) -> list[tuple[str, float, dict]]:
    """[(name, uses a second, its useRates row)] of the other groups' own skills that `want`(name) picks (the note above)."""
    from builder.search import assumptions, conditions

    if not SIDE_PRESSES:
        return []
    try:
        main = build.call("groups").get("mainSocketGroup")
        groups = [g for g in build.groups() if g.get("enabled") is not False and g["index"] != main]
        gems = getattr(getattr(build, "ctx", None), "gems", None) or {}
        theirs = set(conditions.companion_firsts(groups, gems))
        indices = sorted({g["index"] for g in groups if g["index"] not in theirs
                          and any(want(s["name"]) for s in g.get("skills") or [])})
        rows = assumptions.rated_rows(build, indices) if indices else []
    except (AttributeError, KeyError, TypeError):  # (a stand-in build)
        return []
    choices, out = models.press_choices(build), []
    for row in rows:
        if row.get("triggered") or row.get("itemTriggered") or not want(str(row.get("name") or "")):
            continue
        uses = conditions.skill_use_rate(row, choices)[0]
        if uses > 0:
            out.append((str(row["name"]), uses, row))
    return out


def side_hits(build, attacks: bool = False, first_set: bool = False) -> list[tuple[str, float]]:
    """(MECHR65) [(name, hits a second)] of the hits YOU land beside the main skill: the last resolve's side_hit_rows
    (build.side_rows: each skill at its use rate x its hit chance; no source, 0), a totem's left out (conditions' _own_side_hits).
    `attacks`: Attacks alone; `first_set`: not a group used from the second weapon set (its hits are the other weapons')."""
    rows = list(getattr(build, "side_rows", None) or []) if SIDE_PRESSES else []
    if not rows:
        return []
    try:
        shown = [s for s in build.call("activeSkills").get("skills") or [] if not s.get("disabled")]
        off = {g["index"] for g in build.groups() if g.get("set1") is False} if first_set else set()
    except (AttributeError, KeyError, TypeError):  # (a stand-in build)
        return []
    totems = {s.get("group") for s in shown if s.get("byTotem")}
    kinds = {(s.get("group"), s.get("name")) for s in shown if s.get("attack")}
    return [(str(r.get("name")), number(r.get("hits"))) for r in rows
            if number(r.get("hits")) > 0 and r.get("index") not in totems and r.get("index") not in off
            and (not attacks or (r.get("index"), r.get("name")) in kinds)]


def side_strikes(build) -> tuple[float, str]:
    """(Strikes a second you use beside the main skill, which): side_presses of the skills context.is_strike names."""
    from builder.search.context import is_strike

    ctx = getattr(build, "ctx", None)
    found = side_presses(build, lambda name: is_strike(ctx, name)) if ctx is not None else []
    return sum(u for _, u, _ in found), ", ".join(f"{n} {u:.2f}/s" for n, u, _ in found)


def side_slams(build) -> list[tuple[str, float, float]]:
    """[(name, uses a second, its area's radius in metres)] of the Slams you use beside the main skill."""
    from builder.search.context import skill_types_of

    ctx = getattr(build, "ctx", None)
    if ctx is None:
        return []
    out = []
    for name, uses, row in side_presses(build, lambda n: "Slam" in skill_types_of(ctx, n)
                                        and not {"Triggered", "UsedByTotem"} & set(skill_types_of(ctx, n))):
        sets = build.call("setRates", index=row["index"], **({"active": row["active"]} if row.get("active") else {})).get("sets") or []
        out.append((name, uses, max((number(s.get("AreaOfEffectRadius")) for s in sets), default=0.0) / 10))
    return out


OWN_SECOND = os.environ.get("POE2_OWN_SECOND", "1") != "0"
NOT_A_BLOW = frozenset({"Buff", "Persistent", "HasReservation", "Meta", "Warcry", "SummonsTotem", "Triggered"})


def own_seconds(build, index: int | None) -> dict[str, str]:
    """(U305) {a skill of group `index` that the gem's own pressed Attack or Spell sets off: that skill}, by the skills' data: PoB's
    Triggered type with InbuiltTrigger, not a support's (Gems.pressed_options has those), an item line's or a minion. Left as they
    were: either of the two with a cooldown (a trap, Forge of the Molten One: its share of the time isn't its share of PoB's rate), and
    what a Buff, Warcry, Meta or reserved gem sets off (it follows your other skills). (checked: the 65 gems of the 1.0 overlay
    game-27643583 with a triggered skill beside one of their own, and PoB v0.23.1's 25; the rule picks Arohongui's Bloodmoon, Blade
    Plunge, Blade of Night, Duplicity, Earthrend, Escape Shot, Fragments of the Past, His Winnowing Flame, Rain of Steel, Shard of
    Winter, Shattering Palm, Shred, Viper Strike and Voltaic Barrier.) {} on a stand-in build. POE2_OWN_SECOND=0: {}."""
    from builder.search.context import skill_types_of

    if not OWN_SECOND or index is None:
        return {}
    try:
        rows = [r for r in build.call("activeSkills")["skills"] if r.get("group") == index and not r.get("disabled")]
        maker = next((r["name"] for r in rows if not r.get("triggered") and not r.get("byTotem") and number(r.get("cooldown")) <= 0
                      and (kinds := set(skill_types_of(build.ctx, r["name"]))) & {"Attack", "Spell"} and not kinds & NOT_A_BLOW), None)
    except (AttributeError, KeyError, TypeError):  # (a stand-in build)
        return {}
    if maker is None:
        return {}
    return {r["name"]: maker for r in rows if r.get("triggered") and r.get("inbuiltTrigger") and not r.get("grantedBySupport")
            and not r.get("itemTriggered") and not r.get("summon") and not r.get("minion") and number(r.get("cooldown")) <= 0
            and r["name"] != maker}


def palm_share(build, index: int, hit: float) -> tuple[float, str]:
    """(U305) (The share of group `index`'s Shattering Palm strikes that shatter a coat, how): one coating strike, then those that deal
    the coat's threshold, at least one (models.shattering_palm_model's rule and its unknowns)."""
    level = next((s.get("levelStats") or {} for s in build.call("activeSkills", levelStats=[models.SHATTERING_PALM])["skills"]
                  if s.get("name") == models.SHATTERING_PALM and s.get("group") == index), {})
    threshold = number(level.get(models.SHATTERING_PALM_THRESHOLD))
    share = models.palm_shatters(hit, threshold)
    return share, (f"{share:.1%} of the strikes shatter a coat ({hit:,.0f} a strike against its {threshold:,.0f} threshold)"
                   if threshold > 0 else "the coat's threshold not read: every other strike taken to shatter one")


def child_keep(build, group: dict, child: str, press: float, main: bool, counted: bool = True) -> tuple[float, str] | None:
    """(The share of PoB's own entry of a group's second part `child` that the maker's uses make, how), or None where
    `child` isn't one. `press`: the maker's press scale (1 for the main skill). A main Siege's Sand Dash is siege_for's.
    `counted` (U305): a main Shattering Palm's explosions are in its own number already (GEM49's note; False: you ruled that out)."""
    from builder.search import r10_gemr1 as g1

    if not FOLLOW_UPS:
        return None
    maker = FOLLOWS.get(child)
    if maker and _spot(group, maker):
        rows = _rows(build, group["index"], [_spot(group, maker), _spot(group, child)])
        if not rows or number(rows[1].get("speed")) <= 0:
            return None
        uses, each, nonstop = number(rows[0].get("speed")) * press, 1.0, number(rows[1].get("speed"))
        what = f"one {child} a {maker}"
        if child == models.SHATTERING_PALM_EXPLOSION:
            if main and counted:
                return 0.0, f"counted in {maker}'s own number"
            each, what = palm_share(build, group["index"], _hit(rows[0]))
    elif child == g1.SIEGE_DASH and not main:
        plan = (getattr(build, SIEGE_PLANS, None) or {}).get(group["index"])
        if plan is None:
            return None
        uses, each, nonstop = plan["maker"] * press, float(plan["stages"]), plan["dash"]
        what = f"{plan['stages']} Sand Mirages a {plan['name']} (one a Stage; {plan['use']:.1f} s a use)"
    else:
        return None
    keep = min(1.0, uses * each / nonstop)
    return keep, f"{what}, {uses:.3f} uses a second against PoB's {nonstop:.2f} a second nonstop"


def _entry(build, name: str) -> float:
    return sum(number(e.get("dps")) * entry_count(e.get("count"))
               for e in build.call("stats", fields=["SkillDPS"]).get("SkillDPS") or [] if e.get("name") == name)


def ngamahu_held(assumptions, main, stats: dict, texts: list[str]) -> tuple[float, str]:
    """(Spirits of Ngamahu up on average, how) from the main skill's Ancestrally Boosted Fire Spell Hits."""
    from builder.search import parse8_lines, r10_models10
    from builder.search.context import skill_types_of

    build = assumptions.build
    if scored(build, FLAME_ID):  # (U407: the main's uses are the Spirits' own, not Fire Spells you cast)
        return 0.0, (f"{FLAME} is the Spirits' own Spell, and no Fire Spell of yours is the main skill: no Boosted Hit read (another "
                     "skill's aren't: an UNDERCOUNT where one is Boosted)")
    speed = number(stats.get("Speed"))
    boosted = 1.0
    for share, _how in (r10_models10.boost_support_shares(build, main.name, speed) if main is not None else []):
        boosted *= 1.0 - min(max(number(share), 0.0), 1.0)
    # (MECHR65, A67-548, an UNDERCOUNT) Kaom's Blessing: "The next Fire Spell you cast yourself after using a Warcry is
    # Ancestrally Boosted" (models.KAOMS_BLESSING, as the main's own Boost reads it): one cast a Warcry
    if (main is not None and speed > 0 and not main.triggered and callable(getattr(assumptions, "warcry_uses", None))
            and r10_models10.boost_support_skill(skill_types_of(build.ctx, main.name)) and any(models.KAOMS_BLESSING.match(t.strip()) for t in texts)):
        boosted *= 1.0 - min(max(number(assumptions.warcry_uses()[0]), 0.0) / speed, 1.0)
    return parse8_lines.spirits_held(texts, (1.0 - boosted) * speed)


def ngamahu_ash(assumptions, main, stats: dict, texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) (MISSING8 25): the Spirits' Ancestral Flame Covers the boss in Ash, whether or not its damage is counted."""
    from builder.search import missing8, parse8_lines

    build = assumptions.build
    if not FOLLOW_UPS or missing8.ASH_ENTRY in set(build.ctx.request.forbid_ledger_entries) or not any(
            g.get("enabled") is not False and any(s.get("id") == FLAME_ID for s in g.get("skills") or []) for g in build.groups()):
        return [], []
    return missing8.ash_cover(*ngamahu_held(assumptions, main, stats, texts), parse8_lines.NGAMAHU_SPIRIT_SECONDS)


def ngamahu_flame(assumptions, main, stats: dict, texts: list[str], mods: list[dict] | None = None) -> list[dict]:
    """Notes; PoB's Ancestral Flame entry cut to the Spirits of Ngamahu the build's Boosted Fire Spell Hits keep up (U407: as the main
    skill by `mods`, added to)."""
    build = assumptions.build
    if not FOLLOW_UPS or not any(
            g.get("enabled") is not False and g.get("fullDPS")
            and any(s.get("id") == FLAME_ID for s in g.get("skills") or []) for g in build.groups()):
        return []
    entry, own = _entry(build, FLAME), scored(build, FLAME_ID)
    if entry <= 0 and not own:
        return []
    held, how = ngamahu_held(assumptions, main, stats, texts)
    kept = min(held, 1.0)
    if own and mods is not None:
        mods += at_share(FLAME, kept, build.main_group().get("index"))
    elif kept < 1.0:
        assumptions.cut_entries({FLAME: entry * (1 - kept)}, side=True)
    notes = [{
        "label": "Spirits of Ngamahu: Ancestral Flame at the Spirits your Boosted Fire Spells make*",
        "value": (f"x{kept:.2f} of PoB's one Spirit, always up" if own else
                  f"{entry * kept:,.1f} DPS (PoB's {entry:,.1f} for one Spirit x {kept:.2f})"),
        "confidence": "MEDIUM-LOW", "entry": FLAME_ENTRY,
        "basis": (how + ". Counted at most PoB's one Spirit casting (the cautious reading: how often a Spirit casts isn't "
                  "published, UNVERIFIED). PoB counts one Spirit always up. Meta Minions' Boosted Hits not read"),
        "play": ("Hit the boss with Ancestrally Boosted Fire Spells: each makes a Spirit for 12 s. Without them: 0; as "
                 + (f"built: x{kept:.2f} of one Spirit always up" if own else f"built: {entry * kept:,.1f} DPS"))}]
    if held > 1:
        notes.append({"label": "Spirits of Ngamahu if every Spirit up casts throughout (not counted)",
                      "value": f"{entry * held:,.1f} DPS", "confidence": "LOW", "entry": FLAME_ENTRY,
                      "basis": f"{held:.2f} Spirits up, each casting at PoB's one-caster rate"})
    return notes


def blitz_rate(rolls: dict, cooldown: float) -> float:
    """(A67-549) Blasts a second from roll_rate's `rolls`: the first roll once the blast's `cooldown` is over (a roll before that
    is a plain one). The fight's rolls come with the boss's attacks (one each "every" s, a "share" of them rolled), a pace on
    purpose every "every" s: models.cooldown_trigger_rate's own count. Rolls with no such pattern: at random."""
    rate, every, share = (number(rolls.get(k)) for k in ("rolls", "every", "share"))
    if rate <= 0 or cooldown <= 0:
        return max(rate, 0.0)
    if every > 0 and share > 0 and abs(share / every - rate) <= 1e-6 * rate:
        return models.cooldown_trigger_rate(1 / every, share, cooldown)
    return 1 / (cooldown + 1 / rate)


def blitz_ignite(build, rate: float) -> str:
    """(MECHR66, an OVERCOUNT) PoB's Best Ignite DPS where the blast is its source, held to the share of the fight a blast's
    Ignite burns at `rate` blasts a second (its chance a blast x its seconds; the rest of the time the build's next best
    Ignite, the Full DPS groups' own). Sets the entry's press scale; gives the note's words, or "" where it isn't the source."""
    objective = getattr(build, "objective", None)
    if objective is None or not getattr(objective, "full", False):
        return ""
    entries = [e for e in build.call("stats", fields=["SkillDPS"]).get("SkillDPS") or []
               if e.get("name") == "Best Ignite DPS" and models.named(e.get("source"), {BLITZ})]
    if not entries or number(entries[0].get("dps")) <= 0:
        return ""
    held = [g["index"] for g in build.groups() if g.get("fullDPS") and g.get("enabled", True)]
    rows = build.call("useRates", indices=held)["rates"] or []
    own = next((r for r in rows if models.named(r.get("name"), {BLITZ})), {})
    burns, chance = number(own.get("IgniteDuration")), number(own.get("IgniteChancePerHit")) / 100
    if burns <= 0 or chance <= 0:
        return ""  # (no reading: PoB's stays)
    up = min(rate * min(chance, 1.0) * burns, 1.0)
    now = number(entries[0].get("dps"))
    other = min(max((number(r.get("IgniteDPS")) for r in rows if not models.named(r.get("name"), {BLITZ})), default=0.0), now)
    kept = up * now + (1 - up) * other
    objective.press_scales[models.press_key("Best Ignite DPS", entries[0].get("source"))] = kept / now
    return (f". Its Ignite burns {up:.0%} of the fight ({burns:.3g} s a blast, {min(chance, 1.0):.0%} chance)"
            + (f", the next best ({other:,.1f}) the rest" if other > 0 else "") + f": {kept:,.1f} DPS of PoB's {now:,.1f}")


def black_powder_blitz(assumptions, texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Black Powder Blitz's blast at the build's dodge rolls: PoB's nonstop entry cut to it where the group
    is in Full DPS, else added beside PoB."""
    from builder.search import assumptions as assumptions_mod, bosses, packs

    build = assumptions.build
    if not FOLLOW_UPS:
        return [], []
    group, spot = next(((g, i) for g in build.groups() if g.get("enabled") is not False
                        for i, s in enumerate(g.get("skills") or [], start=1) if s.get("id") == BLITZ_ID), (None, 0))
    row = next(iter(_rows(build, group["index"], [spot])), {}) if group else {}
    speed, hit = number(row.get("speed")), _hit(row)
    if hit <= 0:
        return [], []
    rolls = assumptions_mod.roll_rate(build, texts)
    cooldown = number(row.get("cooldown"))
    rate = min(blitz_rate(rolls, cooldown), speed)
    metres, where = assumptions.fight_metres()
    edge = bosses.hit_radius({"_boss": getattr(getattr(build.ctx, "request", None), "boss", None) or bosses.DEFAULT})[0]
    near = packs.is_mapping_build(build) or metres <= BLITZ_RADIUS + edge
    want = hit * rate if near else 0.0
    ticked = bool(group.get("fullDPS"))
    if group.get("main") and not packs.is_mapping_build(build):  # (U381: the note above)
        each = max(cooldown, 1 / speed if speed > 0 else 0.0)
        return [], [{
            "label": "Black Powder Blitz: its blast at your dodge rolls*", "value": f"{hit / each if each > 0 else 0.0:,.1f} DPS",
            "confidence": "MEDIUM-LOW", "entry": BLITZ_ENTRY,
            "basis": (f"your main skill, so you roll for it on purpose: from beside the boss, one each {each:.2f} s x {hit:,.0f} a blast. The "
                      f"main skill's number counts that. The blast reaches {BLITZ_RADIUS:g} m round where you rolled from; from "
                      f"{BLITZ_RADIUS + edge:.1f} m or more away: 0"),
            "rows": [f"only at the boss's attacks, {rate:.3f} a second ({rolls.get('how', '')}): {hit * rate:,.1f} DPS"],
            "play": "Stand beside the boss and roll away as soon as Black Powder Blitz is ready; walk back in"}]
    mods: list[dict] = []
    burn = ""
    if ticked:
        burn = blitz_ignite(build, rate if near else 0.0)
        assumptions.cut_entries({BLITZ: max(min(number(row.get("TotalDPS")), _entry(build, BLITZ)) - want, 0.0)}, side=True)
    elif packs.is_mapping_build(build):
        want = 0.0  # (its map rolls leave a cleared pack for the next one: fight_rolls)
    elif want > 0 and getattr(getattr(build, "objective", None), "full", False):
        mods = [models.added_input("BlackPowderBlitz", want)]
    return mods, [{
        "label": "Black Powder Blitz: its blast at your dodge rolls*", "value": f"{want:,.1f} DPS",
        "confidence": "MEDIUM-LOW", "entry": BLITZ_ENTRY,
        "basis": (f"it replaces your dodge roll, so it blasts when you dodge: {rate:.3f} a second ({rolls.get('how', '')}; "
                  f"the first roll once its {cooldown:.2f} s cooldown is over) x {hit:,.0f} a blast; "
                  + (f"the boss is in the {BLITZ_RADIUS:g} m blast you leave ({where}, its {edge:g} m)" if near else
                     f"the boss isn't in the {BLITZ_RADIUS:g} m blast you leave behind ({where}, its {edge:g} m): 0")
                  + (f". PoB counted {hit * speed:,.1f} DPS, {speed:.2f} blasts a second nonstop" if ticked else
                     ". PoB counts none of it: the group isn't in Full DPS")
                  + (burn + ". Its Blind not counted" if burn else ". Its Blind and Ignite not counted")),
        "play": f"Dodge away from beside the boss: without a dodge there 0, as built {want:,.1f} DPS"}]
