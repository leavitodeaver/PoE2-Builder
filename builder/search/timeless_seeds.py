"""(SEEDS1, part C, 29 Dec 2026) Which Timeless jewel, with which seed and conqueror, in which socket: worked out for THIS build.

A seed makes something else of every notable in every socket (builder/timeless_draw.py), 7,901 seeds for Heroic Tragedy and
30,899 for Undying Hate. No seed is tried blindly:
1. GLANCE, every circle (a jewel in a socket). The jewel is really socketed, so the build has lost the jewel that was there,
   the original notables and a replaced keystone, and has the Tribute of the small passives. One what-if with every conquered
   notable giving nothing (bridge.timelessDeltas) is the circle's base.
2. VALUE, once a jewel: each notable it can make, put on one place by a what-if. Undying Hate's go with the Tribute, so in
   another circle they count by its Tribute.
3. SUM: a seed's worth is the circle's base and the sum over its places, a table look-up a place, all seeds at once.
4. STUDY, the STUDIED best circles: what leaving a held notable would free, what walking to a free one costs and gives (REACH
   points at most). Notables that serve the same end give less together (two "increased damage"), so the TOGETHER strongest
   are tried two by two, once a jewel, and the SHORT best sums are put in order again with that. The best few seeds are
   scored whole, by one what-if each. The notables are then valued again beside the best seed's others, summed again, and so
   on until the best seed stays.
5. MAKE the best circles for real: weak branches out, the notables worth it in, the tree grown round them, the seed chosen
   once more on the new tree. Kept only if the build is better, both at rest (at_rest): on a finished build a what-if's
   0.26 of score came down to 0.04 once settled (2b75b, POE2T39815), so the real build alone decides.
A look keeps to its share of the round (jewels.TIMELESS_SHARE) but carries its best circle through; what the time cut short
goes on in the next round (Look), nothing done twice.
A jewel given with its seed (an owned one, one the request names) keeps its seed, its conqueror and its lines: each of its circles
has that one seed, and only the socket and the tree round it are chosen, from more sockets (NAMED_REACH), for there the choice is.
What so many points cost comes from the build's own weakest branches, all of them gone at once (costs_of_points). The conqueror's name changes nothing but the keystone, so
it is chosen by the keystones in reach, for and against.

What a what-if can't see: a condition the search settles between steps (Rage from "Gain 1 Rage on Melee Hit", say). Such a
notable is worth too little in 2 to 4 and its full worth in 5 (an UNDERCOUNT of those seeds).
A price is the jewel's own, for any seed: whether anybody sells THIS seed is not known here, and the note says so."""

from __future__ import annotations

import dataclasses
import heapq
import itertools
import operator
from dataclasses import dataclass, field

from builder import clock, timeless_draw
from builder.search import timeless, unfinished
from builder.search.radius import compact, variants_of
from builder.search.state import EPSILON, SETTLE_NOISE
from builder.search.tree import FULL_EVERY

VERSIONS = timeless_draw.VERSIONS
REACH = 5  # points walked to a conquered notable or keystone, at most
SOCKET_REACH = 4  # points walked to a socket the tree doesn't have yet
NEW_SOCKETS = 3  # the nearest of them looked at
NAMED_REACH, NAMED_SOCKETS = 8, 10  # the same for a jewel given with its seed: one seed a circle, so a socket costs little
STUDIED = 4  # circles studied
MARGIN = 0.02  # a circle whose best sum is this much below the build isn't studied
WHOLE = 8  # seeds scored whole a round
TOGETHER = 6  # the strongest notables, tried two by two
SHORT = 4000  # the best sums put in order again with that
WORTH = 1e-4  # (a notable worth less than this score has no say in it)
ROUNDS = 3  # rounds of whole scores, the notables valued again beside the best seed between them, at most
BUILT = 2  # circles made for real
PRICE_POINTS = 8  # the points the price of one is read from: the weakest branches of about so many
MOST_POINTS = 40  # the most the build could free for a circle
PAYING = 4  # rounds of what-ifs in which the branches that pay are found, at most
TOO_MUCH = 0.002  # score a point: a branch that costs this much more once the others are gone stays
NO_MORE = 1.0  # score a point that the tree can't free
GLANCED = 500  # the best sums of a glance, their points paid exactly
LOOKING = 0.4  # of a look's time for finding the circles; then the best is made for real, whatever is left
MAKING = 0.7  # of it, until which another circle is begun
MADE = 3.0  # times the build's way to rest: a circle made, grown and at rest again takes about so long
AGAIN_SHARE = 0.3  # a further whole look only where the last one's time is no more than this of what is left
LISTED = 4.0  # times a ranking of 8 seeds in 2 rounds: a list ranks 40 in 3 and reads 20 once more
NEVER = float("-inf")
SOCKET_PART = "the Timeless jewel's socket"  # (Jewels.seed_socket_open's "Not finished" row, gone once a look is whole)


@dataclass
class Place:
    """A notable or keystone the jewel conquers."""

    id: int
    name: str
    path: tuple[int, ...] = ()  # the points to it; empty: the tree holds it
    branch: tuple[int, ...] = ()  # held: what would leave with it; empty: it can't leave
    own: float = 0.0  # free: what the way there gives, the notable itself giving nothing
    without: float = NEVER  # held: what leaving it gives, its points spent at the price


