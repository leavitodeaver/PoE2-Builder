"""ROLES14: the cost cap counts a part-time box's regeneration at its uptime in both its states (MECHR44's Nightscale find)."""
import re
from pathlib import Path

from builder.search import assumptions


class FakeBuild:
    def __init__(self, shares, state, flips):
        self.box_shares = lambda: dict(shares)
        self._got = {"state": state, "flips": flips}
        self.calls = []

    def call(self, method, **kw):
        self.calls.append((method, kw))
        assert method == "regenFlips"
        return self._got


POOLS = {"Mana": (0.0, "none", 24.1)}


def test_box_off_counts_the_gated_regeneration_at_its_uptime():
    # Nightscale with the Crit Recently box off: PoB reads 0 Mana regeneration, 512.2 with the box on, crits 11.6% of the
    # fight: the cap reads 59.4 a second (paid), not 0
    build = FakeBuild({"conditionCritRecently": 0.116}, {"CritRecently": False}, {"Mana": {"CritRecently": 512.2}})
    shift, how = assumptions.regen_uptime_shift(build, POOLS, {"Mana": 0.0})
    assert abs(shift["Mana"] - 0.116 * 512.2) < 1e-9
    assert build.calls == [("regenFlips", {"vars": ["CritRecently"]})]
    assert "11.6% uptime" in how


def test_box_on_takes_off_the_regeneration_of_the_share_it_is_off():
    build = FakeBuild({"conditionCritRecently": 0.116}, {"CritRecently": True}, {"Mana": {"CritRecently": -512.2}})
    shift, _ = assumptions.regen_uptime_shift(build, POOLS, {"Mana": 512.2})
    # both states now read the same 59.4 a second, so weigh_uptimes' blend leaves the cap whole
    assert abs(512.2 + shift["Mana"] - 0.116 * 512.2) < 1e-9


def test_full_uptime_boxes_flasks_and_multipliers_are_not_flipped():
    build = FakeBuild({"conditionCritRecently": 0.999, "multiplierRage": 0.5, "flaskSlot:Flask 1:x": 0.4}, {}, {})
    assert assumptions.regen_uptime_shift(build, POOLS, {"Mana": 0.0}) == ({}, "")
    assert build.calls == []


def test_an_empty_lua_table_and_a_stand_in_build_read_nothing():
    build = FakeBuild({"conditionCritRecently": 0.3}, {"CritRecently": False}, [])
    assert assumptions.regen_uptime_shift(build, POOLS, {"Mana": 0.0}) == ({}, "")

    class Bare:
        pass

    assert assumptions.regen_uptime_shift(Bare(), POOLS, {"Mana": 0.0}) == ({}, "")


def test_the_switch_restores_the_old_reading(monkeypatch):
    monkeypatch.setattr(assumptions, "REGEN_UPTIME_CAP", False)
    build = FakeBuild({"conditionCritRecently": 0.116}, {"CritRecently": False}, {"Mana": {"CritRecently": 512.2}})
    assert assumptions.regen_uptime_shift(build, POOLS, {"Mana": 0.0}) == ({}, "")


class PacedBuild(FakeBuild):
    def __init__(self, delta):
        super().__init__({}, {"CritRecently": False}, {"Mana": {"CritRecently": delta}})
        # Rake under Nightscale on MECHR44's probe (POE2T34841): 5.32% crit, 0.602 uses/s, 76% to hit
        self.box_stats = lambda: {"CritChance": 5.32, "Speed": 0.60206, "HitChance": 76}


def pace(shift):
    return min(1.0, shift.get("Mana", 0.0) / 24.1)


def test_the_crit_share_is_solved_with_the_caps_pace_from_full_not_held_at_zero():
    # the conditions read Crit Recently 0 at a x0 cap (no crits at no uses): the cap now starts at full pace, where the
    # main's crits give ~9.5% of the fight, 48.7 Mana/s against 24.1: paid, x1
    from builder.search import conditions

    build = PacedBuild(512.2)
    up = conditions.crit_recently_share({**build.box_stats(), "_main_share": 1.0})
    shift, how = assumptions.regen_uptime_shift(build, POOLS, {"Mana": 0.0}, pace, None)
    assert 0.05 < up < 0.15
    assert abs(shift["Mana"] - up * 512.2) < 1e-6
    assert pace(shift) == 1.0 and "solved with the cap's pace" in how


def test_a_crit_gated_regeneration_too_small_at_the_margin_still_falls_to_its_fixed_point():
    # 100 Mana/s gated by crits at ~9.5% of the fight pays 39% at full pace; fewer uses, fewer crits: the pace falls
    build = PacedBuild(100.0)
    shift, _ = assumptions.regen_uptime_shift(build, POOLS, {"Mana": 0.0}, pace, None)
    assert pace(shift) < 0.2


def test_an_item_triggered_row_keeps_its_added_cost_and_loses_only_its_base():
    # A67-472 (real PoB POE2T34846): a ring's on-Hit Enfeeble with "+10 to Total Mana Cost of Skills" costs 10 a use
    # (PoB's own 51 = its level's 41 + 10); "50% increased Mana Cost of Skills" of a 0 base stays 0
    text = open(Path(__file__).resolve().parents[1] / "engine" / "bridge.lua", encoding="utf-8").read()
    helper = text[text.index("function bridge.itemAddedCost(skill, resource)"):][:1200]
    assert 'resource.."CostNoMult"' in helper and 'resource.."Cost", "Cost"' in helper and '"HasNoCost"' in helper
    at = text.index("if src and src.triggered then")
    block = text[at:at + 1600]
    assert 'bridge.itemAddedCost(skill, "Mana"), bridge.itemAddedCost(skill, "Life")' in block
    assert "entry.manaPerSecond, entry.lifePerSecond = jsonNumber(mana * rate), jsonNumber(life * rate)" in block


def test_a_triggered_skill_1_0_names_has_no_cost_at_all():
    # (ROLES17; the manager 22 Dec) 1.0.0.md 874's 59 names take no added cost either; an item's curse trigger isn't named
    text = open(Path(__file__).resolve().parents[1] / "engine" / "bridge.lua", encoding="utf-8").read()
    block = text[text.index("bridge.NO_COST_NAMED = (function()"):text.index("function bridge.itemAddedCost(skill, resource)")]
    names = "".join(re.findall(r'"([^"]*, )"', block)).split(", ")[:-1]
    assert len(names) == len(set(names)) == 59 and {"Meteor", "Valako's Charge", "Shattering Spite"} <= set(names)
    assert not {"Enfeeble", "Despair", "Tear Through Reality", "Spark"} & set(names)
    helper = text[text.index("function bridge.itemAddedCost(skill, resource)"):][:600]
    assert "bridge.NO_COST_NAMED[tostring(effect.name" in helper
    assert "elseif not ((entry.baseManaCost or 0) > 0) and skill.activeEffect" in text  # (a named skill with a base cost keeps it)
