"""(R10 NEWS4) Real PoB on the 1_0 tree (GGG1's tree from GGG's 1.0.0 preview export 73854d1): the Shadow's nodes whose
lines counted for nothing reach the 1.0 preview models' readers, and every line those models send PoB parses whole.

Needs the export in data/ggg-tree (data/ is not committed): skipped without it. 1.0 PREVIEW: subject to change."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from builder.pob import tree10

SOURCES = (tree10.GGG_TREE_DIR / tree10.SOURCE_10 / "data.json", tree10.GGG_TREE_DIR / tree10.SOURCE_05 / "data.json")
pytestmark = pytest.mark.skipif(not all(p.is_file() for p in SOURCES) and not os.environ.get(tree10.DIR_VARIABLE),
                                reason="GGG's 1.0 export is not in data/ggg-tree (data/ is not committed)")
FIELDS = ["Life", "TotalDPS"]
# GGG's tree export 73854d1 node ids (data/pob-tree-1_0)
ASSASSIN_AMBUSH_SMALL = 30998  # "20% increased Damage with Ambushing Skills"
DARK_FORTUNE = 63282
ELUSIVE_SHADE = 7897
DARKNESS_EFFECT = 10414  # "Skills that consume Darkness count as consuming 8% increased amount of Darkness"
AMBUSH_DAMAGE = 27955  # main tree, 15% (7 steps from the Shadow's start)
MAXIMUM_DARKNESS = 50587  # main tree, +3 (14 steps)
SHADE_LIFE = 11556  # main tree, 15%
PERFECT_CRIME = 1226
CADIGANS_FORGE = 15622
STOLEN_SIGHT = 27091


@pytest.fixture(scope="module")
def engine10():
    import faulthandler

    from builder.pob.engine import PobEngine

    old = {k: os.environ.get(k) for k in ("POE2_TREE", "POE2_RULES")}
    os.environ.update({"POE2_TREE": "1.0", "POE2_RULES": "1.0"})
    faulthandler.disable()
    # (TRAIN176D) the engine boots INSIDE the try: without real PoB its boot skips the test, and a boot before the
    # try left POE2_TREE=1.0 set for every later test in that process (the Knight / Master at Arms / Shadow tests)
    eng = None
    try:
        eng = PobEngine()
        yield eng
    finally:
        if eng is not None:
            eng.close()
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _build(engine):
    return SimpleNamespace(call=engine.call, ctx=SimpleNamespace(gems={}, request=None))


def test_the_assassins_tree_lines_reach_the_ambush_readers(engine10):
    from builder.preview import assassin, stealth

    assert engine10.call("newBuild")["treeVersion"] == "1_0"
    engine10.call("setClass", className="Shadow", ascendancy="Assassin")
    b = _build(engine10)
    bare = stealth.ambush_inputs(b)
    assert bare["max"] == stealth.DARKNESS_MAX and bare["damage"] == 0
    got = engine10.call("allocate", add=[DARKNESS_EFFECT, ASSASSIN_AMBUSH_SMALL, DARK_FORTUNE, ELUSIVE_SHADE],
                        fields=FIELDS)
    assert got["summary"]["ascendancyAllocated"] >= 4
    have = assassin.allocated(b)
    assert {"Dark Fortune", "Elusive Shade", "Darkness Effect"} <= have, have
    engine10.call("allocate", add=[AMBUSH_DAMAGE, MAXIMUM_DARKNESS, SHADE_LIFE], fields=FIELDS)
    got = stealth.ambush_inputs(b)
    # the paths may cross more of these nodes: the sums are the build's own lines, counted here by their numbers
    import re

    texts = [e["text"] for e in engine10.call("sourceLines")["lines"]]
    def total(pattern: str) -> float:
        return sum(float(m.group(1)) for t in texts if (m := re.match(pattern, t)))
    assert got["damage"] == total(r"^(\d+)% increased Damage with Ambushing Skills$") >= 20 + 15, got
    assert got["max"] == stealth.DARKNESS_MAX + total(r"^\+(\d+) to Maximum Darkness$") >= stealth.DARKNESS_MAX + 3, got
    assert got["shade_life"] == total(r"^Shades have (\d+)% increased maximum Life$") >= 15, got
    assert got["consume"] == pytest.approx(8)


def test_the_infiltrators_nodes_are_read_by_name(engine10):
    from builder.preview import infiltrator

    engine10.call("newBuild")
    engine10.call("setClass", className="Shadow", ascendancy="Infiltrator")
    engine10.call("allocate", add=[PERFECT_CRIME, CADIGANS_FORGE], fields=FIELDS)
    have = infiltrator.allocated(_build(engine10))
    assert {"Perfect Crime", "Cadigan's Forge"} <= have, have
    mods, notes = infiltrator.cadigans_forge_model(_build(engine10), None, {})
    assert notes and "Runic Ward" in notes[0]["label"]  # (no body armour: +0, said)


def test_every_line_the_models_send_pob_parses_whole(engine10):
    lines = ["1% less Damage taken from Hits", "1% less Physical Damage taken from Hits",
             "1% increased Mana Regeneration Rate", "+1 to maximum Runic Ward", "1% more Damage"]
    results = engine10.call("parseLines", lines=lines)["results"]
    bad = [r["line"] for r in results if not r["supported"]]
    assert not bad, bad
    names = {r["line"]: [m["name"] for m in r["parsed"]] for r in results}
    assert names["1% less Damage taken from Hits"] == ["DamageTakenWhenHit"]
    assert names["1% less Physical Damage taken from Hits"] == ["PhysicalDamageTakenWhenHit"]
    assert names["+1 to maximum Runic Ward"] == ["Ward"]
