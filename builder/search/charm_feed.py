"""(ROLES3, ROLES2's design: the manager's 16 Dec ~07:05 row 2) Charms that feed Cast on Charm Use.

Why: Bijouborne's Cast on Charm Use gains Energy per charm charge USED (cast_on_using_charm_gain_X_centienergy_per_charm_
charge_used_on_using_charm; models.META_GEMS "charm"), and a charm is used only when its trigger fires (KeywordPopups 306
Charm: "used automatically ... when a specific condition is met"). finalize chooses charms (Gear.flask_fill) BEFORE the meta
holds a spell (light_supports seeds it), so a charm's what-if never sees the spell it would trigger, and run1's five charms
all trigger on a damage type some worst-case boss doesn't deal (POE2T28923: 0 uses each), so the meta's spell triggered 0
times. THE USER (15 Dec ~23:15): "cast on charm use can [add to DPS] as well, it entirely depends on what skill you socket
into it"; the repo's no-flat-rates rule: a player who takes the mechanic plays to feed it, so the search may pick a source
on purpose.

The round (after the light supports, so the meta's group is filled): with a Cast on Charm Use group enabled and the
equipped charms spending 0 charges a second (assumptions.charm_stats), each charm candidate whose OWN reading spends
charges against the worst-case boss (flasks.charm_charges_used: its trigger fires from the boss preset's landed hits and
what they bring, its charges pay for a use) is ranked by those charges; the best CHARM_FEED_TRIES are each tried for real
in the slot PoB's what-if likes best (a slot the user locked, owns or requires is never touched): the charm on, the meta's
spell taken out and chosen again by real trials at the Energy now read (Gems.granted_meta_round, only that group), and the
whole build judged on the fillers' checks (the score higher, no game-limit shortfall added, no floor further, the budget
held). The best is kept; else the build is restored. Rows say what each try gave (with / without). POE2_CHARM_FEED=0: off.
"""
from __future__ import annotations

import os
import re

from builder import clock
from builder.search.gems import EPSILON, LIGHT_SUPPORT_TRIES
from builder.search.state import OutOfTime

FEED_META = "Cast on Charm Use"
CHARM_FEED_TRIES = LIGHT_SUPPORT_TRIES  # (LOW, search effort: each try is a put, settle, a spell round and a weigh)
CHARM_FEED_SECONDS = 180.0  # (LOW, search effort: the round's own window, clamped by finalize's hard end)


def charm_feed_on(env=os.environ) -> bool:
    return env.get("POE2_CHARM_FEED", "1") != "0"


def feed_groups(build) -> list[dict]:
    """The enabled groups whose first gem is Cast on Charm Use (an item grants it: Bijouborne)."""
    return [g for g in build.groups() if g.get("enabled") and g.get("gems") and g["gems"][0]["name"] == FEED_META]


def kept_slot(build, slot: str, option, request) -> bool:
    """True for a slot the fill must not change: locked, or holding the user's own or a required item."""
    if slot in (getattr(build, "locked_slots", None) or ()):
        return True
    if option is None:
        return False
    from builder.search.gear import OWNED

    required = set(getattr(getattr(request, "require", None), "uniques", None) or [])
    return getattr(option, "confidence", None) == OWNED or getattr(option, "name", None) in required


def kept_why(build, slot: str, option, request) -> str:
    """(ROLES11, the manager's row 3: the note said "your Belt is your own, required or locked") WHICH of the three keeps
    `slot` (kept_slot's reasons, in its order): "locked", "your own (you own it)" or "required (your request names it)";
    "" for a slot kept_slot doesn't keep."""
    if slot in (getattr(build, "locked_slots", None) or ()):
        return "locked"
    if option is None:
        return ""
    from builder.search.gear import OWNED

    if getattr(option, "confidence", None) == OWNED:
        return "your own item"
    required = set(getattr(getattr(request, "require", None), "uniques", None) or [])
    return "required by your request" if getattr(option, "name", None) in required else ""


def firing(options: list, infos: list[dict], gain) -> list[tuple[float, str, object]]:
    """[(charges a second the charm alone spends against the boss, how, option)] for the candidates that spend any,
    the most first (flasks.charm_charges_used: its trigger, its charges, its duration)."""
    from builder.search.flasks import charm_charges_used

    out = []
    for option, info in zip(options, infos):
        if (info or {}).get("kind") != "Charm":
            continue
        spent, how = charm_charges_used([(info, option.raw)], gain)
        if spent > 1e-9:
            out.append((spent, how, option))
    out.sort(key=lambda r: (-r[0], getattr(r[2], "price", 0.0) or 0.0, r[2].name))
    return out


def spell_of(group: dict) -> str | None:
    return next((g["name"] for g in group["gems"][1:] if not g.get("support")), None)


