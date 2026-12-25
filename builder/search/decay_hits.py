"""(MECHR63) The hits that inflict Herald of Chayula's Decay, read ONCE for every reader of it.

THE USER's build (22 Dec 2026): with the 1.0 tree on (as the site runs) the passive Herald of the Dreamer's own reader
(preview/new_nodes.py) counted the MAIN skill's hits alone (0.31 a second: 76 Decay a second, 57 DPS), while the gem's
reader (assumptions.herald_of_chayula_gem) counted the build's other Attacks too (1,353.8 DPS) and stood down for the
passive. Same skill, same code: POE2T36922 (tree setting off) rests at 136,376.0, POE2T36914 (on) at 135,518.9. Now there
is one reader, attack_hits below; the gem's reader scores the explosions in both cases, the passive's gives the Decay to
Soul Extraction's reader.

What counts (the 1.0 skill's stat skill_grants_apply_X_decay_on_hit_with_non_herald_attacks, "Non-Herald Attack Hits
inflict N Decay"): every Hit of yours from an Attack that is no Herald.
- The main skill's hits (its Speed x hit chance x its share of the fight, x2 where it hits with both weapons:
  conditions.dual_wield_hits_per_use) and its Sand Disks' (build.sand_disks, a hit a disk, a round behind).
- Every other enabled group's Attack skills at the rates _skill_hits gives them (press choices, both weapons).
- Sandblast's Sand Disk: its ticks (one each 0.15 s while it is on you, mechr1.sandblast_disk_model's), not one hit a use.
- A triggered part of a skill (Volcanic Eruption, Living Bolt, Moonbeam ...): PoB gives it its trigger's own top rate,
  whatever its maker does. Held to (1) the rate its own model works out (child_rate: Moonbeam, Gale Force), else (2) the
  rate this tool set as its triggerRate (Chayula's Will), else (3) one a hit of the skill that makes it. (3) is the lower
  reading for a part that hits more than once. A maker that never hits by itself (a buff) and has no model: PoB's rate,
  as before, said in the row.
- (MISSING10 U152) The Echoes of a Strike (ancestral spirits, Shades, afterimages): their hits are yours (KeywordPopups Echo:
  "Any damage dealt is dealt by you, not the clone"), and the Decay a hit is flat, so each counts whole.
- Living Lightning's Living Bolts are Attacks only where the supported skill is one ("the Matching one": the 1.0 text).
- (MISSING10 U152) What a stance or a Frenzy Charge adds to a use, on the main or beside it: blood waves and shockwaves (one hit
  each), Sand Disks (their path's hits), Worldcutter's storm: missing10.added_hits.
Not read (named, UNDERCOUNTS): a held channel beside the main counts the hits of the time its presses pay, no more.
Switch: POE2_DECAY_HITS_ONE_READER=0 (the triggered parts at PoB's rates and one Sandblast hit a use, as before).
"""

from __future__ import annotations

import os
from typing import Any, NamedTuple

ONE_READER = os.environ.get("POE2_DECAY_HITS_ONE_READER", "1") != "0"
LIVING_BOLT = "Living Bolt"


class Hits(NamedTuple):
    main: float  # the main skill's non-Herald Attack hits a second on the boss (0: no Attack, or a Herald)
    herald_main: bool
    side: list[tuple[str, float]]  # [(what, hits a second)] of everything else that inflicts it


def publish(build: Any, name: str, rate: float) -> None:
    """A model's own rate for a triggered Attack it scores outside PoB (hits a second), for child_rate; a round behind."""
    try:
        build.__dict__.setdefault("child_rates", {})[name] = max(float(rate or 0.0), 0.0)
    except (AttributeError, TypeError):  # (a stand-in build with no attributes)
        pass


