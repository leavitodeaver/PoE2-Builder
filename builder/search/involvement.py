"""(SEARCH71; THE USER's ruling 9 Dec 2026 ~12:45, memory note named-main-involvement) A main skill the request NAMES
must be INVOLVED IN THE MAJORITY OF THE BUILD'S DAMAGE. THE USER: "it's fine if the main skill actually triggers other
skills to go off (cast on crit, doedre's undoing, molten shower, etc.). your example where tornado being triggered by cast
on dodge isn't acceptable, since it's the dodge that's the impetus. cast on minion death would be fine, as an example,
since the skeletal warrior dying is what triggers anything else. if a main skill is chosen, it needs to be at least
involved in the majority of the damage, even if it's just in a support interaction (priming a payoff skill, for example)".

Each damage source (a PoB Full DPS entry, or damage our models add outside PoB) gets a weight 0-1, the part of it the
named main is involved in, with the reason:
- the main's OWN damage (its entry, its minions' entries: PoB names a minion's damage by the summoning skill, Calcs.lua
  373-380; an ailment entry whose source is the main): 1;
- a skill in the MAIN'S OWN GROUP (a support's triggered skill: Doedre's Undoing, Living Lightning, Elemental Discharge, a
  skill the main's group grants), when that group is not a meta gem's group the main merely sits in: 1;
- a skill a META GEM triggers (models.META_GEMS' Energy kinds), by what fills its Energy:
  - from your own hits / casts (Cast on Critical "crit", Cast on Elemental Ailment / Elemental Invocation "ailment",
    Thundergod's Wrath / Fire Spell on Hit "melee hit", Spellslinger "cast", Reaper's Invocation "melee kill"): the
    main's part of the skills that can feed it (models.feeder_fits), weighted by their own Full DPS (a proxy for their
    share of the hits / crits / casts: LOW-MEDIUM, said in the row); 0 when the main can't feed that kind;
  - from your minions dying (Cast on Minion Death): the main's part of the build's Persistent minions by their limits
    (models.minion_deaths counts those; LOW-MEDIUM: the deaths aren't read by source);
  - from anything else (Cast on Dodge: your rolls; Cast on Block; Cast on Charm Use; Barrier Invocation: Energy Shield
    lost; a meta kind not in META_GEMS): 0, its impetus isn't the main;
  - when the MAIN IS the meta gem (or a totem / the group's leader), its group's skills are the main's: 1;
- a PAYOFF the main PRIMES (complements.payoff_reads: a state the payoff reads by its stats or skill types, EXPLICIT,
  that the main's group builds, complements.main_builds: Leap Slam's Heavy Stun primed for Boneshatter): 1 when the main
  builds it EXPLICITLY (its stats / types name it), or GENERICALLY (any hit of its kind) where the payoff can't build it
  itself (MEDIUM: the main's part of the priming isn't split from other builders');
- anything else (side skills dealing damage on their own, an item's trigger): 0.

THE RULE (MAINRULE1; THE USER 19 Dec 2026, memory named-main-involvement's 19 Dec section, replacing the 9 Dec "over
half"): "I think hard-coding 50% of damage as a requirement is a mistake"; the card answer "Out-damage unnamed skills": "No
fixed %. You can name several mains, and each one (with what it triggers or sets up) must deal more than any skill you
didn't name." So, for the request's named mains M (BuildRequest.main_skills, one or several):
- involved(m) = the boss DPS m is involved in: each source's DPS x m's weight above (the same weights as before);
- the BAR = the biggest DPS of any single skill the request did NOT name, counting only the part of it no named main is
  involved in (a source's uninvolved part: DPS x (1 - the named mains' weights summed, at most 1: the feeder / minion
  splits above are disjoint parts, so their sum is the mains' joint part); a source's skill is its entry's source skill
  (an ailment's), its own name otherwise; PoB's combined entries (POOLED, CULLING) name no skill, so their uninvolved
  part is spread over the unnamed skills by those skills' own uninvolved DPS, as their weights are);
- the build meets the request when involved(m) > BAR for EVERY named main (strictly: a tie fails). With one named main
  that means it is the single biggest source. Below it the build fails the request: a floor scored like one
  (Objective._deficits, floor_short) and a failing check row in the result (run.result, check_row).
POE2_SEARCH_MAIN_RULE=half: the 9 Dec rule (the mains' joint involved share over INVOLVED_SHARE), for A/B.
POE2_SEARCH_NAMED_MAIN_SHARE=0: old (no floor, no row).

(MAINRULE2; THE USER, 19 Dec 2026 LATER, memory named-main-involvement's last section) THE MAIN-SKILL CATEGORY IS RETIRED.
THE USER: "do we really need to identify user-required skills as 'main skills' or 'regular skills'? it seems
superfluous, if we just say a user-required skill is something the build must include. the optimizer can add other skills
it deems beneficial up to the maximum number of active buttons, but it doesn't seem like we need separate categories for
skills." Card answer: "One list, flag + variant (Recommended)". So:
- the request has ONE list, its REQUIRED skills (require.skills; an old main_skill / main_skills folds into it,
  schema.BuildRequest); the search maximizes the build's total boss DPS with NO share floor (Objective.involved_short is
  0 unless the A/B switch below is set);
- the same weights and the same bar as above, read with the REQUIRED skills as the "mains", now only DESCRIBE the build:
  skill_table() is the result's share table (each required skill with what it triggers / primes; each skill the search
  added with its own part), and a required skill that a skill the SEARCH ADDED out-damages (verdict's per-skill
  "flagged": bar > involved) is FLAGGED, never failed. advice.py records, per required skill, the best reading where it
  CARRIES the damage (verdict's per-skill "carries": involved > bar), the variant the result offers for a flagged skill;
- POE2_SEARCH_MAIN_RULE=half (the 9 Dec over-half rule) or =outdamage (MAINRULE1's bar; "bar" reads the same) puts the
  floor back for A/B, with the required skills as the named mains (an old request's main can't be told apart from its
  other required skills once folded: LABELLED).
"""
from __future__ import annotations

import os
import re
from typing import Any, Iterable

NAMED_MAIN_SHARE = os.environ.get("POE2_SEARCH_NAMED_MAIN_SHARE", "1") != "0"
INVOLVED_SHARE = 0.5  # (the 9 Dec rule, POE2_SEARCH_MAIN_RULE=half only) THE USER's "the majority of the damage"
LABEL = "Named main skill's share of the damage"  # (the floor's / check row's label: advice.py and run.py match it)
MAIN_RULE_SWITCH = "POE2_SEARCH_MAIN_RULE"  # "half": the 9 Dec over-half rule; anything else: THE USER's 19 Dec bar
NO_SKILL = "PoB's combined entries (no skill named)"  # (a pooled part with no unnamed skill to spread it over)


FLAG_LABEL = "Required skills' share of the damage"  # (MAINRULE2: the result's share table / flags, never a failure)


def rule_mode() -> str | None:
    """(MAINRULE2) The A/B floor POE2_SEARCH_MAIN_RULE sets: "half" (the 9 Dec over-half rule), "outdamage" (MAINRULE1's
    19 Dec bar; "bar" reads the same), None (THE USER's later 19 Dec ruling, the default: no floor, flags only)."""
    mode = os.environ.get(MAIN_RULE_SWITCH, "").strip().lower()
    return "half" if mode == "half" else "outdamage" if mode in ("outdamage", "bar") else None


