"""Buried Blades and Sand Disks: how many the build makes, from its own skills (R10 NEWD1; the manager, 8 Dec: "BUILD the
Buried Blades model ... and, if a Duelist skill makes them, Sand Disks"; FOR GEMB1's Eroding Sands and Quench, and
Seething Metal, 1.0.0 line 72). No flat rates (CLAUDE.md): every Blade / Disk comes from a skill the build uses, at that
skill's own use rate; no maker in the build: 0.

Sources (poe2db 1.0 pages read 8 Dec 2026, provisional until the 11 Dec game files):
- Buried Blades (poe2db Blade Plunge's Buried Blade block: "blades 8 s, limit 10"):
  - Earthrend: its fissure ends in one Buried Blade a use (builder/preview/skills.py).
  - Rain of Steel: 18 swords a use, "each Triggering Buried Blade (+10 to its limit)"; its uses are Glory-gated by the
    build's Heavy Stuns (builder/preview/rain.py), never its bare attack speed.
  - Blade Plunge: 3 Blades a plunge (one a fissure). RESEARCH101 R101-52 (MEDIUM-LOW): releasing the channel explodes
    EVERY Buried Blade (its own and those already on the ground: Rain of Steel's, Earthrend's), each ONCE, used up; the
    8 s is an unexploded Blade's life. So with Blade Plunge in the build a Blade lives until the next release (half a
    channel on average), and plunge_combo_dps counts each other maker's Blade in reach exploding once (row: Blades
    survive and re-explode, an upper reading, not counted).
  Reach (R101-53, MEDIUM-LOW): Rain of Steel's 18 Blades spread evenly over its 9 x 3 m storm centred on the boss; only
  those within the reach (explosion radius 1.7 m, 2.3 m primed; 2 m of you for Galvanising Blades and Seething Metal,
  you taken to stand at the boss, LOW) + the boss preset's hit radius count (rain.in_storm: ~7-8 / ~10-11 of 18). The
  other makers' Blades are taken to land at the boss (LOW: the aimed fissure's end).
- Sand Disks: Sand Scour / Gladiator's Prowess 3 disks a use that Consumes a Frenzy Charge (MECHR4, the 1.0 text; was
  poe2db's "a use from Sand Stance"); the Sand Stance parts: Cyclone's
  Sand-Enhanced 1 disk every 0.33 s for the first 8 s of a channel; Blade Plunge's "every 0.15 s" not read as a count).
  R101-54 (MEDIUM-HIGH): Sand Stance is not timed: ONE Sand Scour that consumed a Frenzy Charge or Heavy Stunned, held,
  puts you in it, and the next skill is used from it. Uses from Sand Stance a second = min(the Sand Scour + payoff pair's
  rate, Frenzy Charges reaching Sand Scour + Heavy Stuns a second); no Frenzy and no Heavy Stun: 0.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from builder.preview import ASTERISK

BLADE_SECONDS, BLADE_LIMIT = 8.0, 10.0
EARTHREND, RAIN, PLUNGE = "Earthrend", "Rain of Steel", "Blade Plunge"
RAIN_BLADES, RAIN_LIMIT_BONUS = 15.0, 5.0  # (GEMR33: 1.0 RainOfSteelPlayer 15 swords, dummy_+_maximum_number_of_blade_pillars_allowed 5 = TriggeredBladePillarPlayerHighLimit's limit 15; was the preview's 18 / +10)
PLUNGE_BLADES = 3.0  # (the base only: plunge_fissures reads the build's count, MECHR40's plunge.fissures_a_plunge)
EXPLODE_REACH, PRIMED_REACH, NEAR_YOU = 1.7, 2.3, 2.0  # (m: Blade Plunge's explosion, primed; Galvanising's 2 m)
CYCLONE_SAND_S = 6.0  # (Cyclone's Sand-Enhanced part: the first 6 s of a channel, at most: MECHR1, the 1.0 data's
# cyclone_empower_duration_ms 6000 (export 27404403); was poe2db's 8 s, an OVERCOUNT of disks)
SAND_SCOUR, CYCLONE, PROWESS = "Sand Scour", "Cyclone", "Gladiator's Prowess"
SCOUR_DISKS = 3.0  # a use that Consumes a Frenzy Charge (MECHR4: the 1.0 text; was "a use, in Sand Stance")
CYCLONE_DISK_S = 0.33  # one disk every 0.33 s while Sand-Enhanced
SEETHING = "Seething Metal"
LIQUEFY_S, FLOATING_MAX = 2.0, 6.0
# (MECHR39, GEMR33's two unread 1.0 effects, UNDERS) SeethingMetalReservationPlayer (game-27491293 act_str.lua):
# "cooldown_recovery_modifiers_also_apply_to_repeat_interval" (the build's Cooldown Recovery on the skill shortens the 2 s
# base_cooldown_modifiable_repeat_interval_ms: PoB's CooldownRecovery multiplier, bridge activeSkills cooldownRecovery)
# and "sword_assault_surpassing_chance_%_to_generate_another_blade_per_additional_projectile" 50 ("Modifiers to the number
# of Projectiles instead grant 50% Surpassing chance to gain an additional Floating Sword": + 0.5 swords a liquefied Blade
# per extra projectile on the sword skill, PoB's ProjectileCount - 1; no extra Blade used). Its sword cap
# (maximum_sword_assault_projectiles) is level-scaled in 1.0, 9 at level 20 (FLOATING_MAX is the preview's 6); the model
# fires the swords as made, so the cap doesn't enter its DPS.
SURPASS_PER_PROJECTILE = 0.5


def seething_recovery(build: Any, group: dict) -> float:
    """(MECHR39) PoB's Cooldown Recovery multiplier on the group's Seething Metal (1.0 when it can't be read)."""
    from builder.search import models

    try:
        rows = build.call("activeSkills")["skills"]
    except Exception:  # (a stand-in build)
        return 1.0
    row = next((r for r in rows or () if r.get("name") == SEETHING and r.get("group") == group.get("index")), None)
    return max(models.number((row or {}).get("cooldownRecovery")) or 1.0, 0.0) or 1.0


def liquefied(build: Any, group: dict, blades: float) -> tuple[float, str]:
    """(MECHR39) (Buried Blades liquefied a second, how): one every 2 s / the skill's Cooldown Recovery, at most the
    build's Blades a second."""
    recovery = seething_recovery(build, group)
    every = LIQUEFY_S / recovery
    how = f"one Buried Blade every {every:.2f} s" + (f" (2 s / its x{recovery:.2f} Cooldown Recovery)"
                                                      if abs(recovery - 1.0) > 1e-9 else "")
    return min(1 / every, max(blades, 0.0)), how


@dataclass
class Supply:
    """Made a second, alive on average, the limit, and each maker's (name, made a second, how)."""

    rate: float = 0.0
    alive: float = 0.0
    limit: float = BLADE_LIMIT
    makers: list[tuple[str, float, str]] = field(default_factory=list)
    with_stance: float = 0.0  # (Sand Disks only: uses from Sand Stance a second)
    taken: str = ""  # (MECHR15, A67-402: the Blades Seething Metal liquefies, off every maker's rate)

    def how(self) -> str:
        made = "; ".join(f"{name} {rate:.2f}/s ({how})" for name, rate, how in self.makers) or "no maker in the build: 0"
        return made + (f"; {self.taken}" if self.taken else "")


def _uses(build: Any, main: Any, stats: dict, name: str) -> tuple[float, str, dict]:
    """(uses a second, how, PoB's useRates entry or {}) of a skill in the build: the main skill's own share, else its
    group's rate (conditions.skill_use_rate), else 0."""
    from builder.preview.duplicity import _group
    from builder.search import conditions, models

    if main is not None and main.name == name:
        return models.number(models.at_main_share(stats).get("Speed")), f"{name}'s own uses", {}
    if build is None:  # (no build to read its other skills from)
        return 0.0, "", {}
    group = _group(build, name)
    if group is None:
        return 0.0, "", {}
    rates = build.call("useRates", indices=[group["index"]])["rates"]
    row = next((r for r in rates if r.get("name") == name), rates[0] if rates else {})
    rate, how, _ = conditions.skill_use_rate(row, models.press_choices(build))
    return rate, how, row


def plunge_fissures(build: Any, main: Any = None) -> float:
    """(GEMR38, MECHR40 (2), an UNDERCOUNT: was a fixed 3) Blade Plunge's Blades a plunge, as plunge_model reads them:
    plunge.fissures_a_plunge over PoB's level stats (its count with quality: 4 at q20), its supports' additional
    Fissures and the build's chance lines; the main's group when it is the main, else its group; 3 unread."""
    from builder.preview import plunge
    from builder.preview.duplicity import _group
    from builder.search import models, r10_models10

    if build is None:
        return PLUNGE_BLADES
    try:
        rows = build.call("activeSkills", levelStats=[PLUNGE], supportStats=[models.FISSURE_EXTRA_STAT])["skills"]
        group = (getattr(main, "group", None) if main is not None and main.name == PLUNGE
                 else (_group(build, PLUNGE) or {}).get("index"))
        lines = r10_models10.build_lines(build)
    except Exception:  # (a stand-in build in pure tests: the base 3)
        return PLUNGE_BLADES
    got = next((x for x in rows if x.get("name") == PLUNGE and (group is None or x.get("group") == group)), None)
    if got is None:
        return PLUNGE_BLADES
    return plunge.fissures_a_plunge(got.get("levelStats"), got.get("supportStats"), lines)


def _rain_uses(build: Any, main: Any, stats: dict) -> tuple[float, str]:
    """Rain of Steel's Glory-gated uses a second (rain.py's reading, as the main skill or beside it)."""
    from builder.preview import rain
    from builder.search import bosses, models

    speed, how, row = _uses(build, main, stats, RAIN)
    if speed <= 0:
        return 0.0, how
    heavy, heavy_how = models.heavy_stun_rate(stats)
    power = models.power_of(stats)
    if main is not None and main.name == RAIN:
        on_boss = rain.swords_on_boss(bosses.hit_radius(stats)[0], rain.sword_count(stats))
        per_use = heavy / speed * on_boss * rain.GLORY_PER_POWER * power
        return (speed if per_use >= rain.GLORY_COST else 0.0), f"Glory-gated by its own Heavy Stuns ({heavy_how})"
    own = models.number(row.get("speed")) or speed
    return rain.gated_uses(heavy, power, own), f"Glory-gated by the build's Heavy Stuns ({heavy:.3f}/s: {heavy_how})"


def _rain_swords(build: Any, main: Any, stats: dict) -> float:
    """(GEMR33) Rain of Steel's swords a use, a Blade each: PoB's projectile count for it (the main skill's stats, else its
    group's useRates row); the 1.0 base 15 with no build to read."""
    from builder.preview import rain

    if main is not None and main.name == RAIN:
        return rain.sword_count(stats)
    if build is None:
        return rain.SWORDS
    from builder.preview.duplicity import _group

    group = _group(build, RAIN)
    if group is None:
        return rain.SWORDS
    rates = build.call("useRates", indices=[group["index"]])["rates"]
    return rain.sword_count(next((r for r in rates if r.get("name") == RAIN), rates[0] if rates else {}))


def _boss_radius(stats: dict) -> float:
    from builder.search import bosses

    return bosses.hit_radius(stats)[0]


def blade_supply(build: Any, main: Any, stats: dict, only: set[str] | None = None, reach: float = NEAR_YOU,
                 liquefy: bool = True) -> Supply:
    """The build's Buried Blades within `reach` of the boss (only: the makers to count, e.g. a support's own group;
    None: all). With Blade Plunge in the build, each lives until its next release (R101-52). liquefy: take off the
    Blades Seething Metal turns into swords (its own model reads the whole supply: False)."""
    from builder.preview import plunge, rain

    from builder.search import live_stats, r10_models10  # (R10 MODEL10: 1.0's '+N to Buried Blade Limit', on both limits)

    bonus = r10_models10.blade_limit_bonus(r10_models10.build_lines(build))
    out = Supply(limit=float(plunge.blade_limit()) + bonus)  # (REL10: 10; 12 from 1.0.1)
    plunge_uses, plunge_how, _ = _uses(build, main, stats, PLUNGE)
    fis = plunge_fissures(build, main) if plunge_uses > 0 else PLUNGE_BLADES  # (GEMR38, MECHR40 (2): was 3)
    n = plunge.best_channel(plunge_uses, plunge.blade_limit() + bonus, fis)[0] if plunge_uses > 0 else 0
    channel_s = n / plunge_uses if n else 0.0
    life = min(BLADE_SECONDS, channel_s / 2) if n else BLADE_SECONDS
    alive = 0.0
    if only is None or EARTHREND in only:
        uses, how, _ = _uses(build, main, stats, EARTHREND)
        if uses > 0:
            out.makers.append((EARTHREND, uses, f"one a use, {how}"))
            alive += uses * life
    if only is None or RAIN in only:
        uses, how = _rain_uses(build, main, stats)
        if uses > 0 or how:
            swords = _rain_swords(build, main, stats)
            near = rain.in_storm(_boss_radius(stats) + reach, swords)
            out.makers.append((RAIN, uses * near, f"{near:.1f} of {swords:g} a use within {reach:g} m of the boss at "
                                                    f"{uses:.3f} uses/s, {how}"))
            out.limit += live_stats.value("RainOfSteelPlayer", "dummy_+_maximum_number_of_blade_pillars_allowed",
                                          RAIN_LIMIT_BONUS)
            alive += uses * near * life
    if (only is None or PLUNGE in only) and n:
        made = min(plunge.blade_limit() + bonus, fis * n) / channel_s
        out.makers.append((PLUNGE, made, f"{fis:g} a plunge up to {plunge.blade_limit() + bonus}, {n} plunges a channel "
                                         f"({plunge_how}); every Blade explodes, used up, at the channel's end ({channel_s:.1f} s)"))
        alive += made * min(BLADE_SECONDS, channel_s / 2)
    out.rate = sum(rate for _, rate, _ in out.makers)
    out.alive = min(out.limit, alive)
    if liquefy and out.rate > 0:
        # (MECHR15, A67-402 AUDIT102 pass 406x; a small OVERCOUNT) Seething Metal liquefies a Buried Blade in your
        # Presence every 2 s into a floating sword (seething_model counts the swords), so that Blade is gone: every
        # other reader of the supply (the Blades in your Presence lines, Buried Blade supports, Blade Plunge's combo)
        # counted it too. The swords' share comes off every maker alike (which maker's Blade it takes: LOW).
        from builder.preview.duplicity import _group

        if build is not None and _group(build, SEETHING) is not None:
            full = out if only is None else blade_supply(build, main, stats, reach=reach, liquefy=False)
            swords = liquefied(build, _group(build, SEETHING), full.rate)[0]  # (MECHR39: its Cooldown Recovery)
            keep = max(0.0, 1 - swords / full.rate) if full.rate > 0 else 1.0
            out.makers = [(name, rate * keep, how) for name, rate, how in out.makers]
            out.rate *= keep
            out.alive *= keep
            out.taken = (f"Seething Metal liquefies {swords:.2f}/s of the {full.rate:.2f}/s into swords: "
                         f"x{keep:.2f} left")
    return out


def plunge_combo_dps(build: Any, main: Any, stats: dict, hit: float) -> tuple[float, str]:
    """(added DPS, how) of Blade Plunge's releases exploding the OTHER makers' Blades in reach, each once (R101-52 / -53):
    primed (2.3 m, 150% more in 1.0) when the channel lasts more than one plunge, else 1.7 m. `hit` is the plunge's own hit."""
    from builder.preview import plunge

    from builder.search import r10_models10  # (R10 MODEL10: the same channel as plunge_model's, at the build's limit)

    uses = models_number(stats)
    limit = plunge.blade_limit() + r10_models10.blade_limit_bonus(r10_models10.build_lines(build))
    n = plunge.best_channel(uses, limit, plunge_fissures(build, main))[0] if uses > 0 else 0  # (GEMR38: plunge_model's)
    if not n:
        return 0.0, ""
    primed = n > 1
    reach = PRIMED_REACH if primed else EXPLODE_REACH
    others = blade_supply(build, main, stats, only={EARTHREND, RAIN}, reach=reach)
    if others.rate <= 0:
        return 0.0, ""
    each = (max(0.0, hit) * plunge.explosion_ratio(getattr(main, "gem_level", None))  # (MECHR7: the 1.0 tables)
            * (plunge.PRIMED_MORE if primed else 1.0))
    return others.rate * each, (f"{others.rate:.2f} other Blades a second in its {reach:g} m reach explode once each "
                                f"({'primed' if primed else 'unprimed'}, {each:,.0f}): {others.how()}")


def models_number(stats: dict) -> float:
    from builder.search import models

    return models.number(models.at_main_share(stats).get("Speed"))


def sand_stance_rate(build: Any, main: Any, stats: dict) -> tuple[float, str]:
    """(uses from Sand Stance a second, how) (R101-54): min(Sand Scour's uses / 2, the pair Sand Scour + the payoff
    skill, Frenzy Charges reaching Sand Scour + Heavy Stuns a second (the main skill's: Sand Scour's own when it is the
    main)); no Sand Scour, or no Frenzy and no Heavy Stun: 0."""
    from builder.search import conditions, models

    uses, how, _ = _uses(build, main, stats, SAND_SCOUR)
    if uses <= 0:
        return 0.0, "no Sand Scour: 0"
    frenzy, frenzy_how = conditions.charges_reaching(build, "Frenzy", SAND_SCOUR) if build is not None else (0.0, "")
    heavy, heavy_how = models.heavy_stun_rate(stats) if main is not None and main.name == SAND_SCOUR else (0.0, "")
    rate = min(uses / 2, frenzy + heavy)
    return rate, (f"min(Sand Scour's {uses:.2f} uses/s / 2 (it and the payoff skill), Frenzy {frenzy:.3f}/s "
                  f"({frenzy_how or 'none'}) + Heavy Stuns {heavy:.3f}/s ({heavy_how or 'not the main skill'}))")


def disk_supply(build: Any, main: Any, stats: dict, only: set[str] | None = None) -> Supply:
    """The build's Sand Disks a second. (MECHR4, the manager 16 Dec 10:51: one headline, the 1.0 text) Sand Scour and
    Gladiator's Prowess fire theirs on a use that Consumes a Frenzy Charge, in or out of Sand Stance (1.0 ActiveSkills
    channelled_sand_scour: "Consumes a Frenzy Charge if possible to additionally fire Sand Disks"; gladiators_prowess:
    "Consumes a Frenzy Charge if possible to ... send out Sand Disks on use"; game 27404403): 3 x min(its uses, the
    Frenzy Charges reaching it) (mechr1.frenzy_disks). Was (poe2db 8 Dec): Sand Scour 3 a use FROM Sand Stance, which
    counted Heavy-Stun-only entries (no Frenzy Charge: no disk) and halved the Frenzy uses. The Sand Stance payoff
    (sand_stance_rate; with_stance holds that rate): Cyclone 1 / 0.33 s for the first 6 s of its channel (LOW)."""
    from builder.search import conditions as disk_conditions, mechr1 as disk_mechr1

    out = Supply(limit=0.0)
    stance, stance_how = sand_stance_rate(build, main, stats)
    out.with_stance = stance
    for name in (SAND_SCOUR, PROWESS):
        if only is not None and name not in only:
            continue
        uses = _uses(build, main, stats, name)[0]
        if uses <= 0:
            continue
        frenzy, frenzy_how = (disk_conditions.charges_reaching(build, "Frenzy", name) if build is not None
                              else (0.0, ""))
        from builder.search import missing6  # (U96: a 4th disk, their alternate quality)

        rate, _, how = disk_mechr1.frenzy_disks(name, uses, frenzy, frenzy_how or "none", missing6.more_disks(build, name))
        if rate > 0:
            out.makers.append((name, rate, how))
    payoffs = []
    if only is None or CYCLONE in only:
        if _uses(build, main, stats, CYCLONE)[0] > 0:
            payoffs.append((CYCLONE, CYCLONE_SAND_S / CYCLONE_DISK_S, "1 / 0.33 s for the first 6 s of a channel, LOW"))
    if stance > 0 and payoffs:
        name, disks, how = max(payoffs, key=lambda p: p[1])
        out.makers.append((name, stance * disks, f"{how}, {stance_how}"))
    from builder.preview import master_at_arms  # (the Master at Arms' Sand of the Dunes: a disk a Heavy Stun, no Stance)

    if (only is None or master_at_arms.DUNES in only) and master_at_arms.is_master(build) and (
            master_at_arms.allocation(build).get("formative") == master_at_arms.DUNES):
        from builder.search import models

        heavy, heavy_how = models.heavy_stun_rate(stats)
        if heavy > 0:
            out.makers.append((master_at_arms.DUNES, heavy, f"a disk a Heavy Stun ({heavy_how})"))
    out.rate = sum(rate for _, rate, _ in out.makers)
    return out


SEETHING_SWORD = "Floating Sword Projectile"  # (1.0: SeethingMetalProjectilePlayer, hidden)


def seething_sword_rate(build: Any, group: dict) -> tuple[float, float] | None:
    """(PoB's attacks a second, average hit) of Seething Metal's hidden sword skill in its group, or None where PoB has
    no such skill (0.5 data)."""
    got = _seething_sword_row(build, group)
    return None if got is None else got[:2]


def _seething_sword_row(build: Any, group: dict) -> tuple[float, float, float] | None:
    """(speed, average hit, extra projectiles: PoB's ProjectileCount - 1, MECHR39) of the hidden sword skill, or None."""
    from builder.search import models

    names = [s.get("name") for s in group.get("skills") or []]
    if SEETHING_SWORD not in names:
        return None
    rows = build.call("setRates", index=group["index"], active=names.index(SEETHING_SWORD) + 1).get("sets") or []
    row = rows[0] if rows else {}
    count = models.number(row.get("ProjectileCount"))
    return (models.number(row.get("Speed")), models.number(row.get("AverageDamage")),
            max(count - 1.0, 0.0) if count > 0 else 0.0)


def seething_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """Seething Metal (1.0.0 line 72; poe2db 8 Dec: 30 Spirit; liquefies a Buried Blade in your Presence every 2 s, up
    to 6 floating swords, fired by using a skill from Ready Stance). Its swords' damage isn't published (no Attack Damage
    on its page): 0 DPS, with the swords it would make from the build's own Blades shown."""
    from builder.preview.duplicity import _group

    group = _group(build, SEETHING) if main is not None else None
    if group is None:
        return [], [], 0.0
    blades = blade_supply(build, main, stats, liquefy=False)  # (its swords take from the whole supply)
    swords, every_how = liquefied(build, group, blades.rate)  # (MECHR39: its Cooldown Recovery)
    sword = _seething_sword_row(build, group)
    extra = sword[2] if sword is not None else 0.0
    taken = swords
    swords *= 1 + SURPASS_PER_PROJECTILE * extra  # (MECHR39: + 0.5 swords a Blade per extra projectile)
    every_how += (f"; x{1 + SURPASS_PER_PROJECTILE * extra:.2f} swords a Blade ({extra:g} extra projectiles x 50% "
                  f"Surpassing chance)" if extra > 0 else "")
    if sword is not None:
        # (MECHR15, the manager 17 Dec 02:56 item 1; an OVERCOUNT: real PoB POE2T31233, a bare Seething Metal skeleton
        # with no Buried Blade maker: Full DPS 2,651, all of it the hidden Floating Sword Projectile at its own attack
        # rate, while this note said 0) 1.0's data now gives the sword's hit (act_str SeethingMetalProjectilePlayer, hidden,
        # granted only by the gem), so the swords the build's Blades make are an added source (0 with no Blades) and PoB's own
        # entry goes to 0 (as Shadow Assault's Shade Dash, preview.skills.HELPER_SKILLS). Each fired sword taken to hit the boss once, and fired as made (a skill used from
        # Ready Stance each time: the play, LOW). Row: 0 (no skill used from Ready Stance).
        speed, hit = sword[:2]
        dps = swords * hit
        return [], [{"label": f"Seething Metal's floating swords{ASTERISK}", "value": f"{dps:,.0f} DPS",
                     "confidence": "LOW", "full_dps": {SEETHING_SWORD: 0.0},
                     "basis": (f"{swords:.2f} swords a second ({taken:.2f} Buried Blades liquefied a second: {every_how}; "
                               f"at most the build's {blades.rate:.2f} Blades a second: {blades.how()}), fired when a skill "
                               f"is used from Ready Stance, each {hit:,.0f} (PoB's {SEETHING_SWORD} hit, 1.0 data): "
                               f"{dps:,.0f} DPS, in place of PoB's own entry ({speed:.2f} a second, no Blade needed). "
                               f"Each sword taken to hit the boss once and fired as made (LOW). Row: no skill used from "
                               f"Ready Stance, 0{ASTERISK}"),
                     "play": f"Keep making Buried Blades near you, then use a skill from Ready Stance{ASTERISK}"}], dps
    return [], [{"label": f"Seething Metal's floating swords{ASTERISK}", "value": 0, "confidence": "LOW",
                 "basis": (f"{swords:.2f} swords a second (one Buried Blade liquefied every 2 s, at most the build's "
                           f"{blades.rate:.2f} Blades a second: {blades.how()}), up to 6 held, fired when a skill is "
                           f"used from Ready Stance. Their damage isn't published (poe2db 8 Dec 2026): 0 DPS until "
                           f"1.0's data (WAITS-1.0-DATA; the swords count takes its Cooldown Recovery, MECHR39"
                           f"){ASTERISK}"),
                 "play": f"Keep making Buried Blades near you, then use a skill from Ready Stance{ASTERISK}"}], 0.0
