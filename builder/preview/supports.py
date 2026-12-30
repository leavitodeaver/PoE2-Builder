"""The 1.0 preview support gems' effects (PREVIEW4; every number '1.0 preview, subject to change'). Which skills each
supports is its gems.json row (requireSkillTypes / excludeSkillTypes, read from its own "Supports ..." text, the 0.5.5
supports with the same wording as the pattern); what it does to the build is here.

poe2db pages read 24 Nov 2026 (numbers exact, text near-verbatim; scratch notes in the PREVIEW4 report):
- Overchannel: "Supports Channelling Skills." "Gain Overchannel after Channelling Supported Skills for 1.5 seconds";
  "Overchannel grants Skills 15% more damage"; a non-Channelling Skill used right after you finish Channelling is
  Empowered with the same bonus.
- Impaling Blade II / Rending Blade: "Supports Strikes you use yourself, causing a gigantic sword to periodically erupt
  from the earth on Hitting a target in front of you" (Impaling Blade II: "impaling them"); cooldown 5 s; Attack Damage
  343% / 143%; blade length 4 / 4.5 m.
- Volatile Shades: "Supports Skills which create Shades, causing them to Trigger an explosion on death"; Attack Damage
  125%, radius 1.6 m; "Modifiers to Shade Damage also apply to explosion Damage".
- Sandstorm: Sand Disks "Gain 40% of damage as extra Lightning" (and less Physical: no number shown).
- Galvanising Blades: Buried Blades grant 3% more melee weapon damage within 2 m, up to 5 Blades.
- Abundant Remnants I: "25% chance for Supported Skills to create an additional Remnant".
No flat rates (CLAUDE.md): the sword's rate is the main strike's own hits under its 5 s cooldown; the Shade explosions
are Shroud's own uses; Overchannel's Empower is the build's own channel uses.
Abundant Remnants I is counted by the existing Remnant models (its description's line), not here: NOTE_ONLY says so.
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK, gem_rows

OVERCHANNEL = "Overchannel"
OVERCHANNEL_SECONDS = 1.5
OVERCHANNEL_MORE = 15.0
SWORDS = {"Impaling Blade II": (343.0, True), "Rending Blade": (143.0, False)}  # (Attack Damage %, Impales)
SWORD_COOLDOWN = 5.0
# (R10 NEWD1; 1.0.0 line 1126 "New Support: Impaling Blade III."; poe2db 1.0, 8 Dec 2026, provisional: Cooldown 10 s, Attack
# Damage 256%, "Impales 5 times on Hit", blade 4.5 m)
SWORDS["Impaling Blade III"] = (256.0, True)
SWORD_COOLDOWNS = {"Impaling Blade III": 10.0}  # (the others: SWORD_COOLDOWN)
SWORD_IMPALES = {"Impaling Blade III": 5}  # (Impales a sword; the others 1)
VOLATILE = "Volatile Shades"
# (MECHR64, an OVERCOUNT: POE2T37152, Shroud with it ticked, 98.36 -> 141.74 DPS) PoB scores the hidden skill the support
# grants nonstop; the blasts counted here are the Shades', so its entry is 0 (preview.skills.HELPER_SKILLS).
SHADE_EXPLOSION = "Shade Explosion"
GALVANISING, GALVANISING_MORE, GALVANISING_MAX = "Galvanising Blades", 3.0, 5.0
# (R10 GEMR3) 1.0's two gems (game-27404403 sup_dex.lua SupportGalvanisingBladesPlayer / ...PlayerTwo, constant stats
# support_buried_blade_fountain_melee_weapon_damage_+%_final 3 / 4, buried_blade_damage_font_radius 20 = 2 m; "You and
# Allies deal N% more Melee damage with Melee Weapons per Supported Buried Blade within 2 metres, up to a maximum of 5
# Blades"). The reader below matched only the preview's one name, so under 1.0 neither counted (real PoB POE2T29486: no note,
# no change): {name: % more a Blade}.
GALVANISING_10 = {GALVANISING: GALVANISING_MORE, "Galvanising Blades I": 3.0, "Galvanising Blades II": 4.0}
BLADE_SECONDS, BLADE_LIMIT = 8.0, 10.0  # (Earthrend's Buried Blades)
VOLATILE_PCT = 125.0  # (the card's: used only when no gem level is read)
# (MECHR64, an UNDERCOUNT x1.96 at gem level 20) the blast grows with the supported skill's gem level: the 1.0 overlay's
# TriggeredVolatileShadesExplosionPlayer and ShroudPlayer baseMultipliers, levels 1-40 (game-27491293 act_int.lua /
# act_dex.lua): 245% against Shroud's 94% at 20. 125 / 94 set a level-10 blast against a level-20 Shroud.
VOLATILE_MULT = (0.6, 0.66, 0.73, 0.8, 0.87, 0.94, 1.02, 1.09, 1.16, 1.23, 1.31, 1.4, 1.49, 1.6, 1.71, 1.83, 1.97,
                 2.11, 2.27, 2.45, 2.64, 2.84, 3.06, 3.3, 3.55, 3.83, 4.13, 4.44, 4.79, 5.16, 5.56, 5.99, 6.45, 6.95,
                 7.48, 8.06, 8.69, 9.36, 10.08, 10.86)
SHROUD_MULT = (0.3, 0.33, 0.36, 0.4, 0.43, 0.46, 0.49, 0.52, 0.55, 0.57, 0.6, 0.63, 0.66, 0.7, 0.73, 0.77, 0.81, 0.85,
               0.89, 0.94, 0.98, 1.03, 1.08, 1.14, 1.19, 1.25, 1.32, 1.38, 1.45, 1.52, 1.6, 1.68, 1.76, 1.85, 1.95,
               2.04, 2.14, 2.25, 2.36, 2.48)
SHADOW_ASSAULT = "Shadow Assault"
SHADE_MAKERS = {"Shroud": 94.0}  # (the Shade makers whose Shades are modelled, by their own Attack Damage %)
NOTE_ONLY = {
    "Sandstorm": "30% of a Sand Disk's damage as extra Lightning: counted by PoB on every Sand Disk part of the skill it "
                 "supports (engine/data10_patch.lua), 0 on its other parts",
    "Abundant Remnants I": "its 25% chance of an additional Remnant is counted by the build's Remnant models from its "
                           "text (the bridge's sourceLines gives each enabled gem's description; assumptions."
                           "remnant_multiplier reads 'N% chance to create an additional Remnant'), on every Remnant the "
                           "build makes: an OVERCOUNT where Remnants also come from a skill it doesn't support (LOW)",
}
FIELDS = ["AverageHit", "MainHand.AverageHit", "Speed", "HitChance", "PhysicalHitAverage",
          "MainHand.PhysicalHitAverage", "LedgerImpaleChance", "LedgerImpaleEffect", "LedgerBaseMultiplier"]


def shade_blast(build: Any, group: dict) -> float:
    """(MECHR64) One Shade Explosion's damage by PoB's own row of the group's hidden skill (its gem level, its modifiers, the
    boss's mitigation, hit chance); 0 when PoB lists none (then the yardstick, volatile_pct)."""
    from builder.preview import skills as preview_skills

    try:
        return preview_skills._per_use(preview_skills._rows(build, group, SHADE_EXPLOSION))
    except Exception:  # noqa: BLE001  (a stand-in build)
        return 0.0


