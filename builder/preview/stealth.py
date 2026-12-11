"""The 1.0 Stealth cycle: Ambushing, Darkness and Shades (PREVIEW2; every number '1.0 preview, subject to change').

Rules from poe2db's Stealth, Ambushing, Darkness, Shade, Shroud and Conceal pages (read 23 Nov 2026, paraphrased):
- an Ambush is an Attack used in Stealth that breaks it; Channelling skills can't Ambush;
- skill cooldowns don't recover in Stealth;
- an Ambush spends all Darkness for 2% more damage a point (default maximum 30; GGG's official popup, RESEARCH103
  R103-1; poe2db's 23 Nov page said 3%);
- an Ambushing Melee Attack is repeated by each Shade in range, a Shade's part at 50% less (default limit 3, 6 s).

No flat rate (CLAUDE.md): the Ambush rate is the build's own Stealth source. Counted: Shroud, at its use rate;
Duplicity (PREVIEW5), at its triggers: pressed and then Hit by the boss (builder/preview/duplicity.py). Not counted (each
an UNDERCOUNT, with no published rate): Eclipse. Not a 1.0 source: the 25-Spirit Stealth buff ("Gain Stealth after not using Skills or being
Hit for a short time") on poe2db's Shroud page, a second card: 1.0's Shroud does NOT grant it (RESEARCH101 R101-16,
MEDIUM: 1.0's Shroud is the dagger dash attack; the second card is the 0.5 client's prototype, BaseItemTypes
Metadata/Items/Gems/SkillGemShroud -> GrantedEffects ShroudPlayer -> ActiveSkills "shroud", DisplayedName
"[DNT-UNUSED] Shroud"). AUDIT67 A67-2 had held it as a possible undercount until R101-16 gave the evidence.
No source in the build: 0, with a note. Darkness (PREVIEW5): Conceal's 10 on the Stealth it supports, plus
Engulf in Darkness's Remnants (+5 an explosion) and Impales on an Engulfed boss (+1 each) over the cycle, and (NEWS1)
Grim Bargain's 5 a Critical Hit of the main skill, at most 30.
"""

from __future__ import annotations

import math
import re
from typing import Any

from builder.preview import ASTERISK

STEALTH_SKILL = "Shroud"
DARKNESS_SUPPORT = "Conceal"
DARKNESS_ON_STEALTH = 10
DARKNESS_MAX = 30
# (RESEARCH103 R103-1: GGG's official Darkness popup (post 683's Assassin screenshot): "Ambushing Attacks expend all of
# your Darkness to deal 2% more damage per Darkness expended. By default you have 30 maximum Darkness"; poe2db's
# Darkness page (23 Nov) said 3%: the official 2% used, MEDIUM-HIGH, an OVERCOUNT fixed; row: 3%; RE-CHECK at 1.0)
DARKNESS_MORE = 0.02
DARKNESS_MORE_POE2DB = 0.03
SHADE_LIMIT = 3
# (R10 NEWD5, AUDIT75 A67-119) "+N to Shade Limit" read by meaning from the build's own lines (shade_limit): GGG's tree
# export 73854d1 has it on two MAIN-TREE notables, 5207 Dissimulation and 19206 Deceptive Coin ("+1 to [Shade] Limit",
# ascendancyId null), and ITEMS2's Nightwalker (an only_1_0 unique) carries "+2 to Shade Limit". PoB 0.5 has neither
# node nor the line's stat, so today the line reaches sourceLines only from the unique; the 1.0 tree's notables count
# once a 1.0 tree is searchable. 1.0 PREVIEW: subject to change.
SHADE_LIMIT_LINE = re.compile(r"^\+(\d+) to (?:maximum )?Shade Limit$", re.IGNORECASE)
SHADE_SECONDS = 6.0
SHADE_DAMAGE = 0.5
AMBUSH_SKILLS = frozenset({"Shadow Assault", "Viper Strike"})  # (poe2db's Ambushing page lists them among 1.0's gems here)
LABEL = f"Ambush (Stealth, Darkness, Shades){ASTERISK}"
# (NEWS1, 8 Dec) Grim Bargain, a 60-Spirit Persistent buff (1.0.0 line 99): "Gain 5 Darkness on Critical Hit"; "Skills
# that consume Darkness count as consuming 10% increased amount of Darkness" (poe2db 1.0, 8 Dec 2026, provisional:
# https://poe2db.tw/us/Grim_Bargain, level 8). Read from the build: the main skill's own crits a second (models.
# crits_per_second); crits from the build's other skills are an UNDERCOUNT. The 10% counts on the Ambush's more damage
# per Darkness (taken past the 30 cap: 'count as consuming' reads as the effect, not the pool, LOW); not on Whirling
# Blades' knives per Darkness (UNVERIFIED either way: left at 1).
GRIM_BARGAIN = "Grim Bargain"
GRIM_DARKNESS_ON_CRIT = 5.0
GRIM_CONSUME_MORE = 0.10
# (NEWS1, 9 Dec) Cloak of Darkness, a 60-Spirit Persistent buff (1.0.0 line 87; poe2db 1.0, 8 Dec, provisional): "Gain
# 10 Guard per Darkness consumed", Guard 4 s. Shown, not counted (an UNDERCOUNT of survival: gems.json's row).
CLOAK_OF_DARKNESS = "Cloak of Darkness"
CLOAK_GUARD_PER_DARKNESS = 10.0
CLOAK_GUARD_SECONDS = 4.0


