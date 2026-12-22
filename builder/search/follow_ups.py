"""(MECHR64 row 6) The second part of a skill, which PoB's Full DPS counts as if you used it nonstop.

PoB builds a gem's or item's hidden skill as an active skill of its group and, the group being in Full DPS, counts it at
its own attack or cast rate. Found by ticking every 1.0 gem that brings a hidden damage skill into Full DPS on real PoB
(POE2T37153 / POE2T37154, 91 gems beside a main that holds their weapon). The ones no model of ours read:

- Embrace The Fall (NightfallEmbraceTheFallPlayer; Nightfall's Soaring Midnight). ActiveSkills: "Hurl your Shield as a
  Projectile which Returns to you ... While the Shield is in flight, this skill is replaced with Embrace the Fall": one
  slam a throw at most, and a throw has a 4 s cooldown (NightfallSoaringMidnightPlayer, every level). PoB slams each
  1.5 s: 326.9 DPS beside a 55.9 DPS main (POE2T37154), an OVERCOUNT x2.7 that the finish's include_granted could tick.
  Now: at the throws made, and each press takes the throw's time and the slam's. The throw's cooldown skipped by catching
  the Shield or by breaking an Ice Crystal with the slam is NOT counted (an UNDERCOUNT, named).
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

POE2_FOLLOW_UPS=0: none of it.
"""

from __future__ import annotations

import os

from builder.search import models
from builder.search.models import entry_count, number

FOLLOW_UPS = os.environ.get("POE2_FOLLOW_UPS", "1") != "0"

EMBRACE, SOARING = "Embrace The Fall", "Soaring Midnight"
FOLLOWS = {EMBRACE: SOARING}  # ({hidden second part: the skill that opens it}; Gems.never_sets: never the calculated skill)

FLAME_ID, FLAME = "SpiritOfNgamahuSpell", "Ancestral Flame"
FLAME_ENTRY = "model-mechr64-ngamahu-flame"
BLITZ_ID, BLITZ = "BlackPowderBlitzPlayer", "Black Powder Blitz"
BLITZ_RADIUS = 2.4  # (m: active_skill_base_area_of_effect_radius 24, 1.0 overlay act_str.lua BlackPowderBlitzPlayer)
BLITZ_ENTRY = "model-mechr64-black-powder-blitz"
SIEGE_PLANS = "siege_side_plans"  # (the build attribute: {group: siege_side's plan}, set by mark_rows each pass)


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


def child_keep(build, group: dict, child: str, press: float, main: bool) -> tuple[float, str] | None:
    """(The share of PoB's own entry of a group's second part `child` that the maker's uses make, how), or None where
    `child` isn't one. `press`: the maker's press scale (1 for the main skill). A main Siege's Sand Dash is siege_for's."""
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


def ngamahu_flame(assumptions, main, stats: dict, texts: list[str]) -> list[dict]:
    """Notes; PoB's Ancestral Flame entry cut to the Spirits of Ngamahu the build's Boosted Fire Spell Hits keep up."""
    from builder.search import parse8_lines, r10_models10

    build = assumptions.build
    if not FOLLOW_UPS or not any(
            g.get("enabled") is not False and g.get("fullDPS")
            and any(s.get("id") == FLAME_ID for s in g.get("skills") or []) for g in build.groups()):
        return []
    entry = _entry(build, FLAME)
    if entry <= 0:
        return []
    speed = number(stats.get("Speed"))
    boosted = 1.0
    for share, _how in (r10_models10.boost_support_shares(build, main.name, speed) if main is not None else []):
        boosted *= 1.0 - min(max(number(share), 0.0), 1.0)
    held, how = parse8_lines.spirits_held(texts, (1.0 - boosted) * speed)
    kept = min(held, 1.0)
    if kept < 1.0:
        assumptions.cut_entries({FLAME: entry * (1 - kept)}, side=True)
    notes = [{
        "label": "Spirits of Ngamahu: Ancestral Flame at the Spirits your Boosted Fire Spells make*",
        "value": f"{entry * kept:,.1f} DPS (PoB's {entry:,.1f} for one Spirit x {kept:.2f})",
        "confidence": "MEDIUM-LOW", "entry": FLAME_ENTRY,
        "basis": (how + ". Counted at most PoB's one Spirit casting (the cautious reading: how often a Spirit casts isn't "
                  "published, UNVERIFIED). PoB counts one Spirit always up. Meta Minions' Boosted Hits not read"),
        "play": ("Hit the boss with Ancestrally Boosted Fire Spells: each makes a Spirit for 12 s. Without them: 0; as "
                 f"built: {entry * kept:,.1f} DPS")}]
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
    mods: list[dict] = []
    if ticked:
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
                     ". PoB counts none of it: the group isn't in Full DPS") + ". Its Blind and Ignite not counted"),
        "play": f"Dodge away from beside the boss: without a dodge there 0, as built {want:,.1f} DPS"}]