def half_rule() -> bool:
    """Whether the 9 Dec over-half rule is on (POE2_SEARCH_MAIN_RULE=half, for A/B)."""
    return rule_mode() == "half"


def floor_on() -> bool:
    """(MAINRULE2) Whether a share floor prices the score (POE2_SEARCH_MAIN_RULE=half|outdamage only; off by default)."""
    return NAMED_MAIN_SHARE and rule_mode() is not None


def required_of(request: Any) -> list[str]:
    """(MAINRULE2) The request's required skills, the one list the involvement reads (require.skills; a stand-in request
    object that still carries main_skill / main_skills: those first, as the schema folds them), [] with none."""
    if request is None:
        return []
    legacy = [getattr(request, "main_skill", None)] + list(getattr(request, "main_skills", None) or [])
    require = getattr(request, "require", None)
    skills = list(getattr(require, "skills", None) or []) if require is not None else []
    return [n for n in dict.fromkeys(str(x).strip() for x in legacy + skills if x) if n]
# Energy kinds a meta gem fills from your own skills' hits / casts (models.META_GEMS "gain")
FROM_YOUR_SKILLS = frozenset({"crit", "ailment", "melee hit", "cast", "melee kill"})
MINION_DEATH = "minion death"
ADDED_SUFFIX = " (computed outside PoB)"
POOLED = frozenset({"Full DoT DPS", "Full Impale DPS", "Full Decay DPS"})  # (PoB's Full DPS entries with no skill)
# (SEARCHB31; bt42) PoB's culling entry: combinedDPS x (cullingMulti - 1), over every skill's damage PoB counts (Calcs.lua
# 472-476 / 479-483), so it is split by the PoB entries' own share, not counted against the main
CULLING = "Full Culling DPS"
_ROMAN = re.compile(r"\s+(?:I|II|III|IV|V)$")


def plain(name: Any) -> str:
    """(U221) A name to compare by: lower case, no apostrophe. An added source is named after its input ("Queens Procession", from
    AddedQueensProcession), the skill is "Queen's Procession". (Checked: 1,737 names in PoB's Gems.lua and Skills/*.lua with the 1.0
    overlay's, 143 with an apostrophe; no two are the same but for it.)"""
    return str(name or "").lower().replace("'", "").replace("\u2019", "")


def _base(name: str) -> str:
    """A gem name without its tier (Living Lightning II -> living lightning), as plain() reads it."""
    return plain(_ROMAN.sub("", str(name or "")).strip())


# (MECHR59, A67-516; AUDIT96) One skill's names: a gem and the active skills it makes are named alike but for these
# (checked: every gem of PoB's Gems.lua against its granted effects' names, 434 gems with the 1.0 overlay, scratch
# mechr59/names.py: "Load X" for crossbow ammunition, "Summon X", "Compose X", "X Minion", a Command's own name), and an
# entry can carry a label ("X (Cold-Infused)", "X, exploding", "X (computed outside PoB)").
_NAME_PREFIX = re.compile(r"^(?:load|summon|compose|command:|spectre:|companion:)\s+", re.I)
_NAME_SUFFIX = re.compile(r"\s+minion$")
_NAME_LABEL = re.compile(r"\s*[(\[,:].*$")


def _skill_name(name: str) -> str:
    """A gem's / active skill's / entry's name as one skill's name (above), lower case, without its tier."""
    core = _NAME_PREFIX.sub("", str(name or "").strip())
    return _NAME_SUFFIX.sub("", _base(_NAME_LABEL.sub("", core)))


def is_main(main: str, name: str | None) -> bool:
    """Whether a skill / entry name is the main's: the same skill's name (_skill_name). (MECHR59, A67-516) Whole names:
    before, either one inside the other, so a required Arc took Arctic Armour and Archon of Chayula into Full DPS as its
    own, Snap took Time Snap, Barrage Oil Barrage (32 pairs of different gems, names.py)."""
    if not name or not main:
        return False
    a, b = _skill_name(main), _skill_name(name)
    return bool(a) and a == b


def names_it(gem: str, text: str) -> bool:
    """(MECHR59) Whether `text` (an added source's name) and a gem's name hold one another as whole words ("Living
    Lightning" from Living Lightning II), never part of a word ("Arc" in "Arctic Armour")."""
    if not gem or not text:
        return False
    return any(re.search(rf"(?<!\w){re.escape(x)}(?!\w)", y) for x, y in ((gem, text), (text, gem)))


def _attr(s: Any, key: str, default: Any = None) -> Any:
    return s.get(key, default) if isinstance(s, dict) else getattr(s, key, default)