def cloak_guard(darkness: float, consume: float, cycle: float) -> tuple[float, float]:
    """(Guard gained an Ambush, share of the fight it is up): 10 a Darkness consumed, for 4 s of each cycle."""
    guard = CLOAK_GUARD_PER_DARKNESS * max(0.0, darkness) * max(0.0, consume)
    return guard, (min(1.0, CLOAK_GUARD_SECONDS / cycle) if cycle > 0 and guard > 0 else 0.0)




def grim_bargain_darkness(crits_per_second: float, cycle: float) -> float:
    """Darkness Grim Bargain adds over one Stealth cycle: 5 a Critical Hit (poe2db 1.0, provisional)."""
    return GRIM_DARKNESS_ON_CRIT * max(0.0, crits_per_second) * max(0.0, cycle)


def shade_limit(build: Any) -> tuple[int, str]:
    """(the build's Shade Limit, how): the default 3 plus every "+N to Shade Limit" on its allocated passives and equipped
    items (PoB's sourceLines; the note at SHADE_LIMIT). The lines unread: the default, said."""
    try:
        entries = build.call("sourceLines")["lines"]
    except Exception as error:  # (said in the row, not silent)
        return SHADE_LIMIT, f"limit {SHADE_LIMIT} (the build's lines not read: {type(error).__name__})"
    adds = []
    for entry in entries or []:
        text = str(entry.get("text") or "").replace("[", "").replace("]", "").strip()
        if m := SHADE_LIMIT_LINE.match(text):
            adds.append((int(m.group(1)), str(entry.get("source") or "?")))
    limit = SHADE_LIMIT + sum(n for n, _ in adds)
    return limit, (f"limit {limit}: {SHADE_LIMIT} + " + ", ".join(f"{n} ({src})" for n, src in adds) if adds else
                   f"limit {SHADE_LIMIT}")


def shades_alive(cycle: float, seconds: float = SHADE_SECONDS, limit: int = SHADE_LIMIT) -> int:
    """Shades alive at an Ambush with one made per cycle: this cycle's and those younger than their duration."""
    if cycle <= 0:
        return 0
    return min(limit, 1 + math.floor(seconds / cycle - 1e-9))