def _maker(group: dict, position: int) -> int | None:
    """The position of the skill that makes the triggered part at `position`: the group's first skill that is one of its
    own enabled, non-support gems; None when `position` is such a gem itself or no gem is known."""
    gems = {g.get("name") for g in group.get("gems") or [] if not g.get("support") and g.get("enabled", True)}
    skills = group.get("skills") or []
    if not gems or not 0 < position <= len(skills) or skills[position - 1].get("name") in gems:
        return None
    return next((i for i, s in enumerate(skills, start=1) if s.get("name") in gems), None)


def child_rate(build: Any, group: dict, position: int, got: float, press: dict) -> tuple[float, str]:
    """(hits a second, how) of the skill at `position`: `got` (what _skill_hits read), held for a triggered part as the
    module's note says. Any other skill: `got`, unchanged."""
    from builder.search import assumptions, models

    skills = group.get("skills") or []
    name = skills[position - 1].get("name")
    maker = _maker(group, position)
    if maker is None:
        return got, ""
    own = getattr(build, "child_rates", None) or {}
    if name in own:
        return min(got, own[name]), "its own model's rate"
    if name in (getattr(build, "trigger_rated", None) or ()):
        return got, ""
    made, row = assumptions._skill_hits(build, group, maker, press)
    if made <= 0 and max(models.number(row.get("TotalDPS")), models.number(row.get("AverageHit"))) <= 0:
        return got, "PoB's trigger rate: its maker never hits and no model reads it"
    return min(got, made), f"at most one a hit of {skills[maker - 1].get('name')}"


def sandblast_ticks(build: Any, group: dict, position: int, press: dict) -> float | None:
    """Sandblast's Sand Disk's hits a second on the boss from the group's uses (sandblast_disk_model's: 1 / 0.15 s while
    it is up, both weapons a tick while dual wielding), x hit chance; None where the skill holds no such set."""
    from builder.search import assumptions, mechr1, models

    skill = (group.get("skills") or [])[position - 1]
    at = next((i for i, label in enumerate(skill.get("statSets") or [], 1) if label == "Sand Disk"), None)
    if skill.get("name") != mechr1.SANDBLAST or at is None:
        return None
    uses, _row = assumptions._skill_hits(build, group, position, press, per_hit=False)
    row = next(iter(build.call("useRates", indices=[group["index"]], actives=[position], statSets=[at])["rates"]), None) or {}
    chance = models.hit_fraction(_row)
    pressed, lasts, _ = mechr1.sandblast_held(build, uses / chance if chance > 0 else 0.0,  # (MECHR64: its Glory's uses)
                                              models.number(row.get("duration")) or mechr1.SANDBLAST_SECONDS)
    return min(1.0, pressed * lasts) / mechr1.DISK_HIT_S * mechr1.disk_hits(row) * chance