def spell_rate(build, spell: str | None) -> float:
    if not spell:
        return 0.0
    try:
        return float((getattr(build, "trigger_rates", None) or {}).get(spell) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def charm_feed_round(search, deadline: float) -> list[dict]:
    """The round above. Returns its rows ({"slot", "charm", "was", "charges", "spell", "rate", "score", "kept", "why"})
    and leaves the build with the best try kept, or as it was."""
    from builder.search.assumptions import charm_stats
    from builder.search.flasks import CHARM_SLOTS, Charges
    from builder.search import wildwood10

    build, gear, gems = search.build, search.gear, search.gems
    rows: list[dict] = []
    search.charm_feed_rows = gems.charm_feed_rows = rows  # (Gems.role_notes reads them)
    if not charm_feed_on() or not feed_groups(build):
        return rows
    fed = float(charm_stats(build).get("_charm_charges") or 0.0)
    if fed > 1e-9:  # (the build's charms already feed it: their choice stays the fill's)
        # (ROLES5: every way out leaves a row, so the result says what the round did: THE USER's run1, POE2T28929)
        rows.append({"kept": False, "zero": False,
                     "why": f"the build's charms already spend {fed:.3f} charges a second against the boss, so the "
                            "charm feed left them as they are"})
        return rows
    gain = Charges.of(build)
    open_slots = [s for s in CHARM_SLOTS[:wildwood10.charm_slots(build, gear.charges.charm_limit)] if s in gear.slots]
    slots = [s for s in open_slots if not kept_slot(build, s, build.equipped.get(s), search.ctx.request)]
    if not slots:
        rows.append({"kept": False, "why": (
            f"every charm slot ({', '.join(open_slots) or 'none'}) holds a charm you own, one you required or a locked "
            "slot, and the charm feed never replaces those; they spend 0 charges against the worst-case boss (the tool's reading)"
            + fire_hint(gear, open_slots, gain, deadline))})
        return rows
    # each firing charm once, in the slot PoB's what-if likes best for it (its base not worn in another charm slot: a
    # second charm of a base adds no buff. (checked, ROLES7 18 Dec, AUDIT106 A67-441: PoB CalcPerform mergeCharms keys
    # the charm buff on item.baseName and mergeBuff keeps the larger of a matching pair, its affix lines still stack;
    # poe2wiki.net/wiki/Charm: of a matching pair whose condition is met, one activates at a time. No GGG line found:
    # MEDIUM. A second same-base charm whose AFFIXES help is not tried: a possible small UNDERCOUNT, LOW))
    best_of: dict[str, tuple[float, float, str, str, object]] = {}
    timed_out = False
    for slot in slots:
        if clock.now() > deadline:
            timed_out = True
            break
        worn = {getattr(o, "base", None) or getattr(o, "name", None) for s, o in build.equipped.items()
                if o is not None and s != slot and s in CHARM_SLOTS}
        options = [o for o in gear.candidates(slot) if gear.allowed(slot, o)
                   and (getattr(o, "base", None) or o.name) not in worn]
        fires = firing(options, gear.flask_info([o.raw for o in options]), gain)
        if not fires:
            continue
        top = fires[:max(CHARM_FEED_TRIES * 2, 1)]
        scores = gear.deltas(slot, [o.raw for _, _, o in top])
        for (spent, how, option), (score, _) in zip(top, scores):
            key = option.name
            if key not in best_of or score > best_of[key][1]:
                best_of[key] = (spent, gear.adjusted(score, option), slot, how, option)
    ranked = sorted(best_of.values(), key=lambda r: (-r[0], -r[1], r[4].name))[:CHARM_FEED_TRIES]
    if not ranked:
        rows.append({"kept": False, "why": (
            "the charm feed's time ran out before it found a charm to try" if timed_out else
            "no charm within the budget and the request fires against the worst-case boss (its trigger's events, its "
            "charges)")})
        return rows
    objective = build.objective
    from builder.search.gear import hard_count

    before, base_stats, spent0 = build.score, dict(build.stats), build.spent()
    hard = hard_count(objective.deficits(base_stats))
    weight = objective._weight(objective.deficits(base_stats))
    start = build.snapshot()
    unfed0 = dict(getattr(gems, "unfed_metas", {}) or {})
    best: tuple[float, dict, dict] | None = None
    for spent, _, slot, how, option in ranked:
        if clock.now() > deadline:
            break
        was = build.equipped.get(slot)
        gear.put(slot, option)
        gear.settle()
        if getattr(gear, "reweigh", None) is not None:
            gear.reweigh()
        spells = []
        for group in feed_groups(build):  # (the spell chosen again at the Energy the charm gives)
            names = [g["name"] for g in group["gems"] if g.get("support") or g is group["gems"][0]]
            if spell_of(group):
                gems.set_meta_gems(group, names)
            gems.unfed_metas.pop(group["index"], None)
        gems.granted_meta_round(deadline, fill=False, only={g["index"] for g in feed_groups(build)})
        for group in feed_groups(build):
            spell = spell_of(group)
            spells.append((spell, spell_rate(build, spell), group["index"]))
        ok = (build.score > before + EPSILON and hard_count(objective.deficits(build.stats)) <= hard
              and objective._weight(objective.deficits(build.stats)) <= weight + 1e-12
              and build.spent() <= max(search.ctx.budget, spent0) + 1e-9)
        row = {"slot": slot, "charm": option.name, "was": getattr(was, "name", None), "charges": round(spent, 4),
               "trigger": how, "spells": [(s, round(r, 4)) for s, r, _ in spells], "score": round(build.score, 4),
               "fed": [i for s, r, i in spells if s and r > 0],
               "before": round(before, 4), "kept": False,
               "why": "" if ok else ("the score not higher" if build.score <= before + EPSILON else
                                     "a floor, a game limit or the budget")}
        rows.append(row)
        if ok and (best is None or build.score > best[0]):
            best = (build.score, build.snapshot(), row)
        build.restore(start)
        gems.unfed_metas = dict(unfed0)
    if best is None:
        return rows
    build.restore(best[1])
    best[2]["kept"] = True
    # (fed now: no "triggers 0 times" note; a spell still at 0 keeps its note. The rates as the kept try read them: the
    # restore doesn't bring back build.trigger_rates, which hold the last try's, POE2T28926)
    for index in best[2].get("fed") or []:
        gems.unfed_metas.pop(index, None)
    return rows


def fire_hint(gear, slots: list[str], gain, deadline: float, most: int = 3) -> str:
    """(ROLES5) For a round that may not change any charm slot: the charms on offer that would spend charges against
    the boss there ("" with none, past the deadline, or on a reading error), the most first: the player's own choice."""
    if not slots or clock.now() > deadline:
        return ""
    try:
        slot = slots[0]
        options = [o for o in gear.candidates(slot) if gear.allowed(slot, o)]
        fires = firing(options, gear.flask_info([o.raw for o in options]), gain)[:most]
    except Exception:  # (a hint only: no reading, no hint)
        return ""
    if not fires:
        return ""
    return ("; charms that would fire there and feed its spell: "
            + ", ".join(f"{o.name} ({spent:.3f} charges a second: {how})" for spent, how, o in fires))


def plain_note(text: str) -> str:
    """(ROLES11) A note as THE USER reads it: report.display.plain (the ONE display filter, the manager's 19 Dec 10:03
    decision: applied at render time; the stored notes keep their tags)."""
    from builder.report.display import plain

    return plain(text)


def pct(gain: float) -> str:
    """(ROLES10, POE2T34245) A score change as THE USER reads it: "no change" under 0.05% (the notes said "-0.0%")."""
    return "no change" if abs(gain) < 0.0005 else f"{gain:+.1%}"


def feed_notes(rows: list[dict]) -> list[str]:
    """Plain result notes (with it / without it), for Gems.role_notes."""
    notes = []
    for row in rows or []:
        if not row.get("charm"):
            if row.get("why"):
                notes.append(f"{FEED_META}: {row['why']}"
                             + (", so its spell triggers 0 times" if row.get("zero", True) else "") + " (ROLES3)")
            continue
        spells = ", ".join(f"{s} {r:.3f} times a second" for s, r in row.get("spells") or [] if s) or "no spell"
        if row.get("kept"):
            notes.append(f"{FEED_META} casts its spell only when you use a charm: {row['charm']} was put in "
                         f"{row['slot']} (in place of {row['was'] or 'an empty slot'}) because it is used in the fight "
                         f"({row['trigger']}; {row['charges']:.3f} charges a second spent), so it triggers {spells}. "
                         f"Your score with it {row['score']}; without it (the charm it replaced) {row['before']}, where "
                         "the spell triggered 0 times (ROLES3)")
        else:
            notes.append(f"{FEED_META}: {row['charm']} in {row['slot']} was tried to make it cast ({spells}), but not "
                         f"kept: {row['why']} (score {row['score']} against {row['before']}) (ROLES3)")
    return notes


# (ROLES5; THE USER 17 Dec, Q-17-1: "the tool should definitely count charms into its calculations, and offer charms that
# give the player the most use in their build and shore up any weaknesses (thawing charm if there is no freeze
# protection, dousing if there is no ignite protection, rite of passage if extra damage is needed, etc.)") The fill
# (Gear.flask_fill) already picks a charm for an EMPTY slot by its whole-build score: the charm's uses against the boss
# (flasks.uses_per_second: its trigger after your "taken as", its charges, its effect), the ailments on you its effect
# covers (boss_hits.ailments_on_you reads the build's lines), its damage. A slot holding the player's OWN charm (an
# import, a slot pick), a required one or a locked slot is never changed: there, the same trials run as ADVICE. Each such
# slot's candidates are ranked by PoB's what-if, the best CHARM_ADVICE_TRIES put on for real (settle, the uptime weigh,
# the whole score, the fillers' checks), and the build restored. A row per slot whose best try scores higher: with it /
# without it (your charm). One slot at a time, the others as they are (two swaps together aren't tried: LOW).
# POE2_CHARM_ADVICE=0: off.
CHARM_ADVICE_TRIES = LIGHT_SUPPORT_TRIES  # (LOW, search effort: full tries for the WHOLE round, ROLES6)
CHARM_ADVICE_SECONDS = 180.0  # (LOW, search effort: its own window, clamped by finalize's hard end)
CHARM_ADVICE_GRACE = 2.0  # (PERF189: a try past the window stops at its next evaluation after this many seconds)
# (LOW, display only: POE2T31956 on run1 advised swaps worth +0.0% / +0.1%, noise beside the score's own settle) a row is
# shown only for a gain of at least this share of the score
CHARM_ADVICE_MIN_GAIN = 0.005


def stopped_try(build, deadline: float, fn) -> bool:
    """(PERF190 for TRAIN188; AUDIT106's FIX REQUEST 20 Dec 05:36, item 3) Run one try (put, settle, reweigh) under a hard
    stop at its round's window + CHARM_ADVICE_GRACE, as charm_advice_round's tries (PERF189): True when it ran, False when
    the stop cut it (the caller puts the build back and says so). An outer stop already armed earlier is kept."""
    armed = getattr(build, "stop_at", None)
    build.stop_at = deadline + CHARM_ADVICE_GRACE if armed is None else min(armed, deadline + CHARM_ADVICE_GRACE)
    try:
        fn()
        return True
    except OutOfTime:
        build.stopped = False
        return False
    finally:
        build.stop_at = armed


def charm_advice_on(env=os.environ) -> bool:
    return env.get("POE2_CHARM_ADVICE", "1") != "0"


def charm_advice_round(search, deadline: float) -> list[dict]:
    """The advice above. Returns rows ({"slot", "charm", "was", "score", "before", "why"}); the build is left as it was."""
    from builder.search.flasks import CHARM_SLOTS
    from builder.search.gear import hard_count
    from builder.search import wildwood10

    build, gear = search.build, search.gear
    rows: list[dict] = []
    search.charm_advice_rows = search.gems.charm_advice_rows = rows  # (Gems.role_notes reads them)
    if not charm_advice_on():
        return rows
    slots = [s for s in CHARM_SLOTS[:wildwood10.charm_slots(build, gear.charges.charm_limit)]
             if s in gear.slots and build.equipped.get(s) is not None
             and kept_slot(build, s, build.equipped.get(s), search.ctx.request)]
    objective = build.objective
    # (ROLES6, the manager's 17 Dec row 2: 868 s on run1 against the round's 180 s window) the CHEAP pass first: every
    # (slot, candidate) pair ranked by PoB's what-if (gear.deltas: the charm at its uptime share, the slot's own charm
    # out), each slot's gain over the build as it is; then only the CHARM_ADVICE_TRIES best pairs overall, one per slot
    # and one per base (a second of a base adds no buff: the evidence at charm_feed_round's base exclusion, A67-441),
    # get the full try (put, settle, the uptime weigh, the fillers' checks). Before: that many full
    # tries in EVERY slot (5 slots: 15 settles). A slot whose best what-if pair isn't among them isn't tried (LOW: the
    # what-if ranks it lower; named in a row when its what-if gain reaches CHARM_ADVICE_MIN_GAIN).
    timing = {"rank": 0.0, "tries": 0.0, "tried": 0}
    search.charm_advice_timing = timing
    t0 = clock.now()
    before = build.score
    pairs = []
    for slot in slots:
        if clock.now() > deadline:
            rows.append({"slot": slot, "why": "the advice's time ran out before this slot"})
            break
        was = build.equipped.get(slot)
        worn = {getattr(o, "base", None) or getattr(o, "name", None) for s, o in build.equipped.items()
                if o is not None and s != slot and s in CHARM_SLOTS}
        options = [o for o in gear.candidates(slot) if gear.allowed(slot, o)
                   and (getattr(o, "base", None) or o.name) not in worn
                   and (getattr(o, "base", None) or o.name) != (getattr(was, "base", None) or getattr(was, "name", None))]
        if not options:
            continue
        for (score, _), option in zip(gear.deltas(slot, [o.raw for o in options]), options):
            pairs.append((score - before, -(getattr(option, "price", 0.0) or 0.0), option.name, slot, option))
    pairs.sort(key=lambda r: (-r[0], -r[1], r[2], slots.index(r[3])))
    picked, used_slots, used_bases = [], set(), set()
    for pair in pairs:
        base = getattr(pair[4], "base", None) or pair[4].name
        if pair[3] in used_slots or base in used_bases:
            continue
        picked.append(pair)
        used_slots.add(pair[3])
        used_bases.add(base)
        if len(picked) >= CHARM_ADVICE_TRIES:
            break
    timing["rank"] = clock.now() - t0
    t1 = clock.now()
    base_stats, spent0 = dict(build.stats), build.spent()
    hard = hard_count(objective.deficits(base_stats))
    weight = objective._weight(objective.deficits(base_stats))
    start = build.snapshot()
    rates0 = dict(getattr(build, "trigger_rates", None) or {})  # (restore doesn't bring them back: POE2T28926)
    found, tries = [], []  # (ROLES7: tries = (slot, charm, score gain share, why not offered) for the trace)
    for _, _, _, slot, option in picked:
        if clock.now() > deadline:
            rows.append({"slot": slot, "why": "the advice's time ran out before this slot's try"})
            break
        was = build.equipped.get(slot)
        # (PERF189, the manager 20 Dec 05:31: never an unbounded step) the try runs under a hard stop at the window: one
        # try (put, settle, reweigh) on a heavy build outlasted it (POE2T35440: "play" 113.9 s with the advice). Cut
        # mid-way, the build goes back and the slot gets its row; the rows already found stay (partial beats empty)
        armed = getattr(build, "stop_at", None)
        build.stop_at = deadline + CHARM_ADVICE_GRACE if armed is None else min(armed, deadline + CHARM_ADVICE_GRACE)
        try:
            gear.put(slot, option)
            gear.settle()
            if getattr(gear, "reweigh", None) is not None:
                gear.reweigh()
        except OutOfTime:
            build.restore(start)
            build.trigger_rates = dict(rates0)
            build.stopped = False
            rows.append({"slot": slot, "why": "the advice's time ran out during this slot's try (the build as it was)"})
            timing["cut"] = slot
            break
        finally:
            build.stop_at = armed
        timing["tried"] += 1
        ok = (build.score > before + EPSILON and hard_count(objective.deficits(build.stats)) <= hard
              and objective._weight(objective.deficits(build.stats)) <= weight + 1e-12
              and build.spent() <= max(search.ctx.budget, spent0) + 1e-9)
        score = build.score
        build.restore(start)
        build.trigger_rates = dict(rates0)
        if ok and score >= before + abs(before) * CHARM_ADVICE_MIN_GAIN:
            found.append({"slot": slot, "charm": option.name, "was": getattr(was, "name", None),
                          "price": getattr(option, "price", None), "score": round(score, 4),
                          "before": round(before, 4), "why": ""})
        share = (score - before) / abs(before) if before else 0.0
        tries.append((slot, option.name, share,
                      "" if ok and score >= before + abs(before) * CHARM_ADVICE_MIN_GAIN else
                      ("a floor, a game limit or the budget" if score > before + EPSILON and not ok else
                       f"under the {CHARM_ADVICE_MIN_GAIN:.1%} shown" if ok else "the score not higher")))
    timing["tries"] = clock.now() - t1
    rows.extend(sorted(found, key=lambda r: slots.index(r["slot"])))
    left = sorted({p[3] for p in pairs if p[3] not in used_slots and p[0] >= abs(before) * CHARM_ADVICE_MIN_GAIN},
                  key=slots.index)
    if left:
        rows.append({"slot": ", ".join(left), "why": f"not tried: only the {CHARM_ADVICE_TRIES} swaps PoB's what-if "
                                                     "ranks best are tried for real (search effort)"})
    search.charm_advice_trace = advice_trace(search, slots, pairs, tries, before)
    # (PERF190 for TRAIN188: ROLES7's "none beats yours" is true only of a round that ran to its end; cut by its window,
    # the slots it didn't try have their own "time ran out" row instead)
    cut_short = timing.get("cut") or any("time ran out" in str(r.get("why", "")) for r in rows)
    if not found and slots and not cut_short:
        rows.append({"slot": ", ".join(slots) or "none", "why": search.charm_advice_trace["why"]})
    return rows


def advice_trace(search, slots: list[str], pairs: list, tries: list, before: float) -> dict:
    """(ROLES7, the manager 18 Dec 13:29: the advice must leave a trace) what the advice ranked (PoB's what-if over every
    candidate in each slot), what it tried for real and why nothing was offered, with the charm charges the build makes
    in a boss fight (the charges, not the triggers, are what limit a charm that fires: POE2T33382)."""
    best = [f"{p[2]} in {p[3]} ({pct(p[0] / abs(before) if before else 0.0)} estimated)" for p in pairs[:3]]
    tried = [f"{c} in {s} ({pct(g)}{': ' + w if w else ''})" for s, c, g, w in tries]
    charges = getattr(getattr(search, "gear", None), "charges", None)
    made = float(getattr(charges, "charm", 0.0) or 0.0) if charges is not None else 0.0
    why = (f"none of the {len(pairs)} charms on offer beats yours by {CHARM_ADVICE_MIN_GAIN:.1%} in your "
           f"{len(slots)} charm slot(s) (the best estimates: {'; '.join(best) or 'none'}; tried on the whole build: "
           f"{'; '.join(tried) or 'none'}). Your charms gain {made:.2f} charges a second in a boss fight"
           + (": with nothing refilling them, each fires only from the charges it starts with, so a charge source, "
              "not another charm, is what would make them count" if made <= 1e-9 else ""))
    return {"slots": list(slots), "ranked": len(pairs), "best": best, "tried": tried, "charges": round(made, 4),
            "why": why}


def advice_notes(rows: list[dict]) -> list[str]:
    """Plain result notes (with it / without it), for Gems.role_notes."""
    notes = []
    for row in rows or []:
        if not row.get("charm"):
            if row.get("why"):
                notes.append(f"Charm advice ({row['slot']}): {row['why']} (ROLES5)")
            continue
        gain = (row["score"] / row["before"] - 1) if row.get("before") else 0.0
        price = f", {row['price']:.2f} divine" if isinstance(row.get("price"), (int, float)) and row["price"] else ""
        notes.append(f"A better charm for your {row['slot']}: {row['charm']}{price}, in place of your "
                     f"{row['was'] or 'charm'}: your score with it {row['score']}, without it (your charm) "
                     f"{row['before']} ({pct(gain)}). Your own charm stays in the build code; the swap is yours to make "
                     "(ROLES5)")
    return notes


# (ROLES8; ROLES7's design, scratch/roles7/charm_charge_sources.md; THE USER 17 Dec: "the tool should definitely count
# charms into its calculations, and offer charms that give the player the most use in their build") A worn charm with no
# charge source fires only from its starting charges in a long boss fight (ROLES7 POE2T33382, THE USER's run1 + Lightning
# Coil: 0 charges a second, each charm up 0-3%, Cast on Charm Use 0.027 triggers/s), so another CHARM can't help; a
# charge SOURCE can. This round tries each source the build can take, for real, and the build is restored (advice: the
# player's choice): with it / without it rows naming the charms' uses a second and Cast on Charm Use's trigger rate.
# - Items: each slot that isn't a charm or flask slot and isn't kept (locked, your own or a required item: kept_slot)
#   whose candidates carry a charm-charge line (SOURCE_ITEM_LINES: "Charms gain N charges per Second", "Charms use no
#   Charges", Zerphi's "...granted to your Charms"): the best one put on (the whole item: what it replaces is lost).
# - Lines no item candidate carries, at the TOP of the line's range (LINE_SOURCES; the range in the row): the line's charges
#   alone, added to the charge model for the try (build.charm_charge_trial, Charges.of). LOW, named in the row: what
#   the line displaces (an affix slot, a jewel socket's other jewel, the points to Vale Shelter) isn't priced.
# Each source at its own value; no flat rate (CLAUDE.md). Sources (checked, ROLES8 18 Dec: game-27491293 Stats.json, the
# 19 ids holding "charm" + "charge", their Mods / PassiveSkills / SoulCoreStats / GrantedEffectStatSets holders; PoB 1.0
# overlay Mod*.lua / Uniques / ModRunes; the 1.0 tree; poe2db.tw/us/Charms + /us/Elevore 18 Dec; scratch/roles8/
# charge_sources_checked.md). Not offered, named: the Rune of Liberation's / Legacy of Elevore's BONDED 0.25 / 0.5 (a
# Bonded source needed), the 200-Tribute historic Abyss notable, a mutated Vaal unique's 0.5 (its unique not found), the
# upgraded amulet corruption 0.33-0.58 (which currency: not found): LOW. None of the 19 ids gives charm charges when hit
# (checked as above; poe2db 18 Dec: none either). Kill sources (Bounty, a charm's own "on kill") stay the preset's adds
# (packs.kill_stats). POE2_CHARGE_SOURCES=0: off.
CHARM_CHARGE_TRIAL = "charm_charge_trial"  # (the build attribute Charges.of adds to the charms' charges a second)
CHARGE_SOURCE_TRIES = 8  # (LOW, search effort: each try is a settle and a weigh; ROLES9: 6 -> 8 for the two new sources)
CHARGE_SOURCE_SECONDS = 180.0  # (LOW, search effort: its own window, clamped by finalize's hard end)
# (name, where, low, high): where = an item slot (offered only when that slot isn't kept) or "tree" / "jewel"
# (POE2T33701, run1 + Coil: 0.27 charges/s put the protective charms up 4-5%, the worn ones 5-10%: charges, not triggers,
# are the limit; "Charms use no Charges" lifts it. Elevore in 1.0 (poe2db 18 Dec; flasks.CHARMS_FREE, MECHC25; game Mods
# UniqueCharmsNoCharges1 / 2). When no helmet candidate carries it within the budget (POE2T33701: none), the line alone
# through build.charm_free_trial (Charges.of sets charms_free); the helmet it replaces isn't priced: LOW)
CHARM_FREE_TRIAL = "charm_free_trial"
NO_CHARGES = float("inf")
LINE_SOURCES = (
    ("Elevore's 'Charms use no Charges' (helmet unique)", "Helmet", NO_CHARGES, NO_CHARGES),
    ("Vale Shelter (tree notable)", "tree", 0.2, 0.2),
    ("a gloves essence suffix (HandWrapsEssenceGoldDropped1)", "Gloves", 0.13, 0.27),
    ("an amulet corruption (CorruptionCharmChargeGeneration1)", "Amulet", 0.08, 0.17),
    ("a belt prefix, Amanamu's (AbyssModBeltAmanamuPrefixCharmsGainChargesPerSecond)", "Belt", 0.1, 0.2),
    ("a radius jewel's 'of the Lightless' (AbyssModRadiusJewelPrefixCharmChargesPerSecond)", "jewel", 0.1, 0.1),
    # (ROLES9, RESEARCH129 (3): poe2db lists it on a Vaal-mutated Zerphi's Genesis; game ModItemExclusive
    # UniqueMutatedVaalCharmChargeGeneration "Charms gain 0.5 charges per Second", tag mutatedunique_vaal; the belt's
    # mutation is a chance, its price not read: LOW, the line alone)
    ("a Vaal-mutated Zerphi's Genesis (UniqueMutatedVaalCharmChargeGeneration)", "Belt", 0.5, 0.5),
)
# (ROLES9, RESEARCH129 (3); game 27491293 Mods / the overlay's ModCharm.lua) a charm's OWN suffix: FlaskFillCharges
# PerMinute1-3 "of the Foliage / Verdant / Sylvan", "Gains 0.15 / 0.2 / 0.25 Charges per Second" (PoB reads it as the
# charm's gainBase, flasks.charges_per_second: that charm only), and FlaskChanceRechargeOnKill1-3 "of the Medic /
# Doctor / Surgeon", "(21-35)% Chance to gain a charge when you kill an enemy" (flasks.local_kill_charges: kills only).
# Tried on each worn non-unique charm at once, at the top tier (the suffix it would displace not priced: LOW; one
# suffix a magic charm: the two tried apart).
OWN_SUFFIX = ("each worn charm's own 'of the Sylvan' suffix (FlaskFillChargesPerMinute1-3)", "Gains {:g} Charges per Second",
              0.15, 0.25)
OWN_KILL = ("each worn charm's own 'of the Surgeon' suffix (FlaskChanceRechargeOnKill1-3)",
            "{:g}% Chance to gain a charge when you kill an enemy", 21.0, 35.0)
OWN_LINE = re.compile(r"^gains \d+(?:\.\d+)? charges? per second$|^\d+(?:\.\d+)?% chance to gain a charge when you kill",
                      re.I | re.M)
# (ROLES9, RESEARCH129 (3)) SCALERS: "N% increased Charm Charges gained" (PoB CharmChargesGained; "increased Flask and
# Charm Charges gained", charges_gained_+%, reaches it too) multiply the charges the charms GAIN, so they are tried only
# when the build (or the best source tried) makes some: 0 x anything is 0. At the top of each range (LOW, as LINE_SOURCES)
CHARM_GAIN_TRIAL = "charm_gain_trial"  # (the build attribute Charges.of adds to charm_gain_inc, %)
SCALER_SOURCES = (
    ("a belt suffix 'increased Charm Charges gained' (BeltIncreasedCharmChargesGained1-6)", "Belt", 5.0, 40.0),
    ("a jewel's 'increased Charm Charges gained' (JewelCharmChargesGained)", "jewel", 8.0, 12.0),
)
SCALER_TRIES = 2  # (LOW, search effort)
# (ROLES9, RESEARCH129 (1)/(3)) KILL-ONLY sources: the own "on kill" suffix (OWN_KILL) and the Bounty support
# (support_charm_charges_gained_+%_final_from_killing_blow; flasks.BOUNTY_STATS reads it when the build has it). In a
# fight with no add kills (gain.add_kills 0: every preset but the King's totems / Atziri's acolytes, RESEARCH129 (2);
# a mapping request kills packs) they give 0, so they are named, not tried. (ROLES10, the manager 19 Dec 05:36 (2)) With
# kills (a mapping request's packs, a preset's adds) the BOUNTY support is TRIED in the main skill (bounty_try), in place
# of its least valuable support. Bounty, not Charm Bounty: Charm Bounty, Life / Mana Bounty and Bounty II can't be had
# (checked: context.GONE_GEMS, COV23's two sources: no Gemcutting row + the wiki's item data, removed 0.3.0; 1.0.0.md
# 1195-1196 brings none back and says "Bounty II: Can no longer be obtained"; live.json 1.0 (game-27491293) gives
# "drops (uncut gem tier 2)" to Bounty alone, the others only a support weight). The 1.0 Bounty gives 5 + 10 charm
# charges a kill (1.0.0.md 1195; flasks.BOUNTY_10_FLAT, read by flasks.bounty_charges when the main group holds it).
# (ROLES9, RESEARCH129 (3)) NOT charm sources, never offered: "Flasks gain N charges per second", "Flasks gain a Charge
# every N seconds", "Gain a Flask Charge when you deal a Critical Hit", "N% increased Flask Charges gained" (checked:
# PoB maps them to FlaskChargesGenerated / FlaskChargesGained / FlaskChargeOnCritChance, never the Charm* mods, ModParser
# 951-964 / 5547-5587, CalcSections 1968-1970; poe2db /us/Charms 18 Dec lists them flask-only; Charges.charges_per_second
# adds gain.flask / flask_on_crit only to a non-Charm; UNVERIFIED in game). SOURCE_ITEM_LINES match "Charms ..." only.
FLASK_ONLY_LINES = re.compile(r"^flasks gain|flask charge when you deal a critical|increased flask charges gained", re.I | re.M)
BOUNTY_TRY = "Bounty"  # (ROLES10: the 1.0 reworked support; BOUNTY_TRY's note above)
SOURCE_PER_SECOND = re.compile(r"^charms gain (\d+(?:\.\d+)?) charges? per second$", re.I | re.M)
SOURCE_ITEM_LINES = (SOURCE_PER_SECOND,
                     re.compile(r"^charms use no charges$", re.I | re.M),
                     re.compile(r"of charges consumed by used life flasks are granted to your charms", re.I))


def charge_sources_on(env=os.environ) -> bool:
    return env.get("POE2_CHARGE_SOURCES", "1") != "0"


def item_charges(raw: str) -> float:
    """How much an item's charm-charge lines give, for ranking: charges a second, "no charges" first (inf), Zerphi's 0.01."""
    if SOURCE_ITEM_LINES[1].search(raw or ""):
        return float("inf")
    got = sum(float(m.group(1)) for m in SOURCE_PER_SECOND.finditer(raw or ""))
    return got if got > 0 else (0.01 if SOURCE_ITEM_LINES[2].search(raw or "") else 0.0)


def charm_state(search) -> dict:
    """The worn charms' uses a second against the boss, Cast on Charm Use's spells' trigger rates, the charm charges a
    second the build makes, and the score: one side of a with / without row."""
    from builder.search.flasks import CHARM_SLOTS, Charges, uptime, uses_per_second

    build, gear = search.build, search.gear
    gain = Charges.of(build)
    uses = []
    for slot in CHARM_SLOTS[:getattr(gain, "charm_limit", len(CHARM_SLOTS))]:
        option = build.equipped.get(slot)
        if option is None:
            continue
        info = gear.flask_info([option.raw])[0] or {}
        try:  # (its share of the fight up: under conditions.SWITCH_ON (7%) a charm's effect isn't counted at all)
            up = round(float(uptime(info, gain, None, option.raw)), 4)
        except Exception:  # noqa: BLE001 (a stand-in charge reading: no share shown)
            up = None
        uses.append((option.name, round(float(uses_per_second(info, gain, option.raw, None)[0]), 4), up))
    spells = [(s, round(spell_rate(build, s), 4)) for g in feed_groups(build) if (s := spell_of(g))]
    return {"score": round(build.score, 4), "uses": uses, "spells": spells, "charges": round(charm_charges(gain), 4)}


def charm_charges(gain) -> float:
    """(ROLES10, POE2T34244) The charges a second a charm gains from every source, kills and Bounty's included
    (flasks.charges_per_second with no charm's own base): the per-second lines alone (gain.charm) read 0.00 beside a
    Bounty trial that made the charms fire 12 times as often. A stand-in reading: gain.charm."""
    from builder.search.flasks import charges_per_second

    try:
        return float(charges_per_second({"kind": "Charm"}, gain, None))
    except (AttributeError, TypeError):
        return float(getattr(gain, "charm", 0.0) or 0.0)


def charge_source_round(search, deadline: float) -> list[dict]:
    """The round above. Rows ({"source", "where", "value", "with", "without", "kept", "why"}); the build left as it was."""
    from builder.search.flasks import CHARM_SLOTS, FLASK_SLOTS, Charges
    from builder.search.gear import hard_count

    build, gear = search.build, search.gear
    rows: list[dict] = []
    search.charge_source_rows = search.gems.charge_source_rows = rows  # (Gems.role_notes reads them)
    if not charge_sources_on():
        return rows
    if not any(build.equipped.get(s) is not None for s in CHARM_SLOTS):
        return rows
    objective = build.objective
    without = charm_state(search)
    before, spent0 = build.score, build.spent()
    hard = hard_count(objective.deficits(dict(build.stats)))
    weight = objective._weight(objective.deficits(dict(build.stats)))
    request = search.ctx.request
    tries, covered = [], set()
    for slot in [s for s in gear.slots if s not in CHARM_SLOTS and s not in FLASK_SLOTS]:
        if kept_slot(build, slot, build.equipped.get(slot), request) or clock.now() > deadline:
            continue
        have = item_charges(getattr(build.equipped.get(slot), "raw", "") or "")
        found = [(item_charges(o.raw), o) for o in gear.candidates(slot) if gear.allowed(slot, o)]
        found = [(v, o) for v, o in found if v > max(have, 0.0)]
        if not found and slot in {w for _, w, _, _ in LINE_SOURCES}:
            rows.append({"source": f"an item for {slot}", "where": slot, "kept": False, "not_tried": "no_item",
                         "count": len(gear.candidates(slot)),
                         "why": f"none of the {len(gear.candidates(slot))} {slot} item(s) within the budget carries a "
                                "charm-charge line, so the line alone is tried below"})
        if found:
            value, option = max(found, key=lambda r: (r[0], -(getattr(r[1], "price", 0.0) or 0.0), r[1].name))
            tries.append(("item", option.name, slot, value, option))
            covered.add(slot)
    for name, where, low, high in LINE_SOURCES:
        if where in covered:
            continue
        if where in gear.slots and kept_slot(build, where, build.equipped.get(where), request):
            rows.append({"source": name, "where": where, "kept": False, "not_tried": "kept",
                         "held": kept_why(build, where, build.equipped.get(where), request),
                         "why": f"your {where} is {kept_why(build, where, build.equipped.get(where), request)}: not "
                                f"tried (the line {low:g}-{high:g} a second would need that item changed)"})
            continue
        tries.append(("line", name, where, high, (low, high)))
    gain0 = Charges.of(build)
    charm_slots = usable_charm_slots(search)
    own = own_suffix_copies(build, charm_slots, OWN_SUFFIX[1].format(OWN_SUFFIX[3]))
    if own:
        tries.append(("own", OWN_SUFFIX[0], "charms", OWN_SUFFIX[3], own))
    kills = float(getattr(gain0, "add_kills", 0.0) or 0.0)
    if kills > 0:  # (the preset's adds or a mapping request's packs: packs.kill_stats via Charges.of)
        own_kill = own_suffix_copies(build, charm_slots, OWN_KILL[1].format(OWN_KILL[3]))
        if own_kill:  # (ranked by its own charges at the fight's kills: chance x kills a second, a charge each)
            tries.append(("own_kill", OWN_KILL[0], "charms", OWN_KILL[3] / 100 * kills, own_kill))
        found, why = bounty_try(search, kills)
        if found is not None:
            tries.append(found)
        else:
            rows.append({"source": f"the {BOUNTY_TRY} support (charm charges on kill)", "where": "your main skill",
                         "kept": False, "why": why})
    else:
        rows.append({"source": f"{OWN_KILL[0]} and the {BOUNTY_TRY} support", "where": "charms / your main skill",
                     "kept": False,
                     "why": "they give charges only when you kill, and a lone boss has nothing else to kill: 0 here "
                            "(a charm regains charges only from kills, RESEARCH129; a mapping request counts its packs)"})
    tries.sort(key=lambda t: -min(t[3], 1e9))
    start = build.snapshot()
    rates0 = dict(getattr(build, "trigger_rates", None) or {})

    def trial(kind, name, where, value, what, under=None) -> bool:
        def put() -> None:
            if under is not None:  # (a scaler tried on a source's charges: the source on first)
                _apply(search, under[0], under[2], under[3], under[4])
            _apply(search, kind, where, value, what)
            gear.settle()
            if getattr(gear, "reweigh", None) is not None:
                gear.reweigh()

        if not stopped_try(build, deadline, put):  # (PERF190: cut mid-try: the build back, a row, the round ends)
            _clear(build)
            build.restore(start)
            build.trigger_rates = dict(rates0)
            gear.charges = Charges.of(build)
            rows.append({"source": name, "where": where, "kept": False,
                         "why": "the round's time ran out during this try (the build as it was)"})
            return False
        with_it = charm_state(search)
        ok = (build.score > before + EPSILON and hard_count(objective.deficits(build.stats)) <= hard
              and objective._weight(objective.deficits(build.stats)) <= weight + 1e-12
              and build.spent() <= max(search.ctx.budget, spent0) + 1e-9)
        _clear(build)
        build.restore(start)
        build.trigger_rates = dict(rates0)
        gear.charges = Charges.of(build)  # (the trial's charges out of the gear's reading)
        shown = ("Charms use no Charges" if value == NO_CHARGES else f"{value:g}%" if kind == "scale" else
                 f"{value:g} chance x kills" if kind == "own_kill" else
                 f"about {value:.3g} charges a second from kills" if kind == "support" else f"{value:g}")
        rows.append({"source": name + (f" (with {under[1]})" if under is not None else ""), "where": where, "kind": kind,
                     "value": shown, "range": what if kind in ("line", "scale") else
                     (OWN_SUFFIX[2], OWN_SUFFIX[3]) if kind == "own" else (OWN_KILL[2], OWN_KILL[3])
                     if kind == "own_kill" else None,
                     "price": getattr(what, "price", None) if kind == "item" else None,
                     "with": with_it, "without": without, "kept": ok,
                     "why": "" if ok else ("the score not higher" if with_it["score"] <= before + EPSILON else
                                           "a floor, a game limit or the budget")})
        return True

    cut = False
    for kind, name, where, value, what in tries[:CHARGE_SOURCE_TRIES]:
        if clock.now() > deadline:
            rows.append({"source": name, "where": where, "kept": False, "why": "the round's time ran out before it"})
            cut = True
            break
        if not trial(kind, name, where, value, what):
            cut = True
            break
    for kind, name, where, value, _ in tries[CHARGE_SOURCE_TRIES:]:
        rows.append({"source": name, "where": where, "kept": False,
                     "why": f"not tried: only the {CHARGE_SOURCE_TRIES} largest sources are tried (search effort)"})
    # (SCALER_SOURCES' note) on the build's own charges, else on the per-second source that gave the charms the most
    tried = [r for r in rows if "with" in r and r.get("kind") in ("item", "line", "own")
             and r["value"] != "Charms use no Charges" and (r["with"].get("charges") or 0.0) > 0]
    under = None
    if (without.get("charges") or 0.0) <= 1e-9 and tried:
        best = max(tried, key=lambda r: (r["with"]["charges"], sum(u[1] for u in r["with"]["uses"])))
        under = next((t for t in tries if t[1] == best["source"] and t[2] == best["where"]), None)
    if (without.get("charges") or 0.0) <= 1e-9 and under is None:
        rows.append({"source": "'increased Charm Charges gained' (belt, jewel, 'Flask and Charm Charges gained')",
                     "where": "Belt / jewel", "kept": False,
                     "why": "it multiplies the charges your charms gain, and they gain none: 0 (tried only with a source)"})
    elif not cut:
        for name, where, low, high in SCALER_SOURCES[:SCALER_TRIES]:
            if clock.now() > deadline:
                rows.append({"source": name, "where": where, "kept": False, "why": "the round's time ran out before it"})
                break
            if where in gear.slots and kept_slot(build, where, build.equipped.get(where), request):
                rows.append({"source": name, "where": where, "kept": False, "not_tried": "kept",
                             "held": kept_why(build, where, build.equipped.get(where), request),
                             "why": f"your {where} is {kept_why(build, where, build.equipped.get(where), request)}: "
                                    "not tried"})
                continue
            if not trial("scale", name, where, high, (low, high), under):
                break
    search.charge_source_tries = tries  # (weakness_round pairs its charm with the best of these)
    return rows


# (ROLES8; THE USER 18 Dec, overruling the per-boss reading (the manager 15:31; memory poe2-build-priorities), verbatim:
# "they shouldn't be picked against specific bosses, they should be picked to shore up the overall build. if a build has
# no ailment threshold increases, then dousing/thawing/grounding charms should score higher. if ailment threshold isn't
# the build's biggest weakness, then maybe anti-stun/slow charms are the right direction. if the build is having issues
# hitting the required DPS floor, then maybe rite of passage is the right choice, along with some other damage-oriented
# charms.") So the offer ranks the BUILD's weaknesses, not a boss's triggers:
# - a missed DPS gate (the request's dps_gate over PoB's FullDPS / CombinedDPS, constraints' dps_check): first, its
#   weight 1 + the share short (a request floor missed outweighs a protection gap: THE USER's ordering);
# - each ailment on you (Ignite, Freeze, Shock, Bleed, Poison): (1 - your avoidance) / (1 + your Ailment Threshold over
#   maximum Life - 1): 1.0 with no avoidance and no threshold increase (PoB's AilmentThreshold and <Ailment>AvoidChance,
#   bridge chargeGain; the threshold's base as maximum Life: MEDIUM-LOW);
# - Stun: the same from your Stun Threshold and Stun avoidance; Slow: (1 - your Chill avoidance) x your Slowing Potency
#   on you (ROLES9: slow_potency).
# Ties keep THE USER's order: Ignite, Freeze, Shock, then Bleed, Poison, Stun, Slow. The weights are a RANKING rule from
# THE USER's words, not a game number (MEDIUM-LOW). Each of the WEAKNESS_TRIES biggest with a weight of at least
# WEAKNESS_MIN gets the charm that covers it (WEAKNESS_CHARMS: each base's buff is that protection, PoB 1.0
# Bases/flask.lua; damage: the charm PoB's what-if ranks highest that isn't protective, Rite of Passage among them) put in
# an empty charm slot, else in place of the worn charm used least (yours too: advice, restored), with the charge source
# that made the charms fire most when the build makes ~0 charm charges (charges are the limit: POE2T33701 / 33702). A row
# each, offered by the weakness whatever the score does, the score with it and without it shown. POE2_CHARM_WEAKNESS=0: off.
WEAKNESS_CHARMS = {"Ignite": "Dousing", "Freeze": "Thawing", "Shock": "Grounding", "Bleed": "Staunching",
                   "Poison": "Antidote", "Stun": "Stone", "Slow": "Silver"}
PROTECTIVE_BASES = tuple(WEAKNESS_CHARMS.values())
WEAKNESS_TRIES = 3  # (LOW, search effort: each try is a put, a settle and a weigh)
# (POE2T33704: run1's 1,124 Ailment Threshold against 2,247 Life read "no increase" by luck) a player's base Ailment
# Threshold is HALF their Life (checked: KeywordPopups 262 AilmentThreshold "By default a player's Ailment Threshold is
# equal to half their Life", game-27491293; PoB CalcSetup 73, AilmentThreshold BASE 50% of Life); the base Stun Threshold
# is maximum Life (KeywordPopups "Your base Stun Threshold is equal to your maximum Life")
AILMENT_THRESHOLD_BASE = 0.5
THRESHOLD_NOISE = 0.01  # (LOW, rounding: a threshold within 1% of its base is "no increase", THE USER's tie order kept)
WEAKNESS_MIN = 0.5  # (LOW, ranking rule: a weakness at half or more of "no protection at all")
WEAKNESS_SECONDS = 240.0  # (LOW, search effort)


def charm_weakness_on(env=os.environ) -> bool:
    return env.get("POE2_CHARM_WEAKNESS", "1") != "0"


# (ROLES9, row 4; ROLES8's open "Slowing Potency reductions not read: LOW") the Slow weakness x the build's Slowing
# Potency on it: Chill is a Slow (KeywordPopups Chill: "an Ailment that Slows"; Slow: "modifiers from Debuffs that cause
# actions to take longer"), so "N% reduced Slowing Potency of Debuffs on You" shrinks every Slow on you, Chill included,
# and "Your speed is unaffected by Slows" removes them. PoB leaves the potency lines unparsed (statmap base_slow_potency_
# +%: "PoB's parseMod leaves the line unsupported"; it parses only the unaffected line, as UnaffectedBySlows); read with recovery's own readers (SLOW_POTENCY / NO_SLOW_POTENCY, as Overencumbrance),
# the "if you've used a Charm Recently" and "while you have a Totem" lines at their share of the fight
# (assumptions.charm_slow_texts), the Spirit of the Ox's too (missing6.ox_slow_texts). "... while Sprinting" not read: LOW.
def slow_potency(build) -> tuple[float, str]:
    """(the multiplier on Slows on you, 0 .. , how)."""
    from builder.search import flasks, recovery

    try:
        texts = [t.strip() for t in flasks._texts(build)]
    except Exception:  # noqa: BLE001 (a stand-in build with no source lines: none read)
        return 1.0, "no Slowing Potency line read"
    how = ""
    try:
        from builder.search import assumptions

        texts, how = assumptions.charm_slow_texts(build, texts)
        texts = [t.strip() for t in texts]
    except Exception:  # noqa: BLE001 (a stand-in build: the conditional lines left out)
        texts = [t for t in texts if not recovery.CHARM_SLOW_POTENCY.match(t)]
    if any(recovery.NO_SLOW_POTENCY.match(t) for t in texts):
        return 0.0, "your speed is unaffected by Slows"
    potency = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                  for t in texts if (m := recovery.SLOW_POTENCY.match(t)))
    scale = max(1.0 + potency / 100.0, 0.0)
    return scale, (f"Slowing Potency on you {potency:+g}% (x{scale:.2f})" + (f"; {how}" if how else "")
                   if potency else "no Slowing Potency reduction")