def classify(main: str, skills: Iterable[Any], group_gems: dict[int, list[str]] | None = None,
             gems: dict[str, dict] | None = None, own_dps: dict[str, float] | None = None,
             meta_kinds: dict[str, str] | None = None) -> dict[str, tuple[float, str]]:
    """{skill name: (weight 0-1, why)} for every active skill in `skills` (models.Skill or the bridge's activeSkills
    rows: name, group, spell, attack, melee, triggered, energy, summon, by_totem). `group_gems`: {group index: every gem
    name in it, supports too}; `gems`: ctx.gems (for the payoff reads); `own_dps`: {skill: its Full DPS} (the feeder
    weights); `meta_kinds`: {meta gem: Energy kind} (models.META_GEMS' "gain")."""
    from builder.search import models

    skills = [s for s in skills if _attr(s, "name")]
    group_gems = group_gems or {}
    gems = gems or {}
    own_dps = own_dps or {}
    if meta_kinds is None:
        meta_kinds = {k: v.get("gain") for k, v in models.META_GEMS.items()}
    mains = [s for s in skills if is_main(main, _attr(s, "name"))]
    main_groups = {_attr(s, "group") for s in mains if _attr(s, "group") is not None}
    metas = {}  # {group: (meta name, kind)}
    for s in skills:
        if _attr(s, "energy") and _attr(s, "group") is not None:
            metas[_attr(s, "group")] = (_attr(s, "name"), meta_kinds.get(_attr(s, "name")))
    main_is_meta = any(_attr(s, "energy") for s in mains)

    def hitter(s: Any) -> bool:
        return bool((_attr(s, "attack") or _attr(s, "spell")) and _attr(s, "summon") is None and not _attr(s, "energy"))

    def fits(kind: str, s: Any) -> bool:
        return models.feeder_fits(kind, bool(_attr(s, "melee") and _attr(s, "attack")), bool(_attr(s, "spell")),
                                  hitter(s))

    # the skills that can feed a meta: used by you (not triggered, not a meta, not a totem's), outside every meta group
    users = [s for s in skills if _attr(s, "group") not in metas and not _attr(s, "triggered")
             and not _attr(s, "energy") and not _attr(s, "by_totem")]
    persistent: dict[str, float] = {}  # {minion skill: its Persistent minions' limit} (no duration: Killed, not expiring)
    for s in skills:
        summon = _attr(s, "summon")
        if isinstance(summon, dict) and summon.get("persistent", True) and not summon.get("duration"):
            persistent[_attr(s, "name")] = persistent.get(_attr(s, "name"), 0.0) + float(summon.get("limit") or 0.0)
    # the states the main's group builds, for its payoffs
    built: dict[str, tuple[int, str]] = {}
    main_gem_names = [g for grp in main_groups for g in group_gems.get(grp, [])] or [_attr(s, "name") for s in mains]
    if gems:
        try:
            from builder.search import complements
            built = complements.main_builds([gems[n] for n in main_gem_names if n in gems])
        except Exception:  # (no game tables in this checkout: no payoff reading, said in no row)
            built = {}

    out: dict[str, tuple[float, str]] = {}
    for s in skills:
        name, group = _attr(s, "name"), _attr(s, "group")
        if name in out and out[name][0] >= 1.0:
            continue
        found: tuple[float, str]
        if is_main(main, name):
            found = (1.0, "the main skill's own damage")
        elif group is not None and group in main_groups and (group not in metas or main_is_meta):
            found = (1.0, f"in {main}'s own group (a skill its group triggers or grants)")
        elif group is not None and group in metas:
            meta, kind = metas[group]
            if is_main(main, meta):
                found = (1.0, f"triggered by {meta}, the main skill")
            elif kind in FROM_YOUR_SKILLS:
                feeders = [f for f in users if fits(kind, f)]
                mine = [f for f in feeders if is_main(main, _attr(f, "name"))]
                if not mine:
                    found = (0.0, f"triggered by {meta}, whose Energy ({kind}) the main skill can't feed")
                else:
                    total = sum(max(own_dps.get(_attr(f, "name"), 0.0), 0.0) for f in feeders)
                    part = (sum(max(own_dps.get(_attr(f, "name"), 0.0), 0.0) for f in mine) / total if total > 0
                            else len(mine) / len(feeders))
                    found = (part, f"triggered by {meta}, its Energy ({kind}) from the main skill's part of the "
                                   f"{len(feeders)} skill{'s' if len(feeders) > 1 else ''} that feed it ({part:.0%}, "
                                   "by their own DPS: LOW-MEDIUM)")
            elif kind == MINION_DEATH:
                # (its Energy: your Persistent minions Killed, models.META_GEMS' note; models.minion_deaths counts the
                # reviving Persistent ones: the main's part of them by their limits)
                ours = [m for m in persistent if is_main(main, m)]
                total = sum(persistent.values())
                part = (sum(persistent[m] for m in ours) / total if total > 0 else len(ours) / len(persistent))                     if ours else 0.0
                found = (part, f"triggered by {meta} on minion deaths: the main skill's part of the build's "
                               f"{total:g} Persistent minions ({part:.0%}, by their limits; deaths aren't read by "
                               "source: LOW-MEDIUM)" if ours else
                               f"triggered by {meta} on minion deaths, and the main skill makes no Persistent minions")
            else:
                found = (0.0, f"triggered by {meta}: its impetus ({kind or 'not read'}) isn't the main skill")
        else:
            found = (0.0, "deals its damage on its own")
            if built and name in gems:
                from builder.search import complements
                # (the main builds it EXPLICITLY, or GENERICALLY (any hit of its kind) where the payoff can't build it
                # itself: else any hitting main would 'prime' a payoff that primes itself)
                own_builds = complements.builds(gems[name], set(built))
                reads = {st for st, (w, _) in complements.payoff_reads(gems[name]).items()
                         if w == complements.EXPLICIT and st in built
                         and (built[st][0] == complements.EXPLICIT or st not in own_builds)}
                if reads:
                    found = (1.0, f"a payoff the main skill primes ({', '.join(sorted(reads))})")
        if name not in out or found[0] > out[name][0]:
            out[name] = found
    return out


def weight_of(main: str, weights: dict[str, tuple[float, str]], name: str | None, source: str | None = None,
              main_gems: Iterable[str] = ()) -> tuple[float, str]:
    """(weight, why) of one damage source: its entry name, else the skill it came from (`source`: an ailment's), else
    the main's name in it, else a gem of the main's group it is named after (an added source: "Living Lightning" from
    the main's Living Lightning II); 0 otherwise. (SEARCHB49) A djinn's Command by djinn_main.weight."""
    from builder.search import djinn_main

    if (found := djinn_main.weight(main, weights, name)) is not None:
        return found
    for key in (name, source):
        if key and key in weights:
            return weights[key]
    if is_main(main, name) or is_main(main, source):
        return 1.0, "the main skill's own damage"
    base = _base(str(name or "").replace(ADDED_SUFFIX, ""))
    for gem in main_gems:
        g = _base(gem)
        if names_it(g, base):  # (MECHR59: whole words, so an Arc's group doesn't claim "Arctic Armour")
            return 1.0, f"from {gem} in the main skill's group"
    return 0.0, "deals its damage on its own"


def share(rows: list[dict]) -> float | None:
    """The involved share of rows [{dps, weight}] (None with no damage)."""
    total = sum(max(r["dps"], 0.0) for r in rows)
    if total <= 0:
        return None
    return sum(max(r["dps"], 0.0) * r["weight"] for r in rows) / total


def owned_weight(main: str, weights: dict[str, tuple[float, str]], parts: dict[str, float],
                 main_gems: Iterable[str] = ()) -> tuple[float, str] | None:
    """(SEARCHB31; BUILDTEST9 bt42 F16) (weight, why) of an added source several skills deal (`parts`: {skill: DPS},
    Objective.added_owners): each skill's part at its own weight (weight_of: the main's own djinn's Commands are the
    main's damage, 1). None with no parts."""
    parts = {k: max(float(v), 0.0) for k, v in (parts or {}).items()}
    total = sum(parts.values())
    if total <= 0:
        return None
    got = {k: weight_of(main, weights, k, None, main_gems)[0] for k in parts}
    w = sum(parts[k] * got[k] for k in parts) / total
    mine = [k for k in parts if got[k] >= 1.0]
    why = ("dealt by " + ", ".join(f"{k} {parts[k] / total:.0%}" for k in sorted(parts, key=lambda k: -parts[k]))
           + (f": {', '.join(mine)} the main skill's own ({w:.0%})" if mine else ": none of them the main skill"))
    return w, why