def attack_hits(build: Any, main: Any, skip: tuple = ()) -> Hits:
    """The non-Herald Attack hits a second on the boss, each counted once (the module's note). `skip`: group indices left
    out (the Herald's own)."""
    from builder.search import assumptions, conditions, missing10, models

    ctx = getattr(build, "ctx", None)
    gems_of = (getattr(ctx, "all_gems", None) or {}) | (getattr(ctx, "gems", None) or {})
    name = str(getattr(main, "name", "") or "")
    herald_main = "Herald" in ((gems_of.get(name) or {}).get("skillTypes") or ()) or "herald" in name.lower()
    hits = 0.0
    if getattr(main, "attack", False):
        got = build.call("stats", fields=["Speed", "HitChance", *(["DualWieldDoubleHits"] if ONE_READER else [])])
        hits = models.number(got.get("Speed")) * models.spread_hits(got) * models.hit_fraction(got) * assumptions.main_time_share(build, main)
        if ONE_READER:
            hits *= models.number(conditions.dual_wield_hits_per_use(got, None, name)) or 1.0
        hits *= 1 + missing10.main_echo(build, name)
        own = models.number(got.get("Speed")) * models.hit_fraction(got) * assumptions.main_time_share(build, main)
    side: list[tuple[str, float]] = []
    if not assumptions.HERALD_SIDE_HITS:
        return Hits(hits, herald_main, side)
    disks = tuple(getattr(build, "sand_disks", None) or ()) + (0.0, 0.0, "", None)
    # (MECHR66, an OVERCOUNT, x2 of a main Sandblast's Decay) its disk's hits are in `hits` already where the bridge spreads a
    # use's hits over the disk's life (models.SPREAD_HITS, MECHR65): the disk's own row is for a main whose disks it doesn't
    if (ONE_READER and hits > 0 and not herald_main and models.number(disks[0]) > 0 and disks[3] == name
            and models.spread_hits(got) <= 1.0):
        # (MISSING10, an UNDERCOUNT) its rate is at the main's share of the fight already (it was cut by it once more)
        side.append((f"{name}'s Sand Disks", models.number(disks[0]) * models.hit_fraction(got)))
    main_index = (build.main_group() or {}).get("index")
    if ONE_READER and hits > 0 and (added := missing10.added_hits(build, main_index, name, own)) > 0:
        side.append((f"{name}'s waves, storms and Frenzy disks", added))
    press = getattr(getattr(build, "objective", None), "press_scales", None) or {}
    live: dict[tuple, list[bool]] = {}  # (PoB's Attack flag of each copy of a name in a group, in order)
    if assumptions.HERALD_LIVE_ATTACK:
        for s in build.call("activeSkills").get("skills") or []:
            if not s.get("disabled"):
                live.setdefault((s.get("group"), s.get("name")), []).append(bool(s.get("attack")))
    for g in build.groups():
        if not g.get("enabled", True) or g["index"] in skip:
            continue
        for position, active in enumerate(g.get("skills") or [], start=1):
            what = active.get("name")
            if g["index"] == main_index and (not ONE_READER or what == name or _maker(g, position) is None):
                continue  # (the main skill itself is `hits`; its triggered parts are read here)
            types = set(assumptions.skill_types_of(ctx, what) or ()) if ctx is not None else set()
            if not types and any(live.get((g["index"], what)) or ()):
                types = {"Attack"}
            if (not what or what == models.HERALD_OF_CHAYULA or "Attack" not in types or "Herald" in types
                    or "Herald" in ((gems_of.get(what) or {}).get("skillTypes") or ())):
                continue
            if ONE_READER and what == LIVING_BOLT and not _maker_attacks(build, g, position, live, ctx):
                continue
            got, _row = assumptions._skill_hits(build, g, position, press)
            if ONE_READER and got > 0:
                ticks = sandblast_ticks(build, g, position, press)
                got = max(got, ticks) if ticks is not None else child_rate(build, g, position, got, press)[0]
            hands = conditions.both_hands_hits(_row, what)
            added = missing10.added_hits(build, g["index"], what, got / hands, side=True) if ONE_READER else 0.0
            got = got * (1 + missing10.echo_a_use(build, g["index"], what)) + added
            if got > 0:
                side.append((f"{what} (group {g['index']})", got))
    return Hits(hits, herald_main, side)


def _maker_attacks(build: Any, group: dict, position: int, live: dict, ctx: Any) -> bool:
    """A Living Bolt here is an Attack's: the skill it supports is an Attack, and this copy is the Attack Bolt (PoB lists
    one copy of each kind; True where nothing says otherwise)."""
    from builder.search import assumptions

    skills = group.get("skills") or []
    maker = _maker(group, position)
    if maker is not None:
        name = skills[maker - 1].get("name")
        flags = live.get((group["index"], name))
        types = set(assumptions.skill_types_of(ctx, name) or ()) if ctx is not None else set()
        if (flags is not None and not any(flags)) or (types and "Attack" not in types):
            return False
    copies = live.get((group["index"], LIVING_BOLT)) or []
    at = sum(1 for s in skills[:position - 1] if s.get("name") == LIVING_BOLT)
    return copies[at] if at < len(copies) else True
