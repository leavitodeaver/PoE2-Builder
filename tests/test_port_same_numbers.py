"""(PORT1, 10 Dec 2026) The Linux engine gives the Windows engine's numbers: two saved answer sets of
tools/port_compare.py (the same questions on the same code, b75ae476d + the tool: windows3 on this PC through the probe
server, POE2T19314; linux4 in WSL Ubuntu 24.04 with setup-linux.sh's LuaJIT, POE2T19315), compared without PoB.

What they hold: 9 builds (benchmarks/builds + the gate's reference builds 2b75a-e), each loaded and asked 35 read methods
of the bridge, the frontier's first 40 passives as one nodeDeltas batch and exportXml (66,281 numbers); every passive
node's position; LuaJIT's and Python's math library on 3,000 fixed inputs per function; PoB's zlib. Every difference
is named here and bounded:
  - PoB's answers: no number differs; the only other differences are list orders (a Lua table walked with pairs();
    two runs on ONE OS differ the same way: windows1 / windows2 in 14 lists, linux1 / linux2 in 13);
  - the C math library (Windows: MSVC's UCRT; Linux: glibc): some last bits differ (at most 2 ULP, tanh); through
    sin / cos 28 of 4,914 tree node positions differ by 1-2 ULP (about 2e-12 on coordinates near 5,000, so a squared
    distance moves by ~4e-15 relative). Every radius edge the code tests is a base edge x S^2, S = 1 (0.5) or 0.7 (the
    bridge's 1.0 scale), each x (1 + p/100) for an enlarged radius of p = 0..200%: over every socket / keystone centre
    no node is within 9.6e-9 (relative) of any such edge, ~1e6 x that change, so no radius membership can change;
  - zlib: identical output.
Re-make both files (each OS: `python -X utf8 tools/port_compare.py dump <file>`) after a change that should move
nothing on one OS only (a LuaJIT, zlib or PoB pin change)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import zstandard

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import port_compare as pc  # noqa: E402

DATA = ROOT / "tests" / "data" / "port1"


def _load(name: str) -> dict:
    return json.loads(zstandard.ZstdDecompressor().decompress((DATA / f"{name}.json.zst").read_bytes()))


@pytest.fixture(scope="module")
def sets() -> tuple[dict, dict]:
    return _load("windows"), _load("linux")


def test_the_two_sets_are_the_two_oses(sets):
    win, lin = sets
    assert win["meta"]["platform"].startswith("Windows") and lin["meta"]["platform"].startswith("Linux")
    assert win["meta"]["jit"] == lin["meta"]["jit"] == "LuaJIT 2.1.1784580905 x64 true"
    assert win["builds"].keys() == lin["builds"].keys() and len(win["builds"]) == 9


def test_every_pob_number_is_identical(sets):
    win, lin = sets
    pc.ROOTS[:] = sorted({s["meta"]["builder"].replace("\\", "/").rsplit("/", 2)[0] for s in sets}, key=len, reverse=True)
    numbers = 0
    for build in win["builds"]:
        diffs, counts = [], {"numbers": 0, "other": 0}
        pc.walk(win["builds"][build], lin["builds"][build], build, diffs, counts)
        numbers += counts["numbers"]
        assert [d for d in diffs if d["kind"] != "order"] == [], build
    assert numbers == 66281


def test_math_library_differences_are_last_bits(sets):
    win, lin = sets
    for section in ("lua_math", "python_math"):
        assert win[section].get("inputs") == lin[section].get("inputs")
        for name, row in win[section].items():
            if name == "inputs":
                continue
            for x, y in zip(row, lin[section][name]):
                if x != y:
                    assert pc._ulps(float.fromhex(x), float.fromhex(y)) <= 2, (section, name, x, y)
        for name in ("sqrt", "floor", "ceil", "fmod"):  # exact operations: never differ
            assert win[section][name] == lin[section][name]


def test_tree_positions_cannot_move_a_radius(sets):
    win, lin = sets
    moved = 0
    for a, b in zip(win["tree"]["coords"], lin["tree"]["coords"]):
        ida, xa, ya = a.split(":")
        idb, xb, yb = b.split(":")
        assert ida == idb
        for p, q in ((xa, xb), (ya, yb)):
            if p != q:
                moved += 1
                assert pc._ulps(float.fromhex(p), float.fromhex(q)) <= 2
    assert moved <= 40
    for side in sets:
        # 9.6e-9 measured over 402 scales; a squared distance moves ~4e-15 relative: the edge is ~1e6 x farther
        assert side["tree"]["near"] == 0 and side["tree"]["least_margin"] > 1e-12


def test_zlib_is_identical(sets):
    win, lin = sets
    assert win["zlib"] == lin["zlib"]
    assert " true " in win["zlib"]