# (ROLES10, the manager 19 Dec 06:09 (1)) the weakness in words THE USER reads: what happens to you, what protects you
AILMENT_VERB = {"Ignite": "Ignited", "Freeze": "Frozen", "Shock": "Shocked", "Bleed": "made to Bleed",
                "Poison": "Poisoned", "Stun": "Stunned"}


def weak_plain(name: str, avoid: float, up: float, what: str, threshold: float) -> str:
    verb = AILMENT_VERB.get(name, name)
    if avoid <= 0 and up <= 0:
        return (f"nothing protects you from being {verb}: no chance to avoid it, and your {what} ({threshold:,.0f}) "
                "has nothing added to its base")
    return (f"you can still be {verb}: {avoid:.0f}% chance to avoid it, {what} {threshold:,.0f}"
            + (f" ({up:+.0%} over its base)" if up > 0 else " (nothing added to its base)"))


def build_weaknesses(build, request) -> list[dict]:
    """[{"weakness", "weight", "how"}] the build's weaknesses a charm can cover, the biggest first (the note above)."""
    data = build.call("chargeGain") or {}
    life = float(data.get("life") or 0.0)
    out = []
    gate = float(getattr(request, "dps_gate", None) or 0.0)
    if gate > 0:
        # (SEARCHB48, the false-DPS class) the headline's own DPS: PoB's CombinedDPS is the selected skill part's, and a
        # build with no damage source read that as its DPS (POE2T37277: 2,126 where nothing dealt damage)
        score, whose = getattr(getattr(build, "objective", None), "dps", None), "the result's own number"
        if score is not None:
            dps = float(score(build.stats))
        else:
            got, whose = build.call("stats", fields=["FullDPS", "CombinedDPS"]) or {}, "PoB's number"
            dps = float((got.get("FullDPS") if got.get("FullDPS") is not None else got.get("CombinedDPS")) or 0.0)
        if dps < gate:
            out.append({"weakness": "DPS", "weight": 1.0 + (1.0 - dps / gate),
                        "how": f"your DPS {dps:,.0f} is under the DPS gate {gate:,.0f} ({whose})",
                        "plain": f"your damage ({dps:,.0f} DPS) is below the {gate:,.0f} DPS you asked for"})

    def guard(name: str, avoid: float, threshold: float, what: str, base: float = 1.0) -> dict:
        up = max(threshold / (life * base) - 1.0, 0.0) if life > 0 else 0.0
        up = 0.0 if up < THRESHOLD_NOISE else up  # (POE2T33705: PoB's 1,124 over a 1,123.5 base read as +0.04%)
        avoid = min(max(avoid, 0.0), 100.0)
        return {"weakness": name, "weight": (1.0 - avoid / 100.0) / (1.0 + up),
                "how": f"{avoid:.0f}% {name} avoidance, {what} {threshold:,.0f} against its base {life * base:,.0f} "
                       f"({'no increase' if up <= 0 else f'+{up:.0%}'})",
                "plain": weak_plain(name, avoid, up, what, threshold)}

    avoid = data.get("ailmentAvoid") or {}
    threshold = float(data.get("ailmentThreshold") or 0.0)
    for ailment in ("Ignite", "Freeze", "Shock", "Bleed", "Poison"):
        out.append(guard(ailment, float(avoid.get(ailment) or 0.0), threshold, "Ailment Threshold",
                         AILMENT_THRESHOLD_BASE))
    out.append(guard("Stun", float(data.get("stunAvoid") or 0.0), float(data.get("stunThreshold") or 0.0),
                     "Stun Threshold"))
    chill = min(max(float(avoid.get("Chill") or 0.0), 0.0), 100.0)
    potency, potency_how = slow_potency(build)
    out.append({"weakness": "Slow", "weight": (1.0 - chill / 100.0) * potency,
                "how": f"{chill:.0f}% Chill avoidance, {potency_how}",
                "plain": ("nothing keeps Chill and other Slows off you" if chill <= 0 and potency >= 1.0 else
                          f"Slows still slow you ({chill:.0f}% chance to avoid Chill; {potency_how})")})
    order = ["DPS", *WEAKNESS_CHARMS]
    return sorted(out, key=lambda w: (-round(w["weight"], 6), order.index(w["weakness"])))


