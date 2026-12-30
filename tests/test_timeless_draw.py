"""SEEDS1: what a Timeless jewel's seed does (builder/timeless_draw.py), against the in-game readings its finder published
(PathOfBuilding-PoE2 issue #3195, pull request #3194 and its gist) and the tables of #3194. No engine."""
import json
import zlib
from array import array

import pytest

from builder import ROOT
from builder import timeless_draw as draw

# In-game readings from #3194's gist (1.0.1): (socket, Undying Hate's seed, its lines, the notables they landed on)
OVERRIDES = [
    (60735, 20173, ["Certain Hand", "Unburdened Shadow"], ["Catapult", "Wasting"]),
    (60735, 15242, ["Kingslayer"], ["Strike Fast"]),
    (60735, 13908, ["Kingslayer"], ["Wasting"]),
    (60735, 18204, ["Enduring Threats"], ["Counterstancing"]),
    (60735, 27832, ["Terse Curses", "Heightened Shadows"], ["Prolonged Assault", "Non Lethal"]),
    (60735, 15340, ["Twisted Steel", "Unburdened Shadow"], ["Staggering Wounds", "Catapult"]),
    (60735, 15658, ["Kingslayer"], ["Non Lethal"]),
    (60735, 7717, ["Unsavored Feast"], ["Fast Acting Toxins"]),
    (61834, 7717, ["Unsavored Feast"], ["Explosives Expert"]),
    (46882, 15340, ["Twisted Steel", "Unburdened Shadow"], ["Dread Engineer's Concoction", "Bond of the Ape"]),
    (32763, 15340, ["Twisted Steel", "Unburdened Shadow"], ["Inescapable Cold", "Archon of the Blizzard"]),
    (21984, 15340, ["Twisted Steel", "Unburdened Shadow"], ["Bone Armour", "Forthcoming"]),
]
LIVE = ROOT / "data" / "game-27643583"


# The hidden number of each of those jewels, in the same order (the gist writes them -32768 to 32767)
HIDDEN = [29315, 9986, -1992, 19337, -11101, -5703, 18592, -25904, 29476, -6661, 2660, 20852]


def test_the_hidden_number():
    assert draw.hidden(6790, 6, 20) == 17962  # (issue #3195's example: Heroic Tragedy 6790 in socket 21984)
    # one Heroic Tragedy 5998 moved through six sockets (the gist, in game)
    seen = {26725: 12545, 60735: 32675, 61834: -21986, 7960: -7487, 55190: -32132, 26196: 3179}
    assert {s: draw.hidden(5998, 6, draw.row(s)) for s in seen} == {s: v % 65536 for s, v in seen.items()}
    assert [draw.hidden(seed, 7, draw.row(socket)) for socket, seed, *_ in OVERRIDES] == [v % 65536 for v in HIDDEN]


@pytest.mark.skipif(not LIVE.is_dir(), reason="needs the game's own tables (data/game-27643583)")
def test_the_overrides_seen_in_the_game():
    names = {r["PassiveSkillGraphId"]: r["Name"]
             for r in json.loads((LIVE / "tables" / "PassiveSkills.json").read_text(encoding="utf-8"))}
    for socket, seed, lines, taken in OVERRIDES:
        assert [(x, names[node]) for x, node in draw.overridden(seed, socket, lines)] == list(zip(lines, taken))


@pytest.mark.parametrize("version, socket, checksum", [(6, 21984, 3858477618), (7, 61834, 2292172520)])
def test_every_seed_of_a_socket_is_what_the_public_table_holds(version, socket, checksum):
    """The wide way gives the one-by-one answers, and all seeds of one socket are what #3194's table holds (its checksum)."""
    pool = draw.pool(version)
    seeds, weights = range(pool["seeds"][0], pool["seeds"][1] + 1), pool["weights"]
    numbers = draw.hidden_of(seeds, version, draw.row(socket))
    assert [numbers[i] for i in (0, 677, 4142)] == [draw.hidden(seeds[i], version, draw.row(socket)) for i in (0, 677, 4142)]
    nodes = sorted(draw.data()["sockets"][str(socket)]["notables"])
    found = [draw.picks_of_all(node, numbers, weights) for node in nodes]
    for i in range(0, len(seeds), 997):
        assert [f[i] for f in found] == [draw.pick(node, numbers[i], weights) for node in nodes]
    place = [sum(1 for w in weights[:i] if w) for i in range(len(weights))]  # (the table leaves out what is never drawn)
    assert zlib.crc32(bytes(place[i] for f in found for i in f)) == checksum


def test_a_value_past_the_last_whole_multiple_is_drawn_again():
    """The wide way must notice each lane that would draw again (issue #3195: a plain remainder gets 181 of 24 million
    wrong): with weights this large, every fourth draw is such a one."""
    weights, numbers = [1, 2**31 + 5, 2**30], array("Q", range(300))
    assert list(draw.picks_of_all(4331, numbers, weights)) == [draw.pick(4331, n, weights) for n in numbers]


def test_what_it_cannot_answer():
    assert draw.conquered(6, 99, 60735, [4331]) is None and draw.conquered(6, 8001, 60735, [4331]) is None
    assert draw.conquered(6, 4242, 1, [4331]) is None and draw.conquered(5, 4242, 60735, [4331]) is None
    assert draw.overridden(12321, 60735, ["No such notable"]) is None and draw.overridden(12321, 60735, []) is None


@pytest.mark.skipif(not (LIVE.is_dir() and (LIVE.parent / "snapshot-27643583").is_dir()),
                    reason="needs the live build's export and snapshot")
def test_the_data_file_is_the_live_builds():
    import sys

    sys.path.insert(0, str(ROOT / "tools"))
    import build_timeless_draw as tool

    found = tool.build(LIVE)
    assert json.loads(json.dumps(found)) == draw.data()
    assert found["radius"] == 1260 and len(found["sockets"]) == 60
    assert sum(len(s["notables"]) for s in found["sockets"].values()) == 625
