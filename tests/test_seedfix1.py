"""SEEDFIX1 (16 Dec 2026; THE USER's side session, two UNDERCOUNTS on pasted PoB codes).

GAP 1: a pasted code's items get the ledger's item corrections (builder/search/pasted_items.py), as the search's own items
do; a tool result pasted back gets no line twice. Pure tests (no PoB) here; the real-PoB ones in test_engine_seedfix1.py.
"""

import pytest

from builder.search import pasted_items
from builder.search.pasted_items import corrected_pasted

# A pasted Benevolence as PoB's export holds it: rolls fixed, "Rarity: UNIQUE" (made-up rolls, the user's lines' shape)
BENEVOLENCE = "\n".join([
    "Rarity: UNIQUE", "Benevolence", "Commander Sword", "Item Level: 80", "Quality: 20", "LevelReq: 54", "Implicits: 1",
    "Rallies for 12% of Weapon Damage", "Grants Skill: Level 20 Tear Through Reality", "+13% to Critical Hit Chance",
    "Adds 100 to 300 Chaos damage", "240% increased Magnitude of Ignite inflicted with this weapon", "Chaos Incarnate"])

STAND_INS = [
    "Allies in your Presence gain added Attack Damage equal to 12% of your Main Hand Weapon's Damage",
    "Attacks with this Weapon have 240% increased Magnitude of Ignite",
    "Convert 100% of Physical Damage of Attack Skills to Chaos Damage",
    "Convert 100% of Lightning Damage of Attack Skills to Chaos Damage",
    "Convert 100% of Cold Damage of Attack Skills to Chaos Damage",
    "Convert 100% of Fire Damage of Attack Skills to Chaos Damage",
    "LedgerSkillType:Attack Your Chaos Damage can Ignite",
    "LedgerSkillType:Attack Ignite you inflict deals Chaos Damage instead of Fire Damage",
]


def test_a_pasted_benevolence_gets_its_stand_ins_by_template():
    # (the data's gap rows hold the ranges, "(200-300)% increased ..."; a pasted line is rolled: matched by template)
    out = corrected_pasted(BENEVOLENCE).split("\n")
    assert out[:len(BENEVOLENCE.split("\n"))] == BENEVOLENCE.split("\n")  # (the item's own lines kept, quality as pasted)
    assert out[len(BENEVOLENCE.split("\n")):] == STAND_INS


def test_a_pasted_unique_corrected_twice_reads_each_line_once():
    once = corrected_pasted(BENEVOLENCE)
    assert corrected_pasted(once) == once


def test_a_tool_result_pasted_back_gets_no_line_twice():
    # The search's own Benevolence (Context.corrected_raw on the data's ranged text) carries range stand-ins; PoB's export
    # of it may hold them rolled differently: either way no stand-in is added again
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    ctx = Context(make_payload(BuildRequest(main_skill="Tear Through Reality", level=90)))
    unique = next(u for u in ctx.data.uniques if u["name"] == "Benevolence")
    ours = "Rarity: UNIQUE\n" + ctx.corrected_raw("Benevolence", unique["raw"])
    assert corrected_pasted(ours, ctx.unique_gaps) == ours
    rolled = ours.replace("(200-300)%", "250%").replace("(10-12)%", "11%")
    assert corrected_pasted(rolled, ctx.unique_gaps) == rolled
    # one rolled differently from its stand-in (the stand-in's roll kept, nothing added)
    mixed = ours.replace("(200-300)% increased Magnitude of Ignite inflicted", "260% increased Magnitude of Ignite inflicted")
    assert corrected_pasted(mixed, ctx.unique_gaps) == mixed


