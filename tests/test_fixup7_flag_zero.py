"""FIXUP7 (an OVERCOUNT up to ~38% on THE USER's run1, ROLES4 round 3): a bridge flag found "never" (0.0) is written OFF.

engine/bridge.lua's installBridgeConditions turned Condition:<Name> on for any value Lua finds true, and Lua's 0 is
true; poba4.low_life_flag_condition returns (0.0, "never on Low Life ...") for every build with an "on Low Life" line of
its own and no count-as line, so the search counted those builds as on Low Life all fight."""
from types import SimpleNamespace

from builder.search import conditions, poba4


def _resolve(found: dict) -> dict:
    written: dict = {}
    me = conditions.Conditions.__new__(conditions.Conditions)
    me.build = SimpleNamespace(set_config=written.update)
    me.active, me.found_uptimes, me.uptimes = {}, {}, {}
    me.evidence = lambda: dict(found)
    me._rage_edge_hold = lambda f: f
    me._hold_key = lambda: ("main",)
    conditions.Conditions.resolve(me)
    return {"written": written, "active": dict(me.active)}


def test_never_on_low_life_writes_the_bridge_flag_off():
    lines = ["20% increased Damage while on Low Life"]
    stats = {"Life": 1946, "LifeUnreserved": 1946}
    value, how = poba4.low_life_flag_condition(lines, stats)
    assert value == 0.0 and how.startswith("never")  # (the run1 reading: not a bool, a 0)
    out = _resolve({poba4.LIFE_FLAG_VAR: (value, how)})
    assert out["written"].get(poba4.LIFE_FLAG_VAR) is False
    assert poba4.LIFE_FLAG_VAR not in out["active"]


def test_every_bridge_flag_and_check_box_is_a_flag_var_and_a_count_is_not():
    assert conditions.is_flag_var(poba4.LIFE_FLAG_VAR) and conditions.is_flag_var(poba4.MANA_FLAG_VAR)
    assert conditions.is_flag_var(conditions.EMERGENT_VAR)
    assert conditions.is_flag_var("conditionLowLife")  # (PoB's own check box, MECH86 as before)
    assert not conditions.is_flag_var("multiplierRage")  # (a count: 0 is a real value)


def test_a_part_time_flag_still_goes_on():
    out = _resolve({poba4.LIFE_FLAG_VAR: (True, "on Low Life 40% of the fight", 0.4)})
    assert out["written"].get(poba4.LIFE_FLAG_VAR) is True


def test_the_bridge_reads_zero_as_off():
    import pathlib

    lua = (pathlib.Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert "if name and value and value ~= 0 then" in lua


def test_a_zero_crit_weapon_keeps_its_zero_crit_in_a_granted_hit():
    """(FIXUP7 sweep) master_at_arms.granted_weapon_hit sent `crit or 5`: a 0% crit weapon (1.0 Smooth / Dreaming
    Quarterstaff, CritChanceBase 0) scored at 5%."""
    from builder.preview import master_at_arms

    sent: dict = {}

    def call(method, **args):
        if method == "weaponDamage":
            return {"found": True, "damage": {"Physical": [10, 20]}, "crit": 0, "type": "Staff"}
        sent.update(args)
        return {"AverageDamage": 15.0}

    master_at_arms.granted_weapon_hit(SimpleNamespace(call=call), "X", "X", 100.0)
    assert sent["crit"] == 0
    call_none = lambda method, **args: ({"found": True, "damage": {"Physical": [1, 2]}, "crit": None, "type": "Staff"}
                                        if method == "weaponDamage" else (sent.update(args) or {"AverageDamage": 1.0}))
    master_at_arms.granted_weapon_hit(SimpleNamespace(call=call_none), "X", "X", 100.0)
    assert sent["crit"] == 5


def test_a_mana_cap_of_zero_is_capped_not_uncapped():
    """(FIXUP7 sweep) build.mana_cap_scale is 0 when the main's starting pool runs dry with no income (mana_cap_row's
    `worst <= 0`); five readers' `getattr(..., 1.0) or 1.0` read it as 1 (uncapped)."""
    from builder.search import models

    assert models.mana_cap_scale(SimpleNamespace(mana_cap_scale=0.0)) == 0.0
    assert models.mana_cap_scale(SimpleNamespace(mana_cap_scale=0.4)) == 0.4
    assert models.mana_cap_scale(SimpleNamespace()) == 1.0
    assert models.mana_cap_scale(SimpleNamespace(mana_cap_scale=None)) == 1.0


def test_no_reader_turns_a_zero_mana_cap_into_one():
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1] / "builder"
    hits = [str(p) for p in root.rglob("*.py") if '"mana_cap_scale", 1.0) or 1.0' in p.read_text(encoding="utf-8")]
    assert hits == []


def test_a_skill_dps_entry_with_count_zero_adds_nothing():
    """(FIXUP7) PoB reads a gem's Count as written ("0" is 0: SkillsTab.lua 348 / 1081) and adds dps x count (Calcs.lua
    178); `e.get("count") or 1` counted a 0-count entry once."""
    from builder.search import models

    assert models.entry_count(0) == 0.0 and models.entry_count(None) == 1.0 and models.entry_count(3) == 3.0


def test_no_count_or_one_left_on_skill_dps_entries():
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[1] / "builder"
    pat = re.compile(r'(?:number\()?\b(?:e|entry)\.get\("count"\)\)? or 1\b')  # (PoB SkillDPS entries only)
    hits = [f"{p.name}:{i}" for p in root.rglob("*.py") for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            if pat.search(line) and "dps" in line]
    assert hits == []