@dataclass
class Circle:
    """One jewel in one socket."""

    version: int
    socket: int
    path: tuple[int, ...]  # to a socket the tree doesn't have yet
    costs: list[float]  # what so many more points cost the build, in score (costs_of_points)
    base: float = 0.0  # the score with every conquered notable giving nothing (a new socket's points paid)
    bare: float = 0.0  # the same, nothing paid
    tribute: float = 0.0
    places: list[Place] = field(default_factory=list)
    seeds: range = range(0)  # the seeds to choose from, in the order of `known`
    conqueror: int = 1  # 1 to 3 / 1 to 5
    keystones: dict[int, str] = field(default_factory=dict)  # {passive the tree takes: its legion id}
    keystone_paths: set[int] = field(default_factory=set)
    dropped: tuple[int, ...] = ()  # a held keystone's branch, better left
    keystone_gain: float = 0.0
    values: list[float] = field(default_factory=list)  # what each notable of the jewel's pool is worth on a place
    known: dict[int, bytes] = field(default_factory=dict)  # {place: what each seed makes of it}
    glance: float = NEVER  # the best sum, before the circle is studied
    studied: bool = False
    made: bool = False  # for real, and not kept
    best: list[tuple[float, int]] = field(default_factory=list)  # (whole score, seed), best first

    @property
    def price(self) -> float:
        """One point, for the choice of a single place."""
        return self.costs[PRICE_POINTS] / PRICE_POINTS

    def cost(self, points: int) -> float:
        """So many points more than the tree has (fewer: what they are worth elsewhere, at the price of one)."""
        return self.costs[min(points, MOST_POINTS)] if points >= 0 else self.price * points

    @property
    def held(self) -> dict[str, str]:
        """The what-if that every held notable gives nothing."""
        return {str(p.id): "" for p in self.places if not p.path}


def given(option) -> int | None:
    """The seed of a jewel whose text has one; None: any seed may be chosen."""
    return timeless_draw.seed_in(option.raw)


def conqueror_of(option) -> int:
    """The conqueror in the jewel's text, 1 = the first of the game's order; 1 too where it names none."""
    names = timeless_draw.CONQUERORS[option.name]
    return next((i for i, name in enumerate(names, 1) if name in option.raw), 1)


def pool_ids(version: int) -> list[str]:
    return timeless_draw.pool(version)["ids"]


def with_seed(option, conqueror: int, seed: int):
    """The jewel with this conqueror (its variant, 1 = the first) and this seed; None: it has no such variant."""
    from builder.search.jewels import SEED_RANGE

    variants = variants_of(option.raw)
    if variants is None or conqueror not in variants.usable:
        return None
    raw = SEED_RANGE.sub(lambda m: f"{seed}{m.group(3)}", compact(option.raw, (conqueror,)))
    return dataclasses.replace(option, raw=raw, variants=variants.label((conqueror,)))


def as_asked(request, option):
    """A Timeless jewel whose seed and conqueror the request gives (BuildRequest.timeless_seeds): that very jewel; else as it is."""
    asked = next((a for a in getattr(request, "timeless_seeds", None) or () if a.name == option.name), None)
    if asked is None:
        return option
    note = f"seed {asked.seed} ({asked.conqueror}), as you asked. The price is for any seed; what this one costs is not known"
    return dataclasses.replace(with_seed(option, timeless_draw.CONQUERORS[option.name].index(asked.conqueror) + 1, asked.seed),
                               price_note="; ".join(n for n in (option.price_note, note) if n))


def candidate(jewels, option, conqueror: int, seed: int):
    """The jewel with this conqueror (its variant) and this seed, priced as the jewel is (rolled_price), and the note that the
    seed itself has no known price. One given with its seed: itself."""
    if given(option) is not None:
        return option
    chosen = with_seed(option, conqueror, seed)
    if chosen is None:
        return None
    priced = jewels.rolled_price(chosen, variants_of(option.raw))
    note = f"seed {seed} ({chosen.variants[0]}): if you find it. The price is for any seed; what this one costs is not known"
    return dataclasses.replace(priced, price_note="; ".join(n for n in (priced.price_note, note) if n))


@dataclass
class Look:
    """A look at every circle for the build as it stands: one the time cut short goes on where it stopped."""

    signature: tuple
    costs: list[float]
    circles: list[Circle] = field(default_factory=list)
    glanced: set[tuple[int, int]] = field(default_factory=set)  # (version, socket)
    still: float | None = None  # the build's own score at rest