def test_the_search_s_own_corrected_raw_is_unchanged_by_the_refactor():
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    ctx = Context(make_payload(BuildRequest(main_skill="Tear Through Reality", level=90)))
    unique = next(u for u in ctx.data.uniques if u["name"] == "Benevolence")
    out = ctx.corrected_raw("Benevolence", unique["raw"]).split("\n")
    assert "Attacks with this Weapon have (200-300)% increased Magnitude of Ignite" in out
    assert "Convert 100% of Fire Damage of Attack Skills to Chaos Damage" in out
    assert "Quality: 20" in out  # (the search's own uniques still get Quality 20)


def test_a_pasted_rare_reads_pobs_upper_case_rarity():
    # corrected_item reads a rare by "Rarity: Rare"; PoB exports "Rarity: RARE"
    raw = "\n".join(["Rarity: RARE", "Probe Edge", "Dark Blade", "Implicits: 0", "Gains 1 to 2 Added Chaos damage per Rage"])
    out = corrected_pasted(raw)
    assert out != raw and out.split("\n")[0] == "Rarity: Rare"
    added = [x for x in out.split("\n") if x.startswith("{custom}")]
    assert added, out
    assert corrected_pasted(out) == out  # (PoB keeps the {custom} tag on export; corrected_item rebuilds those lines)


def test_an_item_with_nothing_to_correct_is_left_as_pasted():
    raw = "\n".join(["Rarity: MAGIC", "Wary Ultimate Life Flask of the Sylvan", "Implicits: 0",
                     "Gains 0.25 Charges per Second"])
    assert corrected_pasted(raw) == raw


def test_correct_loaded_re_equips_only_changed_items_and_recalculates_once():
    calls = []
    slots = {"Weapon 1": BENEVOLENCE, "Flask 1": "Rarity: MAGIC\nWary Ultimate Life Flask\nImplicits: 0",
             "Ring 1": "Rarity: RARE\nProbe Loop\nRuby Ring\nImplicits: 0\nGains 1 to 2 Added Chaos damage per Rage"}

    def call(method, **args):
        calls.append((method, args))
        return {"slots": dict(slots)} if method == "equipped" else {}

    notes = pasted_items.correct_loaded(call)
    equips = [a for m, a in calls if m == "equip"]
    assert [a["slot"] for a in equips] == ["Ring 1", "Weapon 1"]
    assert equips[0].get("recalc") is False and "recalc" not in equips[1]
    assert len(notes) == 1 and "Benevolence" in notes[0]


def test_the_switch_turns_it_off(monkeypatch):
    monkeypatch.setattr(pasted_items, "ON", False)
    assert pasted_items.correct_loaded(lambda *a, **k: (_ for _ in ()).throw(AssertionError("called"))) == []


def test_a_users_own_custom_lines_are_kept():
    # (AUDIT97 HOLD A67-315) PoB writes "{custom}" for a line the user added (Add modifier -> Custom) and for a game
    # item's mod it can't match to an affix; corrected_item's strip of its own stand-ins must not take them
    raw = "\n".join(["Rarity: RARE", "Probe Loop", "Ruby Ring", "Implicits: 0", "{custom}+35% to Fire Resistance",
                     "{custom}Adds 10 to 20 Physical Damage to Attacks"])
    out = corrected_pasted(raw)
    assert out == raw  # (nothing for the ledger to add: the item exactly as pasted)


def test_a_users_custom_line_beside_a_ledger_stand_in_keeps_both_once():
    raw = "\n".join(["Rarity: RARE", "Probe Edge", "Dark Blade", "Implicits: 0", "{custom}+35% to Fire Resistance",
                     "Gains 1 to 2 Added Chaos damage per Rage"])
    out = corrected_pasted(raw).split("\n")
    assert out[4] == "{custom}+35% to Fire Resistance"  # (kept where it was)
    stand_ins = [x for x in out if x.startswith("{custom}") and x != "{custom}+35% to Fire Resistance"]
    assert len(stand_ins) == 1, out
    # a tool result pasted back (the stand-in now in its text, as PoB exports it): each line once, nothing changed
    back = "\n".join(out).replace("Rarity: Rare", "Rarity: RARE", 1)
    again = corrected_pasted(back)
    assert again in (back, "\n".join(out))
    lines = again.split("\n")
    assert lines.count("{custom}+35% to Fire Resistance") == 1 and lines.count(stand_ins[0]) == 1
    assert not any("seedfix1keep" in x for x in lines)