def _apply(search, kind: str, where: str, value: float, what) -> None:
    """One charge source on for a try: an item put on, a charm copy with its own suffix in each charm slot ("own" /
    "own_kill"), or a line's charges ("line") / gain increase ("scale") added to the charge model."""
    build, gear = search.build, search.gear
    if kind == "item":
        gear.put(where, what)
        return
    if kind in ("own", "own_kill"):
        for slot, option in what:
            gear.put(slot, option)
        return
    if kind == "support":  # (ROLES10: bounty_try's main group, Bounty in)
        index, gems_now = what
        build.set_group(index=index, gems=gems_now)
        return
    attr, val = ((CHARM_GAIN_TRIAL, value) if kind == "scale" else (CHARM_FREE_TRIAL, True) if value == NO_CHARGES
                 else (CHARM_CHARGE_TRIAL, value))
    setattr(build, attr, val)
    for step in (getattr(gear, "sync_flasks", None), getattr(build, "refresh", None)):
        if step is not None:  # (the charge state re-read, the build committed again with the trial's charges)
            step()


def bounty_try(search, kills: float) -> tuple[tuple | None, str]:
    """(ROLES10) The Bounty support in the main skill's group, as a try for the round: (("support", name, where, the
    charges a second it ranks by, (group index, its gems with Bounty in)), "") or (None, why not). It takes the place of
    the main group's least valuable support (a what-if removal of each; a required one is never taken out); a group
    already holding a Bounty-family support (one per skill, R102-17), a skill Bounty can't support (Hits only), a banned
    or unpriced gem, or a level the attributes can't reach: not tried, said. Ranked at BOUNTY_10_FLAT a kill (LOW: the
    10 charges 4 s later counted in full, as flasks.bounty_charges)."""
    from builder.search.flasks import BOUNTY_10_FLAT

    build, gems = search.build, search.gems
    group = build.main_group() if hasattr(build, "main_group") else None
    if group is None or not group.get("gems"):
        return None, "no main skill group to put it in"
    main = group["gems"][0]["name"]
    names = [g["name"] for g in group["gems"]]
    taken = set().union(*(gems.families(n) for n in names[1:])) if len(names) > 1 else set()
    if gems.families(BOUNTY_TRY) & taken or BOUNTY_TRY in names:
        return None, f"{main} already holds a Bounty support (one per skill): its charges are counted"
    if BOUNTY_TRY not in gems.candidates(group["index"], build.groups()):
        return None, (f"{main} can't take {BOUNTY_TRY} here (it supports skills that Hit; or it's banned, already "
                      "used, or has no price)")
    level = gems.usable_level(BOUNTY_TRY)
    if level is None:
        return None, f"the build's attributes don't reach any level of {BOUNTY_TRY}"
    required = set(getattr(gems, "required_supports", set()) or set())
    slots = [i + 1 for i, g in enumerate(group["gems"]) if g.get("support") and g["name"] not in required]
    if not slots:
        return None, f"every support in {main} is one you asked for: none is taken out for {BOUNTY_TRY}"
    scored = build.gem_deltas([{"group": group["index"], "slot": i, "remove": True} for i in slots])
    out = max(zip((sc for sc, _ in scored), slots))[1]
    new = build._group_gems(group) if hasattr(build, "_group_gems") else [dict(g) for g in group["gems"]]
    new[out - 1] = {"name": BOUNTY_TRY, "level": level, "quality": new[out - 1].get("quality", 0)}
    name = f"the {BOUNTY_TRY} support in {main}, in place of {group['gems'][out - 1]['name']}"
    return ("support", name, "your main skill", BOUNTY_10_FLAT * kills, (group["index"], new)), ""