# (MAINRULE4 row 1; the manager 21 Dec ~01:50; THE USER: the Archon tornadoes do the MAJORITY of their damage; REFBUILD3's
# SEARCHB32 row (A)) PRIMED AILMENT UPTIME. When the hits of one skill build a state on the boss that ANOTHER skill's
# damage reads, the builder is involved in the part of that damage the state makes, by its part of the buildup: the 9 Dec
# rule's "priming a payoff skill" (memory named-main-involvement: "even if it's just in a support interaction (priming a
# payoff skill, for example)"). Each prime: {"entry": the PoB Full DPS entry it lifts, "source": that entry's skill ("" any),
# "excess": the part of the entry the state makes (1 - 1 / its lift), "parts": {skill: its part of the buildup, summing
# to 1}, "what", "how"}. A skill's weight on the entry is then excess x the parts of the skills it is involved in (its own,
# its group's, what it triggers: weight_of), at most 1, and only where that beats its own weight (the payoff's own skill
# keeps its 1). The table's overlap rule holds: a source two skills are both involved in counts for each, and a skill the
# search added still shows only the part no required skill is involved in.
# Filled from:
#   - Flammability (conditions.flammability_ignite_scale / flammability_live_parts): the main skill's Ignite ("Best
#     Ignite DPS", Calcs.lua 450, its source the main skill: models.flammability_mods puts the lift on the main) is
#     lifted x L by the live Flammability every Igniting hit stacks on the boss (KeywordPopups: a hit's Ignite chance is
#     all the Flammability on it); the lift's part 1 - 1/L is split by each source's Ignite applications a second (the
#     main's own stacking stays the main's). A LABELLED estimate (MEDIUM-LOW): the lift isn't linear in the applications
#     (the uptime saturates) and PoB's crit weighting of the instance (flammability_crit_split) isn't split by source.
#   - add_prime(objective, prime): a model that knows a lift and who makes it adds it in the same models() pass, after
#     Assumptions set objective.involvement (so a prime never outlives its pass): MECHR48's side Cyclone in Blood / Sand
#     Stance, from the entries Gladiator's Prowess's Frenzy spends (entry "Cyclone", excess 1 - 1 / its channel factor,
#     parts by the stance entries each skill leaves; row 3).
# NOT covered (UNVERIFIED, left as before, never zeroed): Shock, Freeze buildup, Exposure, Armour Break and the other
# states other skills raise for every skill's damage: no model here yet publishes their lift with and without each
# source, so their builders get no primed credit (an UNDER of their share, said in the note).
# POE2_INVOLVEMENT_PRIMED=0: no primed credit; POE2_INVOLVEMENT_OWNER_ROWS=0: an added source stays one row.
PRIMED_ON = os.environ.get("POE2_INVOLVEMENT_PRIMED", "1") != "0"
OWN_COLUMN = os.environ.get("POE2_INVOLVEMENT_OWN_COLUMN", "1") != "0"  # (MAINRULE4: the "own damage" column)
OWNER_ROWS = os.environ.get("POE2_INVOLVEMENT_OWNER_ROWS", "1") != "0"
# (the added sources whose name is no skill, so their owners take them as rows: Volcanic Eruption / Armour Explosion
# from a group's hits, assumptions.EVENT_TRIGGERS_SOURCE. The djinn Commands and Foul Eye keep one row weighed by
# owned_weight, SEARCHB31 / GEMR34's design)
OWNER_SPLIT = frozenset({"Event Triggers"})
BEST_IGNITE = "Best Ignite DPS"  # (PoB's Full DPS entry for the strongest Ignite, Calcs.lua 450)


def flammability_prime(scale: Any, parts: dict | None, main: str | None) -> dict | None:
    """(MAINRULE4 row 1) The prime of the main skill's Ignite from the live Flammability (see above), None where there is
    no lift over 1 or no split: `scale` the build's flammability_scale (x, how), `parts` flammability_live_parts."""
    try:
        lift, how = float(scale[0]), str(scale[1] or "")
    except (TypeError, ValueError, IndexError):
        return None
    parts = {str(k): float(v) for k, v in (parts or {}).items() if isinstance(v, (int, float)) and v > 0}
    if not main or not how or lift <= 1.0 + 1e-3 or not parts:
        return None
    total = sum(parts.values())
    return {"entry": BEST_IGNITE, "source": main, "excess": 1.0 - 1.0 / lift,
            "parts": {k: v / total for k, v in parts.items()}, "what": "Flammability",
            "how": (f"{main}'s Ignite is x{lift:.2f} with the live Flammability the build's Igniting hits stack on the "
                    f"boss, so {1.0 - 1.0 / lift:.0%} of it comes from that Flammability, split by each skill's Ignite "
                    "applications a second (" + ", ".join(f"{k} {v / total:.0%}" for k, v in
                                                          sorted(parts.items(), key=lambda kv: -kv[1])) + ")")}


def primed_uptimes(build: Any) -> list[dict]:
    """(MAINRULE4 row 1) The build's primes Conditions' readings give (the Flammability one; see above). [] with the
    switch off or none."""
    if not PRIMED_ON:
        return []
    flam = flammability_prime(getattr(build, "flammability_scale", None), getattr(build, "flammability_parts", None),
                              getattr(build, "flammability_main", None) or None)  # (Conditions' main_skill)
    return [flam] if flam is not None else []


def add_prime(objective: Any, prime: dict, key: str | None = None) -> bool:
    """(MAINRULE4 row 3's hook) Add a model's prime (the shape above; "key" names it, so a second call in the pass replaces
    it) to objective.involvement["primed"], read by the share table. False (nothing added) with the switch off, no
    involvement read this pass (no required skill), or a malformed prime (no entry, no parts, excess outside (0, 1])."""
    inv = getattr(objective, "involvement", None)
    if not PRIMED_ON or not isinstance(inv, dict) or not isinstance(prime, dict):
        return False
    try:
        excess = float(prime.get("excess") or 0.0)
    except (TypeError, ValueError):
        return False
    parts = {str(k): float(v) for k, v in (prime.get("parts") or {}).items()
             if isinstance(v, (int, float)) and v > 0} if isinstance(prime.get("parts"), dict) else {}
    if not prime.get("entry") or not parts or not 0 < excess <= 1.0:
        return False
    total = sum(parts.values())
    entry = {**prime, "key": key or prime.get("key") or prime["entry"], "excess": excess,
             "parts": {k: v / total for k, v in parts.items()}}
    inv["primed"] = [p for p in inv.get("primed") or [] if p.get("key") != entry["key"]] + [entry]
    return True


def primed_weight(prime: dict, main: str, weights: dict[str, tuple[float, str]],
                  main_gems: Iterable[str] = ()) -> tuple[float, str]:
    """(MAINRULE4 row 1) (weight, why) of `main` on a primed entry: the prime's excess x the parts of the skills main is
    involved in (weight_of each part's skill), at most 1."""
    excess = min(max(float(prime.get("excess") or 0.0), 0.0), 1.0)
    got, mine = 0.0, []
    for skill, part in (prime.get("parts") or {}).items():
        w, why = weight_of(main, weights, skill, None, main_gems)
        if str(why).startswith("a payoff"):
            continue  # (POE2T35853: a skill that primes the builder doesn't make the builder's state: no chain of primes)
        if w > 0 and part > 0:
            got += float(part) * w
            mine.append(f"{skill} {float(part):.0%}")
    w = min(1.0, excess * got)
    if w <= 0:
        return 0.0, "deals its damage on its own"
    return w, (f"a payoff the main skill primes ({prime.get('what') or 'a state on the boss'}: {', '.join(mine)} of it; "
               f"{w:.0%} of this entry, a LABELLED estimate): {prime.get('how') or ''}")