def volatile_pct(level: float) -> tuple[float, float, str]:
    """(the Shade blast's Attack Damage %, Shroud's own %, how) at the supported skill's gem level; none read: the cards'."""
    if not level or level <= 0:
        return VOLATILE_PCT, SHADE_MAKERS["Shroud"], "no gem level read"
    lvl = min(max(int(round(level)), 1), len(VOLATILE_MULT))
    return round(VOLATILE_MULT[lvl - 1] * 100, 2), round(SHROUD_MULT[lvl - 1] * 100, 2), f"gem level {lvl}, 1.0 baseMultipliers"


def _row(name: str) -> dict | None:
    return next((r for r in gem_rows() if r["name"] == name), None)


def overchannel_hold(name: str, types: set[str]) -> tuple[float | None, str]:
    """(seconds a release is held, why): a preview staged channel's own hold (held_stages at its payoff stage);
    a Perfect Timing channel: None (released at its timing window, not read here); any other channel: None meaning held
    on (a sustained channel kept up against the boss)."""
    from builder.preview.readings import payoff_stage

    if name == "Duplicity":  # (PREVIEW5: a bait released by the boss's next Hit)
        return 0.0, "a bait released by the boss's next Hit: how long it is held isn't published (UNVERIFIED)"
    row = _row(name)
    held = ((row or {}).get("model") or {}).get("held_stages")
    if held:
        stage = payoff_stage(held["maximum"], held["more_per_additional_pct"])
        return held["attack_time_ms"] / 1000 * stage, f"held to its payoff stage {stage} (readings.py)"
    if "PerfectTiming" in types:
        return 0.0, "released at its Perfect Timing window, whose time isn't read here (an UNDERCOUNT if it is past 1.5 s)"
    return None, "a channel kept up against the boss (LOW: the first 1.5 s of each channel are left out)"