def _clear(build) -> None:
    for attr in (CHARM_CHARGE_TRIAL, CHARM_FREE_TRIAL, CHARM_GAIN_TRIAL):
        if hasattr(build, attr):
            delattr(build, attr)


def usable_charm_slots(search) -> list[str]:
    """The charm slots the build can activate (POE2T33704: never past its charm limit)."""
    from builder.search import wildwood10
    from builder.search.flasks import CHARM_SLOTS

    limit = getattr(getattr(search.gear, "charges", None), "charm_limit", 0) or 0
    return [s for s in CHARM_SLOTS[:wildwood10.charm_slots(search.build, limit)] if s in search.gear.slots]


def own_suffix_copies(build, slots: list[str], line: str) -> list[tuple[str, object]]:
    """[(slot, the worn charm with `line` as its own suffix)] for each worn NON-unique charm in `slots` that has no
    charge suffix of its own yet (OWN_LINE); a Normal charm made Magic (a suffix needs it)."""
    import copy
    import dataclasses

    out = []
    for slot in slots:
        option = build.equipped.get(slot)
        raw = getattr(option, "raw", "") or ""
        if option is None or getattr(option, "unique", False) or "rarity: unique" in raw.lower() or OWN_LINE.search(raw):
            continue
        new_raw = (raw.replace("Rarity: NORMAL", "Rarity: MAGIC").rstrip("\n") + "\n" + line).lstrip("\n")
        if dataclasses.is_dataclass(option):
            out.append((slot, dataclasses.replace(option, raw=new_raw)))
            continue
        from builder.search.context import ItemOption

        try:  # (POE2T33706: a wrapper around an ItemOption, which copy.copy can't copy) an ItemOption from its fields
            kw = {f.name: getattr(option, f.name) for f in dataclasses.fields(ItemOption) if hasattr(option, f.name)}
            out.append((slot, ItemOption(**{**kw, "raw": new_raw})))
        except TypeError:  # (a stand-in option without ItemOption's fields)
            twin = copy.copy(option)
            twin.raw = new_raw
            out.append((slot, twin))
    return out