def entry_rows(objective: Any, stats: dict, added: dict[str, float], main: str, weights: dict[str, tuple[float, str]],
               main_gems: Iterable[str] = (), owners: dict[str, dict[str, float]] | None = None,
               primed: list[dict] | None = None) -> list[dict]:
    """[{name, dps, weight, why}] of the boss DPS by source, as dps_sources reads them (Full DPS entries x their entry /
    press scales, on-death entries left out; outside Full DPS the main skill's own DPS) and the added sources (`owners`:
    {added source: {the skill dealing it: DPS}}, weighed by owned_weight; (MAINRULE4 row 2) a source in OWNER_SPLIT, whose
    name is no skill, takes one row per skill dealing it, under that skill, at its own weight: before, "Event Triggers"
    read as a skill the search added). `primed` (primed_uptimes): an entry whose damage another skill's priming lifts takes, for `main`,
    the part main primes (primed_weight) where that is more than its own weight."""
    from builder.search import djinn_main, dot_split
    from builder.search.models import entry_count, number, press_key
    from builder.search.objective import busy_back, main_dps, nothing_counted, pooled_dot_change

    main_gems = list(main_gems)
    rows: list[dict] = []
    # (SEARCHB48; the manager, 22 Dec 20:18) nothing in Full DPS is no row: POE2T37277's 2,126, a skill our model rates at 0,
    # read "Ice Shot, the main skill's own damage, 100%"
    if getattr(objective, "full", False) and (number(stats.get("FullDPS")) > 0 or nothing_counted(stats)):
        scales = getattr(objective, "entry_scales", None) or {}
        presses = getattr(objective, "press_scales", None) or {}
        on_death = getattr(objective, "on_death", None) or set()
        for e in stats.get("SkillDPS") or []:
            name, source = e.get("name"), e.get("source") or e.get("name")
            if name in on_death or source in on_death:
                continue
            if name == dot_split.POOL and (parts := dot_split.parts_for(objective, stats, e)):
                for skill, dot in parts.items():  # (SEARCHB49, A67-563: each skill's own damage over time)
                    w, why = weight_of(main, weights, skill, skill, main_gems) if skill else (1.0, "")
                    rows.append({"name": f"{name} ({skill})" if skill else name, "dps": dot, "weight": w, "why": why,
                                 "skill": skill or None, "pob": True})
                continue
            dps = number(e.get("dps")) * entry_count(e.get("count")) * scales.get(name, 1.0) * presses.get(
                press_key(name, e.get("source")), 1.0) - busy_back(objective, e)  # (MECHR50 row 1: dps()'s busy)
            dps += pooled_dot_change(objective, stats, e)  # (ROLES18: a held skill's plain DoT, as dps() takes it off)
            w, why = weight_of(main, weights, name, source, main_gems)
            for p in primed or ():  # (MAINRULE4 row 1: a primed ailment uptime / stance on this entry)
                if name == p.get("entry") and (not p.get("source") or source == p.get("source")):
                    pw, pwhy = primed_weight(p, main, weights, main_gems)
                    if pw > w + 1e-12:
                        w, why = pw, pwhy
            rows.append({"name": name if source == name else f"{name} ({source})", "dps": dps, "weight": w, "why": why,
                         "skill": None if name in POOLED or name == CULLING else source, "pob": True})
    else:
        # (SEARCHB49: a build around a djinn is scored on the djinn; a required Command deals none of that)
        w, why = (1.0, "the main skill's own damage") if djinn_main.command(main) is None else (0.0, "deals its damage on its own")
        scale = objective.main_entry_scale() if hasattr(objective, "main_entry_scale") else 1.0  # (SEARCH73)
        rows.append({"name": str(stats.get("SkillName") or main), "dps": main_dps(stats) * scale, "weight": w, "why": why,
                     "skill": str(stats.get("SkillName") or main), "pob": True})
    pob_names = {r["name"] for r in rows}
    for name, dps in (added or {}).items():
        who = {k: max(number(v), 0.0) for k, v in ((owners or {}).get(name) or {}).items()}
        whole = sum(who.values())
        if OWNER_ROWS and (name in OWNER_SPLIT or any(map(djinn_main.command, who))) and whole > 0 and number(dps) > 0:
            # (MAINRULE4 row 2; REFBUILD3's SEARCHB32 row (B): "Event Triggers" is Volcanic Eruption from Cyclone's
            # group) each skill dealing an added source gets its part as a row of its own, under that skill
            for k in sorted(who, key=lambda k: -who[k]):
                if who[k] <= 0:
                    continue
                w, why = weight_of(main, weights, k, None, main_gems)
                rows.append({"name": f"{name}: {k}{ADDED_SUFFIX}", "dps": number(dps) * who[k] / whole, "weight": w,
                             "why": f"{name} dealt by {k}: {why}", "skill": k})
            continue
        w, why = (owned_weight(main, weights, (owners or {}).get(name) or {}, main_gems)
                  or weight_of(main, weights, name, None, main_gems))
        rows.append({"name": f"{name}{ADDED_SUFFIX}", "dps": number(dps), "weight": w, "why": why, "skill": name})
    # PoB's combined entries name no skill (Calcs.lua 462-476: "Full DoT DPS" sums every skill's damage over time, "Full
    # Impale DPS", "Full Decay DPS"): split as the named entries are, never counted against the main (LOW)
    pooled = [r for r in rows if r["name"] in POOLED]
    if pooled:
        s = share([r for r in rows if r["name"] not in POOLED and r["name"] != CULLING])
        for r in pooled:
            r["weight"] = s if s is not None else 1.0
            r["why"] = (f"PoB's combined entry names no skill: split as the named entries are ({r['weight']:.0%}, "
                        "LOW)")
    culled = [r for r in rows if r["name"] == CULLING]
    if culled:  # (after the pooled ones: culling multiplies PoB's whole combined DPS, the DoT pool included)
        s = share([r for r in rows if r["name"] in pob_names and r["name"] != CULLING])
        for r in culled:
            r["weight"] = s if s is not None else 1.0
            r["why"] = (f"PoB's culling entry is a share of every PoB skill's damage: split as PoB's entries are "
                        f"({r['weight']:.0%}, MEDIUM)")
    return rows


def added_named(mods: Iterable[dict]) -> list[tuple[str, float]]:
    """(SEARCH71; bt8 POE2T16957: Living Lightning's 997 DPS, a support in Spark's own group, read as "computed outside
    PoB" and not Spark's, so the share read 68.8% where it is 100%) Each added derived input among the assumption mods
    (models.ADDED_FNS: name "Added<Source>", value its DPS x 100) as (source name, DPS): what the result's added split
    (inner.added_parts_complete) names, so the share can weigh it by its source."""
    from builder.search.models import ADDED_FNS, number

    out = []
    for m in mods or []:
        if m.get("kind") != "Derived" or m.get("fn") not in ADDED_FNS:
            continue
        value = number(m.get("value")) / 100
        if value <= 0:
            continue
        raw = str(m.get("name") or "")
        raw = raw[len("Added"):] if raw.startswith("Added") else raw
        out.append((re.sub(r"(?<=[a-z])(?=[A-Z])", " ", raw) or "computed outside PoB", value))
    return out


def complete_parts(parts: dict[str, float], named: Iterable[tuple[str, float]], total: float) -> dict[str, float]:
    """(SEARCH70's added_parts_complete, shared) The named parts (Objective.added_parts), and when they fall short of
    the added total, each added derived input (added_named) no named part accounts for, under its own name."""
    from builder.search.models import number

    out = {k: float(v) for k, v in (parts or {}).items() if number(v) > 0}
    if total - sum(out.values()) <= max(0.5, 0.005 * total):
        return out
    listed = list(out.values())
    for name, value in named or []:
        hit = next((i for i, v in enumerate(listed) if abs(v - value) <= 1e-6 * max(1.0, value)), None)
        if hit is not None:
            listed.pop(hit)  # (a named part already counts it)
            continue
        out[name] = out.get(name, 0.0) + value
    return out


def mains_of(objective: Any) -> list[str]:
    """(MAINRULE1) The named mains an objective's involvement reads (its "mains", else its one "main"), [] with none."""
    inv = getattr(objective, "involvement", None) or {}
    return list(inv.get("mains") or ([inv["main"]] if inv.get("main") else []))