class SeedSearch:
    def __init__(self, jewels) -> None:
        self.jewels, self.build, self.tree, self.gear = jewels, jewels.build, jewels.tree, jewels.gear
        self.seen = None  # the state the last whole look left: nothing is looked at twice
        self.worth: dict[int, tuple[list[float], float]] = {}  # {version: (values, the Tribute they were read at)}, one look
        self.pairs: dict[int, dict[tuple[int, int], float]] = {}  # {version: together()'s answer}, one look
        self.record: dict = {}  # what the last look did (the timing and the tests)
        self.took = 0.0  # its seconds
        self.begun: Look | None = None  # the look the time cut short
        self.resting = 0.0  # the seconds the last at_rest took
        self.ranking = 0.0  # the seconds the last rank of the worn jewel's seeds took
        self.spare: list[frozenset[int]] = []  # what pays for more points, in this order (costs_of_points)

    def at_rest(self) -> float:
        """The build's score, its spending counted, once its conditions stand still. One round isn't enough to compare two
        builds by: a strong one's rounds can go in a circle (POE2T39800: 8.31, 8.25, 8.40 with nothing changed), more than a
        jewel is worth."""
        still, began = getattr(self.jewels, "settle_still", None), clock.now()
        still() if callable(still) else self.gear.settle()
        self.resting = clock.now() - began
        return self.worth_it()

    def worth_it(self) -> float:
        return self.build.score - self.gear.lam * self.build.spent()

    # What is in the build -------------------------------------------------------------------------------------------------

    def held(self) -> dict[str, object]:
        return {s: o for s, o in self.build.equipped.items() if o is not None and o.name in VERSIONS}

    def options(self) -> dict[int, object]:
        """{version: the jewel} the request leaves to choose from. A required one is the only one; one the build wears with the
        seed the request gives, or as an owned one, is the only one too, with its seed."""
        from builder.search.gear import OWNED

        ctx = self.jewels.ctx
        asked = {a.name for a in getattr(ctx.compiled.request, "timeless_seeds", None) or ()}
        for worn in self.held().values():
            if given(worn) is not None and (worn.confidence == OWNED or worn.name in asked):
                return {VERSIONS[worn.name]: worn}
        found = {VERSIONS[o.name]: o for o in ctx.item_options.get("Jewel", []) if o.unique and o.name in VERSIONS}
        required = [VERSIONS[n] for n in ctx.compiled.request.require.uniques if n in VERSIONS]
        return {v: o for v, o in found.items() if not required or v in required}

    def choices(self) -> dict[int, object]:
        """options() less an owned jewel whose seed the request doesn't give: it has one already, which one isn't known, so none is chosen
        for it (it counts with the average of what it can be, and lists() shows which seeds would do)."""
        owned = set(getattr(self.jewels.ctx.compiled.request, "owned_uniques", None) or ())
        return {v: o for v, o in self.options().items() if given(o) is not None or o.name not in owned}

    def home(self) -> int | None:
        """The socket of a Historic jewel the request requires (Search.place_required_jewel locks it like a required passive)."""
        return next((int(s.split()[-1]) for s in self.held() if s in self.build.locked_slots and s.startswith("Jewel ")), None)

    def move_lock(self, old: int | None, new: int) -> None:
        """A required jewel in another socket: the lock goes with it, and the tree may leave the old one."""
        if old is not None and old != new:
            locked, required, slot = self.build.locked_slots, self.tree.required, self.jewels.slot
            locked.discard(slot(old))
            locked.add(slot(new))
            required.discard(old)
            required.add(new)

    def first_socket(self, name: str) -> None:
        """A required jewel stands in the first socket that would do, and only a full jewel round tries the others, which a short search
        doesn't reach (POE2T39907: none in 300 s on 2 engines): a "Not finished" row, gone once run() has looked at them all."""
        unfinished.note(self.build, "jewels", SOCKET_PART, detail=(
            f"your {name} stands in the first socket that would do: the time ran out before the round that tries the others and shapes the "
            "tree round it. Under \"Keep working on this build\", choose \"One more jewel round\" and \"Optimize this part only\""))

    def signature(self) -> tuple:
        build = self.build
        nodes = frozenset(n["id"] for n in build.call("allocatedNodes")["nodes"])
        return nodes, tuple(sorted((s, o.raw) for s, o in build.equipped.items() if o is not None)), round(build.score, 4)

    def costs_of_points(self) -> list[float]:
        """What 0, 1, ... MOST_POINTS more points cost the build: nothing while it has points left, then the branches that
        give it least (`spare`), each number measured with all of them gone at once: over a floor one Life passive less is
        free, and so is another, but not both. A branch that costs more so than alone stays, and the next one pays."""
        free, self.spare = max(self.tree.points_left(), 0), []
        costs = [0.0] * (min(free, MOST_POINTS) + 1)
        rest = self.tree.weakest_branches() if free < MOST_POINTS else []
        steps, gone, loss = [], frozenset(), 0.0
        for turn in range(PAYING):
            line, more = [], gone
            for alone, branch in rest:
                if free + len(more) >= MOST_POINTS:
                    break
                if not branch <= more:
                    more |= branch
                    line.append((alone, branch, more))
            if not line:
                break
            scored = self.build.node_deltas([{"remove": sorted(m)} for *_, m in line])
            for (alone, branch, more), (score, _) in zip(line, scored):
                lost = self.build.score - score
                if turn < PAYING - 1 and lost - loss > (max(alone, 0.0) + TOO_MUCH) * len(more - gone):
                    rest = [(a, b) for a, b in rest if not b >= branch]
                    break
                self.spare.append(more - gone)
                gone, loss = more, lost
                steps.append((free + len(gone), lost))
            else:
                break
        for points in range(len(costs), MOST_POINTS + 1):
            enough = [lost for freed, lost in steps if freed >= points]
            costs.append(max(min(enough), 0.0) if enough else costs[-1] + NO_MORE)
        return costs

    # One circle -----------------------------------------------------------------------------------------------------------

    def ask(self, cases: list[dict]) -> list[float]:
        """The score of each what-if; points past the budget cost nothing here (each case's points are paid at the price)."""
        objective = self.build.objective
        slack, objective.points_slack = objective.points_slack, float("inf")
        try:
            return [score for score, _ in self.build._deltas("timelessDeltas", cases)] if cases else []
        finally:
            objective.points_slack = slack

    def walk(self, place: Place, nodes: dict[str, str]) -> dict:
        return {"nodes": nodes, "add": [place.id], "addPaths": True, "attribute": self.tree.attribute}

    def open(self, version: int, socket: int, path: tuple[int, ...], costs: list[float], stays: bool = False,
             named=None) -> Circle | None:
        """The circle of the jewel socketed now: its base, its places, its keystones (`stays`: the tree leaves none of them;
        `named`: a jewel given with its seed, the one there is to choose). None: it would take a passive the request asks for."""
        tree, every = self.tree, timeless_draw.seeds(version)
        circle = Circle(version, socket, path, costs, seeds=every)
        if named is not None:
            circle.seeds = range(given(named), given(named) + 1)
        at = slice(circle.seeds.start - every.start, circle.seeds.stop - every.start)
        nodes = self.build.call("timelessCircle", reach=REACH)["nodes"]
        if any(n["id"] in tree.required for n in nodes):
            return None
        forbidden, protected, keystones = tree.forbidden, tree.protected(), []
        for node in nodes:
            place = Place(node["id"], node["name"], tuple(node.get("path") or ()))
            if node["allocated"]:
                branch = {node["id"], *(node.get("depends") or ())}
                if not stays and not node.get("granted") and socket not in branch and not branch & protected:
                    place.branch = tuple(sorted(branch))
            elif not place.path or place.id in forbidden or forbidden.intersection(place.path):
                continue
            if node["type"] == "Keystone":
                keystones.append(place)
            else:
                circle.places.append(place)
                circle.known[place.id] = timeless_draw.every_seed_of(version, socket, place.id)[at]
        blank, legions = circle.held, {int(k): row["id"] for k, row in timeless.jewel(version)["keystones"].items()}
        if named is not None:
            legions = {k: v for k, v in legions.items() if k == conqueror_of(named)}
        cases, asked = [{"nodes": blank}], []
        for place in keystones:
            for conqueror, legion in legions.items():
                asked.append((place, conqueror))
                become = {**blank, str(place.id): legion}
                cases.append(self.walk(place, become) if place.path else {"nodes": become})
            if place.branch:
                asked.append((place, 0))
                cases.append({"nodes": blank, "remove": list(place.branch)})
        circle.bare, *scores = self.ask(cases)
        circle.base = circle.bare - circle.cost(len(path))
        circle.tribute = float((self.build.call("stats", fields=["Tribute"]) or {}).get("Tribute") or 0.0)
        gains: dict[int, dict[int, float]] = {}  # {keystone: {conqueror, 0 = left: gain}}
        for (place, conqueror), score in zip(asked, scores):
            points = len(place.path) if place.path else 0 if conqueror else -len(place.branch)
            gains.setdefault(place.id, {})[conqueror] = score - circle.bare - circle.price * points
        self._keystones(circle, keystones, legions, gains)
        return circle

    @staticmethod
    def _keystones(circle: Circle, keystones: list[Place], legions: dict[int, str], gains: dict) -> None:
        """The conqueror whose keystone gives the build most (or costs it least), and which keystones the tree then takes."""
        def total(conqueror: int) -> float:
            return sum(max(gains[p.id][conqueror], 0.0 if p.path else gains[p.id].get(0, NEVER)) for p in keystones)

        circle.conqueror = max(legions, key=lambda c: (total(c), -c))
        circle.keystone_gain = total(circle.conqueror)
        for place in keystones:
            gain = gains[place.id]
            if place.path:
                if gain[circle.conqueror] > 0.0:
                    circle.keystones[place.id] = legions[circle.conqueror]
                    circle.keystone_paths.update(place.path)
            elif gain[circle.conqueror] >= gain.get(0, NEVER):
                circle.keystones[place.id] = legions[circle.conqueror]
            else:
                circle.dropped += place.branch

    def ways(self, circle: Circle) -> None:
        """What the way to each free notable gives, and what leaving each held one gives (its points spent at the price)."""
        blank, asked = circle.held, [p for p in circle.places if p.path or p.branch]
        scores = self.ask([self.walk(p, {**blank, str(p.id): ""}) if p.path else {"nodes": blank, "remove": list(p.branch)}
                           for p in asked])
        for place, score in zip(asked, scores):
            if place.path:
                place.own = score - circle.bare
            else:
                place.without = score - circle.bare + circle.price * len(place.branch)

    def value(self, circle: Circle, beside: int | None = None) -> list[float]:
        """What each notable of the jewel's pool gives this build on one place of the circle: the others giving nothing, or
        (`beside`) being what that seed makes them."""
        place = next((p for p in circle.places if not p.path), circle.places[0])
        case: dict = {"nodes": circle.held}
        if beside is not None:
            case, _ = self.case(circle, beside)
            left = set(case.get("remove", ()))
            place = next((p for p in circle.places if str(p.id) in case["nodes"] and p.id not in left), place)
            if place.id in left:
                case["remove"] = sorted(left - set(place.branch))
        if place.path and place.id not in case.get("add", ()):  # (nothing held in the circle: the notable alone, without its way)
            case["add"] = [*case.get("add", ()), place.id]
        weights, ids, key = timeless_draw.pool(circle.version)["weights"], pool_ids(circle.version), str(place.id)
        drawn = [i for i, weight in enumerate(weights) if weight]
        nothing, *scores = self.ask([{**case, "nodes": {**case["nodes"], key: become}} for become in ("", *(ids[i] for i in drawn))])
        values = [0.0] * len(weights)
        for i, score in zip(drawn, scores):
            values[i] = score - nothing
        return values

    def values_in(self, circle: Circle) -> list[float]:
        """value() once a look for each jewel: Heroic Tragedy's notables don't depend on the socket; Undying Hate's go with
        the Tribute ("per 10 Tribute"), so they are read again only where there is much more of it than where they were."""
        tribute = circle.tribute if circle.version == timeless_draw.UNDYING_HATE else 1.0
        found = self.worth.get(circle.version)
        if found is None or tribute > 1.5 * found[1]:
            found = self.worth[circle.version] = (self.value(circle), tribute)
        values, read_at = found
        return values if read_at in (0.0, tribute) else [v * tribute / read_at for v in values]

    def together(self, circle: Circle, values: list[float]) -> dict[tuple[int, int], float]:
        """{(one, other) in the pool: c} for the strongest notables: both at once give theirs and c x the one's x the
        other's worth. The build decides c, the socket hardly does, so it is measured once a look for each jewel."""
        if circle.version not in self.pairs:
            held = list(circle.held)
            if len(held) < 2:
                return {}
            top = sorted(i for i in heapq.nlargest(TOGETHER, range(len(values)), key=values.__getitem__) if values[i] > WORTH)
            duos, ids = list(itertools.combinations_with_replacement(top, 2)), pool_ids(circle.version)
            nothing, *scores = self.ask([{"nodes": circle.held}, *({"nodes": {**circle.held, held[0]: ids[i]}} for i in top),
                                         *({"nodes": {**circle.held, held[0]: ids[i], held[1]: ids[j]}} for i, j in duos)])
            here = {i: score - nothing for i, score in zip(top, scores)}  # (alone in THIS circle: `values` may be another's)
            self.pairs[circle.version] = {(i, j): (score - nothing - here[i] - here[j]) / (here[i] * here[j])
                                          for (i, j), score in zip(duos, scores[len(top):]) if min(here[i], here[j]) > WORTH}
        return self.pairs[circle.version]

    @staticmethod
    def gains(circle: Circle, place: Place, values: list[float]) -> list[float]:
        """What the place adds with each notable of the pool: taken, or (a free one) not walked to, (a held one) left."""
        if place.path:
            cost = place.own - circle.price * len(place.path)
            return [max(value + cost, 0.0) for value in values]
        return [max(value, place.without) for value in values]

    def sums(self, circle: Circle, values: list[float]) -> list[float]:
        """Every seed's sum over the circle, in seeds()' order."""
        totals = [circle.base + circle.keystone_gain] * len(circle.seeds)
        for place in circle.places:
            table = self.gains(circle, place, values)
            totals = list(map(operator.add, totals, map(table.__getitem__, circle.known[place.id])))
        return totals

    @staticmethod
    def worth_walking(circle: Circle, free: list[tuple[float, int, object]]) -> tuple[float, list]:
        """(what they add, which) of the free places as (gain, points, it): the best first for a point, as far as it pays."""
        best, least, points, total = (0.0, 0), len(circle.path) + len(circle.keystone_paths), 0, 0.0
        order = sorted((f for f in free if f[0] > 0.0), key=lambda f: -f[0] / f[1])
        for k, (gain, more, _) in enumerate(order, 1):
            total, points = total + gain, points + more
            added = total - circle.cost(least + points) + circle.cost(least)
            if added > best[0]:
                best = added, k
        return best[0], [it for *_, it in order[:best[1]]]

    def shortlist(self, circle: Circle, totals: list[float], count: int, pairs: dict[tuple[int, int], float],
                  short: int = SHORT) -> list[tuple[float, int]]:
        """[(sum, place in seeds()' order)] of the best `count`: the `short` best sums added up again, all the points paid
        together (a sum pays each at the price of one) and the strong notables' `pairs` seen."""
        values, held, free = circle.values, [], []
        for place in circle.places:
            picks = circle.known[place.id]
            if place.path:
                free.append((picks, place.own, len(place.path)))
            else:
                held.append((picks, place.without))

        def whole(at: int) -> float:
            total, made = circle.base + circle.keystone_gain, []
            for picks, without in held:
                if values[picks[at]] > without:
                    made.append(picks[at])
                    total += values[picks[at]]
                else:
                    total += without
            if free:
                added, walked = self.worth_walking(circle, [(values[p[at]] + own, points, p[at]) for p, own, points in free])
                total += added
                made += walked
            if pairs:
                total += sum(pairs.get(duo, 0.0) * values[duo[0]] * values[duo[1]] for duo in itertools.combinations(sorted(made), 2))
            return total

        first = heapq.nlargest(max(short, count), range(len(totals)), key=totals.__getitem__)
        return heapq.nlargest(count, ((whole(at), at) for at in first), key=lambda x: (x[0], -x[1]))

    def case(self, circle: Circle, seed: int) -> tuple[dict, int]:
        """(the what-if that is this seed's whole answer: what each place becomes, what is walked to, what is left; the
        points it takes more than the tree has, a new socket's aside)."""
        ids, at = pool_ids(circle.version), seed - circle.seeds.start
        nodes, add, walked, left = {}, [], set(circle.keystone_paths), set(circle.dropped)
        wanted = {p.id for p in circle.places if not p.path and circle.values[circle.known[p.id][at]] >= p.without}
        for place in self.worth_walking(circle, [(circle.values[circle.known[p.id][at]] + p.own, len(p.path), p)
                                                 for p in circle.places if p.path])[1]:
            add.append(place.id)
            walked.update(place.path)
        for place in circle.places:
            if not place.path and place.id not in wanted and not wanted.intersection(place.branch):  # (nothing wanted hangs on it)
                left.update(place.branch)
        for place in circle.places:
            if not place.path or place.id in walked:  # (walked through on the way to another counts too)
                nodes[str(place.id)] = ids[circle.known[place.id][at]]
        for passive, legion in circle.keystones.items():
            nodes[str(passive)] = legion
            if passive in circle.keystone_paths:
                add.append(passive)
        case = {"nodes": nodes}
        if add:
            case.update(add=add, addPaths=True, attribute=self.tree.attribute)
        if left:
            case["remove"] = sorted(left)
        return case, len(walked) - len(left)

    def whole(self, circle: Circle, seeds: list[int]) -> list[tuple[float, int]]:
        cases = [self.case(circle, seed) for seed in seeds]
        return [(score - circle.cost(len(circle.path) + points), seed)
                for score, seed, (_, points) in zip(self.ask([case for case, _ in cases]), seeds, cases)]

    def rank(self, circle: Circle, count: int = WHOLE, rounds: int = ROUNDS) -> None:
        """circle.best: the best seeds by their whole score."""
        circle.values = self.values_in(circle)
        first, scored, leader = circle.seeds.start, {}, None
        for turn in range(rounds):
            # (valued beside the best seed's others, a notable's worth has what they take from it already)
            pairs = self.together(circle, circle.values) if turn == 0 else {}
            top = [first + i for _, i in self.shortlist(circle, self.sums(circle, circle.values), count, pairs)]
            fresh = [seed for seed in top if seed not in scored]
            scored.update({seed: score for score, seed in self.whole(circle, fresh)})
            circle.best = sorted(((score, seed) for seed, score in scored.items()), key=lambda x: (-x[0], x[1]))
            if not fresh or turn == rounds - 1 or circle.best[0][1] == leader:
                break
            leader = circle.best[0][1]
            circle.values = self.value(circle, beside=leader)

    # The search -----------------------------------------------------------------------------------------------------------

    def take_out(self) -> None:
        for slot in list(self.held()):
            self.build.equip(slot, None)

    def socket_it(self, socket: int, path: tuple[int, ...], jewel) -> bool:
        """The jewel in this socket, the one Historic jewel of the build; False: it costs more than is left."""
        build, slot = self.build, self.jewels.slot(socket)
        for other in [s for s in self.held() if s != slot]:
            build.equip(other, None)  # (Limited to: 1 Historic)
        if path:
            build.allocate(add=[socket], attribute=self.tree.attribute)
        if (jewel.price or 0.0) > self.gear.left_for(slot) + 1e-9:
            return False
        build.equip(slot, jewel)
        return True

    def sockets(self, reach: int = SOCKET_REACH, new: int = NEW_SOCKETS) -> dict[int, tuple[int, ...]]:
        """{socket: the points to it}: the tree's own that take a unique, those with most conquered notables of the tree in
        reach first, and the `new` nearest free ones."""
        jewels, tree, facts = self.jewels, self.tree, timeless_draw.data()["sockets"]
        nodes = {n["id"] for n in self.build.call("allocatedNodes")["nodes"]}
        own = [s for s in jewels.sync() if str(s) in facts and not jewels.plain_only(s) and not jewels.holds(s)]
        own.sort(key=lambda s: (-len(nodes.intersection(facts[str(s)]["notables"])), s))
        near = [n for n in self.build.call("frontier", maxDistance=reach, sockets="only")["nodes"]
                if str(n["id"]) in facts and not tree.forbidden.intersection(n["path"])]
        near.sort(key=lambda n: (n["distance"], n["id"]))
        return {**{s: () for s in own}, **{n["id"]: tuple(n["path"]) for n in near[:new]}}

    def look(self, options: dict[int, object], snap: dict, look: Look, deadline: float) -> bool:
        """Every circle, each jewel in each socket, at a glance, into `look`; False: not all, for the time. Leaves the build
        without a Historic jewel."""
        build, jewels, whole = self.build, self.jewels, True
        named = all(given(option) is not None for option in options.values())
        sockets = self.sockets(NAMED_REACH, NAMED_SOCKETS) if named else self.sockets()
        self.take_out()
        for socket, path in sockets.items():
            if all((version, socket) in look.glanced for version in options):
                continue
            if look.circles and clock.now() > deadline:
                whole = False
                break
            slot = jewels.slot(socket)
            was = build.equipped.get(slot)
            reload = bool(path) or jewels.reload_to_put_back(socket, was)
            if path:
                build.allocate(add=[socket], attribute=self.tree.attribute)
            for version, option in options.items():
                if (version, socket) in look.glanced:
                    continue
                if look.circles and clock.now() > deadline:
                    whole = False
                    break
                look.glanced.add((version, socket))
                jewel = candidate(jewels, option, 1, timeless_draw.seeds(version).start)
                if jewel is None or not self.socket_it(socket, (), jewel):
                    continue
                circle = self.open(version, socket, path, look.costs, named=option if given(option) is not None else None)
                if circle is None:
                    continue
                if circle.places:
                    circle.values = self.values_in(circle)
                    circle.glance = self.shortlist(circle, self.sums(circle, circle.values), 1, {}, GLANCED)[0][0]
                    look.circles.append(circle)
            if reload:
                build.restore(snap)
                self.take_out()
            else:
                build.equip(slot, was)
        look.circles.sort(key=lambda c: -c.glance)
        return whole

    def study(self, circle: Circle, option, snap: dict) -> None:
        circle.studied = True
        self.build.restore(snap)
        self.socket_it(circle.socket, circle.path, candidate(self.jewels, option, 1, timeless_draw.seeds(circle.version).start))
        self.ways(circle)
        self.rank(circle)

    def make(self, circle: Circle, option, deadline: float) -> None:
        """The circle for real, with its best seed: what the seed leaves goes, what it walks to comes, `spare` pays, then the
        tree grows on."""
        build, tree = self.build, self.tree
        seed = circle.best[0][1]
        case = self.case(circle, seed)[0]
        jewel = candidate(self.jewels, option, circle.conqueror, seed)
        if not self.socket_it(circle.socket, circle.path, jewel):
            return
        left = set(case.get("remove", ()))
        if left:
            tree.remove_branch(frozenset(left))
        keep = {circle.socket, *circle.path, *(p.id for p in circle.places if not p.path and p.id not in left)}
        for passive in sorted(case.get("add", ())):
            now = next((n["path"] for n in build.call("timelessCircle", reach=REACH + 3)["nodes"]
                        if n["id"] == passive and n.get("path")), None)
            if now:
                build.allocate(add=[passive], attribute=tree.attribute)
                keep.update(now)
        self.pay(keep)
        self.gear.settle()
        tree.round += 1
        tree.allocations_since_full = FULL_EVERY
        tree.grow(deadline)
        self.at_rest()

    def pay(self, keep: set[int]) -> None:
        """The points the tree is over by, from `spare`, nothing of `keep` lost; then from the weakest branches there are."""
        tree = self.tree
        over = -tree.points_left()
        if over <= 0:
            return
        hangs = {n["id"]: {n["id"], *n["depends"]} for n in self.build.call("allocatedNodes")["nodes"]}
        guarded, gone = keep | tree.protected(), set()

        def payers():
            yield from self.spare
            yield from (branch for _, branch in tree.weakest_branches())

        for branch in payers():
            here = {i for i in branch if i in hangs}
            if not any(hangs[i] & guarded for i in here):
                gone |= here
            if len(gone) >= over:
                break
        if gone:
            tree.remove_branch(frozenset(gone))
        tree.trim_to_budget()

    def fixed(self, slot: str, worn) -> Circle | None:
        """The circle of the worn jewel, the tree as it stands: nothing is left, nothing walked to."""
        if not slot.startswith("Jewel "):
            return None
        circle = self.open(VERSIONS[worn.name], int(slot.split()[-1]), (), [0.0] * (MOST_POINTS + 1), stays=True)
        if circle is None:
            return None
        circle.places = [p for p in circle.places if not p.path]
        circle.keystones = {k: v for k, v in circle.keystones.items() if k not in circle.keystone_paths}
        circle.keystone_paths = set()
        return circle if circle.places else None

    def reseed(self, options: dict[int, object], deadline: float, weigh=None) -> bool:
        """The best seed for the tree as it stands, the jewel staying in its socket. The finish gives its `weigh` (Search.weigh_uptimes)
        and judges by it, as its tree pass does: coming to rest twice took a big build 57 s."""
        build = self.build

        def judged() -> float:
            if weigh is None:
                return self.at_rest()
            weigh()
            return self.worth_it()

        for slot, worn in self.held().items():
            option = options.get(VERSIONS[worn.name])
            free = option is not None and given(option) is None and clock.now() < deadline
            circle = self.fixed(slot, worn) if free else None
            if circle is None:
                continue
            began = clock.now()
            self.rank(circle, rounds=2)
            self.ranking = clock.now() - began
            jewel = candidate(self.jewels, option, circle.conqueror, circle.best[0][1])
            if jewel is None or jewel.raw == worn.raw or circle.best[0][0] <= build.score + EPSILON:
                continue
            snap, before = build.snapshot(), judged()
            build.equip(slot, jewel)
            if judged() > before + SETTLE_NOISE:
                return True
            build.restore(snap)
            if weigh is not None:
                weigh()
        return False

    def due(self, deadline: float) -> bool:
        """There is a jewel to choose, and a look to go on with; or the build isn't the one the last look left, and that look
        was short beside what is left."""
        if not self.choices():
            return False
        return self.goes_on() or (self.signature() != self.seen and self.took <= AGAIN_SHARE * (deadline - clock.now()))

    def goes_on(self) -> bool:
        """The time cut the last look short, and the build is still the one it is for."""
        return self.begun is not None and self.begun.signature == self.signature()

    def run(self, deadline: float, share: float | None = None) -> bool:
        """One whole look, and the best circles made for real, in `share` seconds (None: all until the deadline) or a little
        more: the best circle found by then is made if that ends before the deadline. True if the build got better."""
        build, tree, options, home = self.build, self.tree, self.choices(), self.home()
        if not self.due(deadline):
            return False
        began, evals, times = clock.now(), build.evals, {}
        mine = deadline - began if share is None else min(share, deadline - began)
        looking, making = began + LOOKING * mine, began + MAKING * mine

        def lap(name: str) -> None:
            times[name] = round(clock.now() - began - sum(times.values()), 2)

        began_at, improved, look = build.score, False, self.begun
        if look is None or look.signature != self.signature():
            self.worth, self.pairs = {}, {}
            improved = self.reseed(options, looking)
            look = self.begun = Look(self.signature(), self.costs_of_points())
        snap, before = build.snapshot(), build.score
        lap("the worn one")
        whole = self.look(options, snap, look, looking)
        lap("glance")
        for circle in [c for c in look.circles[:STUDIED] if c.glance > before - MARGIN and not c.studied]:
            if clock.now() > looking and any(c.studied and not c.made for c in look.circles):
                whole = False
                break
            self.study(circle, options[circle.version], snap)
        lap("study")
        build.restore(snap)
        kept, made = None, []
        studied = sorted((c for c in look.circles if c.studied), key=lambda c: -c.best[0][0])
        ready = [c for c in studied if not c.made and c.best[0][0] > before + EPSILON]
        for circle in ready[:max(BUILT - sum(c.made for c in studied), 0)]:
            if made and clock.now() > making:
                whole = False
                break
            if look.still is None:
                look.still = self.at_rest()
            if clock.now() + MADE * self.resting > deadline:
                whole = False
                break
            self.move_lock(home, circle.socket)
            self.make(circle, options[circle.version], max(making, clock.now()))
            circle.made = True
            self.reseed(options, deadline)
            made.append((circle.version, circle.socket, round(self.worth_it() - look.still, 4)))
            if self.worth_it() > look.still + SETTLE_NOISE:
                improved, kept = True, circle
                break
            if home is not None:
                self.move_lock(circle.socket, home)
            build.restore(snap)
            tree.round += 1
        if kept is None and look.still is not None:
            build.restore(snap)
        lap("make")
        if kept is not None or whole:
            self.seen, self.begun = self.signature(), None
            unfinished.done(build, "jewels", SOCKET_PART)
        self.took = clock.now() - began
        self.record = {"seconds": times, "evals": build.evals - evals,
                       "glance": [(c.version, c.socket, len(c.path), len(c.places), round(c.glance - before, 4)) for c in look.circles],
                       "whole": whole, "study": [(c.version, c.socket, c.best[0][1], round(c.best[0][0] - before, 4)) for c in studied],
                       "made": made, "kept": (kept.version, kept.socket) if kept else None,
                       "gain": made[-1][-1] if kept else round(build.score - began_at, 4)}
        return improved

    def listed(self, circle: Circle, count: int, now: float) -> list[dict]:
        """The circle's best seeds for the tree as it stands, best first, each scored whole (`now`: the build's score), with what it
        makes of each notable the tree holds."""
        self.rank(circle, count=2 * count)
        names, rows = dict(zip(pool_ids(circle.version), timeless_draw.pool(circle.version)["names"])), []
        dps = self.build.objective.dps
        stats = [seen for _, seen in self.build._deltas("timelessDeltas", [self.case(circle, seed)[0] for _, seed in circle.best[:count]])]
        for (score, seed), seen in zip(circle.best, stats):
            made = timeless_draw.conquered(circle.version, seed, circle.socket, [p.id for p in circle.places])
            rows.append({"seed": seed, "gain": score - now, "dps": dps(seen), "changes": {p.id: names[made[p.id]] for p in circle.places}})
        return rows

    def lists(self, count: int = 20, deadline: float = float("inf"), found: list | None = None) -> list[dict]:
        """(Part D) The best seeds of each of the two jewels for the finished build, the tree as it stands: the worn one's in its
        socket; the other's in the tree's own socket where it does most, instead of what the build has there. The build is as before
        afterwards. A jewel that isn't worn isn't begun after `deadline`. Each goes into `found` as it is done, so a hard stop in the
        second leaves the first.
        [{"jewel", "version", "socket", "worn": its seed or None, "instead_of": [names], "conquerors": the ones to look for,
        "notables": {passive: name}, "price": the market's, for any seed, "listed": how many copies of one seed the market should
        have (expected), "dps": the build's now, "rows": listed()'s}]"""
        build, out = self.build, [] if found is None else found
        snap, now, dps = build.snapshot(), build.score, build.objective.dps(build.stats)
        worn = {VERSIONS[o.name]: (s, o) for s, o in self.held().items()}
        self.worth, self.pairs = {}, {}
        try:
            for version, option in sorted(self.options().items(), key=lambda o: o[0] not in worn):
                if version not in worn and clock.now() > deadline:
                    break
                seed, instead = None, []
                if version in worn:
                    slot, jewel = worn[version]
                    seed, circle = given(jewel), self.fixed(slot, jewel)
                    if circle is not None and circle.keystones:  # (the worn conqueror's keystone stands in the build)
                        circle.conqueror = conqueror_of(jewel)
                        circle.keystones, circle.keystone_gain, only = {}, 0.0, [circle.conqueror]
                    else:
                        only = []
                else:
                    circle, instead = self.best_place(version, option, snap)
                    only = [circle.conqueror] if circle is not None and circle.keystones else []
                if circle is not None:
                    names = list(timeless_draw.CONQUERORS[option.name])
                    out.append({"jewel": option.name, "version": version, "socket": circle.socket, "worn": seed, "instead_of": instead,
                                "conquerors": [names[c - 1] for c in only] or names,
                                "price": (self.jewels.ctx.market_price(option.name) or (None,))[0],
                                "listed": self.expected(option.name, len(only) or len(names)),
                                "notables": {p.id: p.name for p in circle.places}, "dps": dps, "rows": self.listed(circle, count, now)})
        finally:
            build.restore(snap)
        return out

    def listing(self, most: float) -> float:
        """The seconds one jewel's list may take on this build: LISTED rankings of the worn jewel's seeds; `most` where none was made."""
        return min(LISTED * self.ranking, most) if self.ranking else most

    def expected(self, name: str, conquerors: int) -> float | None:
        """How many copies of one seed by one of so many conquerors the price feed's listings should hold, if every seed and conqueror
        is as common as the next (LOW: nothing says so, and nothing says otherwise). None: no number of listings known."""
        listings = (self.jewels.ctx.unique_prices.get(name) or (None, None))[1]
        if not listings:
            return None
        return listings / len(timeless_draw.seeds(timeless_draw.VERSIONS[name])) * conquerors / len(timeless_draw.CONQUERORS[name])

    def best_place(self, version: int, option, snap: dict) -> tuple[Circle | None, list[str]]:
        """(the circle in the tree's own socket where this jewel does most, the jewels it takes the place of), socketed; (None, []):
        no socket for it, or it costs more than is left."""
        build, best = self.build, None
        jewel = candidate(self.jewels, option, 1, timeless_draw.seeds(version).start)
        if jewel is None or given(option) is not None:
            return None, []
        for turn, socket in enumerate([s for s, path in self.sockets().items() if not path]):
            if turn:  # (the build stands as in `snap` at first; a restore took a big one 1.4 s)
                build.restore(snap)
            slot = self.jewels.slot(socket)
            goes = [o.name for o in [build.equipped.get(slot), *(o for s, o in self.held().items() if s != slot)] if o is not None]
            circle = self.fixed(slot, jewel) if self.socket_it(socket, (), jewel) else None
            if circle is None:
                continue
            circle.values = self.values_in(circle)
            circle.glance = self.shortlist(circle, self.sums(circle, circle.values), 1, {}, GLANCED)[0][0]
            if best is None or circle.glance > best[0].glance:
                best = circle, goes
        build.restore(snap)
        if best is None:
            return None, []
        self.socket_it(best[0].socket, (), jewel)
        return best
