"""(U330, part B) The quick turn: every part of a build filled once, as a stage of its own that the plan pays for
(POE2_SEARCH_QUICK_TURN=1, OFF). Coarse, then fine: something that helps in every place, by the skill's tags and with
cheap rares, so that the fine turns have more time to go over each choice.

It is the quick first pass that exists (coarse_fill), changed in three ways:

- It has its own time, before the improving rounds. The pass as it was ran only if the plan left those rounds more than
  5 s, which it doesn't at 10 minutes.
- Its order and its forms are those with which the finish filled a build in POE2T39913: the passive points first (score
  -80.8 to -58.3 in 5 s), then the gear, which then finds its attributes (to +8.8 in 45 s), then the supports. The pass as
  it was began with the supports and left the points to later: on the same skill it got from -70.1 to -47.8 in 57 s.
- Nothing stays empty for a reason: side groups that deal damage get their picks too, and a tree without a jewel socket
  takes the nearest one, with a quick rare in it. The fine turns may replace every pick.

What the steps ask is what-ifs alone. The items' batches made real trials of their best few beside them (Build.reassume):
on one engine six items took 75 s with them (score -60.4 to 6.9) and all ten 38 s without (to 9.5; Ice Shot, 30 Dec 2026).
And the effects that are up for part of the fight are read after each step that put something in, plainly (PLAIN's note), and in no
settling: each read every one that had just appeared (Search.follow_uptimes), 12.8 s after the gear alone.

Each step has an end by the clock, by its weight; one that is stopped keeps what it found (inner.kept_stop). The setups
the probes ranked best get their quick turn, one for each engine and two at least, and the choice falls between whole
builds.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from typing import Any

from builder import clock

SWITCH = "POE2_SEARCH_QUICK_TURN"
# (POE2_SEARCH_PLAIN_WEIGHING=1, OFF: the improving tasks too, and the finish up to its last steps) An effect that is up for part of the fight is read with one plain
# recalculation off and one on (Search.weigh_plain). A weighing applies every model after each of them until they rest: 10.9 s
# against 0.6 s for nine effects of a Comet build, where the two that lower the damage read 0.8597 and 0.8325 at rest, 0.8605 and
# 0.8333 plain (30 Dec 2026). "floors": with one pass of the models for the requirements' reading, every effect off at once, where one
# counts through them alone (the boss's Shock). The finish's "uptimes" step and its passes weigh at rest (weigh_exactly): a
# delivered number is no plain one.
PLAIN = "POE2_SEARCH_PLAIN_WEIGHING"
# "feed": a main that lives on something the build doesn't make (Raise Zombie: corpses) deals nothing, and every step then chooses
# blind: gear, 114 points and its supports were in before the Spirit step happened to bring a skill that hits (30 Dec 2026). Its
# weight: three trials took 6.3 s until Sacrifice and a Skeletal Sniper fed it, two were too few; what it leaves goes on
HUNGRY = 10.0  # damage a second: under it a bare build's main lives on what it lacks (LOW: bare, at level 90, Raise Zombie and Summon
# Squire read 0, Comet 63, Essence Drain 341). Over it there is no feeding: Comet's Infused cast is an extra, and looking for its
# Infusions took 17 of 55 s; the finish asks for them on the whole build (Search.starved_finish)
FED = 2.0  # what a main with a little damage is fed with stays only where that at least doubles it (LOW). Siphon Elements, a hundredth
# of a bare Comet's score, took five supports' attributes and 30 Spirit through a whole search (POE2T39933)
STEPS = ("feed", "passives", "gear", "supports", "spirit", "ascendancy", "jewels", "flasks", "gem levels")
# The steps' parts of the time (LOW: from their seconds on one engine of a shared PC: 114 points 12 s, ten items 38 s, two
# groups' supports 5 s, the ascendancy 4 s). What a step leaves goes to those behind it
WEIGHTS = {"feed": 14.0, "passives": 4.0, "gear": 11.0, "supports": 6.0, "ascendancy": 3.0, "jewels": 3.0, "flasks": 1.5, "spirit": 3.0,
           "gem levels": 0.5, "paid supports": 2.0}
WEIGHING = (0.02, 0.1)  # of the time, kept back for the last weighing: at least, at most (weighing_seconds)
WEIGH_TRIALS = 0.1  # trials' prices that weighing one effect plainly takes (0.05 on a Comet build)
FLOORS = ("gear", "supports", "spirit", "last")  # weighings that read the requirements anew; those between keep what these read
SLOTS = 10  # gear slots, for the weight above
AGAIN = ("paid supports", "passives", "supports", "gear", "jewels")  # what is still open after the last step, in what is left of the time
WORK = 0.75  # of a step's time, until it begins nothing new
LEAST = 1.0  # seconds under which no step begins
COMPANION = 0.5  # of the feeding step's time, for a companion's skills (17 s for five of them; LOW)
LINES = 2  # setups that get a quick turn, at least
SHARE = 0.35  # of what is left before the finish, where no plan gives the turn its seconds (POE2_SEARCH_PLAN_TURNS off)
SHARE_LEAST = 0.15  # and never less than this of the time asked: the finish gives way
PLANNED_LEAST = 0.1  # the same under the plan, when the choosing ran far over
MOST = 200.0
JEWEL = 0.7  # of a new socket's time for its jewel, the rest for the points it leaves
FAR = 12  # points to a first jewel socket, while the tree has that many left
TOGETHER = 12  # points left, until they go one by one
MAIN = 0.75  # of the supports' time, at most, for the main skill's
PAID_PART = 0.5  # of what they leave, at most, for those it can't pay for (PAID)
FIRST, AHEAD = 60, 12  # supports asked for the first socket, by their tags; the best of them, asked again for each next one
MISSES = 6  # picks taken back, until the main skill's rest goes with the other groups'
SIDE_MISSES = 6  # supports of the other skills that may turn out unfit, each found by halving
LAST_POINTS = 12.0  # seconds for ascendancy points still unspent in the finish (LOW)
FIRST_SOCKETS = 12.0  # the same before the finish's "open sockets" step, which tries the main skill's five supports anew before it comes to an
# empty socket: 21 to 24 s in seven finishes of POE2T39924 to 39933, for +0.0001 at most, and six and eight sockets stayed open. One unfit
# support among ten is found in four or five readings (LOW)
LAST_GRACE = 5.0  # and after this many more it is stopped (LOW)
LAST_SLACK = 0.002  # what an empty socket's support may cost there (0.2% damage, LOW): no socket stays empty while one fits
MISFITS = 10.0  # seconds to find the side support that breaks the build as the finish first reads it whole (LOW)
LAST_SOCKETS = 3.0  # seconds after which the finish's own fill of them begins nothing new (one settling for all is the rule)
# A main skill that can pay for less than this share of its uses has its supports looked at once more, for what they cost (LOW). Each is
# judged as it goes in, and those after it raise the cost: with Atalui's Bloodletting (its Mana cost paid in Life, for at most 40% more
# damage) a Comet of 300 s paid for 36% of its casts and a Boneshatter for 24%; the same Comet with Zenith II in that socket paid for
# 99.6% (POE2T39939, 39925, 39926)
PAID = 0.9
PAYING = 2  # supports taken out for it at most, one after the other, and as many tried for each (LOW)
PAID_GAIN = 0.03  # (ln) what the change must bring: one build read twice differs by up to that
PAID_SECONDS = 8.0  # for it in the finish, where the build needs it (LOW: a batch, then a settling or two for each one tried)
CHOICES = {"Str": 1, "Dex": 2, "Int": 3}  # an attribute passive's (tree.STRENGTH, DEXTERITY, INTELLIGENCE)
EACH = 5.0  # what one gives, and what a socketed support asks of its colour's (Room)


def on() -> bool:
    return os.environ.get(SWITCH, "0") == "1"


def plain_on() -> bool:
    return os.environ.get(PLAIN, "0") == "1"


# In a worker: one build's quick turn --------------------------------------------------------------------------------

def _open(search: Any, name: str) -> bool:
    """Whether the build has something for this step to fill."""
    from builder.search import coarse_fill, inner

    build = search.build
    if name == "feed":
        if _unskilled(search):
            return True
        reads = getattr(search, "starved_reads", None)
        return callable(reads) and bool(reads()) and build.objective.dps(build.stats) < HUNGRY
    if name == "passives":
        return search.tree.points_left() > 0
    if name == "gear":
        return bool(coarse_fill.open_gear(search))
    if name == "supports":
        return bool(coarse_fill.open_sockets(search))
    if name == "paid supports":
        return unpaid(search) is not None
    if name == "jewels":  # (a tree without a socket takes one)
        sockets = search.jewels.sync()
        return not sockets or any(build.equipped.get(search.jewels.slot(s)) is None for s in sockets)
    if name == "ascendancy":
        return build.call("summary").get("ascendancyAllocated", 0) < search.tree.ascendancy_points()
    if name == "flasks":
        return any(inner.is_flask_slot(s) and build.equipped.get(s) is None and s not in build.locked_slots
                   for s in search.gear.slots)
    if name == "spirit":
        unreserved, floor = inner._spare_spirit(search)
        return unreserved > floor
    return True


def weighing_seconds(search: Any, whole: float) -> float:
    """What the weighing at the end takes: WEIGH_TRIALS trials' prices for each effect that is up for part of the fight. `whole`:
    the turn's seconds."""
    from builder.search import inner

    try:
        cost = WEIGH_TRIALS * len(inner._part_time(search)) * inner.trial_price(search.build)
    except Exception:  # noqa: BLE001 (a stand-in build)
        cost = 0.0
    return min(WEIGHING[1] * whole, max(WEIGHING[0] * whole, cost))