def combine(per_main: dict[str, list[dict]]) -> list[dict]:
    """(MAINRULE1) One row list for several named mains: entry_rows read once per main over the same stats (so the same
    rows in the same order), each row carrying "weights" {main: weight} and "whys", and "weight" the mains' joint part
    (their weights summed, at most 1: the feeder / minion splits are disjoint parts of a source; a source two mains
    both own whole is owned once). PoB's combined entries take the joint share of the entries they pool, as in
    entry_rows. One main: its rows, with "weights" added."""
    mains = [m for m in per_main if per_main[m] is not None]
    if not mains:
        return []
    base = per_main[mains[0]]
    out = []
    for i, r in enumerate(base):
        weights = {m: (per_main[m][i]["weight"] if i < len(per_main[m]) else 0.0) for m in mains}
        whys = {m: (per_main[m][i]["why"] if i < len(per_main[m]) else "") for m in mains}
        out.append({**r, "weights": weights, "whys": whys, "weight": min(1.0, sum(weights.values())),
                    "why": next((whys[m] for m in mains if weights[m] > 0), r["why"])})
    if len(mains) > 1:
        pooled = [r for r in out if r["name"] in POOLED]
        if pooled:
            s = share([r for r in out if r["name"] not in POOLED and r["name"] != CULLING])
            for r in pooled:
                r["weight"] = s if s is not None else 1.0
        culled = [r for r in out if r["name"] == CULLING]
        if culled:
            s = share([r for r in out if r.get("pob") and r["name"] != CULLING])
            for r in culled:
                r["weight"] = s if s is not None else 1.0
    return out


def _skill_of(row: dict) -> str | None:
    """A row's skill: its "skill" (entry_rows), else read from its name (a hand-made row: "X (computed outside PoB)" is
    X, "Ignite (Fireball)" is Fireball); None for PoB's combined entries."""
    if "skill" in row:
        return row["skill"]
    name = str(row.get("name") or "")
    if name in POOLED or name == CULLING:
        return None
    if name.endswith(ADDED_SUFFIX):
        return name[: -len(ADDED_SUFFIX)]
    m = re.match(r"^.+ \((.+)\)$", name)
    return m.group(1) if m else name


def _skill_key(name: str) -> str:
    """(MAINRULE2) One skill's entries under one key: case and a trailing " Gem" ignored, so an added source named after
    the gem ("Herald Of Chayula Gem (computed outside PoB)") joins the skill's PoB entry ("Herald of Chayula")."""
    s = _base(name)
    return s[:-4].strip() if s.endswith(" gem") else s


def _weights_of(row: dict, mains: list[str]) -> dict[str, float]:
    w = row.get("weights")
    if isinstance(w, dict):
        return {m: float(w.get(m, 0.0) or 0.0) for m in mains}
    return {m: (float(row.get("weight") or 0.0) if i == 0 else 0.0) for i, m in enumerate(mains)}


def verdict(rows: list[dict] | None, mains: Iterable[str] | str | None) -> dict | None:
    """(MAINRULE1) THE USER's 19 Dec rule over rows (entry_rows / combine / report's sources as rows) for the named
    `mains`: {"rule", "mains": [{name, involved, share}], "bar", "bar_skill", "ok", "headroom", "share", "total"}, None
    with no damage or no main. "headroom": the margin the build passes by, as a share of the boss DPS (the lowest
    main's involved DPS less the bar; under the half rule, the joint share less INVOLVED_SHARE): > 0 passes."""
    if isinstance(mains, str):
        mains = [mains]
    mains = [m for m in dict.fromkeys(mains or []) if m]
    rows = rows or []
    total = sum(max(float(r.get("dps") or 0.0), 0.0) for r in rows)
    if not mains or total <= 0:
        return None
    involved = {m: 0.0 for m in mains}
    free: dict[str, float] = {}
    shown: dict[str, str] = {}
    pooled_free = 0.0
    for r in rows:
        dps = max(float(r.get("dps") or 0.0), 0.0)
        if dps <= 0:
            continue
        w = _weights_of(r, mains)
        for m in mains:
            involved[m] += dps * w[m]
        joint = min(1.0, float(r["weight"]) if "weights" in r and "weight" in r else sum(w.values()))
        loose = dps * max(0.0, 1.0 - joint)
        skill = _skill_of(r)
        if skill is None:
            pooled_free += loose
            continue
        if loose <= 0 or any(is_main(m, skill) for m in mains):
            continue  # (a named main's own entry, or wholly a named main's: never the bar)
        skill = shown.setdefault(_skill_key(skill), skill)  # (MAINRULE2: one skill's entries joined, its first name)
        free[skill] = free.get(skill, 0.0) + loose
    if pooled_free > 0:  # (PoB's combined entries: spread over the unnamed skills by their own uninvolved DPS)
        spread = sum(free.values())
        if spread > 0:
            free = {k: v + pooled_free * v / spread for k, v in free.items()}
        else:
            free[NO_SKILL] = free.get(NO_SKILL, 0.0) + pooled_free
    bar_skill = max(free, key=lambda k: free[k]) if free else None
    bar = free.get(bar_skill, 0.0) if bar_skill else 0.0
    joint_share = share([{"dps": r.get("dps") or 0.0, "weight": min(1.0, sum(_weights_of(r, mains).values()))
                          if "weights" in r else float(r.get("weight") or 0.0)} for r in rows])
    if half_rule():
        ok = joint_share is not None and joint_share > INVOLVED_SHARE
        headroom = (joint_share or 0.0) - INVOLVED_SHARE
    else:
        ok = all(involved[m] > bar for m in mains)
        headroom = min(involved[m] - bar for m in mains) / total
    # (MAINRULE2) per skill: "carries" (it out-damages every skill outside the list: involved > bar) and "flagged" (a
    # skill outside the list out-damages it: bar > involved; a tie is neither out-damaged nor carrying)
    return {"rule": "half" if half_rule() else "bar" if rule_mode() else "flag",
            "mains": [{"name": m, "involved": round(involved[m], 1), "share": round(involved[m] / total, 4),
                       "carries": involved[m] > bar, "flagged": bar > involved[m]}
                      for m in mains],
            "bar": round(bar, 1), "bar_skill": bar_skill, "ok": ok, "headroom": round(headroom, 6),
            "share": None if joint_share is None else round(joint_share, 4), "total": round(total, 1),
            "others": {k: round(v, 1) for k, v in sorted(free.items(), key=lambda kv: -kv[1])}}


TABLE_PARTS = 6  # (the parts listed per skill row: a display bound)


def _plain_why(why: str) -> str:
    """(MAINRULE2) The weights' reasons read per required skill: "the main skill" there is the skill in that row."""
    return (str(why or "").replace("the main skill's own damage", "its own damage")
            .replace("the main skill's", "this skill's").replace("the main skill", "this skill"))
SHARE_NOTE = ("each required skill's damage counts its own hits and damage over time, what it triggers (Cast on "
              "Critical from its crits, Cast on Minion Death from its minions dying, its own group's supports) and the "
              "payoffs it primes, among them the part of another skill's damage its hits make possible by keeping an "
              "ailment state up on the boss (the Flammability behind an Ignite, by its part of the buildup: an "
              "estimate); a skill the search added counts only the part no required skill is involved in. A source "
              "two required skills are both involved in counts for each, so the shares can sum past 100%")


# (MAINRULE4; the manager's decision 21 Dec 05:00 on MAINRULE4's Q1, THE USER may overrule) TWO columns: "own damage",
# each skill's own entries, every source counted once so the column sums to 100%; and "involved in", the overlapping
# figure above (what it triggers / primes; the flags read it). A source goes to the required skills whose weight on it
# isn't a primed payoff (its own, its own group's, a meta gem it feeds: their weights, at most 1 together); the rest to
# the source's own skill; PoB's combined entries (no skill) spread over the skills by their own damage.
OWN_NOTE = ("Own damage counts each source once, for the skill that deals it (its own hits and damage over time, and what "
            "its own group triggers or grants), so that column sums to 100%; Involved in also counts what a skill "
            "primes for others, so a source can count for several skills there")


