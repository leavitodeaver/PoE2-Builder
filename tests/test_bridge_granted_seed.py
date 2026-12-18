"""(PARSE10; AUDIT100 A67-388) bridge.equip's GRANTED.seed OVERWRITES PoB's removedSocketGroupList entry under the new
item's key with the carried (current) state. Keeping an existing entry let PoB's older save under a reused
"Item:<id>:<name>" key come back over the search's later change (Full DPS / enabled switched off on purpose came back
on: POE2T30502). The real-PoB check is AUDIT100's probe (scratch/audit100/p388/probe_seed.py, POE2T31117)."""
import re
from pathlib import Path

BRIDGE = Path(__file__).resolve().parents[1] / "engine" / "bridge.lua"


def seed_body() -> str:
    text = BRIDGE.read_text(encoding="utf-8")
    start = text.index("function bridge.granted.seed(")
    return text[start:text.index("\nend\n", start)]


def test_seed_overwrites_the_entry_under_the_new_key():
    body = seed_body()
    assert re.search(r"removedSocketGroupList\[key\]\s*=\s*state", body)
    assert not re.search(r"if\s+not\s+skillSet\.removedSocketGroupList\[key\]", body)
    assert "#carried == 0" in body  # (nothing carried: PoB's own entry, if any, is left as it is)


def test_seed_never_deep_copies_the_carried_state():
    """(PARSE19, TRAIN185 push blocker: test_engine_models' reverse meta trial, 'equip: Modules/Common.lua:497: stack
    overflow') copyTable(c.state) without noRecurse recursed into the carried supports' gemData / grantedEffect (PoB's
    data, cyclic). Field values as they are and shallow support copies, as CalcSetup's cacheGrantedSkillGroupState."""
    body = seed_body()
    for call in re.findall(r"copyTable\(([^()]*)\)", body):
        assert re.search(r",\s*true\s*$", call), call