def _weight(search: Any, name: str) -> float:
    """A step's part of the time; the gear's by how many slots are open."""
    from builder.search import coarse_fill

    return WEIGHTS[name] * (min(1.0, len(coarse_fill.open_gear(search)) / SLOTS) if name == "gear" else 1.0)


def _deals(build: Any) -> float:
    """What the build deals, on the request's goal."""
    return float(build.objective.value(build.stats) or 0.0)


def points_at_once(tree: Any, until: float) -> int:
    """Points in a few commits: the nearest targets' what-ifs in one batch, the best of them, for half of the points left,
    allocated together; then the next frontier. No Keystone, no line with a drawback, no jewel socket, none that needs a
    resolve or that gains nothing: those are quick_fill's, one by one, as the last few points are. A set that costs score
    comes off again, and the rest goes one by one. (One by one 114 points took 85 commits and 12 s; Ice Shot, 30 Dec.)"""
    from builder.search import inner
    from builder.search.tree import costed_node

    build, start = tree.build, tree.points_left()
    while clock.now() < until and (left := tree.points_left()) >= TOGETHER:
        found = [c for c in tree.frontier(left, lines=True) if not c.socket and not costed_node(c)]
        if tree.enforce is not None and found:
            restricting = set(tree.restricting({c.id for c in found}))
            found = [c for c in found if c.id not in restricting]
        pool = sorted(found, key=lambda c: (c.cost, c.id))[:inner.QUICK_FILL_RANK]
        if not pool:
            break
        tree.evaluate(pool)
        picked, held = [], set()
        for c in sorted(pool, key=lambda c: (-c.value, c.cost, c.id)):
            path = set(c.path) | {c.id}
            if c.value <= 0 or (picked and len(held | path) > left // 2) or len(held | path) > left:
                continue
            if getattr(tree, "resolve", None) is not None and tree.mana_before_life(path):
                continue
            picked.append(c.id)
            held |= path
        if not picked:
            break
        snap, before = build.snapshot(), build.score
        build.allocate(add=picked, attribute=tree.attribute)
        tree.round += 1
        if build.worse(before) or tree.points_left() < 0:
            build.restore(snap)
            tree.round += 1
            break
    return start - tree.points_left()


def _unskilled(search: Any) -> set[int]:
    """The main group while its companion has no skill to use (Summon Squire, Demon Magus ...: models.GRANTED_FILLED)."""
    held = getattr(search.gems, "granted_meta_groups", None) if hasattr(search, "gems") else None
    return {g["index"] for g in held() if g.get("main")} if callable(held) else set()


def _feed(search: Any, until: float, rows: list) -> Any:
    """What the main skill lives on, if the build is better with it: skills for a companion that has none (a Squire dealt 0
    through a whole quick turn, 30 Dec 2026), for COMPANION of the time at most, so that supports get sockets too; else the
    skill that makes what it reads (Search.starved_finish: persistent ones, then those it would press)."""
    if alone := _unskilled(search):
        fed = search.gems.granted_meta_round(clock.now() + COMPANION * max(0.0, until - clock.now()), only=alone)
        skills = [x["name"] for g in search.build.groups() if g["index"] in alone for x in g["gems"][1:] if not x["support"]]
        rows.append([f"quick feed (skills for your companion): {', '.join(skills) or 'none kept'}", round(search.build.score, 4)])
        return fed
    build = search.build
    had, snap = build.objective.dps(build.stats), build.snapshot()
    fed = search.starved_finish(until)
    row = getattr(search, "starved_row", None) or {}
    made = row.get("persistent") or {}
    if fed and had > 0 and build.objective.dps(build.stats) < FED * had:
        build.restore(snap)
        rows.append([f"quick feed ({', '.join(row.get('states') or ())}): not needed, the main skill deals damage without it", round(build.score, 4)])
        return False
    rows.append([f"quick feed ({', '.join(row.get('states') or ())}): {made.get('kept') or ('a skill to press' if fed else 'none kept')}, "
                 f"{len(made.get('tried') or ()) + len(row.get('ranked') or ())} tried", round(search.build.score, 4)])
    return fed


def _passives(search: Any, until: float, rows: list) -> Any:
    from builder.search import inner

    return points_at_once(search.tree, until) + search.tree.quick_fill(until, inner.QUICK_FILL_RANK)


def _gear(search: Any, until: float, rows: list) -> Any:
    from builder.search import coarse_fill

    got = coarse_fill.quick_gear(search, until, coarse_fill.open_gear(search))
    if got:
        search.settle()
    tried = getattr(search, "coarse_tried", None)
    if tried is None:
        tried = search.coarse_tried = set()
    tried.update(key for key, _ in coarse_fill.part_keys(search, coarse_fill.census(search))["gear"])  # (not again below)
    return got


def main_supports(search: Any, until: float, out: tuple = ()) -> list[str]:
    """The main skill's open sockets, one after the other: the FIRST best by their tags in one what-if batch, then the best of it,
    settled once and taken back where the build is worse with it (a cost paid in Life reads well until the models see it),
    then the best AHEAD of the last batch asked again. What gains nothing still takes a socket, by its tags. The quick pass
    asks 24 by their tags and judges all groups' picks together: for Comet most that raise it stood at places 27 to 54,
    and Atalui's Bloodletting among the picks took all five out again (30 Dec 2026). `out`: what stays out."""
    from builder.search import coarse_fill

    gems, build, put = search.gems, search.build, []
    target = next((t for t in coarse_fill.open_sockets(search) if t["kind"] == "main"), None)
    group = None if target is None else next((g for g in build.groups() if g["index"] == target["index"]), None)
    if group is None:
        return put
    index, data = group["index"], coarse_fill._role_gems(search)
    names, first, open_ = gems.socket_use(group, target.get("meta", True))
    names, barred, misses, ahead = list(names), set(out), 0, None
    budget, spent = coarse_fill._budget(search)
    while len(put) < open_ and misses < MISSES and clock.now() < until:
        options = [c for c in gems._fill_options(index, names, first, build.groups()) if c not in barred]
        by_tags = sorted(options, key=lambda c: tuple(-x for x in coarse_fill.quick_prior(group, data, c)))[:FIRST]
        asked = by_tags if ahead is None else [c for c in ahead if c in options] or by_tags
        if not asked:
            break
        scored = build.gem_deltas([{"group": index, "slot": len(names) + 1, "gem": c} for c in asked])
        value = {c: score for (score, _), c in zip(scored, asked)}
        order = sorted(asked, key=lambda c: (-round(value[c], 6), tuple(-x for x in coarse_fill.quick_prior(group, data, c))))
        ahead = order[:AHEAD]
        taken = set().union(*(gems.families(n) for n in names[first:])) if names[first:] else set()
        pick = coarse_fill._choose(search, order, 1, taken, barred, budget, spent)
        if not pick:
            break
        snap, before = build.snapshot(), build.score
        gems.commit(index, names + pick, group, resolve=False)
        if coarse_fill._settled(search) < before - coarse_fill.QUICK_SLACK:
            build.restore(snap)
            barred.add(pick[0])
            misses += 1
            continue
        names += pick
        put += pick
    return put


def unpaid(search: Any) -> dict | None:
    """The main skill's group, where the build can pay for less than PAID of its uses and this hasn't been looked into as it stands."""
    from builder.search import models

    share = models.mana_cap_scale(search.build)
    if share >= PAID:
        return None
    group = next((g for g in search.build.groups() if g.get("main")), None)
    return None if group is None or _paid_key(group, share) in getattr(search, "quick_paid_tried", ()) else group


def _paid_key(group: dict, share: float) -> tuple:
    return tuple(g["name"] for g in group["gems"]), round(share, 1)


def paid_supports(search: Any, until: float, rows: list) -> list[str]:
    """Where the main skill can't pay for its uses (PAID's note): the support without which it is best by the what-ifs, which read
    each at the pace it would pay (state.cap_factor), comes out, the best of the others goes into its socket (main_supports), and
    the change stays where the settled build is better by PAID_GAIN; else the next one. [what came out]."""
    from builder.pob.engine import PobError
    from builder.search import coarse_fill, models, pins

    build, gems, out = search.build, search.gems, []
    while len(out) < PAYING and clock.now() < until and (group := unpaid(search)) is not None:
        share = models.mana_cap_scale(build)
        search.__dict__.setdefault("quick_paid_tried", set()).add(_paid_key(group, share))
        index = group["index"]
        names, first, _ = gems.socket_use(group, False)
        names = list(names)
        stay = {*pins.pinned_in(gems.ctx, group), *(getattr(gems, "required_supports", None) or ())}
        held = [(slot, n) for slot, n in enumerate(names, 1) if slot > first and n not in stay]
        if not held:
            break
        snap, before, better = build.snapshot(), build.score, False
        scored = build.gem_deltas([{"group": index, "slot": slot, "remove": True} for slot, _ in held])

        def costs(stats: dict) -> float:  # (a skill that pays for none of its uses reads the same without any of them)
            return sum(models.number(stats.get(f)) for f in ("ManaPerSecondCost", "LifePerSecondCost"))

        order = sorted(range(len(held)), key=lambda i: (-round(scored[i][0], 6), costs(scored[i][1])))
        for i in order[:PAYING]:
            if clock.now() >= until:
                break
            name = held[i][1]
            try:
                gems.commit(index, [n for n in names if n != name], group, resolve=False)
                coarse_fill._settled(search)
                put = main_supports(search, until, (*out, name))
            except PobError:
                build.restore(snap)
                continue
            if build.score >= before + PAID_GAIN:
                out.append(name)
                rows.append([f"paid supports: the main skill could pay for {share:.0%} of its uses, now {models.mana_cap_scale(build):.0%}: "
                             f"{name} out, {', '.join(put) or 'nothing'} in", round(build.score, 4)])
                better = True
                break
            build.restore(snap)
        if not better:
            break
    return out


def last_paid(search: Any, trace: list, seconds: float = PAID_SECONDS) -> list[str]:
    """In the finish, before its supports: the same, by the clock (Comet's fine turns had 0.6 s for their supports and the finish's
    own step was cut, POE2T39939). As in the quick turn no settling reads every part-time effect anew; then all is read once, and
    the change stays only where the build is better so too. [what came out]."""
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled
    from builder.search import coarse_fill, inner

    if not on() or unpaid(search) is None:
        return []
    build, out = search.build, []
    snap, score, shorts = build.snapshot(), build.score, search.gems._shorts()
    follow, trials = getattr(search, "follow_uptimes", None), getattr(build, "reassume", None)
    build.reassume, search.follow_uptimes = None, lambda: None
    until = clock.now() + seconds
    try:
        inner.kept_stop(search, until + LAST_GRACE, "paid supports", lambda: bool(out.extend(paid_supports(search, until, trace)) or out))
    except (Cancelled, PobError):
        build.restore(snap)
        return []
    finally:
        build.reassume, search.follow_uptimes = trials, follow
    if out and (coarse_fill._settled(search) < score or coarse_fill._blocking(search, shorts)):
        build.restore(snap)
        trace.append(["paid supports: no better once all is read again; the build as it was", round(score, 4)])
        return []
    return out


def weigh_exactly(search: Any) -> None:
    """From here on every part-time effect is read with all models at rest, as a delivered number needs: what plain weighings
    read before is forgotten (inner.RATIOS_ONCE and WEIGH_REUSE would take it as read). The finish of a search of 300 s
    weighed two or three times on its way there, 17 to 37 s each (POE2T39924 to 39926)."""
    if getattr(search, "weigh_plain", False):
        search.weigh_plain, search._ratios_at, search._weigh_last = False, None, None


class Room:
    """What the supports picked so far leave of the build's Spirit, attributes and budget. PoB asks 5 of its colour's attribute for
    each socketed support (bridge.supportReservation), and an attribute passive gives 5 of the one it is set to: where
    nothing else fits a socket, passives are set to what a support needs, from the attribute with most to spare."""

    def __init__(self, search: Any) -> None:
        from builder.search import coarse_fill

        build = search.build
        got = build.call("stats", fields=[*CHOICES, *("Req" + a for a in CHOICES)])
        self.have = {a: float(got.get(a) or 0) for a in CHOICES}
        self.needs = {a: float(got.get("Req" + a) or 0) for a in CHOICES}
        self.spirit = coarse_fill._spirit_left(search)
        budget, spent = coarse_fill._budget(search)
        self.money = math.inf if budget is None else budget - spent
        names = {v: k for k, v in CHOICES.items()}
        self.passives = [(n["id"], names[n["attribute"]]) for n in build.call("attributeNodes")["nodes"] if n["attribute"] in names]
        self.picked: dict[str, int] = dict.fromkeys(CHOICES, 0)
        self.turned: dict[int, int] = {}  # {passive: the attribute it is set to}
        self.order: list[tuple[int, str, dict[int, int]]] = []  # (each pick: its group, its name, the passives set for it)
        self.names: dict[int, list[str]] = {}  # {group: its gems as the build stands}
        self.groups = [{**g, "gems": list(g["gems"])} for g in build.groups()]  # (with the picks: a Lineage support goes in once)

    def _turn(self, attribute: str, count: int) -> bool:
        """`count` passives set to `attribute`, each from the one with most to spare; False (and nothing moved): not enough."""
        have, passives, turned = dict(self.have), list(self.passives), {}
        for _ in range(count):
            spare = [(have[a] - self.needs[a], a, n) for n, a in passives if a != attribute and have[a] - EACH >= self.needs[a]]
            if not spare:
                return False
            _, giver, node = max(spare)
            passives.remove((node, giver))
            turned[node] = CHOICES[attribute]
            have[giver] -= EACH
            have[attribute] += EACH
        self.have, self.passives = have, passives
        self.turned.update(turned)
        return True

    def takes(self, price: float, spirit: float, wall: tuple | None, turning: bool) -> bool:
        """Whether one more support fits; it then counts for those after it. `wall`: (attribute, what PoB asks of it with this one
        in, ...), without the picks not yet in the build."""
        if (price > 0 and price > self.money + 1e-9) or (spirit > 0 and self.spirit is not None and spirit > self.spirit + 1e-9):
            return False
        if wall is not None:
            attribute, need = wall[0], wall[1] + EACH * self.picked[wall[0]]
            short = need - self.have[attribute]
            if short > 1e-9 and not (turning and self._turn(attribute, math.ceil(short / EACH - 1e-9))):
                return False
            self.picked[attribute] += 1
            self.needs[attribute] = max(self.needs[attribute], need)
        self.money -= price
        if self.spirit is not None:
            self.spirit -= spirit
        return True


def side_picks(search: Any, target: dict, room: Room, orders: dict) -> None:
    """Picks for one group's open sockets into `room.order`. In the quick pass's order (by their tags, or one what-if batch where
    the score reads the group's damage; `orders` keeps it), first what fits as the build stands, then what fits once
    attribute passives are set for it."""
    from builder.search import coarse_fill

    gems = search.gems
    group = next((g for g in room.groups if g["index"] == target["index"]), None)
    if group is None:
        return
    index = group["index"]
    names, first, open_ = gems.socket_use(group, target.get("meta", True))
    names = room.names[index] = list(names)
    options = gems._fill_options(index, names, first, room.groups) if open_ > 0 else []
    if not options:
        return
    if index not in orders:
        orders[index] = coarse_fill.quick_order(search, group, target["kind"], names, options)
    order, lower = orders[index]
    left = set(options) - set(lower) - set((getattr(search, "coarse_barred", None) or {}).get(index, ()))
    order = [c for c in order if c in left]
    adds = coarse_fill._spirit_adds(search, group, order)
    walls = getattr(search, "quick_attr_walls", None) or {}
    taken = set().union(*(gems.families(n) for n in names[first:])) if names[first:] else set()
    picks: list[str] = []
    full: set[str] = set()  # (what the build may hold no more of, these picks counted)
    for turning in (False, True):
        for c in order:
            if len(picks) >= open_:
                break
            turned = set(room.turned)
            if c not in picks and c not in full and not gems.families(c) & taken and room.takes(
                    coarse_fill._price(search, c), adds.get(c, 0.0), walls.get(c), turning):
                picks.append(c)
                room.order.append((index, c, {n: a for n, a in room.turned.items() if n not in turned}))
                taken |= gems.families(c)
                group["gems"].append({"name": c, "support": True})
                full = gems.used_supports(room.groups, index)


def _by_tags(search: Any, group: dict, kind: str) -> bool:
    """Whether the score reads nothing of this group's damage (coarse_fill.quick_order's own test)."""
    from builder.search import roles

    if kind not in ("side", "free"):
        return False
    try:
        return search.gems.light_role(group) != roles.DAMAGE
    except Exception:  # noqa: BLE001 (a stand-in)
        return True


def _tag_picks(search: Any) -> dict[int, tuple[list[str], list[str]]]:
    """{group: (its gems without the picks made by their tags alone, with them)}; from the build's own rows (coarse_parts, which
    travel with it) where another process made them: the finish left four sockets of Elemental Conflux open beside Bow Shot's
    three such picks (POE2T39924)."""
    known = search.__dict__.setdefault("quick_by_tags", {})
    for row in getattr(search, "coarse_parts", None) or []:
        if row.get("by_tags") and row.get("index") not in known:
            known[row["index"]] = ([n for n in row["key"] if n not in row["pick"]], list(row["key"]))
    return known


def _read_alike(search: Any, snap: dict, shorts: dict[str, float]) -> tuple[float, dict[str, float]]:
    """The build `snap` settled as a fill is: (its score, its shortfalls, each at least as in `shorts`). What the settling alone
    moves is no cost of the fill. The build stands on `snap` settled afterwards."""
    from builder.search import coarse_fill

    search.build.restore(snap)
    score, now = coarse_fill._settled(search), search.gems._shorts()
    return score, {k: max(shorts.get(k, 0.0), now.get(k, 0.0)) for k in {*shorts, *now}}


def side_supports(search: Any, until: float, rows: list, slack: float | None = None) -> dict[int, list[str]]:
    """Every other open socket: all groups' picks together, settled once, the group with the fewest supports to choose from
    first. Where the build can't keep them, halving finds the one at fault, which stays out of its group, and the others go
    in with the next in its place: Atziri's Communion (a persistent skill reserves Life instead of Spirit; the what-ifs
    didn't show the Life) had thrown out the picks of three groups for the boss's hits. Where sockets stay open, the picks
    made here by their tags alone are chosen anew with them: Bow Shot, with 216 supports to choose from, had taken the
    Intelligence that the 36 of Elemental Conflux ask for (Ice Shot, 30 Dec 2026). `slack`: what the picks may cost
    (coarse_fill.QUICK_SLACK: the fine turns judge them). {group: its picks}."""
    from builder.search import coarse_fill

    build, gems = search.build, search.gems
    slack = coarse_fill.QUICK_SLACK if slack is None else slack
    rank = {"main": 0, "meta": 1, "granted": 1}
    done = getattr(search, "quick_side_tried", None)  # (no second try at an unchanged build)
    if done is None:
        done = search.quick_side_tried = set()

    def key(target: dict) -> tuple:
        return target["index"], tuple(target.get("gems") or ()), round(build.score, 6)

    def open_groups() -> list[dict]:
        groups = {g["index"]: g for g in build.groups()}
        few = {}
        for t in (found := coarse_fill.open_sockets(search)):
            names, first, _ = gems.socket_use(groups[t["index"]], t.get("meta", True))
            few[t["index"]] = len(gems._fill_options(t["index"], names, first, list(groups.values())))
        return sorted(found, key=lambda t: (rank.get(t["kind"], 2), few[t["index"]], t["index"]))

    targets = [t for t in open_groups() if key(t) not in done]
    if not targets or clock.now() >= until:
        return {}
    orders: dict[int, tuple] = {}
    shorts = gems._shorts()

    def fill(some: list[dict]) -> dict[int, list[str]]:
        """Picks for these groups into the build as it stands, as many as it keeps."""
        snap, before, alike = build.snapshot(), build.score, False
        best: tuple | None = None  # (the build with them, {group: picks}, passives set)
        most, why = 0, ""
        missed: dict[int, int] = {}  # {group: its picks that came out}
        stands: Any = snap  # (what the build stands on now; None: a trial)

        def back(to: Any) -> None:
            nonlocal stands
            if stands is not to:
                build.restore(to)
                stands = to

        def costs(room: Room, count: int) -> tuple[bool, float]:
            """The first `count` picks read together: (they block something, how far the score falls: over `slack`, else 0.0)."""
            nonlocal best, most, why, stands, before, shorts, alike
            back(snap)
            stands = None
            order = room.order[:count]
            turned = {n: a for _, _, turns in order for n, a in turns.items()}
            if turned:
                build.set_attributes(turned)
            picks: dict[int, list[str]] = {}
            for index, pick, _ in order:
                picks.setdefault(index, []).append(pick)
            groups = {g["index"]: g for g in build.groups()}
            for index, new in picks.items():
                gems.commit(index, room.names[index] + new, groups[index], resolve=False)
            coarse_fill._settled(search)
            grown, fell = coarse_fill._blocking(search, shorts), before - build.score
            if (grown or fell > slack) and not alike:  # (once: the build without them, settled the same way)
                trial, alike = build.snapshot(), True
                bare, shorts = _read_alike(search, snap, shorts)
                before = min(before, bare)
                build.restore(trial)
                grown, fell = coarse_fill._blocking(search, shorts), before - build.score
            if grown or fell > slack:
                why = ", ".join(grown) or "the score fell"
            elif count > most:
                stands = build.snapshot()
                best, most = (stands, picks, len(turned)), count
            return bool(grown), fell if fell > slack else 0.0

        try:
            for _ in range(SIDE_MISSES):
                back(snap)
                room = Room(search)
                for target in sorted(some, key=lambda t: missed.get(t["index"], 0)):  # (one that keeps failing doesn't hold up the others)
                    side_picks(search, target, room, orders)
                low, high = 0, len(room.order)
                blocks, fell = costs(room, high) if high else (False, 0.0)
                if not blocks and not fell:
                    break
                while high - low > 1 and clock.now() < until:  # (whose is most of it: a trace of a cost isn't what sinks the whole)
                    middle = (low + high) // 2
                    here, part = costs(room, middle)
                    low, high = (low, middle) if (here if blocks else part > fell / 2) else (middle, high)
                if high - low > 1:
                    break
                index, pick, _ = room.order[low]
                missed[index] = missed.get(index, 0) + 1
                barred = getattr(search, "coarse_barred", None)
                if barred is None:
                    barred = search.coarse_barred = {}
                barred.setdefault(index, set()).add(pick)
                rows.append([f"quick supports: {pick} stays out of {room.names[index][0]} ({why})", round(before, 4)])
                if clock.now() >= until:
                    break
        finally:
            back(snap if best is None else best[0])
        if best is not None and best[2]:
            rows.append([f"{best[2]} attribute passive(s) set for supports", round(build.score, 4)])
        return {} if best is None else best[1]

    put = fill(targets)
    by_tags = _tag_picks(search)
    kinds = {t["index"]: t["kind"] for t in targets}

    def note() -> None:
        for group in build.groups():
            if group["index"] in put and _by_tags(search, group, kinds.get(group["index"], "side")):
                names = [g["name"] for g in group["gems"]]
                by_tags[group["index"]] = ([n for n in names if n not in put[group["index"]]], names)

    note()
    still = coarse_fill.open_sockets(search)
    again = [g for g in build.groups() if [x["name"] for x in g["gems"]] == by_tags.get(g["index"], (None, None))[1]]
    if still and again and clock.now() < until:
        snap, before = build.snapshot(), build.score
        for group in again:
            gems.commit(group["index"], by_tags[group["index"]][0], group, resolve=False)
        anew = fill(open_groups())
        if anew and build.score >= before - slack and sum(t["open"] for t in coarse_fill.open_sockets(search)) < sum(t["open"] for t in still):
            kept = {i: p for i, p in put.items() if i not in {g["index"] for g in again}}
            put = {**kept, **{i: kept.get(i, []) + p for i, p in anew.items()}}
            note()
        else:
            build.restore(snap)
    done.update(key(t) for t in coarse_fill.open_sockets(search))
    return put


def one_copy(search: Any, trace: list) -> list[str]:
    """A support that more skills hold than the game allows (Gems.copies_allowed) comes out where that costs the least, by a
    settling each: PoB refuses such a build whole, whichever step let it in. [what came out, and of which skill]."""
    from builder.pob.engine import PobError
    from builder.search import coarse_fill, pins

    build, gems, out = search.build, search.gems, []
    while True:  # (each round takes one copy out)
        held: dict[str, list[dict]] = {}
        for group in build.groups():
            for name in {g["name"] for g in group["gems"] if g["support"]}:
                held.setdefault(name, []).append(group)
        over = [n for n, groups in held.items() if (most := gems.copies_allowed(n)) is not None and len(groups) > most]
        if not over:
            return out
        name, snap, best = over[0], build.snapshot(), None
        asked = name in (getattr(gems, "required_supports", None) or ())
        for group in held[name]:
            if name in pins.pinned_in(gems.ctx, group) or (asked and group.get("main")):
                continue
            try:
                gems.commit(group["index"], [g["name"] for g in group["gems"] if g["name"] != name], group, resolve=False)
                coarse_fill._settled(search)
            except PobError:
                build.restore(snap)
                continue
            if best is None or build.score > best[0]:
                best = build.score, build.snapshot(), group["gems"][0]["name"]
            build.restore(snap)
        if best is None:  # (the request itself pins every one of them, or none could be read)
            return out
        build.restore(best[1])
        out.append(f"{name} out of {best[2]}")
        trace.append([f"one copy: {out[-1]} (more skills held it than the game allows)", round(build.score, 4)])


def misfits(search: Any, trace: list, shorts: dict[str, float], seconds: float = MISFITS) -> list[str]:
    """In the finish, once the side skills' own damage, their presses and the part-time effects are read: where the build now
    lacks something that it had as it was loaded (`shorts`), and still does settled once more, the one support of a side
    skill without which it lacks nothing, and scores the most, comes out before anything is judged by it. Comet, 30 Dec
    2026: 12.23 loaded, -21.4 so read, for one support of Inevitable Agony; 40 s of the finish went into mending Mana
    (quests, gear) that nothing lacked without it. [what came out]."""
    from builder.pob.engine import PobError
    from builder.search import coarse_fill

    if not on() or not coarse_fill._blocking(search, shorts):
        return []
    build, gems, until = search.build, search.gems, clock.now() + seconds
    coarse_fill._settled(search)
    if not (why := ", ".join(coarse_fill._blocking(search, shorts))):
        return []
    snap, before, by_tags = build.snapshot(), build.score, _tag_picks(search)

    def without(group: dict, out: list[str]) -> float | None:
        """The build's score without these supports; None where it still lacks something, or is no better."""
        build.restore(snap)
        try:
            gems.commit(group["index"], [g["name"] for g in group["gems"] if g["name"] not in out], group, resolve=False)
            coarse_fill._settled(search)
        except PobError:
            return None
        return build.score if build.score > before and not coarse_fill._blocking(search, shorts) else None

    sides = {index: meta for meta, index, kind in gems.fill_targets(side=True) if kind in ("side", "free")}
    cures: list[tuple[float, dict, list[str]]] = []  # (the score without all of a skill's supports, the skill, they)
    for group in [g for g in build.groups() if g["index"] in sides]:
        names, first, _ = gems.socket_use(group, sides[group["index"]])
        if (held := list(names[first:])) and clock.now() < until and (score := without(group, held)) is not None:
            cures.append((score, group, held))
    best: tuple | None = None  # (the score, the build, the skill, what came out)

    def picked(group: dict, name: str) -> bool:  # (put in by its tags alone: the likeliest)
        bare, whole = by_tags.get(group["index"], ((), ()))
        return name in whole and name not in bare

    ones = [(group, name) for _, group, held in cures for name in held]
    for group, name in sorted(ones, key=lambda x: not picked(*x)):
        if clock.now() >= until:
            break
        if (score := without(group, [name])) is not None and (best is None or score > best[0]):
            best = score, build.snapshot(), group, [name]
    if best is None and cures:  # (no single one does it, or the time is up)
        _, group, held = max(cures, key=lambda c: c[0])
        if (score := without(group, held)) is not None:
            best = score, build.snapshot(), group, held
    build.restore(snap if best is None else best[1])
    if best is None:
        return []
    _, _, group, out = best
    if len(out) == 1:
        search.__dict__.setdefault("coarse_barred", {}).setdefault(group["index"], set()).update(out)
    trace.append([f"misfit: {', '.join(out)} out of {group['gems'][0]['name']} ({why})", round(build.score, 4)])
    return out


def last_sockets(search: Any, trace: list, seconds: float = LAST_SOCKETS) -> dict[int, list[str]]:
    """In the finish, before its full support fill and after the light one: what is still open, or was opened by a skill the finish put in when its time
    was over (POE2T39920: nine sockets of Elemental Conflux and Mirage Deadeye), filled the same way, for LAST_SLACK at most:
    judged as in the quick turn, then once with everything read again; picks that this shows to cost something stay out, and the
    next ones get their try. By the clock: POE2T39925 spent 18 and 19 s here, each settling reading every part-time effect
    anew. {group: what went in}."""
    from builder.search import coarse_fill

    if not on():
        return {}
    build = search.build
    armed, build.stop_at = getattr(build, "stop_at", None), None  # (a build that PoB refuses is worth no second saved)
    try:
        one_copy(search, trace)
    finally:
        build.stop_at = armed
    until, first = clock.now() + seconds, True
    while coarse_fill.open_sockets(search):
        # (Ice Shot, 30 Dec 2026: one pick's Life showed only once all was read again, four others were blamed for it, and no
        # time was left to go on without it)
        put, lost = _last_fill(search, trace, until - 0.5 * first * max(0.0, until - clock.now()))
        first = False
        barred = search.__dict__.setdefault("coarse_barred", {})
        for index, picks in lost.items():  # (for the finish's next fill too)
            barred.setdefault(index, set()).update(picks)
        if not lost or clock.now() >= until:
            return put
    return {}


def _last_fill(search: Any, trace: list, until: float) -> tuple[dict[int, list[str]], dict[int, list[str]]]:
    """({group: what went in}, {group: what came out again})."""
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled
    from builder.search import coarse_fill
    from builder.search.state import OutOfTime

    build, shorts = search.build, search.gems._shorts()
    snap, score, armed, stopped = build.snapshot(), build.score, getattr(build, "stop_at", None), getattr(build, "stopped", False)
    follow, trials = getattr(search, "follow_uptimes", None), getattr(build, "reassume", None)
    had = {g["index"]: [x["name"] for x in g["gems"]] for g in build.groups()}
    end = ""
    build.stop_at, build.stopped, build.reassume, search.follow_uptimes = until + LAST_GRACE, False, None, lambda: None
    try:
        side_supports(search, until, trace, LAST_SLACK)
    except (Cancelled, OutOfTime):
        end = ", stopped"  # (what it had kept by then is in)
    except PobError as error:
        build.restore(snap)
        trace.append([f"last sockets (stopped: {type(error).__name__}; the build as it was)", round(score, 4)])
    finally:
        build.stop_at, build.stopped, build.reassume, search.follow_uptimes = armed, stopped, trials, follow
    put = {g["index"]: new for g in build.groups() if (new := [x["name"] for x in g["gems"] if x["name"] not in had.get(g["index"], ())])}
    if not put:
        return {}, {}
    try:
        lost = coarse_fill._settled(search) < score - LAST_SLACK or bool(coarse_fill._blocking(search, shorts))
        if lost:
            trial = build.snapshot()
            bare, shorts = _read_alike(search, snap, shorts)
            build.restore(trial)
            lost = build.score < min(score, bare) - LAST_SLACK or bool(coarse_fill._blocking(search, shorts))
    except (Cancelled, OutOfTime, PobError):
        lost = True
    if lost:
        build.restore(snap)
        names = ", ".join(n for new in put.values() for n in new)
        trace.append([f"last sockets: what {names} cost(s) shows once all is read again; the build as it was", round(score, 4)])
        return {}, put
    trace.append([f"last sockets ({len(put)} group(s), {sum(map(len, put.values()))} socket(s) filled by their tags{end})", round(build.score, 4)])
    return put, {}


def _supports(search: Any, until: float, rows: list) -> Any:
    from builder.search import coarse_fill

    main = main_supports(search, clock.now() + MAIN * max(0.0, until - clock.now()))
    if main:
        rows.append([f"quick supports of the main skill: {', '.join(main)}", round(search.build.score, 4)])
    main = paid_supports(search, clock.now() + PAID_PART * max(0.0, until - clock.now()), rows) or main
    others = side_supports(search, until, rows)
    if others:
        rows.append([f"quick supports of {len(others)} other group(s): {sum(map(len, others.values()))} socket(s)", round(search.build.score, 4)])
        if getattr(search, "coarse_parts", None) is None:
            search.coarse_parts = []
        coarse_fill._record_parts(search, search.coarse_parts, {"supports": others}, {}, [])  # (picks the fine turns may take out)
        known = _tag_picks(search)
        for row in search.coarse_parts:
            if row.get("kind") == "supports" and row.get("key") == known.get(row.get("index"), (None, None))[1]:
                row["by_tags"] = True
    return others or bool(main)


def _ascendancy(search: Any, until: float, rows: list) -> Any:
    """The best full allocation by one batch of what-ifs, without the round's real trials (POE2T39916: with them 5 and 8 s
    weren't enough for any; in the finish the same points brought +0.7 and +1.5)."""
    tree = search.tree
    tree.quick_round = True
    try:
        return tree._ascendancy_round(None)
    finally:
        tree.quick_round = False


def _jewels(search: Any, until: float, rows: list) -> Any:
    return quick_jewels(search.jewels, until)


def _paid(search: Any, until: float, rows: list) -> Any:
    return paid_supports(search, until, rows)


def _flasks(search: Any, until: float, rows: list) -> Any:
    return search.gear.flask_fill(None, clock.now() - 1.0)  # (a stop already past: its light form, a short list for each slot)


def _spirit(search: Any, until: float, rows: list) -> Any:
    """What the what-ifs say gains, the most for its Spirit first, all of it with one settling (Gems.first_spirit). Where they say
    nothing does, the persistent round with its real trials: it asks each skill a model values for real first, which took 10 to 14 s
    and mostly put nothing in; the what-ifs' Elemental Conflux took 2.4 s, 43,360 to 51,914 damage (Ice Shot, 30 Dec 2026)."""
    from builder.search import inner

    gems, before = search.gems, inner._spare_spirit(search)[0]
    gems.quick_round = True
    try:
        gems.first_spirit(until, inner._spare_spirit(search)[1])
    finally:
        gems.quick_round = False
    now, floor = inner._spare_spirit(search)
    if now < before:
        rows.append([f"quick Spirit: {before - now:.0f} of {before:.0f} spent", round(search.build.score, 4)])
        if callable(getattr(search, "checkpoint", None)):
            search.checkpoint()
    elif now > floor and until - clock.now() > LEAST:
        inner.spend_spirit_round(search, until - clock.now(), rows)
    return inner._spare_spirit(search)[0] < before


def _gem_levels(search: Any, until: float, rows: list) -> Any:
    from builder.search import inner

    return inner.relevel_all(search, "quick turn")


FILL: dict[str, Callable[[Any, float, list], Any]] = {
    "feed": _feed, "passives": _passives, "gear": _gear, "supports": _supports, "ascendancy": _ascendancy, "jewels": _jewels,
    "flasks": _flasks, "spirit": _spirit, "gem levels": _gem_levels, "paid supports": _paid}


def run(search: Any, end: float, where: str = "quick turn") -> dict:
    """Every step once until `end`; the build is weighed after the last. coarse_fill.coarse_pass's row: seconds, before,
    after, filled, whole, cut (steps with something open that had no turn, or were stopped), steps (seconds each)."""
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled
    from builder.search import coarse_fill, fine_turns, inner, turn_notes

    build, started = search.build, clock.now()
    before = coarse_fill.census(search)
    rows: list = []
    order = list(STEPS)
    over, whole = end, max(0.0, end - started)
    # (between the steps alone, plainly, and what-ifs alone in them: the note at the top)
    weigh, follow, trials = search.weigh_uptimes, getattr(search, "follow_uptimes", None), getattr(build, "reassume", None)
    plain, objective = getattr(search, "weigh_plain", False), build.objective

    def read(step: str) -> None:
        floors = getattr(objective, "floor_deltas", None)
        search.weigh_plain = "floors" if step in FLOORS else True
        weigh()
        if step not in FLOORS and floors:
            objective.floor_deltas = floors
            build.score = objective.score(build.stats)

    start = (build.snapshot(), build.score, _deals(build))
    steps: dict[str, float] = {}
    filled: dict[str, Any] = {}
    cut: list[str] = []
    busy, search._coarse_busy = getattr(search, "_coarse_busy", False), True  # (no refill inside)
    search.weigh_uptimes = search.follow_uptimes = lambda: None
    build.reassume = None
    try:
        for i, name in enumerate(order + list(AGAIN)):
            now, again = clock.now(), i >= len(order)
            end = over - weighing_seconds(search, whole)
            if end - now <= LEAST:
                cut += [s for s in order[i:] if _open(search, s)]
                break
            if not _open(search, name):
                continue
            later = AGAIN[i - len(order):] if again else order[i:]
            mine = _weight(search, name)
            stop = now + (end - now) * mine / (mine + sum(_weight(search, s) for s in later if s != name and _open(search, s)))
            until = now + WORK * (stop - now)
            got: list = []

            def fill(name: str = name, until: float = until, got: list = got) -> bool:
                got.append(FILL[name](search, until, rows))
                return bool(got[0])

            snap, score, deals = build.snapshot(), build.score, _deals(build)
            try:
                _, stopped = inner.kept_stop(search, stop, f"quick {name}", fill)
            except (PobError, Cancelled) as error:  # (as coarse_fill: the build as it was, the next step goes on)
                build.restore(snap)
                if isinstance(error, Cancelled):
                    raise
                rows.append([f"quick {name} failed: {str(error)[:120]}; the build as it was", round(build.score, 4)])
                stopped = True
            if stopped or (got and got[0]):
                read(name)
            # (a fill never costs. Supports that deal more stay though a requirement reads lower: their cost, which the gear and
            # the fine turns mend. POE2T39916: ten good picks came out again for that, and the sockets stayed empty)
            # (and the cost is the fill's only where the build without it, read the same way, stands higher: Comet's ten supports
            # came out for 0.013 that the reading alone had taken, 11.5158 with them and 11.5138 without, POE2T39939)
            if build.score < score - coarse_fill.QUICK_SLACK and not (name == "supports" and _deals(build) > deals):
                put = (build.snapshot(), build.score) if got and got[0] else None
                build.restore(snap)
                read(name)
                if put is not None and put[1] >= build.score - coarse_fill.QUICK_SLACK:
                    build.restore(put[0])
                else:
                    got = []
            elif stopped and not got and build.score > score:
                got = ["in part"]
            if stopped and name not in cut:
                cut.append(name)
            if got and got[0]:
                filled[name] = got[0]
                if callable(getattr(search, "checkpoint", None)):
                    search.checkpoint()
            took = clock.now() - now
            steps[name] = round(steps.get(name, 0.0) + took, 2)
            rows.append([f"quick {name}{' again' if again else ''} ({took:.0f} s{', stopped' if stopped else ''})",
                         round(build.score, 4)])
        cut = [name for name in cut if _open(search, name)]
        search.follow_uptimes, build.reassume = follow, trials
        read("last")
        if filled and build.score < start[1] - coarse_fill.QUICK_SLACK and _deals(build) <= start[2]:
            put = build.snapshot(), build.score
            build.restore(start[0])  # (what looked better with every effect always up)
            read("last")
            if put[1] >= build.score - coarse_fill.QUICK_SLACK:  # (as above: the start, read the same way, is no better)
                build.restore(put[0])
            else:
                rows.append(["quick turn: no better once weighed; the build as it was", round(build.score, 4)])
                filled = {}
    finally:
        search._coarse_busy, search.weigh_uptimes, search.follow_uptimes, build.reassume = busy, weigh, follow, trials
        search.weigh_plain = plain
    fine_turns.quick_steps(search, {name: True for name in filled})  # (U330 C)
    turn_notes.found(search, filled)  # (U330 F)
    after = coarse_fill.census(search)
    row = {"where": where, "quick": True, "seconds": round(clock.now() - started, 2), "before": coarse_fill._counts(before),
           "after": coarse_fill._counts(after), "filled": {k: v if isinstance(v, (int, float, str)) else True for k, v in filled.items()},
           "whole": coarse_fill.whole(after), "cut": cut, "steps": steps,
           "rows": [r for r in rows if isinstance(r, list)][:20]}
    search.coarse_rows = [*(getattr(search, "coarse_rows", None) or []), row]
    return row


# Jewels: a cheap rare in every open socket ---------------------------------------------------------------------------

def quick_jewel(jewels: Any, socket: int, until: float) -> bool:
    """One plain rare built by `until`, in where the build reads no worse with it (a part-filled jewel beats an empty
    socket). No unique, no radius base: those are the fine turns'."""
    from builder.search.jewels import plain_bases
    from builder.search.state import EPSILON

    build, gear, slot = jewels.build, jewels.gear, jewels.slot(socket)
    rare = jewels.build_rare(slot, until, bases=plain_bases())
    if rare is None or (rare.price or 0.0) > gear.left_for(slot) + 1e-9:
        return False
    score = build.item_deltas([{"slot": slot, "raw": rare.raw}])[0][0]
    if gear.adjusted(score, rare) <= gear.adjusted(build.score, build.equipped.get(slot)) + EPSILON:
        return False
    snap, before = build.snapshot(), build.score
    build.equip(slot, rare)
    gear.settle()
    if build.worse(before):
        build.restore(snap)
        return False
    jewels.plain_rare = rare
    return True


def take_socket(jewels: Any, until: float) -> bool:
    """The nearest jewel socket, room made for it out of the weakest branches, a quick rare in it, the points left spent
    again. Kept only if it pays."""
    from builder.search import inner
    from builder.search.jewels import SOCKET_REACH
    from builder.search.state import EPSILON

    build, tree = jewels.build, jewels.tree
    reach = max(SOCKET_REACH, min(FAR, tree.points_left()))  # (farther while points are left to spend)
    nodes = [n for n in build.call("frontier", maxDistance=reach, sockets="only")["nodes"]
             if not tree.forbidden.intersection(n["path"])]
    if not nodes:
        return False
    target = min(nodes, key=lambda n: (n["distance"], n["id"]))
    snap, before = build.snapshot(), build.score
    for _, branch in tree.weakest_branches():
        if tree.points_left() >= target["distance"]:
            break
        if not branch & set(target["path"]):
            tree.remove_branch(branch)
    if tree.points_left() >= target["distance"]:
        build.allocate(add=[target["id"]], attribute=tree.attribute)
        tree.round += 1
        now = clock.now()
        if quick_jewel(jewels, target["id"], now + JEWEL * max(0.0, until - now)):
            if tree.points_left() > 0:
                tree.quick_fill(until, inner.QUICK_FILL_RANK)
            if build.score > before + EPSILON and not build.worse(before):
                return True
    build.restore(snap)
    tree.round += 1
    return False


def quick_jewels(jewels: Any, until: float) -> bool:
    build = jewels.build
    sockets, improved = jewels.sync(), False
    empty = [s for s in sockets if build.equipped.get(jewels.slot(s)) is None]
    items = [(slot, bases) for slot, bases in jewels.item_sockets() if build.equipped.get(slot) is None]
    parts: list[Callable[[float], bool]] = [lambda end, s=s: quick_jewel(jewels, s, end) for s in empty]
    parts += [lambda end, s=slot, b=bases: jewels.fill_item_socket(s, b, end) for slot, bases in items]
    if not sockets:
        parts.append(lambda end: take_socket(jewels, end))
    for i, part in enumerate(parts):
        now = clock.now()
        if now >= until:
            break
        improved = part(now + (until - now) / (len(parts) - i)) or improved
    return improved


# In the run: which setups get one, and for how long -------------------------------------------------------------------

def lines(workers: int) -> int:
    return max(LINES, workers)


def seconds(run: Any, finalize: float, waves: int, fresh: bool = False) -> float:
    """One wave's seconds: the plan's (turn_plan), or a share of what is left before the finish. `fresh`: the setups had no
    probe and are set up inside this turn, so it gets the choosing's time too."""
    from builder.search import turn_plan

    if turn_plan.on():
        whole = max(PLANNED_LEAST * run.seconds, turn_plan.left_for_quick(run, finalize, fresh))
    else:
        whole = min(MOST, max(SHARE * (run.remaining() - finalize), SHARE_LEAST * run.seconds))
    return whole / max(1, waves)


def batch(run: Any, pool: Any, setups: list, states: dict, by_line: dict, each: float, salt: int = 0, said: str = "") -> list[dict]:
    """A quick turn of `each` seconds for every one of `setups`, from its best probe where it had one (`states`); the results, best
    first. Every line of a setup goes on from its result."""
    from builder.search import trial_pick
    from builder.search.run import FOCUS_FULL_DPS, replica_goals

    goal = replica_goals(run.request.objective, 1)[0]
    run.emit("status", message=f"A quick turn for every part of {len(setups)} setup(s){said}, {each:.0f} s each")
    tasks = [("builder.search.inner:optimize_task", {
        "payload": run.payload, "skeleton": s.as_dict(), "seconds": each, "seed": run.task_seed(7907 + salt + i),
        "state": run.line_state(by_line, states, s.label, 0, goal), "goal": goal, "full": FOCUS_FULL_DPS, "quick": True})
        for i, s in enumerate(setups)]
    close = getattr(run, "task_close", None)
    raw = run._tasks(pool, tasks)
    if close is not None:  # (as the coarse round: its close-out isn't a fine turn's)
        run.task_close = close
    results = run._record(raw)
    run.keep_states(states, results)
    for result in results:
        for replica in range(max(1, run.workers)):
            by_line[(result["label"], replica, goal or "")] = result["state"]
    run.coarse_rows = [*getattr(run, "coarse_rows", []), *(
        {**r["coarse"], "line": r.get("label"), "round": "quick turn"} for r in raw if isinstance(r, dict) and r.get("coarse"))]
    ranked = sorted(results, key=trial_pick.trial_key)
    for r in ranked:
        run.emit("probe", skeleton=r["label"], dps=r["dps"], clear=r.get("clear"), value=r.get("value"), score=r["score"],
                 deficits=[d["label"] for d in r["deficits"]])
    return ranked


def turn(run: Any, pool: Any, setups: list, states: dict, by_line: dict, finalize: float) -> list | None:
    """Run.execute's quick turn: one task for each of `setups` (the probes' order, best first). The setups in the order of their
    whole builds; None: none came back, all is as before."""
    from builder.search.skeletons import Skeleton

    if not setups or run.should_cancel():
        return None
    each = seconds(run, finalize, math.ceil(len(setups) / max(1, run.workers)), fresh=not states)
    ranked = batch(run, pool, setups, states, by_line, each)
    if not ranked:
        return None
    kept = run.with_required(ranked[:max(1, run.workers // 3)], ranked)
    return [Skeleton(**r["skeleton"]) for r in kept]