def own_split(rows: list[dict] | None, required: Iterable[str] | str | None) -> dict[str, float]:
    """(MAINRULE4) {skill: its own damage} over rows (see OWN_NOTE); the values sum to the rows' total."""
    if isinstance(required, str):
        required = [required]
    required = [m for m in dict.fromkeys(required or []) if m]
    shown: dict[str, str] = {}
    own: dict[str, float] = {}
    pooled = 0.0

    def add(skill: str, dps: float) -> None:
        key = shown.setdefault(_skill_key(skill), skill)
        own[key] = own.get(key, 0.0) + dps

    for m in required:
        shown.setdefault(_skill_key(m), m)
    for r in rows or []:
        dps = max(float(r.get("dps") or 0.0), 0.0)
        if dps <= 0:
            continue
        skill = _skill_of(r)
        if skill is None:
            pooled += dps
            continue
        whys = r.get("whys") if isinstance(r.get("whys"), dict) else None
        weights = _weights_of(r, required)
        got: dict[str, float] = {}
        for i, m in enumerate(required):
            why = (whys or {}).get(m) if whys is not None else (r.get("why") if i == 0 else "")
            if weights[m] > 0 and not str(why or "").startswith("a payoff"):
                got[m] = weights[m]
        if any(is_main(m, skill) for m in required):  # (a required skill's own entry: wholly its own)
            got = {next(m for m in required if is_main(m, skill)): 1.0}
        whole = sum(got.values())
        if whole > 1.0:
            got = {k: v / whole for k, v in got.items()}
            whole = 1.0
        for m, w in got.items():
            add(m, dps * w)
        if whole < 1.0:
            add(skill, dps * (1.0 - whole))
    if pooled > 0:
        spread = sum(own.values())
        if spread > 0:
            own = {k: v + pooled * v / spread for k, v in own.items()}
        else:
            own[NO_SKILL] = own.get(NO_SKILL, 0.0) + pooled
    return own


def skill_table(rows: list[dict] | None, required: Iterable[str] | str | None) -> dict:
    """(MAINRULE2; THE USER 19 Dec, card "One list, flag + variant") The result's share table over rows (entry_rows /
    combine, the required skills as the mains): {"total", "rows": [{skill, required, dps, share, carries, flagged,
    parts: [{name, dps, why}]}] largest first, "flagged": [names], "bar", "bar_skill", "note"}. A required skill's DPS is
    what it is involved in (verdict's involved: its own, what it triggers, what it primes); a skill the search added
    shows its uninvolved part (PoB's pooled entries spread over them as in verdict). "flagged": a skill the search added
    out-damages that required skill, a FLAG only (never a failure)."""
    if isinstance(required, str):
        required = [required]
    required = [m for m in dict.fromkeys(required or []) if m]
    rows = rows or []
    v = verdict(rows, required) if required else None
    total = sum(max(float(r.get("dps") or 0.0), 0.0) for r in rows)
    out: list[dict] = []
    if v is not None:
        for m in v["mains"]:
            parts = []
            for r in rows:
                dps = max(float(r.get("dps") or 0.0), 0.0)
                w = _weights_of(r, required)[m["name"]]
                if dps > 0 and w > 0:
                    why = (r.get("whys") or {}).get(m["name"]) if isinstance(r.get("whys"), dict) else r.get("why")
                    parts.append({"name": r.get("name"), "dps": round(dps * w, 1), "why": _plain_why(why)})
            parts.sort(key=lambda x: -x["dps"])
            out.append({"skill": m["name"], "required": True, "dps": m["involved"], "share": m["share"],
                        "carries": m["carries"], "flagged": m["flagged"], "parts": parts[:TABLE_PARTS]})
        others = v.get("others") or {}
    else:  # (no required skill: every skill by its own entries)
        others = {}
        for r in rows:
            dps = max(float(r.get("dps") or 0.0), 0.0)
            skill = _skill_of(r) or NO_SKILL
            if dps > 0:
                others[skill] = others.get(skill, 0.0) + dps
    for skill, dps in others.items():
        if dps <= 0:
            continue
        parts = []
        for r in rows:
            if _skill_key(_skill_of(r) or "") != _skill_key(skill):
                continue
            d = max(float(r.get("dps") or 0.0), 0.0)
            joint = min(1.0, sum(_weights_of(r, required).values())) if required else 0.0
            if d * (1.0 - joint) > 0:
                parts.append({"name": r.get("name"), "dps": round(d * (1.0 - joint), 1), "why": r.get("why") or ""})
        parts.sort(key=lambda x: -x["dps"])
        out.append({"skill": skill, "required": False, "dps": round(dps, 1),
                    "share": round(dps / total, 4) if total > 0 else 0.0, "carries": None, "flagged": None,
                    "parts": parts[:TABLE_PARTS]})
    # (MAINRULE4, the manager's 05:00 decision) "own" / "own_share" beside the involved figure ("dps" / "share")
    own = own_split(rows, required) if OWN_COLUMN else {}
    keys = {_skill_key(x["skill"]): x for x in out}
    for skill, dps in own.items():
        if _skill_key(skill) not in keys and dps > 0:  # (a skill with own damage only: shown with no involved part)
            keys[_skill_key(skill)] = {"skill": skill, "required": False, "dps": 0.0, "share": 0.0, "carries": None,
                                       "flagged": None, "parts": []}
            out.append(keys[_skill_key(skill)])
    if OWN_COLUMN:
        for x in out:
            o = sum(d for k, d in own.items() if _skill_key(k) == _skill_key(x["skill"]))
            x["own"] = round(o, 1)
            x["own_share"] = round(o / total, 4) if total > 0 else 0.0
    out.sort(key=lambda x: (-x["dps"], -x.get("own", 0.0)))
    return {"total": round(total, 1), "rows": out,
            "flagged": [m["name"] for m in (v or {}).get("mains") or [] if m["flagged"]],
            "bar": (v or {}).get("bar"), "bar_skill": (v or {}).get("bar_skill"),
            "note": SHARE_NOTE + (f". {OWN_NOTE}" if OWN_COLUMN else "")}


def enables(inv: dict | None, skill: str) -> list[tuple[str, str]]:
    """(MAINRULE3, the manager's Q2 decision) What required skill `skill` is involved in beyond its own damage: the
    involvement report's rows for it (inv["per"][skill]["weights"]: {name: [weight, why]}) with a weight, its own entry
    left out (Gladiator's Prowess: Ready Stance, "in Gladiator's Prowess's own group")."""
    weights = (((inv or {}).get("per") or {}).get(skill) or {}).get("weights") or {}
    out = []
    for name, entry in weights.items():
        weight, why = (entry[0], entry[1]) if isinstance(entry, (list, tuple)) and len(entry) > 1 else (entry, "")
        if _skill_key(name) != _skill_key(skill) and isinstance(weight, (int, float)) and weight > 0:
            out.append((name, str(why)))
    return out


