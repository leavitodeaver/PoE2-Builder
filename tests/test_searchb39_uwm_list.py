"""SEARCHB39: pob_audit2.STAT_ONLY_WHILE_MOVING is the 1.0 data's list (the *Player skills whose stat sets carry
can_perform_skill_while_moving with no UsableWhileMoving type), re-derived from the version current.txt names."""
from __future__ import annotations

import glob
import re
from pathlib import Path

import pytest

from builder.search import pob_audit2

ROOT = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"


def stat_only(game: Path) -> set[str]:
    out = set()
    for f in glob.glob(str(game / "Data" / "Skills" / "*.lua")):
        text = open(f, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r'^skills\["([^"]+)"\] = \{(.*?)^\}', text, re.S | re.M):
            sid, body = m.group(1), m.group(2)
            if not sid.endswith("Player"):
                continue
            types = re.search(r"^\tskillTypes = \{([^}]*)\}", body, re.M)
            name = re.search(r'^\tname = "([^"]*)"', body, re.M)
            if pob_audit2.MOVING_STAT in body and "UsableWhileMoving" not in (types.group(1) if types else "") and name:
                out.add(name.group(1))
    return out


def test_the_list_is_the_current_1_0_datas():
    current = ROOT / "current.txt"
    if not current.exists():
        pytest.skip("no 1.0 data in this checkout")
    game = ROOT / current.read_text(encoding="utf-8").strip()
    assert stat_only(game) == set(pob_audit2.STAT_ONLY_WHILE_MOVING)


def test_sandblast_and_the_herald_move_tear_through_reality_doesnt():
    assert pob_audit2.usable_while_moving("Sandblast", [])
    assert pob_audit2.usable_while_moving("Herald of Chayula", [])
    assert not pob_audit2.usable_while_moving("Tear Through Reality", ["Attack", "Melee"])