def shades_at_ambush(cycle: float, delay: float, hit_every: float, hits_to_kill: int,
                     seconds: float = SHADE_SECONDS, limit: int = SHADE_LIMIT, phases: int = 8,
                     span: float = 120.0) -> float:
    """(NEWS2, AUDIT69 A67-65) Shades alive at an Ambush, on average, when the boss's landing Hits kill them (Perfect
    Crime: 20% of each Hit taken from the nearest Shade's Life): a Shade made every `cycle` s, the Ambush `delay` s after
    it; a landing Hit every `hit_every` s (averaged over `phases` offsets) wears down the NEWEST Shade (taken as the
    nearest: it was made beside you; LOW), which dies after `hits_to_kill` of them; each lives at most `seconds`, the
    oldest dropped past the `limit`. Counted from the first Ambush after `seconds` (the steady state)."""
    if cycle <= 0:
        return 0.0
    if hit_every <= 0 or hits_to_kill <= 0:
        return float(min(limit, 1 + math.floor(max(0.0, seconds - delay) / cycle - 1e-9))) if delay < seconds else 0.0
    counts: list[int] = []
    for i in range(phases):
        events = [(n * cycle, 1) for n in range(int(span / cycle) + 1)]  # (1: a Shade made)
        events += [(n * cycle + delay, 2) for n in range(int(span / cycle) + 1)]  # (2: an Ambush)
        hit = (i + 0.5) / phases * hit_every
        while hit <= span + delay:
            events.append((hit, 0))  # (0: a landing Hit; at a tie it lands first)
            hit += hit_every
        alive: list[list[float]] = []  # ([made at, Hits taken])
        for t, kind in sorted(events):
            alive = [s for s in alive if t - s[0] < seconds]
            if kind == 0 and alive:
                alive[-1][1] += 1
                if alive[-1][1] >= hits_to_kill:
                    alive.pop()
            elif kind == 1:
                alive = (alive + [[t, 0]])[-limit:]
            elif kind == 2 and t >= seconds:
                counts.append(len(alive))
    return sum(counts) / len(counts) if counts else 0.0


def ambush_more(ambush_rate: float, uses: float, darkness: float, shades: int,
                knives: float = 1.0, consume: float = 1.0,
                shade_damage: float = SHADE_DAMAGE) -> tuple[float, float, float]:
    """(average more damage over all the main skill's uses, an Ambush's multiplier, the share of uses that Ambush).
    `knives`: an Ambush's knives on the boss over a plain use's (Whirling Blades' knives per Darkness spent).
    `consume`: Darkness counted as consumed per point held (Grim Bargain: 1.1). `shade_damage`: a Shade's part of the
    Ambush (50% less: 0.5; the tree's "increased damage with Shades" scales it, shade_inputs)."""
    if ambush_rate <= 0 or uses <= 0:
        return 0.0, 1.0, 0.0
    share = min(1.0, ambush_rate / uses)
    each = (1 + DARKNESS_MORE * min(darkness, DARKNESS_MAX) * consume) * (1 + shade_damage * shades) * knives
    return share * (each - 1), each, share


def knife_ambush(build: Any, main: Any, stats: dict, darkness: float, ambush_rate: float) -> dict | None:
    """(PREVIEW4) A knife skill's Ambush (builder/preview/knives.py), else None: {'no_hit': its Stealth use deals no
    damage (Ethereal Knives), 'row': that use's Spectral Impale row, 'ratio': an Ambush's knives on the boss over a plain
    use's (Whirling Blades: '+1 projectile for each Darkness spent when Ambushing', before the dual wield 35% more: the
    order is UNVERIFIED, this one gives more knives)}."""
    from builder.preview import knives
    from builder.search import bosses, models
    from builder.search.conditions import MELEE_DISTANCE

    row = knives.knife_row(main.name)
    if row is None:
        return None
    stats = {**stats, **build.call("stats", fields=knives.FIELDS)}
    if row["knives"].get("stealth_version", {}).get("hits") is False:
        return {"no_hit": True, "row": knives.spectral_row(build, main, stats, ambush_rate), "ratio": 0.0}
    per = row["knives"].get("per_darkness_on_ambush", 0) * min(darkness, DARKNESS_MAX)
    if per <= 0:
        return {"no_hit": False, "row": "", "ratio": 1.0}
    dual = models.number(stats.get("OffHand.AverageHit")) > 0
    projectiles = max(models.number(stats.get("ProjectileCount")), 1.0)
    radius, _ = bosses.hit_radius({"_boss": getattr(build.ctx.request, "boss", None)})
    # (at least one knife a use, as knives.knife_model counts: PoB's one)
    plain = max(1.0, knives.knives_on_boss(knives.knife_count(projectiles, dual, row), row["knives"]["layout"], radius,
                                  MELEE_DISTANCE)["headline"])
    more = max(1.0, knives.knives_on_boss(knives.knife_count(projectiles + per, dual, row), row["knives"]["layout"], radius,
                                 MELEE_DISTANCE)["headline"])
    return {"no_hit": False, "row": "", "ratio": more / plain}


