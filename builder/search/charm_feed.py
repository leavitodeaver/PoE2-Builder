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
            notes.append(f"{FEED_META}: {row['charm']} put in {row['slot']} (was {row['was'] or 'empty'}) so a charm "
                         f"fires against the boss ({row['charges']:.3f} charges a second spent: {row['trigger']}); it "
                         f"triggers {spells}. With it the build scores {row['score']}; without it (the charm it "
                         f"replaced) {row['before']}, the spell triggered 0 times (ROLES3)")
        else:
            notes.append(f"{FEED_META}: tried {row['charm']} in {row['slot']} ({row['charges']:.3f} charges a second, "
                         f"{spells}): not kept, {row['why']} ({row['score']} vs {row['before']}) (ROLES3)")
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
# (LOW, display only: POE2T31956 on run1 advised swaps worth +0.0% / +0.1%, noise beside the score's own settle) a row is
# shown only for a gain of at least this share of the score
CHARM_ADVICE_MIN_GAIN = 0.005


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
        gear.put(slot, option)
        gear.settle()
        if getattr(gear, "reweigh", None) is not None:
            gear.reweigh()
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
    if not found and slots:
        rows.append({"slot": ", ".join(slots) or "none", "why": search.charm_advice_trace["why"]})
    return rows


def advice_trace(search, slots: list[str], pairs: list, tries: list, before: float) -> dict:
    """(ROLES7, the manager 18 Dec 13:29: the advice must leave a trace) what the advice ranked (PoB's what-if over every
    candidate in each slot), what it tried for real and why nothing was offered, with the charm charges the build makes
    in a boss fight (the charges, not the triggers, are what limit a charm that fires: POE2T33382)."""
    best = [f"{p[2]} in {p[3]} ({(p[0] / abs(before) if before else 0.0):+.1%} what-if)" for p in pairs[:3]]
    tried = [f"{c} in {s} ({g:+.1%}{': ' + w if w else ''})" for s, c, g, w in tries]
    charges = getattr(getattr(search, "gear", None), "charges", None)
    made = float(getattr(charges, "charm", 0.0) or 0.0) if charges is not None else 0.0
    why = (f"no charm on offer beats yours by {CHARM_ADVICE_MIN_GAIN:.1%}: {len(pairs)} charm(s) ranked by PoB's what-if "
           f"over {len(slots)} slot(s) (best: {'; '.join(best) or 'none'}); tried for real: {'; '.join(tried) or 'none'}"
           f". Your charms gain {made:.2f} charges a second in a boss fight"
           + (" (no charm-charge source: each fires from its starting charges only, so a charge source, not another "
              "charm, is what would make them count)" if made <= 1e-9 else ""))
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
        notes.append(f"Charm advice: {row['charm']}{price} in {row['slot']} in place of your {row['was'] or 'charm'}: "
                     f"with it the build scores {row['score']}; without it (your charm) {row['before']} "
                     f"({gain:+.1%}). Your charm is kept in the code; the swap is yours to make (ROLES5)")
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
CHARGE_SOURCE_TRIES = 6  # (LOW, search effort: each try is a settle and a weigh)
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
)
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
    return {"score": round(build.score, 4), "uses": uses, "spells": spells,
            "charges": round(float(getattr(gain, "charm", 0.0) or 0.0), 4)}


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
            rows.append({"source": f"an item for {slot}", "where": slot, "kept": False,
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
            rows.append({"source": name, "where": where, "kept": False,
                         "why": f"your {where} is your own, required or locked: not tried (the line {low:g}-{high:g} a "
                                "second would need that item changed)"})
            continue
        tries.append(("line", name, where, high, (low, high)))
    tries.sort(key=lambda t: -min(t[3], 1e9))
    start = build.snapshot()
    rates0 = dict(getattr(build, "trigger_rates", None) or {})
    for kind, name, where, value, what in tries[:CHARGE_SOURCE_TRIES]:
        if clock.now() > deadline:
            rows.append({"source": name, "where": where, "kept": False, "why": "the round's time ran out before it"})
            break
        if kind == "item":
            gear.put(where, what)
        else:
            setattr(build, CHARM_FREE_TRIAL if value == NO_CHARGES else CHARM_CHARGE_TRIAL,
                    True if value == NO_CHARGES else value)
            for step in (getattr(gear, "sync_flasks", None), getattr(build, "refresh", None)):
                if step is not None:  # (the charge state re-read, the build committed again with the trial's charges)
                    step()
        gear.settle()
        if getattr(gear, "reweigh", None) is not None:
            gear.reweigh()
        with_it = charm_state(search)
        ok = (build.score > before + EPSILON and hard_count(objective.deficits(build.stats)) <= hard
              and objective._weight(objective.deficits(build.stats)) <= weight + 1e-12
              and build.spent() <= max(search.ctx.budget, spent0) + 1e-9)
        for attr in (CHARM_CHARGE_TRIAL, CHARM_FREE_TRIAL):
            if hasattr(build, attr):
                delattr(build, attr)
        build.restore(start)
        build.trigger_rates = dict(rates0)
        gear.charges = Charges.of(build)  # (the trial's charges out of the gear's reading)
        rows.append({"source": name, "where": where, "kind": kind,
                     "value": "Charms use no Charges" if value == NO_CHARGES else f"{value:g}",
                     "range": what if kind == "line" else None, "price": getattr(what, "price", None) if kind == "item" else None,
                     "with": with_it, "without": without, "kept": ok,
                     "why": "" if ok else ("the score not higher" if with_it["score"] <= before + EPSILON else
                                           "a floor, a game limit or the budget")})
    for kind, name, where, value, _ in tries[CHARGE_SOURCE_TRIES:]:
        rows.append({"source": name, "where": where, "kept": False,
                     "why": f"not tried: only the {CHARGE_SOURCE_TRIES} largest sources are tried (search effort)"})
    rows.extend(protect_with_source(search, tries, rows, start, rates0, before, hard, weight, spent0, deadline))
    return rows


# (ROLES8, POE2T33702 on run1 + Coil; THE USER 17 Dec: "thawing charm if there is no freeze protection, dousing if there
# is no ignite protection") A protective charm (its base's buff: immunity to the ailment that triggers it, PoB 1.0
# Bases/flask.lua) is up a few % without a charge source (run1: 1.3%, 3.8-4.7% at 0.27 charges/s, under the 7%
# switch-on) and 17-33% with "Charms use no Charges", while the worn Ruby / Sapphire fire 0 times against the worst case.
# So after the single tries: the source that made the worn charms fire most, TOGETHER with each protective charm whose
# trigger fires against the boss that inflicts its ailment (flasks.protect_read: the build lacks that protection, else
# its rate is 0), in place of the worn charm used least (one of each base; your own charm too: advice, restored).
# At most PROTECT_TRIES. A row each: with it / without it.
PROTECTIVE_BASES = ("Thawing", "Dousing", "Grounding", "Staunching", "Antidote")
PROTECT_TRIES = 3  # (LOW, search effort)


def _apply(search, kind: str, where: str, value: float, what) -> None:
    build, gear = search.build, search.gear
    if kind == "item":
        gear.put(where, what)
        return
    setattr(build, CHARM_FREE_TRIAL if value == NO_CHARGES else CHARM_CHARGE_TRIAL,
            True if value == NO_CHARGES else value)
    for step in (getattr(gear, "sync_flasks", None), getattr(build, "refresh", None)):
        if step is not None:
            step()


def _clear(build) -> None:
    for attr in (CHARM_CHARGE_TRIAL, CHARM_FREE_TRIAL):
        if hasattr(build, attr):
            delattr(build, attr)


def protect_with_source(search, tries: list, rows: list, start, rates0: dict, before: float, hard, weight,
                        spent0: float, deadline: float) -> list[dict]:
    """The combined tries above; the build left as `start`."""
    from builder.search.flasks import CHARM_SLOTS, Charges, uses_per_second
    from builder.search.gear import hard_count

    build, gear = search.build, search.gear
    tried = [r for r in rows if "with" in r]
    if not tried or clock.now() > deadline:
        return []
    best = max(tried, key=lambda r: sum(u[1] for u in r["with"]["uses"]))
    spec = next((t for t in tries if t[1] == best["source"] and t[2] == best["where"]), None)
    if spec is None:
        return []
    kind, name, where, value, what = spec
    used = {u[0]: u[1] for u in best["with"]["uses"]}
    worn = [(s, build.equipped[s]) for s in CHARM_SLOTS if s in gear.slots and build.equipped.get(s) is not None]
    worn = [(s, o) for s, o in worn if not any(b in o.name for b in PROTECTIVE_BASES)]
    if not worn:
        return []
    slot, was = min(worn, key=lambda so: (used.get(so[1].name, 0.0), CHARM_SLOTS.index(so[0])))
    others = {getattr(o, "base", None) or o.name for s, o in build.equipped.items()
              if o is not None and s != slot and s in CHARM_SLOTS}
    _apply(search, kind, where, value, what)
    gain = Charges.of(build)
    options = [o for o in gear.candidates(slot) if gear.allowed(slot, o) and any(b in o.name for b in PROTECTIVE_BASES)
               and (getattr(o, "base", None) or o.name) not in others]
    infos = gear.flask_info([o.raw for o in options]) if options else []
    ranked, bases = [], set()
    for rate, option in sorted(((float(uses_per_second(i or {}, gain, o.raw, None)[0]), o)
                                for o, i in zip(options, infos)), key=lambda r: (-r[0], r[1].name)):
        base = getattr(option, "base", None) or option.name
        if rate > 1e-9 and base not in bases:
            ranked.append(option)
            bases.add(base)
    _clear(build)
    build.restore(start)
    build.trigger_rates = dict(rates0)
    out = []
    objective = build.objective
    for option in ranked[:PROTECT_TRIES]:
        if clock.now() > deadline:
            out.append({"source": f"{name} + {option.name}", "where": slot, "kept": False,
                        "why": "the round's time ran out before it"})
            break
        _apply(search, kind, where, value, what)
        gear.put(slot, option)
        gear.settle()
        if getattr(gear, "reweigh", None) is not None:
            gear.reweigh()
        with_it = charm_state(search)
        ok = (build.score > before + EPSILON and hard_count(objective.deficits(build.stats)) <= hard
              and objective._weight(objective.deficits(build.stats)) <= weight + 1e-12
              and build.spent() <= max(search.ctx.budget, spent0) + 1e-9)
        _clear(build)
        build.restore(start)
        build.trigger_rates = dict(rates0)
        out.append({"source": f"{name} + {option.name} in {slot} (in place of your {was.name})", "where": slot,
                    "kind": "combo", "value": best["value"], "range": best.get("range"), "with": with_it,
                    "without": best["without"], "kept": ok,
                    "why": "" if ok else ("the score not higher" if with_it["score"] <= before + EPSILON else
                                          "a floor, a game limit or the budget")})
    gear.charges = Charges.of(build)
    return out


def source_notes(rows: list[dict]) -> list[str]:
    """Plain result notes (with it / without it), for Gems.role_notes."""
    def side(state: dict) -> str:
        uses = ", ".join(f"{r[0]} {r[1]:.3f}/s" + (f" (up {r[2]:.0%})" if len(r) > 2 and r[2] is not None else "")
                         for r in state.get("uses") or []) or "no charm"
        spells = "; ".join(f"Cast on Charm Use triggers {s} {r:.3f} times a second" for s, r in state.get("spells") or [])
        return (f"charms gain {state.get('charges', 0.0):.2f} charges a second, used {uses}"
                + (f"; {spells}" if spells else "") + f"; score {state.get('score')}")

    notes = []
    for row in rows or []:
        if "with" not in row:
            if row.get("why"):
                notes.append(f"Charm charges ({row['source']}): {row['why']} (ROLES8)")
            continue
        before, after = row["without"].get("score") or 0.0, row["with"].get("score") or 0.0
        gain = (after / before - 1) if before else 0.0
        what = (f"{row['source']} in {row['where']}" + (f", {row['price']:.2f} divine" if row.get("price") else "")
                if row.get("kind") == "item" else f"{row['source']} (a charge source and a protective charm together)"
                if row.get("kind") == "combo" else
                (f"{row['source']} (the line alone" if row["value"] == "Charms use no Charges" else
                 f"{row['source']} at {row['value']} a second (its range {row['range'][0]:g}-{row['range'][1]:g}")
                + "; the "
                f"line's charges alone, what it displaces not priced: LOW)")
        verdict = "worth taking" if row.get("kept") else (
            f"not better ({row.get('why')}: a charm effect up under 7% of the fight isn't counted, and one that "
            "doesn't move your DPS or a floor (a resistance already capped, a curse that can't land) adds nothing)")
        notes.append(f"Charm charges: {what}: {verdict} ({gain:+.1%}). With it: {side(row['with'])}. Without it: "
                     f"{side(row['without'])} (ROLES8)")
    return notes
