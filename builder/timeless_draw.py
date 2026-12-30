"""What a Timeless jewel's SEED does (SEEDS1, 29 Dec 2026): which notable each conquered notable becomes, and where a
desecrated Undying Hate's "One Conquered Notable Passive Skill becomes X" lands. Nothing here needs Path of Building:
plain Python and builder/data/timeless_draw.json (tools/build_timeless_draw.py, from the game's own files).

THE METHOD (public since 29 Dec 2026: PathOfBuilding-PoE2 issue #3195, its pull request #3194 for the overrides; written
here from the words, no code copied). PROVEN on the game: the in-game readings published there (19 hidden numbers, 12
overrides), and every seed's notables are those of #3194's tables (tests/test_timeless_draw.py).
1. A hidden number for the jewel IN THIS SOCKET: the first roll of [seed, version, 1, socket row, 0], its low 16 bits
   with the top one flipped. Version: 6 Heroic Tragedy, 7 Undying Hate. Socket row: the row of the game's table
   PassiveJewelSlots, from 0. So one seed does something else in every socket, and the conqueror's name changes nothing
   but the keystone.
2. Each conquered notable: a new generator from [passive, hidden number, 12345]; one roll below 101 is thrown away; then
   down the jewel's notables in table order: total += weight; a roll below total that is < weight takes this one. The
   last one taken stays.
3. An override (Undying Hate only): the notables in the radius by distance (32-bit float), then by the graph's own order;
   a sum over their table rows ("sum" in the data file); the first line's place is one roll of [passive of X + sum,
   hidden number, the last notable if the first one's number is odd, else the socket]; a second line lands a fixed
   number of places further, so never on the first one's notable.

The generator is TinyMT32 (Saito / Matsumoto) as the game has it: the two shifts of its step are swapped. `Rng` runs ONE
generator; `Lanes` runs thousands side by side in one big Python number (64 bits a lane): the way to look at every seed
(picks_of_all)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from array import array
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "timeless_draw.json"
KEPT = "POE2_TIMELESS_KEPT"  # another folder for every_seed's files (tests)
HEROIC_TRAGEDY, UNDYING_HATE = 6, 7
VERSIONS = {"Heroic Tragedy": HEROIC_TRAGEDY, "Undying Hate": UNDYING_HATE}
CONQUERORS = {"Heroic Tragedy": ("Vorana", "Medved", "Olroth"),  # in the game's order (PoB's variants of the jewel are in it too)
              "Undying Hate": ("Amanamu", "Kulemak", "Kurgal", "Tecrod", "Ulaman")}
GIVEN = re.compile(r"(?<![\d-])(\d+)(?: songworthy deeds| souls)")  # (a price list's text has "(100-8000)")
_M = 0xFFFFFFFF
_MAT1, _MAT2, _TMAT = 0x8F7011EE, 0xFC78FF1F, 0x3793FDFF


class Rng:
    """One generator, seeded with a list of whole numbers."""

    __slots__ = ("a", "b", "c", "d")

    def __init__(self, *key: int):
        st, n = [0, _MAT1, _MAT2, _TMAT], len(key)
        r = st[0] ^ st[1] ^ st[3]
        r = ((r ^ (r >> 27)) * 1664525) & _M
        st[1] = (st[1] + r) & _M
        r = (r + n) & _M
        st[2], st[0], i = (st[2] + r) & _M, r, 1
        for j in range(max(n + 1, 8) - 1):
            r = st[i] ^ st[(i + 1) & 3] ^ st[(i + 3) & 3]
            r = ((r ^ (r >> 27)) * 1664525) & _M
            st[(i + 1) & 3] = (st[(i + 1) & 3] + r) & _M
            r = (r + (key[j] if j < n else 0) + i) & _M
            st[(i + 2) & 3] = (st[(i + 2) & 3] + r) & _M
            st[i], i = r, (i + 1) & 3
        for _ in range(4):
            r = (st[i] + st[(i + 1) & 3] + st[(i + 3) & 3]) & _M
            r = ((r ^ (r >> 27)) * 1566083941) & _M
            st[(i + 1) & 3] ^= r
            r = (r - i) & _M
            st[(i + 2) & 3] ^= r
            st[i], i = r, (i + 1) & 3
        self.a, self.b, self.c, self.d = st
        for _ in range(8):
            self.next()

    def next(self) -> int:
        x = self.d ^ (self.d << 1 & _M)
        y = (self.a & 0x7FFFFFFF) ^ self.b ^ self.c
        y ^= (y >> 1) ^ x
        self.a, self.b, self.c, self.d = self.b, self.c, x ^ (y << 10 & _M), y
        if y & 1:
            self.b ^= _MAT1
            self.c ^= _MAT2
        t = (self.a + (self.c >> 8)) & _M
        return self.d ^ t ^ _TMAT if t & 1 else self.d ^ t

    def below(self, n: int) -> int:
        """A whole number below n, every one as likely: a value past the last whole multiple of n is drawn again. (An n
        of 1 or less draws nothing, as #3194 has it.)"""
        if n <= 1:
            return 0
        top = 2**32 - 2**32 % n
        while (value := self.next()) >= top:
            pass
        return value % n


@lru_cache(maxsize=8)
def _ones(count: int) -> int:
    return int.from_bytes((1).to_bytes(8, "little") * count, "little")


class Lanes:
    """Many generators side by side: each state word is one big number, 64 bits a lane (32 used)."""

    def __init__(self, count: int, *key: int | array):
        """`key`: whole numbers (the same in every lane) or array('Q') of `count` values."""
        one = self.one = _ones(count)
        self.count, self.mask, self.low31 = count, one * _M, one * 0x7FFFFFFF
        packed = [one * k if isinstance(k, int) else int.from_bytes(k.tobytes(), "little") for k in key]
        mask, five, n = self.mask, one * 31, len(key)
        st, i = [0, one * _MAT1, one * _MAT2, one * _TMAT], 1

        def mix(v: int, factor: int) -> int:
            return ((v ^ (v >> 27 & five)) * factor) & mask

        r = mix(st[0] ^ st[1] ^ st[3], 1664525)
        st[1] = (st[1] + r) & mask
        r = (r + one * n) & mask
        st[2], st[0] = (st[2] + r) & mask, r
        for j in range(max(n + 1, 8) - 1):
            r = mix(st[i] ^ st[(i + 1) & 3] ^ st[(i + 3) & 3], 1664525)
            st[(i + 1) & 3] = (st[(i + 1) & 3] + r) & mask
            r = (r + (packed[j] if j < n else 0) + one * i) & mask
            st[(i + 2) & 3] = (st[(i + 2) & 3] + r) & mask
            st[i], i = r, (i + 1) & 3
        for _ in range(4):
            r = mix((st[i] + st[(i + 1) & 3] + st[(i + 3) & 3]) & mask, 1566083941)
            st[(i + 1) & 3] ^= r
            r = (r + one * (2**32 - i)) & mask
            st[(i + 2) & 3] ^= r
            st[i], i = r, (i + 1) & 3
        self.st = st
        for _ in range(8):
            self._step()

    def _step(self) -> None:
        a, b, c, d = self.st
        mask, one = self.mask, self.one
        x = d ^ (d << 1 & mask)
        y = (a & self.low31) ^ b ^ c
        y ^= (y >> 1 & self.low31) ^ x
        odd = y & one
        self.st = [b, c ^ odd * _MAT1, x ^ (y << 10 & mask) ^ odd * _MAT2, y]

    def next(self) -> array:
        """The next 32-bit value of every lane."""
        self._step()
        a, _, c, d = self.st
        t = (a + (c >> 8 & self.one * 0xFFFFFF)) & self.mask
        out = array("Q")
        out.frombytes((d ^ t ^ (t & self.one) * _TMAT).to_bytes(8 * self.count, "little"))
        return out


def hidden(seed: int, version: int, row: int) -> int:
    """The jewel's hidden number in the socket of this row (0 to 65,535)."""
    return (Rng(seed, version, 1, row, 0).next() & 0xFFFF) ^ 0x8000


def pick(passive: int, number: int, weights: tuple[int, ...] | list[int]) -> int:
    """The place in the jewel's pool of the notable this conquered passive becomes."""
    rng, total, got = Rng(passive, number, 12345), 0, -1
    rng.below(101)
    for place, weight in enumerate(weights):
        if weight:
            total += weight
            if rng.below(total) < weight:
                got = place
    return got


def hidden_of(seeds: range, version: int, row: int) -> array:
    """hidden() of every seed."""
    values = Lanes(len(seeds), array("Q", seeds), version, 1, row, 0).next()
    return array("Q", [(v & 0xFFFF) ^ 0x8000 for v in values])


def picks_of_all(passive: int, numbers: array, weights: tuple[int, ...] | list[int], lanes: int = 4096) -> bytes:
    """pick() of one passive for every hidden number, a byte each."""
    out = bytearray()
    for start in range(0, len(numbers), lanes):
        part = numbers[start:start + lanes]
        rng, got, total, again = Lanes(len(part), passive, part, 12345), bytearray(len(part)), 0, set()
        top = 2**32 - 2**32 % 101
        again.update(i for i, v in enumerate(rng.next()) if v >= top)
        for place, weight in enumerate(weights):
            if not weight:
                continue
            total += weight
            if total <= 1:  # (one outcome: nothing is drawn, as in below())
                got = bytearray([place]) * len(part)
                continue
            values, top = rng.next(), 2**32 - 2**32 % total
            for i, v in enumerate(values):
                if v % total < weight:
                    got[i] = place
            if max(values) >= top:
                again.update(i for i, v in enumerate(values) if v >= top)
        for i in again:  # (a lane that would draw again: worked out alone)
            got[i] = pick(passive, part[i], weights)
        out += got
    return bytes(out)


@lru_cache(maxsize=1)
def data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def row(socket: int) -> int | None:
    """The socket's row in the game's table, or None for a socket this file doesn't know."""
    found = data()["sockets"].get(str(socket))
    return found["row"] if found else None


def pool(version: int) -> dict:
    """{"name", "seeds": [lowest, highest], "ids", "names", "weights"} of a jewel, in the game's order."""
    return data()["jewels"][str(version)]


def conquered(version: int, seed: int, socket: int, passives) -> dict[int, str] | None:
    """{passive: the id of the notable it becomes} for these conquered notables; None for a socket or a seed this
    jewel can't have."""
    at, jewel = row(socket), data()["jewels"].get(str(version))
    if at is None or jewel is None or not jewel["seeds"][0] <= seed <= jewel["seeds"][1]:
        return None
    number = hidden(seed, version, at)
    return {p: jewel["ids"][pick(p, number, jewel["weights"])] for p in passives}


def seed_in(text: str) -> int | None:
    """The seed in a Timeless jewel's text; None: it has none yet (a price list's says "(100-8000)")."""
    found = GIVEN.search(text)
    return int(found.group(1)) if found else None


def seeds(version: int) -> range:
    """Every seed this jewel can have."""
    low, high = pool(version)["seeds"]
    return range(low, high + 1)


@lru_cache(maxsize=1)
def _kept_folder() -> Path:
    """Where every_seed keeps its answers: a folder of its own for each data file and for what this file makes of it (64
    seeds of two passives and both jewels), so a new game build or a mended rule never reads old answers."""
    chosen = os.environ.get(KEPT)
    root = Path(chosen) if chosen else Path(__file__).resolve().parents[1] / "data" / "timeless-seeds"
    mark = hashlib.sha256(DATA.read_bytes().replace(b"\r\n", b"\n"))
    for version in (HEROIC_TRAGEDY, UNDYING_HATE):
        numbers = hidden_of(seeds(version)[1000:1064], version, 13)
        mark.update(b"".join(picks_of_all(passive, numbers, pool(version)["weights"]) for passive in (5410, 13980)))
    return root / mark.hexdigest()[:12]


@lru_cache(maxsize=32)
def every_seed(version: int, socket: int) -> dict[int, bytes]:
    """{conquered notable: the place in the jewel's pool it becomes, one byte a seed (seeds()' order)} for this jewel in this
    socket. Worked out once (about 3 s for an Undying Hate, 1 s for a Heroic Tragedy), then read from disk; {} for a
    socket this file can't answer. `python -m builder.timeless_draw [part of parts]` works all sockets out ahead."""
    found = data()["sockets"].get(str(socket))
    if not found or not found["notables"]:
        return {}
    notables, count = found["notables"], len(seeds(version))
    path = _kept_folder() / f"{version}-{socket}.bin"
    try:
        raw = path.read_bytes()
    except OSError:
        raw = b""
    if len(raw) != count * len(notables):
        numbers = hidden_of(seeds(version), version, found["row"])
        raw = b"".join(picks_of_all(p, numbers, pool(version)["weights"]) for p in notables)
        try:  # (whole or not at all: other workers may read or write the same file)
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_name(f"{path.name}.{os.getpid()}")
            part.write_bytes(raw)
            os.replace(part, path)
        except OSError:
            pass  # (not kept: worked out again next time)
    return {p: raw[i * count:(i + 1) * count] for i, p in enumerate(notables)}


@lru_cache(maxsize=256)
def every_seed_of(version: int, socket: int, passive: int) -> bytes:
    """every_seed for one conquered notable, also one the data file doesn't list in this socket's circle."""
    known = every_seed(version, socket)
    if passive in known:
        return known[passive]
    return picks_of_all(passive, hidden_of(seeds(version), version, row(socket)), pool(version)["weights"])


def overridden(seed: int, socket: int, names: list[str], unseen=()) -> list[tuple[str, int]] | None:
    """[(X, the passive it takes)] for an Undying Hate's one or two "One Conquered Notable Passive Skill becomes X"
    lines, in the item's order. None: a socket, a seed or a name this can't answer.
    16 of the 60 sockets have notables in reach that most characters can't see (an Oracle's, or one another passive
    unlocks). They count here, as #3194's rule has it; the game hasn't shown it (UNVERIFIED). `unseen` (passives) gives the
    other reading: those left out of the order and of the sum."""
    found, targets = data()["sockets"].get(str(socket)), [data()["overrides"].get(n) for n in names]
    low, high = pool(UNDYING_HATE)["seeds"]
    if not found or not names or len(names) > 2 or None in targets or not low <= seed <= high or not found["notables"]:
        return None
    nodes, total = found["notables"], found["sum"]
    if unseen and "parts" in found:
        left = [(n, own, placed) for n, (own, placed) in zip(nodes, found["parts"]) if n not in unseen]
        nodes = [n for n, _, _ in left]
        total = sum(own + place * placed for place, (_, own, placed) in enumerate(left, 1)) & _M
        if not nodes:
            return None
    first = (targets[0] + total) & _M
    third = nodes[-1] if nodes[0] % 2 else socket
    at = Rng(first, hidden(seed, UNDYING_HATE, found["row"]), third).below(len(nodes))
    out = [(names[0], nodes[at])]
    if len(names) == 2 and len(nodes) > 1:
        step = 1 if len(nodes) == 2 else ((targets[1] + first) & _M) % (len(nodes) - 2) + 1
        out.append((names[1], nodes[(at + step) % len(nodes)]))
    return out


if __name__ == "__main__":
    part, parts = (int(a) for a in sys.argv[1:3]) if len(sys.argv) > 2 else (0, 1)
    for each in sorted(int(s) for s in data()["sockets"])[part::parts]:
        for jewel in (HEROIC_TRAGEDY, UNDYING_HATE):
            every_seed(jewel, each)
    print(f"part {part} of {parts}: done, in {_kept_folder()}")