def _stealth_group(groups: list[dict], name: str) -> dict | None:
    return next((g for g in groups for gem in g.get("gems") or []
                 if gem.get("name") == name and gem.get("enabled", True)), None)


def _concealed(group: dict | None) -> bool:
    return group is not None and any(g.get("name") == DARKNESS_SUPPORT and g.get("enabled", True)
                                     for g in group.get("gems") or [])


# (TREAD3, 1.0 PREVIEW (GGG 73854d1) tree lines PoB can't read) "N% increased Shade duration" (7 nodes) and "N% increased
# damage with Shades" (5 nodes): the ledger's mult:ShadeDuration / mult:ShadeDamage (ledger/entries/tree10-c.yaml),
# read from the build's lines (models.read_inputs). Duration scales SHADE_SECONDS (how long a Shade lives to repeat an
# Ambush); damage scales a Shade's 50%-less part of the Ambush (each Shade's hit, not the player's: theory, RE-CHECK at 1.0).
def shade_inputs(build: Any) -> tuple[float, float, str]:
    """(Shade seconds, a Shade's part of the Ambush, how) from the build's tree / item lines."""
    from builder.search import models

    try:
        inputs = models.read_inputs(build.call("sourceLines")["lines"])
    except Exception:  # noqa: BLE001 (a build without the bridge call: the defaults)
        return SHADE_SECONDS, SHADE_DAMAGE, ""
    duration, damage = inputs.total("ShadeDuration"), inputs.total("ShadeDamage")
    seconds = SHADE_SECONDS * max(0.0, 1 + duration / 100)
    part = SHADE_DAMAGE * max(0.0, 1 + damage / 100)
    how = ", ".join(s for s in ((f"Shade duration {duration:+g}%: {seconds:.2f} s" if duration else ""),
                                (f"damage with Shades {damage:+g}%: each Shade x{part:.3f}" if damage else "")) if s)
    return seconds, part, how


# (TREAD3, 1.0 PREVIEW (GGG 73854d1) tree lines PoB can't read) lines that hold while the boss is on High Alert, on
# Ambushing Skills, or while you are in Stealth, at the shares this model's own Stealth cycle gives (no Stealth source: 0).
# High Alert (RESEARCH53: "Entering or breaking [Stealth] gives enemies High Alert for 8 s"): each entry's 8 s and its
# break's 8 s one main-skill use later overlap, so 8 s + one use a cycle, up to the whole fight. In Stealth: from the
# entry to the Ambush, one main-skill use (the model's own reading, LOW). Ambushing Skills: the main skill's Ambush share.
HIGH_ALERT_SECONDS = 8.0
STEALTH_SIDE_LINES = (  # (pattern, PoB's line at a magnitude of 1, which share, on the main skill only)
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Damage against High Alert (?:Enemies|Targets)$", re.I),
     "1% increased Damage", "alert", False),
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Critical Damage Bonus against High Alert (?:Enemies|Targets)$", re.I),
     "1% increased Critical Damage Bonus", "alert", False),
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Critical Damage Bonus with Ambushing Skills$", re.I),
     "1% increased Critical Damage Bonus", "ambush", True),
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Mana Regeneration rate while in Stealth$", re.I),
     "1% increased Mana Regeneration Rate", "stealth", False),
)


