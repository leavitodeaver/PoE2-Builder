"""(SEARCHT2, POBA3B's jewel-socket item) On real PoB: 2b75b's reference hangs its whole tree on Split Personality
(Jewel 61834). A rare put in its socket drops every node and the socket (PoB's prune); equipping Split Personality back
re-allocates nothing. Jewels.reload_to_put_back says so for this jewel, and the fill's put-back then reloads: the 114
nodes stay."""
from __future__ import annotations

from pathlib import Path

from tests.test_mechb49_engine import engine  # noqa: F401

from builder.pob.codes import decode
from builder.search.context import ItemOption
from builder.search.jewels import Jewels

REF = Path(__file__).resolve().parents[1] / "benchmarks" / "reference" / "2b75b.txt"
RARE = "Rarity: RARE\nProbe Bead\nRuby\n+20 to maximum Life"


class EngineBuild:
    """Just what Jewels.reload_to_put_back reads: bridge calls and the equipped options."""

    def __init__(self, engine) -> None:
        self.engine, self.equipped = engine, {}

    def call(self, method, **args):
        return self.engine.call(method, **args)


def nodes(engine) -> int:
    return len(engine.call("allocatedNodes")["nodes"])


def test_split_personality_is_put_back_by_a_reload_and_the_tree_stays(engine):  # noqa: F811
    xml = decode(REF.read_text(encoding="utf-8").strip())
    engine.call("loadXml", xml=xml)
    slots = engine.call("equipped")["slots"]
    slot, raw = next((s, r) for s, r in slots.items() if s.startswith("Jewel ") and r and "Split Personality" in r)
    socket = int(slot.split()[1])
    current = ItemOption(name="Split Personality", base="Ruby", type="Jewel", sub_type=None, raw=raw, unique=True,
                         price=None, confidence="yours", level=1)
    build = EngineBuild(engine)
    build.equipped[slot] = current
    jewels = object.__new__(Jewels)
    jewels.build, jewels._traits = build, {}
    before = nodes(engine)
    assert before > 100
    assert jewels.reload_to_put_back(socket, current) is True
    # The fill's commit and its put-back, as Jewels.fill does them
    snap = engine.call("exportXml")["xml"]
    engine.call("equip", slot=slot, raw=RARE, fields=[])
    assert nodes(engine) < before  # PoB's prune: the tree hung on the jewel's class start
    engine.call("equip", slot=slot, raw=raw, fields=[])
    assert nodes(engine) < before  # equipping it back re-allocates nothing (why a reload is needed)
    engine.call("loadXml", xml=snap)
    assert nodes(engine) == before
    assert socket in {s["id"] for s in engine.call("jewelSockets")["sockets"]}
    assert "Split Personality" in engine.call("equipped")["slots"][slot]
