"""(FIXUP2, the manager 16 Dec 07:10) Every skill type the 1.0 game renamed is read under both names; granted Slams count
for the tag readers as granted Strikes do. Pure: no PoB."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.preview import knight, master_at_arms
from builder.search.context import SKILL_TYPE_ALIASES_10, has_strike_type, has_type

ROOT = Path(__file__).resolve().parents[1]


def test_has_type_reads_the_new_and_pobs_name():
    assert has_type(["Attack", "Damage"], "Hit") and has_type(["Hit"], "Hit") and has_type(["Hit"], "Damage")
    assert has_type(["Trapped"], "ThrowsTrap") and has_type(["Triggers"], "TriggersOtherSkill")
    assert has_type(["RequiresShield"], "ShieldSkill") and has_strike_type(["MeleeSingleTarget"])
    assert not has_type(["Attack"], "Hit") and has_type(["Slam"], "Slam") and not has_type(None, "Slam")


def test_the_aliases_are_the_overlays():
    root = ROOT / "data" / "pob-data-1_0"
    if not (root / "current.txt").exists():
        pytest.skip("no 1.0 overlay data here")
    text = (root / (root / "current.txt").read_text().strip() / "Data" / "Global.lua").read_text(encoding="utf-8")
    line = re.search(r"SkillTypeAlias = \{([^}]*)\}", text).group(1)
    assert dict(re.findall(r'(\w+) = "(\w+)"', line)) == SKILL_TYPE_ALIASES_10


# not skill-type reads, or another lane's file with a fallback (each named)
ALLOWED = {
    "models.py": "mod_flags: a PoB ModFlag 'Hit', not a skill type",
    "gems.py": "ROLES1's file; its 'trap' gem-tag fallback on the same line catches a Trap (FOR ROLES1)",
}


def test_no_reader_tests_a_renamed_type_by_its_new_name_alone():
    """Guard: a "<new name>" in <types> test without its PoB name on the same line."""
    hits = []
    for p in (ROOT / "builder").rglob("*.py"):
        if p.name == "context.py":
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            for new, pob in SKILL_TYPE_ALIASES_10.items():
                if (re.search(rf"""["']{new}["']\s+(not\s+)?in\s""", line) and pob not in line
                        and not (p.name in ALLOWED and ("mod_flags" in line or "trap" in line))):
                    hits.append(f"{p.relative_to(ROOT)}:{i}")
    assert not hits, hits


def test_a_granted_slam_reads_as_a_slam():
    maul = {"name": "Bear Slam", "tags": [], "skillTypes": ["Attack", "Melee", "Slam", "Area"]}
    build = SimpleNamespace(ctx=SimpleNamespace(gems={}, any_gems={"Bear Slam": maul}))
    assert "slam" in master_at_arms._tags(build, "Bear Slam") and "slam" in knight._tags(build, "Bear Slam")
    assert "strike" not in master_at_arms._tags(build, "Bear Slam")