# (ROLES9, RESEARCH129 (5); THE USER's memory "rite of passage if extra damage is needed" read with it) a damage charm
# helps a DPS weakness only if its trigger fires in the fight. Golden Charms (Rite of Passage among them: Bases/flask.lua
# implicit "Used when you kill a Rare or Unique enemy") fire only on that kill: against a lone pinnacle boss, only at its
# death, when the fight is over (checked, RESEARCH129: game BaseItemTypes + Mods, every 1.0 charm trigger stat holder;
# the preset adds are Normal, MonsterVarieties: no rarity mod; poe2db /us/Charms agrees; whether Atziri's phase change or
# the King's form change counts as a Unique kill: UNVERIFIED, not counted). So for a boss request a kill-triggered charm
# is never offered for DPS; a mapping request (packs.is_mapping_build: Rares in the packs, memory mapping-requests-packs)
# keeps it, PoB's what-if deciding. Every other candidate is kept only if flasks.uses_per_second reads uses against this
# fight (the boss's elemental hits, its ailments, a Deflect through "Use a Random Charm"; its charges): one that never
# fires can't raise the damage, whatever a what-if with its buff always on says.
def fires_in_fight(search, options: list) -> tuple[list, list[str]]:
    """(the options whose trigger fires in this fight, the names of those that don't)."""
    from builder.search import packs
    from builder.search.flasks import KILL_TRIGGER, Charges, uses_per_second

    if not options:
        return [], []
    build = search.build
    try:
        mapping = bool(packs.is_mapping_build(build))
    except Exception:  # noqa: BLE001 (a stand-in build: a boss request)
        mapping = False
    gain = Charges.of(build)
    infos = search.gear.flask_info([o.raw for o in options])
    kept, unfired = [], []
    for option, info in zip(options, infos):
        raw = (getattr(option, "raw", "") or "").lower()
        golden = KILL_TRIGGER in raw or "golden charm" in f"{option.name} {getattr(option, 'base', '')}".lower()
        if golden and not (KILL_TRIGGER in raw and float(getattr(gain, "random_charm", 0.0) or 0.0) > 0):  # (U454: your Deflected Hits use it then)
            (kept if mapping else unfired).append(option if mapping else option.name)
            continue
        if float(uses_per_second(info or {}, gain, option.raw, None)[0]) > 0:
            kept.append(option)
        else:
            unfired.append(option.name)
    return kept, unfired