def flag_text(row: dict, table: dict, enabled: list[tuple[str, str]] | None = None) -> str:
    """(MAINRULE2) One plain-English line for a flagged required skill (a flag, never a failure). (MAINRULE3, the
    manager's Q2 decision; memory skill-roles-not-utility) a required skill with no damage in the build is still flagged,
    worded "deals no damage in this build", with what it enables (`enabled`: enables()), since a 0 there often means the
    tool doesn't model the skill's use yet."""
    if not float(row.get("dps") or 0.0) > 0:
        what = (f" Here it gives {', '.join(f'{n} ({w})' if w else n for n, w in enabled)}, which deal no boss damage "
                "either." if enabled else " Nothing in this build reads it as triggering, granting or priming another skill.")
        return (f"{row['skill']} (required) deals no damage in this build: the tool's reading gives it 0 boss DPS "
                f"(the biggest skill the search added, {table.get('bar_skill')}, deals "
                f"{float(table.get('bar') or 0.0):,.0f}).{what} It is kept as you asked; a 0 here can mean the tool "
                "doesn't yet model what you use it for.")
    return (f"{row['skill']} (required) is a minor part of this build's damage: {row['dps']:,.0f} boss DPS "
            f"({row['share']:.0%}) counting what it triggers and primes, while {table.get('bar_skill')}, a skill the "
            f"search added, deals {float(table.get('bar') or 0.0):,.0f}. The build keeps {row['skill']} as you asked; "
            "the search delivered its highest-DPS build.")


def report(rows: list[dict], mains: Iterable[str] | str | None = None) -> dict:
    """The result's view: {share, required, rule, sources: [{name, dps, share, involved, why, (by_main)}]} largest
    first; "rule": verdict() for `mains` (None when no main is given or no damage)."""
    total = sum(max(r["dps"], 0.0) for r in rows)
    s = share(rows)
    rule = verdict(rows, mains) if mains else None
    return {"share": round(s, 4) if s is not None else None,
            "required": INVOLVED_SHARE if half_rule() else "more than any skill not named",
            "rule": rule,
            "sources": [{"name": r["name"], "dps": round(r["dps"], 1),
                         "share": round(r["dps"] / total, 4) if total > 0 else 0.0,
                         "involved": round(r["weight"], 4), "why": r["why"],
                         **({"skill": r["skill"]} if "skill" in r else {}),
                         **({"by_main": {m: round(w, 4) for m, w in r["weights"].items()}}
                            if isinstance(r.get("weights"), dict) and len(r["weights"]) > 1 else {})}
                        for r in sorted(rows, key=lambda r: -r["dps"]) if r["dps"] > 0]}


def deficit(s: float | None) -> float:
    """(the 9 Dec half rule) The floor's normalized shortfall: (INVOLVED_SHARE - share) / INVOLVED_SHARE, 0 above it
    (or no damage)."""
    if s is None or s > INVOLVED_SHARE:
        return 0.0
    return max(INVOLVED_SHARE - s, 0.0) / INVOLVED_SHARE + 1e-3  # (exactly half isn't "the majority")


def floor_short(rows: list[dict] | None, mains: Iterable[str] | str | None) -> float:
    """(MAINRULE1) The floor's normalized shortfall for Objective._deficits: under THE USER's 19 Dec rule, summed over
    the named mains at or under the bar, (bar - involved(m)) / bar (1 where the bar is 0: a named main with no damage
    while the named ones deal it all) + 1e-3 (a tie fails); 0 when every main is over it, or no damage. Under
    POE2_SEARCH_MAIN_RULE=half: deficit() of the joint share."""
    v = verdict(rows, mains)
    if v is None:
        return 0.0
    if v["rule"] == "half":
        return deficit(v["share"])
    bar, out = float(v["bar"]), 0.0
    for m in v["mains"]:
        inv = float(m["involved"])
        if inv > bar:
            continue
        out += (min(1.0, (bar - inv) / bar) if bar > 0 else 1.0) + 1e-3
    return out


def _source_rows(rep: dict) -> list[dict]:
    """A report's sources back as rows (verdict's input) for a report written without its "rule"."""
    out = []
    for x in rep.get("sources") or []:
        row = {"name": x.get("name"), "dps": float(x.get("dps") or 0.0), "weight": float(x.get("involved") or 0.0),
               "why": x.get("why") or ""}
        if "skill" in x:
            row["skill"] = x["skill"]
        if isinstance(x.get("by_main"), dict):
            row["weights"] = dict(x["by_main"])
        out.append(row)
    return out


def check_row(main: str | Iterable[str], rep: dict) -> dict:
    """The result's requirement row (run.result): each named main's involved damage, the bar and the skill that sets
    it, pass / fail (THE USER 19 Dec); POE2_SEARCH_MAIN_RULE=half: the 9 Dec share row."""
    mains = [main] if isinstance(main, str) else [m for m in main if m]
    rule = rep.get("rule") if isinstance(rep.get("rule"), dict) else None
    if rule is None or [m["name"] for m in rule.get("mains") or []] != mains:
        rule = verdict(_source_rows(rep), mains)
    if half_rule():
        s = rep.get("share") if rep.get("share") is not None else (rule or {}).get("share")
        others = [x for x in rep.get("sources") or [] if x["involved"] < 1.0][:3]
        note = ("the damage the main skill deals, triggers (Cast on Critical from its crits, Cast on Minion Death from "
                "its minions, its own group's supports) or primes, over the boss DPS (THE USER, 9 Dec; "
                f"{MAIN_RULE_SWITCH}=half)")
        if others:
            note += "; not the main's: " + ", ".join(f"{x['name']} {x['dps']:,.0f} ({x['why']})" for x in others)
        return {"label": LABEL, "requested": f"> {INVOLVED_SHARE:.0%} from {', '.join(mains)}",
                "delivered": "no damage" if s is None else f"{s:.1%}", "ok": s is not None and s > INVOLVED_SHARE,
                "note": note, "rule": rule}
    names = ", ".join(mains)
    requested = (f"{names} deals more than any skill not named" if len(mains) == 1 else
                 f"each of {names} deals more than any skill not named")
    if rule is None:
        return {"label": LABEL, "requested": requested, "delivered": "no damage", "ok": False,
                "note": "no damage was read, so no named main out-damages anything", "rule": None}
    each = "; ".join(f"{m['name']} {m['involved']:,.0f} ({m['share']:.0%})" for m in rule["mains"])
    bar = (f"the biggest skill not named: {rule['bar_skill']} {rule['bar']:,.0f}" if rule["bar_skill"] else
           "no skill outside the named ones deals damage")
    short = [m["name"] for m in rule["mains"] if not m["involved"] > rule["bar"]]
    note = ("each named main's damage counts its own hits and damage over time, what it triggers (Cast on Critical "
            "from its crits, Cast on Minion Death from its minions dying, its own group's supports) and the payoffs it "
            "primes; the bar is the biggest skill you didn't name, counting only the part of it no named main is "
            "involved in (THE USER, 19 Dec: no fixed share, each named main must out-damage every skill you didn't "
            "name; a tie fails)")
    if short:
        note += f"; at or under the bar: {', '.join(short)}"
    return {"label": LABEL, "requested": requested, "delivered": f"{each}; {bar}", "ok": bool(rule["ok"]),
            "note": note, "rule": rule}


__all__ = ["own_split", "OWN_NOTE", "add_prime", "primed_uptimes", "primed_weight", "flammability_prime", "skill_table", "flag_text", "required_of", "rule_mode", "floor_on", "FLAG_LABEL", "classify", "weight_of", "share", "entry_rows", "report", "deficit", "check_row", "INVOLVED_SHARE",
           "NAMED_MAIN_SHARE", "LABEL", "combine", "verdict", "floor_short", "half_rule", "MAIN_RULE_SWITCH"]
