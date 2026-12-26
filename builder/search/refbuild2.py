"""(REFBUILD2 row 1, REFBUILD1's row c; an UNDERCOUNT / OVERCOUNT of Tear Through Reality's Ready Stance use)

Tear Through Reality (the 1.0 skill Benevolence grants; data/pob-data-1_0/game-27491293 other.lua
TearThroughRealityPlayer) has two stat sets:
- "Dash": a hit, 100% Physical converted to Chaos, gains 100% of damage as Fire;
- "Tear": "Can be used in Ready Stance to slash a tear in reality, causing chaotic flames to wash out over nearby enemies
  until the tear closes" (the skill's description); base_skill_effect_duration 7000; display_fake_attack_hit_ignite,
  whose text is "Does not Hit, but Ignites targets as though Hitting them" (skill_stat_descriptions.csd 39307, game
  27491293). Second source: poe2db's Tear Through Reality page (read 19 Dec 2026) carries the same two sets and lines.

PoB scores TTR on one chosen set at every use. On "Dash" it never counts the Tear. On "Tear" it counts a hit that the
game says doesn't happen (SkillStatMap maps the stat to EnemyIgniteChance 100 only): on a private build, real PoB
probe POE2T35210, the Tear set reads a TotalDPS as large as the Dash's that isn't dealt. So:
- a Ready Stance use of TTR performs the Tear instead of the Dash (the description's reading; whether it ALSO dashes is
  UNVERIFIED: the Tear set keeps base_melee_dash_range, which may be a leftover; the lower reading, no Dash, is taken);
- its damage is the Ignite only (PoB's Tear set IgniteDPS), at 100% Ignite chance (PoB's IgniteChancePerHit 100);
- Ignite doesn't stack (PoB's IgniteStacksMax 1): the boss burns from the strongest Ignite on it. Each set's Ignite is
  an instance (IgniteDPS / min(1, IgniteStackPotential)) up for a share of the fight. The two shares are taken
  independently, and the stronger instance counts first: I_hi x u_hi + I_lo x u_lo x (1 - u_hi);
- the uptime of each: PoB's own count (IgniteStackPotential: chance x duration x uses) at the uses that set gets, the
  Dash's raised by the tool's stacked-Flammability scale where that applies (conditions.flammability_ignite_scale, the
  main skill's only). That scale goes on as more Ignite MAGNITUDE on the main skill (models.flammability_mods), so it
  also inflates both sets' IgniteDPS in setRates; it is divided out of the instances here (counted once, as uptime);
- how often the open tear re-Ignites over its 7 s is UNVERIFIED (the page says only "until the tear closes"). The
  lower reading is taken: one Ignite a tear, lasting PoB's IgniteDuration. The higher reading (Ignited for the whole tear
  + one Ignite duration) is in the note.

The Readied share of TTR's uses comes from the build's own Ready Stance entries (r10_models10.READY_ENTERS: Gladiator's
Prowess's hold, Bloodied Blade, Sand Scour), one entry a use, as r10_models10.readied_share reads for a main skill: for
a TTR main, readied_share's r; for a side TTR, the entries left after the main's Readied uses and the side stance-set
groups' takes (mechr1.take_stance_share), over its granted uses. No entry: 0, and every use is a Dash (said).
"""

from __future__ import annotations

TTR = "Tear Through Reality"
DASH, TEAR = "Dash", "Tear"
ENTRY = "model-refbuild2-ttr-tear"