def _gate_row(delivered: float) -> dict:
    from builder.request.constraints import fmt

    return {"label": "DPS gate", "requested": "≥ 200,000", "delivered": fmt(delivered), "ok": delivered >= 200_000,
            "note": "PoB number before ledger corrections"}


def test_a_dps_gate_met_only_by_pobs_raw_number_is_not_met():
    # (AUDIT97 A67-318: ROLES1's after arm, raw FullDPS 201,055 "all requirements met", its own headline 166,530)
    from builder.search.run import dps_gate_on_headline

    checks = [_gate_row(201_054.63)]
    assert checks[0]["ok"] is True  # (what constraints' dps_check says on PoB's raw number)
    dps_gate_on_headline(checks, 200_000, 166_530.0, 201_054.63)
    assert checks[0]["ok"] is False and checks[0]["delivered"] == "166,530"
    assert "201,055" in checks[0]["note"] and "headline" in checks[0]["note"]


def test_a_dps_gate_met_by_the_headline_is_met_and_no_gate_is_left_alone():
    from builder.search.run import dps_gate_on_headline

    checks = [_gate_row(150_000.0)]
    dps_gate_on_headline(checks, 200_000, 210_000.0)
    assert checks[0]["ok"] is True and checks[0]["delivered"] == "210,000"
    other = [{"label": "Life", "requested": "≥ 3,000", "delivered": "3,100", "ok": True, "note": ""}]
    dps_gate_on_headline(other, 200_000, 1.0)
    dps_gate_on_headline(checks, None, 1.0)
    assert other[0]["ok"] is True and checks[0]["ok"] is True


def test_the_result_reads_the_gate_on_its_headline():
    # the hook sits in Run.result after the floors, on the same headline the result's dps.full shows
    import inspect

    from builder.search import run

    source = inspect.getsource(run.Run.result)
    assert "dps_gate_on_headline(checks, self.request.dps_gate, unsettled_headline(final)[0]" in source
    assert source.index("dps_gate_on_headline(") < source.index("failing = [c for c in checks if c[\"ok\"] is False]")


# (RESEARCH114 Q1: the game gains a skill's own extra damage first, then other sources convert it; PoB never converts
# gained damage) the bridge's own block (bridge.skillGainShift) run in a bare LuaJIT state on a stub mod list: no PoB
_GAIN_STUB = """
local block, case = ...
bridge = { }
assert(loadstring(block, "=seedfix1_gain"))()
local function newList(mods)
    local l = { mods = mods }
    function l:Tabulate(t, cfg, ...)
        local out, n = { }, select("#", ...)
        assert(n <= 8, "ModStore:Tabulate reads at most 8 names")
        for _, m in ipairs(self.mods) do
            for i = 1, n do
                if m.name == select(i, ...) then out[#out + 1] = { value = m.value, mod = m } end
            end
        end
        return out
    end
    function l:NewMod(name, t, value, source, flags, kw)
        self.mods[#self.mods + 1] = { name = name, type = t, value = value, source = source, flags = flags, keywordFlags = kw }
    end
    return l
end
local own = "Skill:OwnSkill"
local cases = {
    full = { { "DamageGainAsFire", 100, own }, { "FireDamageConvertToChaos", 100, "Item:Benevolence" } },
    part = { { "DamageGainAsFire", 100, own }, { "FireDamageConvertToChaos", 40, "Item:Ring" } },
    chain = { { "DamageGainAsCold", 50, own }, { "ColdDamageConvertToFire", 50, "Tree:1" },
              { "FireDamageConvertToChaos", 100, "Item:Benevolence" } },
    back = { { "DamageGainAsLightning", 100, own }, { "LightningDamageConvertToPhysical", 50, "Item:Ring" },
             { "PhysicalDamageConvertToChaos", 100, "Tree:2" } },
    support = { { "DamageGainAsFire", 30, "Skill:SomeSupport" }, { "FireDamageConvertToChaos", 100, "Item:Benevolence" } },
    skillconv = { { "DamageGainAsFire", 100, own }, { "FireDamageConvertToChaos", 100, own } },
}
local mods = { }
for _, m in ipairs(cases[case]) do
    mods[#mods + 1] = { name = m[1], type = "BASE", value = m[2], source = m[3], flags = 0, keywordFlags = 0 }
end
local list = newList(mods)
local skill = { skillModList = list, skillCfg = { }, activeEffect = { grantedEffect = { modSource = own } } }
local first, second = bridge.skillGainShift(skill), bridge.skillGainShift(skill)
local sums = { }
for _, m in ipairs(list.mods) do
    if m.name:match("GainAs") then sums[m.name] = (sums[m.name] or 0) + m.value end
end
local out = { "first=" .. first, "second=" .. second }
for _, t in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
    out[#out + 1] = t .. "=" .. string.format("%.4f", sums["DamageGainAs" .. t] or 0)
end
return table.concat(out, ";")
"""