def _number(value) -> float:
    from builder.search.models import number

    return number(value)


def support_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods on the main skill, notes, added DPS beside it) from the preview supports in the build's enabled groups."""
    from builder.search import conditions, models

    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    gems = build.ctx.gems
    mods: list[dict] = []
    notes: list[dict] = []
    added = 0.0
    main_group = next((g for g in groups for s in g.get("skills") or [] if s.get("name") == main.name), None)
    if main_group is None:
        main_group = next((g for g in groups for gem in g.get("gems") or [] if gem.get("name") == main.name), None)

    def supports(group: dict) -> set[str]:
        return {gem.get("name") for gem in group.get("gems") or [] if gem.get("enabled", True)}

    main_types = set((gems.get(main.name) or {}).get("skillTypes") or [])
    uses = _number(models.at_main_share(stats).get("Speed"))
    hits = 0.0 if _number(stats.get("LedgerNoHit")) else uses * min(_number(stats.get("HitChance")) or 100.0, 100.0) / 100

    # Overchannel on the main channel
    if main_group is not None and OVERCHANNEL in supports(main_group) and "Channel" in main_types:
        hold, why = overchannel_hold(main.name, main_types)
        if hold is not None and hold < OVERCHANNEL_SECONDS:
            notes.append({"label": f"Overchannel on {main.name}{ASTERISK}", "value": 0, "confidence": "LOW",
                          "basis": f"{main.name} is {why}: not channelled 1.5 s, so no Overchannel{ASTERISK}"})
        else:
            mods.append(models.line("1% more Damage", OVERCHANNEL_MORE, skill=main.name))
            notes.append({"label": f"Overchannel on {main.name}{ASTERISK}", "value": OVERCHANNEL_MORE,
                          "confidence": "LOW",
                          "basis": (f"15% more damage after 1.5 s of channelling (poe2db): {main.name} is {why}"
                                    + (f", {hold:g} s a release" if hold else "") + f". Row: 0 if released sooner{ASTERISK}"),
                          "play": f"Channel {main.name} for at least 1.5 s each time{ASTERISK}"})
    # Overchannel's Empower: a side channel with it, the main skill not a channel
    elif "Channel" not in main_types:
        side = [g for g in groups if g is not main_group and OVERCHANNEL in supports(g)]
        if side:
            rates = build.call("useRates", indices=[g["index"] for g in side])["rates"]
            for rate in rates:
                types = set((gems.get(rate.get("name")) or {}).get("skillTypes") or [])
                if "Channel" not in types:
                    continue
                hold, why = overchannel_hold(str(rate.get("name")), types)
                used, how, _ = conditions.skill_use_rate(rate, models.press_choices(build))
                if (hold is not None and hold < OVERCHANNEL_SECONDS) or used <= 0 or uses <= 0:
                    notes.append({"label": f"Overchannel's Empower from {rate.get('name')}{ASTERISK}", "value": 0,
                                  "confidence": "LOW",
                                  "basis": f"{rate.get('name')} isn't channelled 1.5 s at a rate the build sets "
                                           f"({how or why}): 0{ASTERISK}"})
                    continue
                share = min(1.0, used / uses)
                more = OVERCHANNEL_MORE * share
                mods.append(models.line("1% more Damage", more, skill=main.name))
                notes.append({"label": f"Overchannel's Empower from {rate.get('name')}{ASTERISK}", "value": round(more, 2),
                              "confidence": "LOW",
                              "basis": (f"each {rate.get('name')} channel of 1.5 s+ ({how}) Empowers the next "
                                        f"non-channelled skill with 15% more: {share:.0%} of {main.name}'s uses, "
                                        f"+{more:.1f}% on average (the 1.5 s hold's time is the side skill's use time "
                                        f"as scored, LOW){ASTERISK}"),
                              "play": f"Channel {rate.get('name')} for 1.5 s, then use {main.name} at once{ASTERISK}"})
                break

    # Impaling Blade II / Rending Blade on the main Strike (0.5 / preview only: under 1.0, r10_gemr1.impaling_blade reads
    # the three 1.0 gems from PoB's own sword rows, R10 GEMR6)
    from builder import rules10

    for sword, (pct, impales) in ({} if rules10.on() else SWORDS).items():
        if main_group is None or sword not in supports(main_group) or "MeleeSingleTarget" not in main_types:
            continue
        label = f"{sword}'s giant sword{ASTERISK}"
        cooldown = SWORD_COOLDOWNS.get(sword, SWORD_COOLDOWN)
        rate = min(1 / cooldown, hits)
        # (PREVIEW5: the yardstick is the main Strike's own damage effectiveness at its gem level, published by the
        # bridge (LedgerBaseMultiplier, CalcOffence's baseMultiplier), so a 0.5.5 Strike gets the sword too; a preview
        # row's shown damage_pct only if the bridge gave none)
        published = _number(stats.get("LedgerBaseMultiplier")) * 100
        own = published or ((_row(main.name) or {}).get("model") or {}).get("damage_pct")
        source = "its damage effectiveness at its gem level" if published else "its shown damage %"
        if not own or rate <= 0:
            why = ("the main skill's damage effectiveness (the sword's yardstick) wasn't published: 0, an UNDERCOUNT"
                   if not own else "no hits: 0")
            notes.append({"label": label, "value": 0, "confidence": "LOW", "basis": why + ASTERISK})
            continue
        ratio = pct / own
        hit = _number(stats.get("AverageHit") or stats.get("MainHand.AverageHit")) * ratio
        dps = rate * hit
        impale = 0.0
        if impales and _number(stats.get("LedgerImpaleChance")) <= 0:
            physical = _number(stats.get("PhysicalHitAverage") or stats.get("MainHand.PhysicalHitAverage")) * ratio
            impale = rate * models.IMPALE_STORED * physical * SWORD_IMPALES.get(sword, 1)  # (each Extracted by a later hit, LOW)
        added += dps + impale
        notes.append({"label": label, "value": f"{dps + impale:,.0f} DPS", "confidence": "LOW",
                      "basis": (f"one sword a {cooldown:g} s cooldown on hitting ({rate:.3f}/s: {main.name} hits "
                                f"{hits:.2f}/s), each {pct:g}% Attack Damage against {main.name}'s {own:g}% ({source}): x{ratio:.2f} its "
                                f"hit ({hit:,.0f}; LOW: the sword taken to get the same modifiers as {main.name}, the "
                                f"blade to reach the boss in front of you, the cooldown not sped up)"
                                + (f"; its Impale Extracted by {main.name}'s next hit, +{impale:,.0f} DPS" if impale else
                                   ("; its Impale not counted beside the skill's own (an UNDERCOUNT)" if impales else ""))
                                + ASTERISK),
                      "play": f"Keep hitting the boss with {main.name}: the sword comes every {cooldown:g} s{ASTERISK}"})

    # Volatile Shades: Shades that die explode
    for group in groups:
        if VOLATILE not in supports(group):
            continue
        if "Duplicity" in supports(group):  # (PREVIEW5: its Shade takes the boss's Hit: taken to die and explode)
            from builder.preview import duplicity as dup

            read = {**build.call("stats", fields=dup.FIELDS), **stats,
                    "_boss": getattr(getattr(build.ctx, "request", None), "boss", None)}
            baited, bait = dup.duplicity_rate(build, read)
            own = _number(stats.get("LedgerBaseMultiplier")) * 100
            attack = "Attack" in main_types and own > 0
            blast, _shroud, at = volatile_pct(dup.gem_level(build))
            hit = (_number(stats.get("AverageHit") or stats.get("MainHand.AverageHit")) * blast / own
                   if attack else 0.0)
            by = f"{blast:g}% ({at}) against {main.name}'s {own:g}% (the Shade taken to carry the main skill's modifiers, LOW)"
            pobs = shade_blast(build, group)
            if pobs > 0:
                hit, attack, by = pobs, True, "PoB's own Shade Explosion"
            dps = baited * hit
            added += dps
            notes.append({"label": f"Volatile Shades on Duplicity{ASTERISK}", "value": f"{dps:,.0f} DPS",
                          "confidence": "LOW",
                          "basis": (f"one Shade a Duplicity trigger ({baited:.3f}/s), taken to die to the Hit it takes "
                                    f"(327 Life) and explode, {by}, {hit:,.0f} a blast"
                                    + ("" if attack else f"; {main.name} isn't an Attack, so no yardstick: 0")
                                    + f". Row: 0 if the Shade survives the Hit{ASTERISK}"),
                          "play": f"Bait the boss's attacks with Duplicity: each Shade that dies explodes{ASTERISK}"})
            continue
        if any(s.get("name") in models.ILLUSIONS or s.get("id") in {i for i, _ in models.ILLUSIONS.values()}
               for s in group.get("skills") or []):
            continue  # (MISSING6, U155: Void / Shadow Illusion's own models count its blast: void_illusion_model, shades_on_packs)
        makers = [s for s in supports(group) if s in SHADE_MAKERS]
        if not makers and SHADOW_ASSAULT in supports(group):
            # (MECHR64; was 0) "the Final Strike creating a Shade" (its 1.0 description): one a third use, main or side
            from builder.preview import skills as preview_skills

            pobs = shade_blast(build, group)
            if group is main_group:
                made, how = uses / 3, f"{uses:.2f} uses a second"
            else:
                made, how = preview_skills._side_rate(build, preview_skills._rows(build, group, SHADOW_ASSAULT))
                made /= 3
            dps = made * pobs
            added += dps
            notes.append({"label": f"Volatile Shades on {SHADOW_ASSAULT}{ASTERISK}", "value": f"{dps:,.0f} DPS",
                          "confidence": "LOW",
                          "basis": (f"one Shade a Final Strike, every third use ({how}): {made:.3f}/s, exploding when it dies at "
                                    f"the end of its 6 s or when a newer one passes the limit (LOW: an expiring Shade taken to "
                                    f"die), PoB's own Shade Explosion {pobs:,.0f} a blast, within its 1.6 m of the boss (LOW). "
                                    f"Row: 0 if an expiring Shade doesn't explode{ASTERISK}"),
                          "play": f"Keep striking the boss with {SHADOW_ASSAULT}: its Shades explode beside it{ASTERISK}"})
            continue
        if not makers:
            notes.append({"label": f"Volatile Shades{ASTERISK}", "value": 0, "confidence": "LOW",
                          "basis": "how often its skill makes a Shade that dies isn't modelled: 0 (an UNDERCOUNT)" + ASTERISK})
            continue
        rate_row = next(iter(build.call("useRates", indices=[group["index"]])["rates"]), None)
        used, how, _ = (conditions.skill_use_rate(rate_row, models.press_choices(build)) if rate_row
                        else (0.0, "no rate read", True))
        row = rate_row or {}
        # (an attack's hit is kept per hand, so the row's AverageHit can be absent: then one use's damage, TotalDPS over
        # its uses a second, hit chance included)
        speed = _number(row.get("speed"))
        shroud_hit = _number(row.get("AverageHit")) or (_number(row.get("TotalDPS")) / speed if speed > 0 else 0.0)
        from builder.preview.duplicity import gem_level

        blast, own_pct, at = volatile_pct(gem_level(build, makers[0]))
        hit, by = shroud_hit * blast / own_pct, f"{blast:g}% against {makers[0]}'s {own_pct:g}% ({at})"
        pobs = shade_blast(build, group)
        if pobs > 0:
            hit, by = pobs, "PoB's own Shade Explosion"
        dps = used * hit
        added += dps
        notes.append({"label": f"Volatile Shades on {makers[0]}{ASTERISK}", "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                      "basis": (f"one Shade a {makers[0]} use ({how}), exploding when it dies at the end of its 6 s or "
                                f"when a newer one passes the limit (LOW: an expiring Shade taken to die), {by}: "
                                f"{hit:,.0f} a blast, within its 1.6 m of "
                                f"the boss (LOW). Row: 0 if an expiring Shade doesn't explode{ASTERISK}"),
                      "play": f"Use {makers[0]} next to the boss so its Shade's blast reaches it{ASTERISK}"})
    # Galvanising Blades: the Buried Blades its own group's skills make (R10 NEWD1: builder/preview/buried.py, every
    # maker: Earthrend, Rain of Steel, Blade Plunge), 3% more melee weapon damage each within 2 m, up to 5
    from builder.preview import buried

    galv_best = None  # (AUDIT99 NIT: Galvanising in two groups: only the best group's more counts, not their sum)
    for group in groups:
        names = supports(group)
        galv = next((n for n in GALVANISING_10 if n in names  # (R10 GEMR3: the 1.0 names I / II too)
                     and not (n == GALVANISING and rules10.on())), None)  # (U320: no gem of 1.0 has the preview's name)
        if galv is None:
            continue
        each = GALVANISING_10[galv]
        label = f"{galv}{ASTERISK}"
        supply = buried.blade_supply(build, main, stats, only=set(names))
        blades = min(supply.alive, GALVANISING_MAX)
        melee = "Melee" in main_types and "Attack" in main_types
        more = each * blades if melee else 0.0
        if more > 0 and (galv_best is None or more > galv_best[0]):
            galv_best = (more, models.line("1% more Damage", more, skill=main.name))
        notes.append({"label": label, "value": round(more, 2), "confidence": "LOW",
                      "basis": (f"its skills' Buried Blades: {supply.how()}; {supply.alive:.2f} alive on average (8 s "
                                f"each, Limit {supply.limit:g}), up to 5 counted, each {each:g}% more damage with Melee weapons, "
                                f"all taken within 2 m of you (LOW)"
                                + ("" if melee else f"; {main.name} isn't a melee weapon attack: 0") + ASTERISK),
                      "play": f"Fight standing on your Buried Blades (within 2 m){ASTERISK}"})
    if galv_best is not None:
        mods.append(galv_best[1])
    for name, why in NOTE_ONLY.items():
        if any(name in supports(g) for g in groups):
            notes.append({"label": f"{name}{ASTERISK}", "value": 0, "confidence": "LOW", "basis": why + ASTERISK})
    if added > 0:  # (the bridge's LedgerAddedDPS for what-ifs: fixed at this resolve, as Thorns', models.added_input)
        mods.append(models.added_input("PreviewSupports", added))
    return mods, notes, added