def _num(x) -> float:
    try:
        return float(x or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _instance(dps: float, potential: float, lift: float = 1.0) -> float:
    """One Ignite's DPS from PoB's IgniteDPS (= instance x min(1, potential)), the tool's magnitude `lift` divided out."""
    cover = min(1.0, max(potential, 0.0))
    if cover <= 0 or dps <= 0:
        return 0.0
    return dps / cover / max(lift, 1e-9)


def strongest(a: tuple[float, float], b: tuple[float, float]) -> float:
    """DPS of a non-stacking ailment from two sources (instance DPS, uptime), the stronger burning first."""
    (i_hi, u_hi), (i_lo, u_lo) = sorted((a, b), key=lambda x: x[0], reverse=True)
    u_hi, u_lo = min(max(u_hi, 0.0), 1.0), min(max(u_lo, 0.0), 1.0)
    return i_hi * u_hi + i_lo * u_lo * (1.0 - u_hi)


def tear_model(share: float, p: float, dash: dict, tear: dict, lift: float = 1.0,
               ignite_seconds: float = 0.0, how: str = "") -> tuple[float, dict | None]:
    """(added DPS against what is counted, note or None) for TTR's Readied uses performing the Tear (module doc).
    `share` the Readied share of its uses; `p` the share of its full rate the build counts (the main skill's share of
    the fight, or a side group's press scale); `dash` / `tear` its setRates rows (TotalDPS, IgniteDPS,
    IgniteStackPotential, Duration); `lift` the tool's Flammability scale on the main's Ignite (1 for a side group);
    `ignite_seconds` PoB's IgniteDuration (for the higher reading in the note only)."""
    s = min(max(_num(share), 0.0), 1.0)
    p = max(_num(p), 0.0)
    lift = max(_num(lift), 1e-9) if lift else 1.0
    hit = _num(dash.get("TotalDPS"))
    sp_d, sp_t = _num(dash.get("IgniteStackPotential")), _num(tear.get("IgniteStackPotential"))
    i_d = _instance(_num(dash.get("IgniteDPS")), sp_d, lift)
    i_t = _instance(_num(tear.get("IgniteDPS")), sp_t, lift)
    cover_d = min(1.0, sp_d) * lift  # the Dash's uptime at its full rate, the Flammability raise in
    old = i_d * min(1.0, cover_d * p)
    u_d = min(1.0, cover_d * p * (1.0 - s))
    u_t = min(1.0, sp_t * p * s)
    new = strongest((i_d, u_d), (i_t, u_t))
    lost = s * p * hit
    added = new - old - lost
    if p <= 0:
        return 0.0, None
    tear_s = _num(tear.get("Duration"))
    longer = ""
    if ignite_seconds > 0 and tear_s > 0 and s > 0:
        u_t2 = min(1.0, sp_t * p * s * (tear_s + ignite_seconds) / ignite_seconds)
        longer = (f"; if the open tear re-Ignites for its whole {tear_s:g} s (UNVERIFIED): the Tear's Ignite up "
                  f"{u_t2:.0%}, {strongest((i_d, u_d), (i_t, u_t2)) - old - lost:+,.0f} DPS")
    if s <= 0:
        value = "0 (no Ready Stance use of it)"
    else:
        value = f"{added:+,.0f} DPS ({s:.0%} of its uses Readied)"
    note = {
        "label": f"{TTR}: its Tear from Ready Stance*", "value": value, "confidence": "MEDIUM-LOW", "entry": ENTRY,
        "set_never": [TEAR],
        "basis": (f"{s:.0%} of its uses come from Ready Stance ({how or 'no Ready Stance entry'}); each such use "
                  f"slashes the Tear instead of dashing: the Dash's hit ({hit * p:,.0f} DPS counted) is lost on them "
                  f"({-lost:+,.0f}); the Tear doesn't Hit but Ignites as though Hitting (100% chance), so the Ignite "
                  f"is the stronger instance on the boss: the Dash's {i_d:,.0f} up {u_d:.0%}, the Tear's {i_t:,.0f} up "
                  f"{u_t:.0%} (PoB's own uptime counts; Ignite doesn't stack) = {new:,.0f} against {old:,.0f} counted"
                  f"{f' (the Flammability raise x{lift:.2f} read as the Dash Ignite uptime, not magnitude)' if abs(lift - 1) > 1e-3 else ''}"
                  f"{longer}. MEDIUM-LOW: whether a Readied use also dashes is UNVERIFIED (no Dash taken). The Tear set "
                  "is never the scored set (PoB would count its hit, which the game says never lands)"),
        "play": (f"Hold a Ready Stance skill (Gladiator's Prowess) before {TTR} to slash the Tear: with every use "
                 f"Readied the Tear's Ignite is up {min(1.0, sp_t * p):.0%}; without a Ready Stance entry every use "
                 "is a Dash")}
    return (added if s > 0 else 0.0), note


# --- Sandblast's Sand Disk: its Ignite and Bleed (REFBUILD2 row 2; REFBUILD1 row k named them an UNDERCOUNT) ----------
# mechr1.sandblast_disk_model counts the disk's HITS (every 0.15 s while it is up); each hit can also Ignite / Bleed the
# boss, which nothing counted (PoB scores its Sand Disk set once a use; the Full DPS "Best <ailment>" rows take one source).
# From PoB's own Sand Disk set row: the ailment's DPS at PoB's one hit a use (IgniteDPS / BleedDPS), its stack potential
# (chance x duration x uses / the stack cap) and its stack cap (IgniteStacksMax / BleedStacksMax). The disk's hits are k
# times PoB's uses (k = the disk's hits a second / PoB's Speed), so its potential is k times PoB's:
#   instance = DPS / min(potential x cap, cap); active = min(potential x k x cap, cap);
#   a cap of 1 (a non-stacking ailment: only the strongest burns / bleeds): the disk adds only where its instance beats the
#   build's own (the oil / Torchoak convention, models.oil_ignite_model: share x max(0, disk - own)), the own being the
#   larger of the main skill's ailment DPS and Full DPS's "Best <ailment> DPS" row at its press scale (the lower reading:
#   the disk never fills the own ailment's gaps);
#   a cap above 1 (stacking; FIXUP13, AUDIT106 A67-500, an OVERCOUNT: the shared cap was not read): the cap is shared
#   with the build's own stacks, filled strongest first (as the cap-1 branch takes the strongest): the own stacks are the
#   main's (PoB's <ailment>StackPotential x <ailment>StacksMax, at most the cap) at an instance of the own DPS / them; an
#   own DPS with no stack count (the Best row from another source) is taken as filling the cap (the lower reading,
#   named). So a disk weaker than the own stacks adds only in the cap the own leave free (cap - own stacks); a stronger
#   one displaces the weaker own stacks, its gain net of them.
# LOW-MEDIUM, as the hits: the boss within the disk all the time it is up.
DISK_AILMENTS = (("Ignite", "IgniteDPS", "IgniteStackPotential", "IgniteStacksMax"),
                 ("Bleed", "BleedDPS", "BleedStackPotential", "BleedStacksMax"))
DISK_AILMENT_ENTRY = "model-refbuild2-sand-disk-ailments"


def _shared_cap_add(inst: float, active: float, cap: float, mine: float, mine_n: float | None) -> tuple[float, str]:
    """(FIXUP13, A67-500) (added DPS, how) of `active` disk stacks at `inst` each beside the build's own `mine` DPS in
    `mine_n` stacks under one shared `cap`, filled strongest first; `mine_n` None with `mine` > 0: the own fill the cap."""
    if mine <= 0:
        return min(active, cap) * inst, "the build holds none of its own"
    known = mine_n is not None and mine_n > 0
    n = min(_num(mine_n), cap) if known else cap
    each = mine / n
    if inst > each:
        d = min(active, cap)
        m = min(n, cap - d)
    else:
        m = n
        d = min(active, cap - m)
    add = d * inst + m * each - mine
    whence = "PoB's stack potential" if known else "no stack count: taken as filling the cap, the lower reading"
    how = (f"the cap shared with the build's own {n:.1f} stacks x {each:,.0f} ({whence}), strongest first: {d:.1f} of "
           "the disk's count")
    return add, how


def disk_ailment_model(row: dict, hits: float, own: dict[str, float],
                       own_stacks: dict[str, float | None] | None = None,
                       windows: dict[str, float] | None = None, both: float = 1.0) -> tuple[float, dict | None]:
    """(added DPS, note or None): the Sand Disk's Ignite / Bleed at `hits` disk hits a second on the boss; `row` PoB's
    Sand Disk set row (setRates: Speed and the DISK_AILMENTS fields); `own` {ailment: the build's own counted DPS};
    `own_stacks` {ailment: the stacks that own DPS holds (None / missing: not known, taken as filling the cap)};
    `windows` (MECHR65, an OVERCOUNT where the disk isn't up all fight) {ailment: the most of the fight it can be on the
    boss, uses x (the disk's life + its duration)}: `hits` are the fight's mean, but they come only while the disk is up.
    `both` (MECHR67): 2 where PoB doubles the disk's hit itself (both weapons, 1.0.1): `row`'s stack potential holds that
    already (CalcOffence 5254: x DpsMultiplier), so `hits` are its ticks and the note names `both` hits each."""
    speed = _num(row.get("Speed"))
    h = max(_num(hits), 0.0)
    if speed <= 0 or h <= 0:
        return 0.0, None
    k = h / speed
    total, parts = 0.0, []
    for name, dps_f, pot_f, cap_f in DISK_AILMENTS:
        dps, pot = _num(row.get(dps_f)), _num(row.get(pot_f))
        cap = max(_num(row.get(cap_f)) or 1.0, 1.0)
        if dps <= 0 or pot <= 0:
            continue
        inst = dps / min(pot * cap, cap)
        window = min(max(_num((windows or {}).get(name, 1.0)), 0.0), 1.0)
        active = min(pot * k * cap, cap * window)
        if cap <= 1.0:
            mine = _num(own.get(name))
            add = active * max(0.0, inst - mine)
            parts.append(f"{name}: {inst:,.0f} an instance, up {active:.0%}; only the strongest counts, so "
                         f"{add:+,.0f} over the build's own {mine:,.0f}")
        else:
            add, how = _shared_cap_add(inst, active, cap, _num(own.get(name)), (own_stacks or {}).get(name))
            parts.append(f"{name}: {active:.1f} of {cap:g} stacks x {inst:,.0f}; {how} = {add:+,.0f}")
        if window < 1.0 and active >= cap * window * (1 - 1e-9):
            parts[-1] += f" (held to {window:.0%} of the fight: the disk's life and one {name} after it)"
        total += add
    if not parts:
        return 0.0, None
    return total, {
        "label": "Sandblast: its Sand Disk's Ignite / Bleed*", "value": f"{total:+,.1f} DPS", "confidence": "LOW-MEDIUM",
        "entry": DISK_AILMENT_ENTRY,
        "basis": (f"the disk hits {h * both:.2f} times a second on the boss ({k:.1f}x PoB's {speed:.3f} uses/s, each scored as "
                  + (f"the {both:g} hits of both weapons" if both > 1 else "one hit")
                  + f"), so its ailments' stack potential is {k:.1f}x PoB's: " + "; ".join(parts)
                  + ". LOW-MEDIUM: the boss within the disk all the time it is up; a non-stacking ailment never fills "
                  "the build's own gaps here (the lower reading)"),
        "play": "Keep the Sand Disk up at the boss: its hits Ignite / Bleed too"}
