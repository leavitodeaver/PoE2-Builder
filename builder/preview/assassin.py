"""The Assassin's nodes (NEWS1; the Shadow's 1.0 ascendancy): GGG's OFFICIAL text (post 683's screenshots, RESEARCH103
R103-1, MEDIUM-HIGH until the 11 Dec PassiveSkills: RE-CHECK). builder/preview/assassin.json holds every line.

Not allocatable in PoB 0.5 (no Shadow class in its tree): (R10 NEWS2, AUDIT69 A67-62) the tool allocates it as a
virtual ascendancy on 1.0 requests (builder/preview/shadow.py: the Shadow sent to PoB as a Monk, its nodes chosen in a
choice round). Each model switches on for a node the build has (allocated: the virtual allocation, else facts' passives
whose ascendancy is "Assassin", a 1.0 PoB tree). Lines PoB parses (pob_text, POE2T15129: Reaper's Touch's 15% more
against Rare and Unique enemies (NEWD4: GGG's tree export 73854d1), Lethal Venom's 30% faster Poison) go to PoB as assumption lines (shadow.shadow_model); these
models cover what PoB can't:
- Dark Fortune: 3 Darkness a second, spent by each Ambush (stealth.ambush_model reads dark_fortune_regen);
- First Blood's Bloodstalker and Veil of Night / Elusive Shade's Into The Shadows: Stealth entries (Ambushes) and Shades
  (stealth_entries, read by stealth.ambush_model), each at the build's own rate, never a flat one;
- Lethal Venom: regular Poison held to one on the boss, plus the Necrotic Poisons expired ones come back as;
- Assassin's Mark: Activated by the build's own Immobilises; its Critical Weakness inside the shared model's 10-stack
  cap (mark_cw_hits, AUDIT69 A67-64), its presses charged to your time;
- notes for the rest: Soul Collector (0 in a fresh arena, rows after a clear), Prospero's Blade (the coins the search
  wears, builder/search/coins.py; Soul Contracts a GAP), Reaper's Touch's stacks (maps: builder/search/missing8.py section 26).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from builder.preview import ASTERISK

HERE = Path(__file__).parent
ASSASSIN = "Assassin"
DARK_FORTUNE = "Dark Fortune"
DARK_FORTUNE_REGEN = 3.0  # (official: "Regenerate 3 Darkness per second")
FIRST_BLOOD, BLOODSTALKER = "First Blood", "Bloodstalker"
BLOODSTALKER_COOLDOWN = 9.0  # (the Bloodstalker card, level 18)
BLOODSTALKER_CAST = 0.60  # (the card's Cast Time; PoB's when it gives one)
# (R10 NEWD4) Death's Dagger, Bloodstalker's second tab at level 1 (GGG's tree export 73854d1 node 19530): "Attack
# Damage: 265%". Triggered only when the Prey is slain: 0 on a lone boss (a note, not a score)
DEATHS_DAGGER_L1 = 2.65
VEIL_OF_NIGHT, ELUSIVE_SHADE, INTO_THE_SHADOWS = "Veil of Night", "Elusive Shade", "Into The Shadows"
INTO_THE_SHADOWS_COOLDOWN = 8.0  # (the Into The Shadows card, level 18: Triggered when you are Hit)
LETHAL_VENOM = "Lethal Venom"
# (R10 NEWD4: GGG's tree export 73854d1 node 22050, '1.0.0 preview', 1.0 PREVIEW: subject to change) "50% chance to be
# re-inflicted as Necrotic Poison after expiring, with an unscalable duration of 16 seconds" (the screenshots' 20% / 20 s)
NECROTIC_CHANCE = 0.50
NECROTIC_SECONDS = 16.0
SOUL_COLLECTOR = "Soul Collector"
MARKED_FOR_DEATH = "Marked for Death"
PROSPEROS_BLADE = "Prospero's Blade"
# Assassin's Mark (the card, level 18): "Inflict 10 Critical Weakness with 42% increased Magnitude on the target when
# Activated" (Activated by Immobilising the Marked target, Consuming the Mark); cooldown 1.00 s, use 0.50 s, 4 s Mark
ASSASSINS_MARK = "Assassin's Mark"
# (RECHECK2 P3, 11 Dec: the installed 1.0 files) 42% is the Mark's L18 value (L1 25%, L20 44%; its granted level isn't
# read here). KeywordPopups CriticalWeakness: '+1% to Total Critical Hit Chance' a stack, up to 10: the Magnitude
# reads as scaling each stack (10 x 1.42% = 14.2%), the higher reading, but the files don't settle how Magnitude meets the
# 10-stack cap: the lower reading below stays (UNVERIFIED), the higher one a row.
MARK_STACKS, MARK_MAGNITUDE = 10, 0.42
MARK_COOLDOWN, MARK_USE, MARK_SECONDS = 1.0, 0.5, 4.0
IMMOBILISE_EVENTS = frozenset({"freeze", "electrocute", "pin", "stun"})


def nodes() -> list[dict]:
    return json.loads((HERE / "assassin.json").read_text(encoding="utf-8"))["nodes"]


def allocated(build: Any) -> frozenset[str]:
    """The Assassin nodes the build has: (R10 NEWS2, AUDIT69 A67-62) the virtual ascendancy's allocation
    (builder/preview/shadow.py), else facts' passives with ascendancy 'Assassin' (a 1.0 PoB tree); a choice node's option
    by its name."""
    from builder.preview import shadow

    virtual = shadow.nodes_of(build, ASSASSIN)
    if virtual is not None:
        return virtual
    try:
        passives = build.call("facts", fields=[]).get("passives") or []
    except Exception:  # (a stand-in build without the read: none)
        return frozenset()
    return frozenset(str(p.get("name")) for p in passives if p.get("ascendancy") == ASSASSIN)


def dark_fortune_regen(build: Any) -> float:
    """Darkness a second Dark Fortune regenerates (0 without it)."""
    return DARK_FORTUNE_REGEN if DARK_FORTUNE in allocated(build) else 0.0


def bloodstalker_use(build: Any) -> tuple[float, float, str] | None:
    """(AUDIT68 A67-56) (uses a second, seconds a use, how) of Bloodstalker as the build uses it: a pressed Spell, so it
    counts while First Blood is held on the virtual Assassin (A67-62: shadow.granted_buttons, its button on the cap) or
    as an enabled skill in a group (a 1.0 PoB), at its use rate (conditions.skill_use_rate: its cooldown with the
    build's Cooldown Recovery, PoB's); no row: its 9 s over the build's global Cooldown Recovery
    (infiltrator.recovery_ratio). None: not used."""
    from builder.preview import shadow
    from builder.preview.infiltrator import recovery_ratio
    from builder.search import conditions, models

    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    group = next((g for g in groups if any(x.get("name") == BLOODSTALKER and x.get("enabled", True)
                                           for x in g.get("gems") or [])), None)
    if group is None and BLOODSTALKER not in shadow.granted_buttons(build):  # (A67-62: used from First Blood)
        return None
    row = None if group is None else next((r for r in build.call("useRates", indices=[group["index"]])["rates"]
                                           if r.get("name") == BLOODSTALKER), None)
    if row:
        rate, how = conditions.skill_use_rate(row, models.press_choices(build))[:2]
    else:
        recovery, rec_how = recovery_ratio(build, groups)
        rate, how = recovery / BLOODSTALKER_COOLDOWN, f"its {BLOODSTALKER_COOLDOWN:g} s cooldown x {recovery:.2f} ({rec_how})"
    return rate, models.number((row or {}).get("castTime")) or BLOODSTALKER_CAST, how


DEATHS_DAGGER = "Death's Dagger"  # (BloodstalkerProjectilePlayer, the Bloodstalker gem's hidden second skill)


def deaths_dagger_rate(uses: float, kills: float) -> tuple[float, str]:
    """(FIXUP6, GEMR11's find) (Death's Daggers a second, how): the card's "Killing your Prey ... Triggers a bloodsoaked
    dagger", one Prey a Bloodstalker use, so at most one Dagger a use, and only when an enemy dies: min(the build's
    Bloodstalker uses a second, the enemies it kills a second: build.kills, the map packs' clear or the boss preset's
    adds). A lone boss: no kill before the fight ends, 0. LOW where kills come from a boss's adds: the Prey is a random
    nearby enemy and may be the boss itself (row: the boss chosen, 0)."""
    uses, kills = max(float(uses or 0.0), 0.0), max(float(kills or 0.0), 0.0)
    if uses <= 0:
        return 0.0, "Bloodstalker isn't used: no Prey, no Dagger"
    if kills <= 0:
        return 0.0, ("no enemy dies before the boss (a lone boss): the Prey is never killed mid-fight, so no Dagger "
                     "(the boss's own death ends the fight)")
    rate = min(uses, kills)
    return rate, (f"min(Bloodstalker {uses:.3f} uses/s, one Prey each; {kills:.3f} enemies killed/s) = {rate:.3f}/s, "
                  "each Prey taken as killed while marked (LOW; row: the Prey is the boss, 0)")


def deaths_dagger_entry(build: Any) -> list[dict]:
    """(FIXUP6; GEMR11's POE2T31088: a Bloodstalker group added ~790 to PoB's Full DPS, an OVERCOUNT on a lone boss) PoB
    scores Death's Dagger as a skill of its own at its own attack rate, with no Prey kill to trigger it. In each enabled
    Full DPS group holding it: PoB's useRates TotalDPS (x assumptions._child_left: a group whose Bloodstalker isn't used
    is cut whole elsewhere) is kept only at deaths_dagger_rate over PoB's own rate (its row's speed); the rest is an
    entry_cut (MECHB45's tally, capped at PoB's own SkillDPS rows). Nothing when no group holds it or PoB scores it 0."""
    from builder.search import models
    from builder.search.assumptions import _child_left

    pob, pob_rate = 0.0, 0.0
    groups = getattr(build, "groups", None)
    if not callable(groups):  # (a test's stand-in build without PoB's groups)
        return []
    for group in groups():
        if not group.get("enabled") or not group.get("fullDPS"):
            continue
        spots = [i for i, s in enumerate(group.get("skills") or (), start=1) if s.get("name") == DEATHS_DAGGER]
        if not spots:
            continue
        rows = build.call("useRates", indices=[group["index"]] * len(spots), actives=spots)["rates"] or []
        pob += sum(models.number(r.get("TotalDPS")) for r in rows) * _child_left(build, group)
        pob_rate = max([pob_rate, *(models.number(r.get("speed")) for r in rows)])
    if pob <= 0:
        return []
    entries = build.call("stats", fields=["SkillDPS"]).get("SkillDPS") or []
    pob = min(pob, sum(models.number(e.get("dps")) * models.entry_count(e.get("count")) for e in entries
                       if e.get("name") == DEATHS_DAGGER))
    if pob <= 0:
        return []
    use = bloodstalker_use(build)
    kills = models.number((getattr(build, "kills", None) or (0.0,))[0])
    rate, how = deaths_dagger_rate(use[0] if use else 0.0, kills)
    if rate <= 0:
        keep = 0.0
    elif pob_rate > 0:
        keep = min(rate / pob_rate, 1.0)
    else:  # (PoB gave no rate: its whole entry kept only while Daggers fire at all; LOW)
        keep, how = 1.0, how + "; PoB gave no rate for its entry: kept whole (LOW)"
    cut = pob * (1.0 - keep)
    note = {"label": f"{DEATHS_DAGGER} (Bloodstalker){ASTERISK}", "value": f"+{pob - cut:,.1f} DPS",
            "confidence": "LOW" if rate > 0 else "MEDIUM",
            "basis": (f"Triggered by killing your Prey (the card): {how}. PoB scores it as a skill of its own at "
                      f"{pob_rate:.3f}/s ({pob:,.1f} DPS in Full DPS): kept at {keep:.1%}"
                      + (f", {cut:,.1f} taken out" if cut > 0 else "") + f"{ASTERISK}")}
    if cut > 0:
        note["entry_cut"] = {DEATHS_DAGGER: cut}
    if rate > 0:
        note["play"] = (f"Press Bloodstalker among packs and kill the Prey: each kill fires a Death's Dagger (with it "
                        f"{rate:.3f}/s, without it 0){ASTERISK}")
    return [note]


def into_shadows_rate(build: Any, stats: dict) -> tuple[float, str, float]:
    """(R10 NEWS4, split out of stealth_entries) (Into The Shadows' Stealth entries a second, the boss cadence's how, the
    build's Cooldown Recovery): each landing boss Hit, at most once per its 8 s cooldown over the build's global Cooldown
    Recovery; 0 without Veil of Night / Elusive Shade."""
    from builder.preview import duplicity
    from builder.preview.infiltrator import recovery_ratio

    if not allocated(build) & {VEIL_OF_NIGHT, ELUSIVE_SHADE}:
        return 0.0, "", 1.0
    hits, _, hit_how = duplicity.boss_hit_rate(stats)
    try:
        groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    except Exception:
        groups = []
    recovery = recovery_ratio(build, groups)[0] if groups else 1.0
    return min(hits, recovery / INTO_THE_SHADOWS_COOLDOWN), hit_how, recovery


def stealth_entries(build: Any, stats: dict) -> tuple[float, list[str], list[str]]:
    """(Stealth entries a second from the Assassin's granted skills, how, play lines). Bloodstalker: as the build uses it
    (bloodstalker_use: pressed, its cooldown with the build's Cooldown Recovery; its casts charged in assassin_model).
    Into The Shadows: each landing boss Hit, at most once per its 8 s cooldown over the build's global Cooldown Recovery
    (duplicity.boss_hit_rate: the boss preset's cadence; into_shadows_rate). Each entry also makes a Shade."""
    have = allocated(build)
    rate, how, play = 0.0, [], []
    if FIRST_BLOOD in have:
        use = bloodstalker_use(build)
        if use is not None and use[0] > 0:
            rate += use[0]
            how.append(f"Bloodstalker {use[0]:.3f}/s ({use[2]})")
            play.append("press Bloodstalker on cooldown to enter Stealth")
    if have & {VEIL_OF_NIGHT, ELUSIVE_SHADE}:
        r, hit_how, recovery = into_shadows_rate(build, stats)
        rate += r
        how.append(f"Into The Shadows on the boss's landing Hits ({hit_how}), at most every "
                   f"{INTO_THE_SHADOWS_COOLDOWN / recovery:.2f} s ({INTO_THE_SHADOWS_COOLDOWN:g} s / {recovery:.2f} "
                   f"recovery): {r:.3f}/s")
        if r > 0:
            play.append("let the boss's Hits trigger Into The Shadows")
    return rate, how, play


def lethal_venom_factor(poison_dps: float, potential: float, limit: float, seconds: float) -> tuple[float, float]:
    """(the main's Poison DPS with Lethal Venom over PoB's, Necrotic Poisons on the boss). PoB's Poison DPS is one Poison's
    x min(stacks, limit), stacks = PoisonStackPotential x limit (models' reading, MECH116 / R60-12); Lethal Venom keeps
    min(stacks, 1) regular Poison, and each that expires (min(stacks, 1) / its duration a second) comes back Necrotic at
    50% for 16 s (the tree export 73854d1), any number at once: Necrotic Poisons on the boss = 0.5 x 16 x min(stacks,
    1) / duration, each taken
    as one regular Poison's DPS (its magnitude unchanged: MEDIUM-LOW). (AUDIT68 A67-57 (b): models.necrotic_poison_dps
    is the home for a Necrotic Poison from an UNSCALABLE hit (base magnitude and base duration); here the Necrotic is a
    scaled Poison re-inflicted with a fixed 16 s, so its DPS is PoB's own per-Poison DPS: a different input, the same
    'outside the limit' rule.)"""
    limit = max(limit, 1.0)
    stacks = max(potential, 0.0) * limit
    now = min(stacks, limit)
    if poison_dps <= 0 or now <= 0 or seconds <= 0:
        return 1.0, 0.0
    held = min(stacks, 1.0)
    necrotic = NECROTIC_CHANCE * NECROTIC_SECONDS * held / seconds
    return (held + necrotic) / now, necrotic


def lethal_venom_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) Lethal Venom on the main skill's Poison (lethal_venom_factor), as more DPS on the skill."""
    from builder.search import models

    label = f"Lethal Venom (Assassin){ASTERISK}"
    read = build.call("stats", fields=["PoisonDPS", "PoisonStackPotential", "PoisonStacksMax", "PoisonDuration",
                                       "TotalDPS"])
    poison = models.number(read.get("PoisonDPS"))
    limit = models.number(read.get("PoisonStacksMax")) or 1.0
    seconds = models.number(read.get("PoisonDuration"))
    factor, necrotic = lethal_venom_factor(poison, models.number(read.get("PoisonStackPotential")), limit, seconds)
    if poison <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"{main.name} inflicts no Poison: nothing for Lethal Venom (its 30% faster line PoB's)"
                              f"{ASTERISK}"}]
    total = models.number(read.get("TotalDPS")) + poison
    k = poison * (factor - 1) / total if total > 0 else 0.0
    return ([models.raw_mod("DPS", "MORE", 100 * k, main.name)],
            [{"label": label, "value": f"x{1 + k:.2f}", "confidence": "MEDIUM",
              "basis": (f"PoB's Poison {poison:.0f} DPS ({models.number(read.get('PoisonStackPotential')) * limit:.2f} "
                        f"Poisons' worth, limit {limit:g}): Lethal Venom holds ONE regular Poison on the boss (a new one "
                        f"can't be inflicted while it lasts), and {NECROTIC_CHANCE:.0%} of those expiring (every "
                        f"{seconds:.2f} s) come back Necrotic for {NECROTIC_SECONDS:g} s with no limit (GGG's tree "
                        f"export 73854d1; the screenshots said 20% / 20 s): {necrotic:.2f} Necrotic Poisons alongside: x{factor:.2f} of the "
                        f"Poison, x{1 + k:.2f} of the skill. The first Poison stays even if a stronger one comes (not "
                        f"modelled, small); the 30% faster line PoB's (RE-CHECK at 1.0){ASTERISK}")}])


def mark_use(build: Any, stats: dict) -> dict | None:
    """(Activations a second, the Mark's own cap a second, how, its PoB row or None) of Assassin's Mark as the build uses
    it, or None when it doesn't: (AUDIT69 A67-62) USED while Marked for Death is held on the virtual Assassin
    (shadow.granted_buttons: its button on the cap; no PoB group exists), or as an enabled skill in a group (a 1.0 PoB).
    Activations: the build's own Immobilise rate on the boss (models.immobilise_rate: the main skill's Freeze /
    Electrocute / Pin / Heavy Stun), at most one a Mark (its cooldown + use: a re-mark after each Consume)."""
    from builder.preview import shadow
    from builder.search import conditions, models

    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    group = next((g for g in groups if any(x.get("name") == ASSASSINS_MARK and x.get("enabled", True)
                                           for x in g.get("gems") or [])), None)
    if group is None and ASSASSINS_MARK not in shadow.granted_buttons(build):
        return None
    immob, how = models.immobilise_rate(stats, set(IMMOBILISE_EVENTS))
    row = None if group is None else next((r for r in build.call("useRates", indices=[group["index"]])["rates"]
                                           if r.get("name") == ASSASSINS_MARK), None)
    cap = (conditions.skill_use_rate(row, models.press_choices(build))[0] if row and models.number(row.get("cooldown"))
           else 1 / (MARK_COOLDOWN + MARK_USE))
    return {"acts": min(immob, cap) if cap > 0 else immob, "cap": cap, "how": how, "row": row}


def mark_cw_hits(build: Any, main: Any, stats: dict) -> list[tuple[str, float]]:
    """(AUDIT69 A67-64) Assassin's Mark's Critical Weakness as one more on-Hit source of the shared Critical Weakness
    model (assumptions' cw_hits -> models.critical_weakness_stacks), so it shares 1.0's 10-stack cap with every other
    source instead of being added beside them: (how, stacks applied a second) = 10 an Activation x 1.42 (its 42%
    increased Magnitude counted as stack-equivalents inside the cap: the LOWER reading; if Magnitude lifts each stack's
    effect past the cap, the Mark's share is up to x1.42 more: UNVERIFIED, said). [] when the build doesn't use it."""
    if main is None or MARKED_FOR_DEATH not in allocated(build):
        return []
    use = mark_use(build, stats)
    if use is None or use["acts"] <= 0:
        return []
    acts = use["acts"]
    return [(f"Assassin's Mark Activated {acts:.3f}/s (the build's Immobilises: {use['how']}; at most one a Mark, "
             f"{use['cap']:.2f}/s): 10 Critical Weakness each at 42% increased Magnitude, counted as x1.42 stack-"
             f"equivalents within the shared cap (the lower reading; MEDIUM-LOW)",
             MARK_STACKS * acts * (1 + MARK_MAGNITUDE))]


def assassins_mark_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) Assassin's Mark's presses (each charged to your time, the time ledger's) and a note; its Critical
    Weakness goes through the shared model with every other source (mark_cw_hits, AUDIT69 A67-64: one 10-stack cap,
    never a second application beside it)."""
    from builder.search import models

    label = f"Assassin's Mark (Assassin){ASTERISK}"
    use = mark_use(build, stats)
    if use is None:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": (f"Marked for Death is taken but the build doesn't use Assassin's Mark (a pressed Mark: "
                               f"not among its skills): 0. Row: used on a build that Immobilises{ASTERISK}")}]
    acts, row = use["acts"], use["row"]
    if acts <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": (f"the Mark Activates when the build Immobilises the boss, and {main.name} doesn't ("
                               f"{use['how'] or 'no Freeze, Electrocute, Pin or Heavy Stun read'}): 0 (not pressed: no "
                               f"time charged){ASTERISK}"),
                     "play": f"Pair Assassin's Mark with a skill that Freezes, Electrocutes, Pins or Heavy Stuns{ASTERISK}"}]
    presses = max(acts, 1 / MARK_SECONDS)  # (a re-mark after each Consume, or when the 4 s Mark lapses)
    share = min(1.0, presses * (models.number((row or {}).get("castTime")) or MARK_USE))
    mods = [{**models.raw_mod("DPS", "MORE", -100.0 * share, main.name),
             models.PLAYER_TIME_KEY: "Assassin's Mark presses"}]
    seconds, most = models.crit_weakness_rules()[:2]
    from builder.search import missing8  # (MISSING8 13: "Hits against Marked target cause 35% increased Immobilisation buildup")

    faster, marked = missing8.mark_buildup(missing8.granted_level(build, ASSASSINS_MARK), acts, MARK_COOLDOWN + MARK_USE)
    if faster > 0:
        mods.insert(0, models.raw_mod("EnemyImmobilisationBuildup", "INC", faster, main.name, tag="model-missing8-mark-buildup"))
    return mods, [{"label": label, "value": f"{acts:.3f} Activations/s", "confidence": "MEDIUM-LOW",
                   "basis": (f"Activated {acts:.3f}/s by the build's Immobilises ({use['how']}; at most one a Mark, "
                             f"{use['cap']:.2f}/s): 10 Critical Weakness each ({seconds:g} s), counted in the 'Critical "
                             f"Weakness on the boss' row with the build's other sources, {most:g} stacks at most in all "
                             f"(AUDIT69 A67-64); its {presses:.2f} presses a second take {share:.1%} of your time; Marked {marked:.0%} of the "
                             f"fight, so {faster:.0f}% increased Immobilisation buildup{ASTERISK}"),
                   "play": f"Mark the boss, then Immobilise it with {main.name}: re-mark after each Activation{ASTERISK}"}]


def soul_collector_note() -> dict:
    from builder.search import live_stats

    # (REL10, patch 1.0.1) two new milestones (150: 30% increased Damage; 450: 10% increased Movement Speed), Haunting moved
    # to 200 and Intimidate to 350, and "Your Killstreak milestones are now saved per-instance"
    new = "30% increased Damage (150), " if live_stats.since_1_0_1() else ""
    return {"label": f"Soul Collector's Killstreak (Assassin){ASTERISK}", "value": 0, "confidence": "MEDIUM",
            "basis": ("milestones last the area and come from the area's kills (Power): a pinnacle arena entered fresh "
                      f"has none: 0 (no source). Rows: a map boss after a full clear: every milestone: {new}+8% increased "
                      "Skill Speed (250), 5% increased Critical Hit chance a second up to 40% reset on each Critical Hit "
                      "(600), Culling Strike against the Unique with 100% increased threshold (1000); an arena with "
                      f"adds: what their Power reaches. A mapping build counts them for the part of an area killed after each{ASTERISK}"),
            "play": f"On a map boss, clear the map first: the Killstreak milestones carry into the fight{ASTERISK}"}


def assassin_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the build's Assassin nodes beyond the Ambush (stealth.ambush_model scores Dark Fortune and the
    Stealth entries)."""
    from builder.search import models

    if main is None:
        return [], []
    have = allocated(build)
    if not have:
        return [], []
    mods, notes = [], []
    if LETHAL_VENOM in have:
        mods, notes = lethal_venom_model(build, main, stats)
    if SOUL_COLLECTOR in have:
        from builder.search import missing11  # (MISSING11, U139: its milestones on a map)

        streak = missing11.killstreak_on_maps(build, main, stats)
        mods, notes = (mods + streak[0], notes + streak[1]) if streak else (mods, notes + [soul_collector_note()])
    if MARKED_FOR_DEATH in have:
        m, n = assassins_mark_model(build, main, stats)
        mods, notes = mods + m, notes + n
    if PROSPEROS_BLADE in have:
        worn = len(getattr(build, "coins", None) or [])  # (ITEMS25: the search's coins, builder/search/coins.py)
        notes.append({"label": f"Prospero's Coins (Assassin){ASTERISK}", "value": worn, "confidence": "MEDIUM",
                      "basis": (f"{worn} of 2 coins worn: the search picks each coin's modifier from the 1.0 coin "
                                "modifiers (Mods Domain 40) and scores it in PoB, with no budget cap only (a coin's "
                                "price is unknown); each coin's row in the play guide names its odds. Soul Contracts "
                                "(the node's other unlock): no effect of their own found: most likely the name of the "
                                "coin system itself (skycoach's 1.0 guide: 'identify and equip up to two Coins through "
                                "the Soul Contracts system'); the 1.0 tables, PoB's overlay and poe2db hold nothing "
                                "else under the name (ITEMS25, 17 Dec). UNVERIFIED in game: a GAP, not a zero"
                                + ASTERISK)})
    if FIRST_BLOOD in have:
        use = bloodstalker_use(build)
        if use is None:
            notes.append({"label": f"Bloodstalker (Assassin){ASTERISK}", "value": 0, "confidence": "MEDIUM",
                          "basis": (f"First Blood is taken but the build doesn't use Bloodstalker (a pressed Spell: not "
                                    f"among its skills): no Stealth from it. Row: used on cooldown{ASTERISK}")})
        elif use[0] * use[1] > 0:  # (A67-56: its casts charged to your time, the time ledger's)
            share = min(1.0, use[0] * use[1])
            mods = mods + [{**models.raw_mod("DPS", "MORE", -100.0 * share, main.name),
                            models.PLAYER_TIME_KEY: "Bloodstalker's casts"}]
            from builder.search import missing4  # (MISSING4: 15% of maximum Life a slain Prey)

            m4_rate, m4_how = deaths_dagger_rate(use[0], (getattr(build, "kills", None) or (0.0,))[0])
            m4_mods, m4_notes = missing4.prey_life(
                models.number(build.call("stats", fields=["Life"]).get("Life")), m4_rate, m4_how)
            mods, notes = mods + m4_mods, notes + m4_notes
        notes.append({"label": f"Death's Dagger (Bloodstalker){ASTERISK}", "value": 0, "confidence": "MEDIUM",
                      "basis": ("Triggered when your Prey is slain: with a lone boss the boss is the Prey, so nothing "
                                f"before the kill: 0. Its card at level 1 ({DEATHS_DAGGER_L1:.0%} Attack Damage; can't be "
                                "Evaded; always Chains from Deathmarked targets; 35% less while Dual Wielding; Hits "
                                "ignore Enemy Monster Physical Damage Reduction: GGG's tree export 73854d1 node 19530, "
                                "1.0 PREVIEW: subject to change; other levels unpublished) scores nothing here. "
                                f"Bloodstalker's Stealth and Shade are in the Ambush line{ASTERISK}")})
    if DARK_FORTUNE in have:  # (AUDIT68 A67-57 (a): Darkness and Rage fight for space: R103-1's Darkness popup)
        rage = models.number(build.call("stats", fields=["Rage"]).get("Rage"))
        if rage > 0:
            notes.append({"label": f"Dark Fortune vs Rage (Assassin){ASTERISK}", "value": 0, "confidence": "LOW",
                          "basis": (f"'Gaining Darkness while you have Rage will cause you to lose Rage if there isn't "
                                    f"space for both' (KeywordPopups Darkness): the {rage:.0f} Rage PoB holds is what is "
                                    f"left beside Dark Fortune's 3 Darkness a second (the Rage held row; the Ambush row "
                                    f"for the Darkness Rage takes){ASTERISK}"),
                          "play": f"Rage and Dark Fortune fight for one space: use one of them, or Ambush often{ASTERISK}"})
    if DARK_FORTUNE in have and not stealth_entries(build, stats)[0] and not _has_stealth(build):
        notes.append({"label": f"Dark Fortune (Assassin){ASTERISK}", "value": 0, "confidence": "MEDIUM",
                      "basis": ("3 Darkness a second, spent only by an Ambush (an Attack from Stealth), and the build "
                                "has no Stealth entry (Shroud, Duplicity, Bloodstalker, Into The Shadows): 0"
                                f"{ASTERISK}"),
                      "play": f"Take a Stealth entry (Bloodstalker, Shroud ...) so your Attacks Ambush{ASTERISK}"})
    return mods, notes


def _has_stealth(build: Any) -> bool:
    from builder.preview import duplicity, stealth

    try:
        groups = build.call("groups")["groups"]
    except Exception:
        return False
    return any(stealth._stealth_group(groups, n) is not None for n in (stealth.STEALTH_SKILL, duplicity.DUPLICITY))