def unfired_why(unfired: list[str]) -> str:
    if not unfired:
        return ""
    golden = [n for n in unfired if "golden" in n.lower() or "rite of passage" in n.lower()]
    other = [n for n in unfired if n not in golden]
    return ("; not offered: " + "; ".join(
        ([f"{', '.join(sorted(set(golden)))}: a Golden Charm fires only when you kill a Rare or Unique, so against a lone "
          "boss only at its death, when the fight is over"] if golden else [])
        + ([f"{len(set(other))} charm(s) whose trigger never fires in this fight or that have no charges for it "
            f"({', '.join(sorted(set(other))[:4])}{', ...' if len(set(other)) > 4 else ''})"] if other else [])))


def weakness_round(search, deadline: float) -> list[dict]:
    """The offer above. Rows ({"weakness", "weight", "how", "charm", "slot", "was", "source", "with", "without",
    "why"}); the build left as it was."""
    from builder.search.flasks import CHARM_SLOTS, Charges

    build, gear = search.build, search.gear
    rows: list[dict] = []
    search.weakness_rows = search.gems.weakness_rows = rows  # (Gems.role_notes reads them)
    if not charm_weakness_on():
        return rows
    from builder.search import wildwood10

    # (POE2T33704: a charm put in "Charm 6", past the build's charm limit of 5, where it is never active) the slots
    # the build can use, as charm_advice_round
    slots = [s for s in CHARM_SLOTS[:wildwood10.charm_slots(build, getattr(gear.charges, "charm_limit", 0))]
             if s in gear.slots]
    if not slots:
        return rows
    weak = [w for w in build_weaknesses(build, search.ctx.request) if w["weight"] >= WEAKNESS_MIN][:WEAKNESS_TRIES]
    if not weak:
        rows.append({"weakness": None, "why": "no weakness a charm covers is at half of 'no protection' or more"})
        return rows
    without = charm_state(search)
    used = {u[0]: u[1] for u in without["uses"]}
    sources = [r for r in (getattr(search, "charge_source_rows", None) or []) if "with" in r]
    tries = getattr(search, "charge_source_tries", None) or []
    source = None
    if sources and without.get("charges", 0.0) <= 1e-9:
        best = max(sources, key=lambda r: sum(u[1] for u in r["with"]["uses"]))
        source = next((t for t in tries if t[1] == best["source"] and t[2] == best["where"]), None)
    start = build.snapshot()
    rates0 = dict(getattr(build, "trigger_rates", None) or {})
    taken: set[str] = set()
    cut = False
    for w in weak:
        if cut:
            break
        if clock.now() > deadline:
            rows.append({**w, "why": "the round's time ran out before it"})
            break
        empty = [s for s in slots if build.equipped.get(s) is None]
        worn = [s for s in slots if build.equipped.get(s) is not None
                and not any(b in build.equipped[s].name for b in PROTECTIVE_BASES)]
        slot = empty[0] if empty else (min(worn, key=lambda s: (used.get(build.equipped[s].name, 0.0), slots.index(s)))
                                       if worn else None)
        if slot is None:
            rows.append({**w, "why": "every charm slot already holds a protective charm"})
            continue
        others = {getattr(o, "base", None) or o.name for s, o in build.equipped.items()
                  if o is not None and s != slot and s in CHARM_SLOTS}
        options = [o for o in gear.candidates(slot) if gear.allowed(slot, o) and o.name not in taken
                   and (getattr(o, "base", None) or o.name) not in others]
        unfired: list = []
        if w["weakness"] == "DPS":
            options = [o for o in options if not any(b in o.name for b in PROTECTIVE_BASES)]
            options, unfired = fires_in_fight(search, options)
            scored = gear.deltas(slot, [o.raw for o in options]) if options else []
            # (POE2T33705: every charm's what-if was ~0 and a plain Golden Charm, which never fires on a lone boss, was
            # offered) only a charm PoB's what-if says raises the score
            ranked = [o for (sc, _), o in sorted(zip(scored, options), key=lambda r: (-r[0][0], r[1].name))
                      if sc > build.score + EPSILON]
        else:
            ranked = sorted([o for o in options if WEAKNESS_CHARMS[w["weakness"]] in o.name],
                            key=lambda o: (getattr(o, "price", 0.0) or 0.0, o.name))
        if not ranked:
            rows.append({**w, "why": (f"no charm on offer raises your DPS in {slot} (within your budget)"
                                      + unfired_why(unfired)
                                      if w["weakness"] == "DPS" else
                                      f"no {WEAKNESS_CHARMS[w['weakness']]} charm on offer for {slot} within the budget")})
            continue
        was, flat = build.equipped.get(slot), []
        # (POE2T33707, run1 + Coil: a Topaz Charm's what-if beat the score, the full try read +0.0%, and it was offered
        # for the DPS weakness) a DPS charm is offered only when the FULL try raises the score; the next ranked are tried
        # (WEAKNESS_TRIES at most). A protective charm is offered for its weakness whatever the score (THE USER 18 Dec).
        for option in ranked[:WEAKNESS_TRIES if w["weakness"] == "DPS" else 1]:
            taken.add(option.name)
            def put() -> None:
                if source is not None:
                    _apply(search, source[0], source[2], source[3], source[4])
                gear.put(slot, option)
                gear.settle()
                if getattr(gear, "reweigh", None) is not None:
                    gear.reweigh()

            if not stopped_try(build, deadline, put):  # (PERF190: cut mid-try: the build back, a row, the round ends)
                _clear(build)
                build.restore(start)
                build.trigger_rates = dict(rates0)
                rows.append({**w, "why": "the round's time ran out during this charm's try (the build as it was)"})
                cut = True
                break
            with_it = charm_state(search)
            _clear(build)
            build.restore(start)
            build.trigger_rates = dict(rates0)
            if w["weakness"] == "DPS" and with_it["score"] <= without["score"] + EPSILON:
                flat.append(option.name)
                continue
            rows.append({**w, "charm": option.name, "slot": slot, "was": getattr(was, "name", None),
                         "price": getattr(option, "price", None), "source": source[1] if source else None,
                         "with": with_it, "without": without, "why": ""})
            break
        else:
            rows.append({**w, "why": f"no charm on offer raises your DPS in {slot} when tried on the full build ("
                                     f"{', '.join(flat)}: +0.0%; PoB's what-if had them higher)" + unfired_why(unfired)})
    gear.charges = Charges.of(build)
    return rows