def stealth_side_shares(entries: float, speed: float, uses: float) -> dict[str, float]:
    """{'alert', 'ambush', 'stealth'}: the boss's share of the fight on High Alert, the main skill's uses that Ambush,
    your share of the fight in Stealth, from `entries` Stealth entries a second and the main skill's `speed` (uses/s;
    `uses`: at its share of the fight)."""
    if entries <= 0 or speed <= 0:
        return {"alert": 0.0, "ambush": 0.0, "stealth": 0.0}
    return {"alert": min(1.0, entries * (HIGH_ALERT_SECONDS + 1 / speed)),
            "ambush": min(1.0, entries / uses) if uses > 0 else 0.0,
            "stealth": min(1.0, entries / speed)}


def stealth_side_lines(texts: list[str], shares: dict[str, float], name: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the build's STEALTH_SIDE_LINES at `shares` (stealth_side_shares)."""
    from builder.search import models

    mods, notes = [], []
    for pattern, line, kind, own in STEALTH_SIDE_LINES:
        value = sum(float(m.group(1)) for t in texts if (m := pattern.match(t.strip())))
        if value <= 0:
            continue
        share = shares.get(kind, 0.0)
        if share > 0:
            mods.append(models.line(line, value * share, skill=name if own else None))
        what = {"alert": "the boss on High Alert (8 s from each Stealth entry and each break)",
                "ambush": f"{name}'s uses that Ambush", "stealth": "you in Stealth (entry to Ambush)"}[kind]
        notes.append({"label": f"{line.replace('1%', f'{value:g}%')} ({kind}){ASTERISK}",
                      "value": f"{value * share:.2f}% on average", "confidence": "LOW",
                      "basis": f"{share:.0%} of the fight {what}, from this build's Stealth entries (1.0 PREVIEW){ASTERISK}",
                      "play": "Enter Stealth and Ambush as the Ambush row says: without it 0, always on: the full "
                              f"{value:g}%{ASTERISK}"})
    return mods, notes


def ambush_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """The main skill's average more damage from the build's own Ambushes, and its labelled notes. Stealth sources:
    Shroud at its use rate; Duplicity at its triggers (PREVIEW5: pressed AND the boss's next landing Hit,
    builder/preview/duplicity.py). Darkness: Conceal's 10 on the Stealth it supports, plus Engulf in Darkness's (each
    explosion's Remnant +5, each Impale on an Engulfed boss +1) gained over the cycle, capped at 30."""
    from builder.preview import duplicity as dup
    from builder.search import conditions, models

    name = main.name
    gems = build.ctx.gems
    types = set((gems.get(name) or {}).get("skillTypes") or [])
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    group = _stealth_group(groups, STEALTH_SKILL) if name != STEALTH_SKILL else None
    baiter = _stealth_group(groups, dup.DUPLICITY) if name != dup.DUPLICITY else None
    from builder.preview import assassin as asn  # (NEWS1: the Assassin's Stealth entries and Dark Fortune, R103-1)

    entry_nodes = asn.allocated(build) & {asn.FIRST_BLOOD, asn.VEIL_OF_NIGHT, asn.ELUSIVE_SHADE}
    if group is None and baiter is None and not entry_nodes:
        if name not in AMBUSH_SKILLS:
            return [], []
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": f"{name} can Ambush, but the build has no skill counted as entering Stealth (Shroud, "
                              "Duplicity): 0. Eclipse has no published rate and isn't counted (an UNDERCOUNT if the build "
                              "uses it); the 25-Spirit Stealth buff on poe2db's Shroud page isn't 1.0's (RESEARCH101 "
                              "R101-16: the 0.5 prototype)"}]
    if "Attack" not in types or "Channel" in types:
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": f"{name} can't Ambush: an Ambush is an Attack and Channelling skills can't (poe2db "
                              "Ambushing): 0"}]
    request = getattr(build.ctx, "request", None)
    read = {**build.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, *dup.FIELDS]))), **stats,
            "_boss": getattr(request, "boss", None)}
    used, why = 0.0, ""
    if group is not None:
        rates = build.call("useRates", indices=[group["index"]])["rates"]
        rate = next((r for r in rates if r.get("name") == STEALTH_SKILL), None)
        used, why, _ = conditions.skill_use_rate(rate, models.press_choices(build)) if rate else (0.0, "", True)
    baited, bait = dup.duplicity_rate(build, read) if baiter is not None else (0.0, {})
    extra = [dup.duplicity_note(baited, bait)] if bait else []
    entered, entered_how, entered_play = asn.stealth_entries(build, read) if entry_nodes else (0.0, [], [])
    speed = models.number(stats.get("Speed"))
    uses = models.number(models.at_main_share(stats).get("Speed"))
    total = used + baited + entered
    sources = " and ".join(s for s, r in ((f"Shroud ({why})", used), (f"Duplicity ({baited:.3f}/s)", baited),
                                          ("; ".join(entered_how), entered)) if r > 0)
    if total <= 0 or speed <= 0:
        if extra and used <= 0 and speed > 0 and bait.get("hits", 0) > 0:  # (PREVIEW6: why it sits at 0 presses)
            rate = bait["hits"]
            boom, _ = dup.engulf_explosions(read, name, rate)
            gain, _ = dup.darkness_gain(read, name, rate, boom)
            cycle = 1 / rate + 1 / speed
            dark = min(DARKNESS_MAX, DARKNESS_ON_STEALTH * _concealed(baiter) + gain * cycle)
            more, _, _ = ambush_more(1 / cycle, uses, dark, 0)
            own = models.number(read.get("LedgerBaseMultiplier")) * 100  # (R65-18: its Shade's 125% retaliation)
            back = rate * dup.RETALIATION_PCT / own / uses if own > 0 and uses > 0 else 0.0
            extra[0]["play"] = dup.idle_play(bait, name, more, dark, _concealed(baiter), back)
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": ("Shroud / Duplicity is in the build but isn't used"
                               + (f" (Shroud: no rate read{': ' + why if why else ''})" if group is not None else "")
                               + ": 0")}] + extra
    # (its cooldown doesn't recover in Stealth, which lasts until the Ambush: one main-skill use later, LOW)
    cycle = 1 / total + 1 / speed
    conceal = DARKNESS_ON_STEALTH * (used * _concealed(group) + baited * _concealed(baiter)) / total
    explosions, boom = dup.engulf_explosions(read, name, baited)
    gain, gained = dup.darkness_gain(read, name, baited, explosions)
    grim = _stealth_group(groups, GRIM_BARGAIN) is not None and name != GRIM_BARGAIN
    crits = models.crits_per_second(models.at_main_share(read)) if grim else 0.0
    grim_gain = grim_bargain_darkness(crits, cycle) if grim else 0.0
    consume = 1 + GRIM_CONSUME_MORE if grim else 1.0
    fortune = asn.dark_fortune_regen(build) * cycle  # (Dark Fortune: 3 Darkness a second between Ambushes)
    darkness = min(DARKNESS_MAX, conceal + gain * cycle + grim_gain + fortune)
    melee = "Melee" in types
    # (R10 NEWD5, AUDIT75 A67-119: NEWD4's note here was wrong) Dissimulation / Deceptive Coin are MAIN-TREE notables in
    # GGG's tree export 73854d1 (5207 / 19206), not Infiltrator nodes: the limit is read by meaning (shade_limit)
    limit, limit_how = shade_limit(build)
    shade_seconds, shade_part, shade_how = shade_inputs(build)  # (TREAD3: the tree's Shade lines)
    from builder.preview.infiltrator import scapegoat_shades  # (NEWS1: Perfect Crime's Scapegoat, R103-2)

    goat, goat_how = scapegoat_shades(build, read)
    makers = used + entered + goat  # (Shroud, Bloodstalker, Into The Shadows and Scapegoat each leave a Shade)
    shades = shades_alive(1 / makers + 1 / speed, limit=limit, seconds=shade_seconds) if makers > 0 and melee else 0
    # (NEWS2, AUDIT69 A67-65) Perfect Crime: every Shade takes 20% of each landing boss Hit, so its life comes from the
    # boss preset's Hits, not a flat 6 s; rows: the Shades surviving their 6 s, one Hit killing one
    from builder.preview.infiltrator import PERFECT_CRIME, allocated, perfect_crime_soak

    survive, one_hit, soak_how = shades, shades, ""
    if shades and PERFECT_CRIME in allocated(build):
        soak = perfect_crime_soak(build, read)
        if soak is None:
            soak_how = ("Perfect Crime's 20% of each Hit wears the Shades down, but no landing boss Hit or hit size is "
                        "read: read as living their 6 s (LOW)")
        else:
            kill, every, soak_how = soak
            shades = shades_at_ambush(1 / makers + 1 / speed, 1 / speed, every, kill, limit=limit, seconds=shade_seconds)
            one_hit = shades_at_ambush(1 / makers + 1 / speed, 1 / speed, every, 1, limit=limit, seconds=shade_seconds)
    try:  # (TREAD3: the High Alert / Ambushing / in-Stealth lines, STEALTH_SIDE_LINES)
        side_texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    except Exception:  # noqa: BLE001
        side_texts = []
    side_mods, side_notes = stealth_side_lines(side_texts, stealth_side_shares(1 / cycle, speed, uses), name)
    knife = knife_ambush(build, main, stats, darkness, 1 / cycle)
    if knife is not None and knife["no_hit"]:  # (PREVIEW4: Ethereal Knives' Stealth version deals no damage)
        share = min(1.0, (1 / cycle) / uses) if uses > 0 else 0.0
        basis = (f"{sources} put {share:.0%} of {name}'s uses in Stealth (every {cycle:.2f} s), and {name} used from "
                 f"Stealth doesn't hit (poe2db: its Stealth version 'Does not Hit'): those uses deal no damage, "
                 f"{-share:+.1%} DPS. {knife['row']}{ASTERISK}")
        return ([models.line("1% more Damage", -100 * share, skill=name)] + side_mods,
                [{"label": LABEL, "value": round(-share, 3), "confidence": "LOW", "basis": basis,
                  "play": f"Don't use {name} from Stealth for damage: its Stealth throw deals none{ASTERISK}"}] + extra
                + side_notes)
    ratio = knife["ratio"] if knife else 1.0
    more, each, share = ambush_more(1 / cycle, uses, darkness, shades, ratio, consume, shade_damage=shade_part)
    plain, _, _ = ambush_more(1 / cycle, uses, darkness, 0, ratio, consume, shade_damage=shade_part)
    bare, _, _ = ambush_more(1 / cycle, uses, conceal, shades, ratio, consume, shade_damage=shade_part)
    lived = shades_alive(cycle, limit=limit, seconds=shade_seconds) if melee and baited > 0 else shades
    living, _, _ = ambush_more(1 / cycle, uses, darkness, lived, ratio, consume, shade_damage=shade_part)
    without_grim, _, _ = ambush_more(1 / cycle, uses, min(DARKNESS_MAX, conceal + gain * cycle), shades, ratio, shade_damage=shade_part)
    survived, _, _ = ambush_more(1 / cycle, uses, darkness, survive, ratio, consume, shade_damage=shade_part)
    one_hit_more, _, _ = ambush_more(1 / cycle, uses, darkness, one_hit, ratio, consume, shade_damage=shade_part)
    if more <= 0:
        return side_mods, [{"label": LABEL, "value": 0, "confidence": "LOW",
                     "basis": f"{sources}: an Ambush every {cycle:.2f} s, but no Darkness (no Conceal, no Engulf, no "
                              f"Grim Bargain crits) and no "
                              "Shade repeats this skill: 0"}] + extra + side_notes
    basis = (f"{sources} give an Ambush every {cycle:.2f} s, {share:.0%} of {name}'s uses. Each Ambush: "
             f"{darkness:.3g} Darkness x{1 + DARKNESS_MORE * darkness * consume:.2f} (Conceal {conceal:.3g}"
             + (f"; Engulf in Darkness +{gain * cycle:.1f} a cycle: {gained}; explosions from {boom}" if gain > 0 else "")
             + (f"; Dark Fortune +{fortune:.1f} a cycle (3 a second)" if fortune > 0 else "")
             + (f"; Grim Bargain +{grim_gain:.1f} a cycle from {crits:.2f} crits a second of {name}, each Darkness "
                f"counted as {consume:.1f}" if grim else "")
             + f"; at most {DARKNESS_MAX}), {shades:.3g} Shade(s) repeating it at 50% less ({limit_how})"
             + (f" ({goat_how})" if goat > 0 else "")
             + (f" ({soak_how})" if soak_how else "")
             + (f", +{darkness:.0f} knives for the Darkness spent (x{ratio:.2f} the knives on the boss)"
                if knife and ratio != 1.0 else "")
             + (f" ({shade_how})" if shade_how else "")
             + f", x{each:.2f} in all. Shades are taken to be in range (LOW: no range is published)"
             + (", Duplicity's Shade taken to die to the Hit it takes (327 Life)" if baited > 0 else "")
             + f". Rows: with them {more:+.1%} DPS on average, with none in range {plain:+.1%}"
             + (f", without Engulf's Darkness {bare:+.1%}" if gain > 0 else "")
             + (f", without Grim Bargain {without_grim:+.1%}" if grim else "")
             + (f", Duplicity's Shades living their 6 s too ({lived}) {living:+.1%}" if lived != shades else "")
             + (f", Shades survive their 6 s ({survive}) {survived:+.1%}, one Hit kills one ({one_hit:.3g}) "
                f"{one_hit_more:+.1%}" if soak_how else "")
             + f". Other Darkness sources aren't counted (an UNDERCOUNT){ASTERISK}")
    plays = []
    if used > 0:
        plays.append(f"Use Shroud on cooldown next to the boss, then attack with {name} to Ambush")
    if baited > 0:
        plays.append(f"press Duplicity as the boss winds up and let its Shade take the Hit, then Ambush with {name}")
    plays += entered_play
    if fortune > 0:
        plays.append("let Dark Fortune refill the Darkness between Ambushes")
    if gain > 0:
        plays.append("collect the Engulf explosions' Remnants (+5 Darkness each)")
    if grim and grim_gain > 0:
        plays.append(f"keep Grim Bargain up: {name}'s Critical Hits fill the Darkness (+5 each)")
    play = "; ".join(plays)
    note = {"label": LABEL, "value": round(more, 3), "confidence": "LOW", "basis": basis,
            "play": play[:1].upper() + play[1:] + f". Stay close so your Shades can reach the boss. Without a Stealth source: no "
                                       f"Ambush{ASTERISK}"}
    if _stealth_group(groups, CLOAK_OF_DARKNESS) is not None and name != CLOAK_OF_DARKNESS:
        guard, up = cloak_guard(darkness, consume, cycle)
        extra = extra + [{"label": f"Cloak of Darkness's Guard{ASTERISK}", "value": round(guard), "confidence": "LOW",
                          "basis": (f"10 Guard a Darkness consumed: {darkness:.3g} an Ambush (x{consume:.1f}) = {guard:,.0f} "
                                    f"Guard for 4 s of each {cycle:.2f} s cycle ({up:.0%} of the fight). Shown only: not "
                                    f"given to PoB's Guard pool, not in the score (an UNDERCOUNT of survival; RE-CHECK at "
                                    f"1.0){ASTERISK}"),
                          "play": f"Ambush with {name}: each one's Darkness becomes Guard for 4 s{ASTERISK}"}]
    return [models.line("1% more Damage", 100 * more, skill=name)] + side_mods, [note] + extra + side_notes