def _gain(case: str) -> dict:
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    runtime = POB_DIR / "runtime"
    if not runtime.exists():
        pytest.skip("no PoB runtime (LuaJIT) here")
    source = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8").replace("\r\n", "\n")
    start = source.index("do  -- (SEEDFIX1, RESEARCH114 Q1")
    end = source.index("\nlocal function installDerived()", start)
    lua = LuaState(runtime)
    try:
        text = lua.run(_GAIN_STUB, "seedfix1_gain_probe", source[start:end], case)[0].decode("utf-8")
    finally:
        lua.close()
    return {k: float(v) for k, v in (x.split("=") for x in text.split(";"))}


def test_a_skills_own_gain_is_converted_by_another_sources_conversion():
    got = _gain("full")  # (TTR's "Gains 100% of damage as Fire" under Chaos Incarnate: all of it Chaos)
    assert got["Fire"] == pytest.approx(0) and got["Chaos"] == pytest.approx(100)
    assert got["first"] == 1 and got["second"] == 0  # (once per skill mod list)
    got = _gain("part")
    assert got["Fire"] == pytest.approx(60) and got["Chaos"] == pytest.approx(40)


def test_the_gained_damage_converts_once_as_pob_converts_the_base():
    """(FIXUP2, AUDIT97 NIT A67-321) PoB's second step converts a type's base ONCE (CalcOffence processDamageConversion,
    'Second step': no chain), to any type: the gained part moves the same way (before: chained Cold -> Fire -> Chaos,
    and a chain could follow a conversion back to an earlier type)."""
    got = _gain("chain")  # (gained Cold: half to Fire, which stays Fire, as Cold's own base does in PoB)
    assert got["Cold"] == pytest.approx(25) and got["Fire"] == pytest.approx(25) and got["Chaos"] == pytest.approx(0)
    got = _gain("back")  # (gained Lightning: half to Physical, not walked on to Chaos)
    assert got["Lightning"] == pytest.approx(50) and got["Physical"] == pytest.approx(50)
    assert got["Chaos"] == pytest.approx(0)


def test_a_supports_gain_and_the_skills_own_conversion_are_left_as_pob_counts_them():
    got = _gain("support")  # (a support's gain: UNVERIFIED whether the game calls it the skill's own; PoB's way kept)
    assert got["Fire"] == pytest.approx(30) and got["Chaos"] == pytest.approx(0) and got["first"] == 0
    got = _gain("skillconv")  # (the skill's own conversion is the same step as its gain: it doesn't convert the gain)
    assert got["Fire"] == pytest.approx(100) and got["Chaos"] == pytest.approx(0)