def weakness_notes(rows: list[dict]) -> list[str]:
    """Plain result notes, for Gems.role_notes. (ROLES10, the manager 19 Dec 06:09 (1)) In THE USER's words: what is
    weak, the charm offered and where, why it helps, what it needs (a charge source), the score with / without; no
    weights or internal readings (the rows keep them)."""
    notes = []
    for row in rows or []:
        weak = row.get("plain") or row.get("how") or ""
        if not row.get("charm"):
            if row.get("why"):
                head = f" ({weak})" if row.get("weakness") else ""
                notes.append(f"Charm for a weakness{head}: {row['why']} (ROLES8)")
            continue
        up = next((u[2] for u in row["with"]["uses"] if u[0] == row["charm"] and len(u) > 2), None)
        before, after = row["without"].get("score") or 0.0, row["with"].get("score") or 0.0
        gain = (after / before - 1) if before else 0.0
        place = f"your {row['was']}" if row.get("was") else "an empty slot"
        needs = (f" It needs charges to fire: {plain_source(row['source'])} would feed your charms (tried with it)."
                 if row.get("source") else "")
        if isinstance(up, float) and up <= 0 and row["weakness"] != "DPS":
            fires = (" It fires only when a boss inflicts that on you, and the boss this build is scored against "
                     "doesn't, so it is there for the bosses that do.")
        elif isinstance(up, float):
            fires = f" It would be active {up:.0%} of the fight."
        else:
            fires = ""
        notes.append(f"Weakness: {weak}. Offered: a {row['charm']} in {row['slot']}, in place of {place}.{fires}{needs}"
                     f" Your score with it {after}, without it {before} ({pct(gain)}): offered to cover the weakness, "
                     "not for the score; the swap is yours to make (ROLES8)")
    return notes


# (ROLES10, the manager 19 Dec 05:36 (4): notes THE USER can read) a game-file id in brackets after a source's name
# ("(AbyssModBeltAmanamuPrefixCharmsGainChargesPerSecond)", "(FlaskFillChargesPerMinute1-3)") is left out of the notes;
# the rows keep it for traces
GAME_ID = re.compile(r" \((?:[A-Z][a-z0-9]+){2,}[A-Za-z0-9]*(?:-\d+)?\)")


def plain_source(name: str) -> str:
    return GAME_ID.sub("", name or "")


def sources_headline(rows: list[dict]) -> str | None:
    """(ROLES10) One plain note first: how many charges the charms gain in this fight now, why, what the round tried
    and what came of it."""
    tried = [r for r in rows or [] if "with" in r]
    if not tried:
        return None
    charges = float(tried[0]["without"].get("charges") or 0.0)
    now = (f"Your charms gain {charges:.2f} charges a second in this fight" if charges > 1e-9 else
           "Your charms gain no charges during this fight: a charm refills only when you kill something (a lone boss "
           "gives no kill until it dies) or from a line that adds charges every second")
    kept = sorted((r for r in tried if r.get("kept")), key=lambda r: -(r["with"].get("score") or 0.0))
    if kept:
        best = kept[0]
        before = tried[0]["without"].get("score") or 0.0
        gain = (best["with"]["score"] / before - 1) if before else 0.0
        end = (f"Worth taking: {plain_source(best['source'])} ({pct(gain)})"
               + (f", and {len(kept) - 1} more below" if len(kept) > 1 else "") + ".")
    else:
        end = ("None of them raises your score: your charms would be used more, but what they do doesn't move your "
               "DPS or a defence floor here (an effect up under 7% of the fight isn't counted).")
    return (f"{now}. Each charge source your build could take was tried for real ({len(tried)}; with / without rows "
            f"below). {end} (ROLES10)")


def not_tried_note(rows: list[dict]) -> str:
    """(ROLES11, the manager 19 Dec row 3; ROLES10's handover (c): 18 notes on run1, 5 of them "not tried") ONE line for
    the sources not tried because the slot is kept (kept_why: locked, your own or required, said which) or because no
    item within the budget carries the line (the line alone is tried in its place)."""
    kept: dict[tuple[str, str], list[str]] = {}
    none: list[tuple[str, int]] = []
    for row in rows or []:
        if row.get("not_tried") == "kept":
            kept.setdefault((row.get("where", ""), row.get("held") or "kept"), []).append(
                plain_source(row.get("source", "")))
        elif row.get("not_tried") == "no_item":
            none.append((row.get("where", ""), int(row.get("count") or 0)))
    parts = [f"your {where} is {held}, so {len(names)} line(s) for it weren't tried ({'; '.join(names)})"
             for (where, held), names in kept.items()]
    if none:
        parts.append(f"no {' / '.join(w for w, _ in none)} item within your budget carries a charm-charge line "
                     f"({' / '.join(str(n) for _, n in none)} looked at), so the line alone is tried instead")
    return ("Charm charges not tried: " + "; ".join(parts)) if parts else ""


def source_notes(rows: list[dict]) -> list[str]:
    """Plain result notes (with it / without it), for Gems.role_notes; (ROLES10) a headline first."""
    def side(state: dict) -> str:
        # (ROLES10, POE2T34245: every charm at 3 decimals a second, the score again: hard to read) the charms used at
        # all, in uses a minute, and the share of the fight each is up; Cast on Charm Use's casts a minute
        used = [r for r in state.get("uses") or [] if r[1] > 0]
        uses = ", ".join(f"{r[0]} {r[1] * 60:.1f} times a minute" + (f" (up {r[2]:.0%})" if len(r) > 2 and r[2] is not None
                                                                     else "") for r in used) or "none"
        spells = "; ".join(f"Cast on Charm Use triggers {s} {r * 60:.1f} times a minute" for s, r in state.get("spells") or [])
        return (f"your charms gain {state.get('charges', 0.0):.2f} charges a second; used: {uses}"
                + (f"; {spells}" if spells else ""))

    headline = sources_headline(rows)
    notes = [headline] if headline else []
    folded = not_tried_note(rows)  # (ROLES11, the manager's row 3: the not-tried rows in one line)
    if folded:
        notes.append(folded)
    for row in rows or []:
        if row.get("not_tried") in ("kept", "no_item"):
            continue
        row = {**row, "source": plain_source(row.get("source", ""))}
        if "with" not in row:
            if row.get("why"):
                notes.append(f"Charm charges ({row['source']}): {row['why']} (ROLES8)")
            continue
        before, after = row["without"].get("score") or 0.0, row["with"].get("score") or 0.0
        gain = (after / before - 1) if before else 0.0
        what = (f"{row['source']} in {row['where']}" + (f", {row['price']:.2f} divine" if row.get("price") else "")
                if row.get("kind") == "item" else f"{row['source']} (a charge source and a protective charm together)"
                if row.get("kind") == "combo" else
                f"{row['source']} ({row['value']}: 5 charm charges a kill and 10 more 4 s later, 1.0 patch notes; the "
                "support it takes out is read by the score)" if row.get("kind") == "support" else
                f"{row['source']} at the top tier (its range {row['range'][0]:g}-{row['range'][1]:g}"
                + (" a second" if row.get("kind") == "own" else "% chance on a kill") + ", on each worn non-unique charm; "
                "what that suffix would replace isn't counted)" if row.get("kind") in ("own", "own_kill") else
                f"{row['source']} at {row['value']} increased (its range {row['range'][0]:g}-{row['range'][1]:g}%; it "
                "multiplies the charges your charms gain; what it would replace isn't counted)" if row.get("kind") == "scale"
                else (f"{row['source']} (the line alone" if row["value"] == "Charms use no Charges" else
                 f"{row['source']} at {row['value']} a second (its range {row['range'][0]:g}-{row['range'][1]:g}")
                + "; the "
                f"line's charges alone, what it would replace isn't counted)")
        verdict = "worth taking" if row.get("kept") else (
            "it doesn't raise your score" if row.get("why") == "the score not higher" else
            f"not offered ({row.get('why')})")
        notes.append(f"Charm charges: {what}: {verdict} ({pct(gain)}). With it: {side(row['with'])}. Without it: "
                     f"{side(row['without'])} (ROLES8)")
    return notes
