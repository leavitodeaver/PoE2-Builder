"""(OLD1, U480) Buffs that only one animal form carries: builder/search/form_buffs.py and the bridge's FORM_BUFFS. Pure."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.search import assumptions, form_buffs, models
from builder.search.models import Skill

BEAR, WOLF, HUMAN = ["Attack", "Slam", "Shapeshift", "Bear"], ["Attack", "Melee", "Shapeshift", "Wolf"], ["Spell"]
LUNAR = "Lunar Blessing remains active in Bear and Wyvern Forms"
CALAMITY = "Walking Calamity remains active in Werewolf and Wyvern Forms"


def test_each_buff_stays_in_its_own_form():
    assert form_buffs.stays("Lunar Blessing", "Shred", WOLF, []) == (True, "")
    up, why = form_buffs.stays("Lunar Blessing", "Molten Crash", BEAR, [])
    assert not up and "Bear form" in why and "outside Werewolf form" in why
    assert form_buffs.stays("Walking Calamity", "Molten Crash", BEAR, [])[0]
    assert not form_buffs.stays("Walking Calamity", "Shred", WOLF, [])[0]
    assert "Human form" in form_buffs.stays("Walking Calamity", "Spark", HUMAN, [])[1]
    assert form_buffs.stays("Walking Calamity", "Meteors", ["Attack", "Triggered"], [])[0]  # (they fall by the Buff itself)
    assert form_buffs.stays("Walking Calamity", "A New Skill", [], [])[0]  # (types not known: as before)


def test_the_talismans_line_adds_the_other_two_forms_and_not_the_human_one():
    assert form_buffs.stays("Lunar Blessing", "Molten Crash", BEAR, [LUNAR])[0]
    assert not form_buffs.stays("Lunar Blessing", "Molten Crash", BEAR, [CALAMITY])[0]  # (each line its own Buff)
    assert form_buffs.stays("Walking Calamity", "Shred", WOLF, [CALAMITY])[0]
    assert not form_buffs.stays("Walking Calamity", "Spark", HUMAN, [CALAMITY])[0]
    off = form_buffs.note("Lunar Blessing", "Molten Crash", BEAR, [])
    on = form_buffs.note("Lunar Blessing", "Molten Crash", BEAR, [LUNAR])
    assert off[0]["value"] == "suppressed: 0" and LUNAR in off[0]["basis"]
    assert on[0]["value"] == "stays up in Bear form" and LUNAR in on[0]["basis"]
    assert form_buffs.note("Lunar Blessing", "Shred", WOLF, []) == []


def test_walking_calamitys_fire_counts_in_the_forms_it_stays_up_in():
    wolf = Skill("Shred", 1, attack=True)
    assert models.walking_calamity_buff_model(wolf, set(WOLF), 40.0, 0.25, "glory") == ([], [])
    mods, notes = models.walking_calamity_buff_model(wolf, set(WOLF), 40.0, 0.25, "glory",
                                                     forms=form_buffs.forms("Walking Calamity", [CALAMITY]))
    assert mods[0]["value"] == pytest.approx(10.0) and "the form of Shred" in notes[0]["play"]


def test_the_builds_own_main_skill_and_lines_are_asked(monkeypatch):
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: {"Shred": WOLF, "Maul": BEAR}[name])
    lines = []
    build = SimpleNamespace(ctx=None, call=lambda name, **k: {"lines": [{"text": t} for t in lines]})
    me = SimpleNamespace(build=build, main_skill=lambda: "Shred")
    ask = assumptions.Assumptions.buff_in_form
    assert not ask(me, "Walking Calamity")[0]
    lines.append(CALAMITY)
    assert ask(me, "Walking Calamity")[0]
    me.main_skill = lambda: "Maul"
    assert ask(me, "Walking Calamity", [])[0]


def test_the_switch_puts_it_back(monkeypatch):
    monkeypatch.setattr(form_buffs, "ON", False)
    assert form_buffs.stays("Lunar Blessing", "Molten Crash", BEAR, [])[0]
    assert form_buffs.note("Lunar Blessing", "Molten Crash", BEAR, []) == []


READ = """
local function told(line)
    local list, extra = modLib.parseMod(line)
    if extra then return "left" end
    local tag = list[1][1]
    return list[1].name .. " " .. list[1].type .. " " .. tostring(list[1].value) .. " (" .. (tag.var or table.concat(tag.varList, " or ")) .. ")"
end
"""


def test_path_of_building_reads_both_lines_by_form():
    from tests.test_fix3_offence import _run

    asked = 'return told("Gain 1% of Damage as Extra Cold Damage while in Werewolf form"), told("' + LUNAR + '"), told("' + CALAMITY + '")'
    assert _run(READ + asked).split(";") == [
        "DamageGainAsCold BASE 1 (WolfForm or LunarBlessingKept)", "Condition:LunarBlessingKept FLAG true (BearForm or WyvernForm)", "left"]
    off = _run(READ + 'bridge_env = function() return "0" end ' + asked).split(";")
    assert off[0] == "DamageGainAsCold BASE 1 (Shapeshifted)"


def test_the_ledger_asks_for_the_line_the_bridge_reads():
    import re

    import yaml

    root = Path(form_buffs.__file__).resolve().parents[2]
    rows = yaml.safe_load((root / "ledger/entries/coverage-batch1.yaml").read_text(encoding="utf-8"))
    rows = rows if isinstance(rows, list) else rows["entries"]
    line = next(r for r in rows if r["id"] == "gem-lunar-blessing-cold")["replace"][0]
    bridge = (root / "engine/bridge.lua").read_text(encoding="utf-8")
    asked = bridge[bridge.index("bridge.FORM_BUFFS = {"):].split('"')[1]
    assert re.match(asked.replace("%%", "%").replace("[%d%.]", r"[\d.]"), line.lower())
