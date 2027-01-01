"""PERF192 on real PoB: with the second pass and the what-if calculator's base pass put off (POE2_CALCS_PASS=check runs a PoB
like that beside PoB as it is and raises on any answer that differs), a gate build's recalculations, what-ifs of every kind
and its saved code are the same; and the put-off passes really didn't run."""
from __future__ import annotations

import faulthandler
import json
import re
from pathlib import Path

import pytest

from builder.data import GameData
from builder.pob import codes

BUILD = Path(__file__).resolve().parents[1] / "benchmarks" / "results" / "gate4-20261112-152004.json"
FIELDS = ["FullDPS", "CombinedDPS", "TotalDPS", "Life", "TotalEHP", "SpiritUnreserved"]
AMULET = "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0", "+100 to maximum Life",
                    "20% increased Damage"])


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("POE2_CALCS_PASS", "check")
        made = PobEngine()
        yield made  # (the setting held for the whole file: the tests' stand-in engine may boot its PoB at the first call)
        made.close()
    if enabled:
        faulthandler.enable()


def pair(engine):
    """POE2_CALCS_PASS=check's two PoBs (engine._Checked) under the tests' stand-in engine (builder.pob.replay)."""
    real = engine._real() if hasattr(engine, "_real") else engine
    assert hasattr(real.lua, "compared"), "this PoB is not the comparing pair: nothing was checked"
    return real.lua


def test_every_answer_is_the_same_with_the_unread_passes_put_off(engine):
    engine.call("loadXml", xml=codes.decode(json.loads(BUILD.read_text(encoding="utf-8"))["rows"][0]["code"]))
    groups = engine.call("groups")
    other = next(g["index"] for g in groups["groups"] if g["index"] != groups["mainSocketGroup"] and g.get("gems"))
    for full in (False, True):
        engine.call("setGroup", index=groups["mainSocketGroup"], fullDPS=full, fields=FIELDS)
        engine.call("setGroup", index=other, fullDPS=full, fields=FIELDS)
        assert engine.call("noFlaskDps")
        plain = engine.call("itemDeltas", cases=[{"slot": "Amulet", "raw": AMULET}], fields=FIELDS)["results"][0]
        assert plain["Life"] > 0
        engine.call("nodeDeltas", cases=[{}], fields=FIELDS)
        # (PoB's fast gem path: the one that reads the base pass's store; then the plain ones again beside it)
        engine.call("gemDeltas", cases=[{"group": groups["mainSocketGroup"], "slot": 2, "remove": True}], fields=FIELDS, fullDPS=full)
        engine.call("itemDeltas", cases=[{"slot": "Amulet", "raw": AMULET}], fields=FIELDS)
        engine.call("useRates", indices=[groups["mainSocketGroup"], other])
        engine.call("setConfig", vars={"enemyIsBoss": "None"}, fields=FIELDS)
        engine.call("setConfig", vars={"enemyIsBoss": "Pinnacle"}, fields=FIELDS)
        engine.call("equip", slot="Amulet", raw=AMULET, fields=FIELDS)
        engine.call("outputAll")
    # (the cost loop: another main group, a disabled one while it is main, and a new build, whose CalcsTab loads Calcs.lua again)
    engine.call("setGroup", index=other, main=True, fields=FIELDS)
    engine.call("setGroup", index=other, enabled=False, fields=FIELDS)
    engine.call("setGroup", index=other, enabled=True, fields=FIELDS)
    engine.call("setGroup", index=groups["mainSocketGroup"], main=True, fields=FIELDS)
    engine.call("outputAll")
    # (a side group's chosen skill, none and one past its last: PoB's own cost loop writes it, and the saved code carries it)
    for chosen in (1, 9):
        engine.call("setGroup", index=other, mainActiveSkill=chosen, fields=FIELDS)
        engine.call("outputAll")
        assert engine.call("exportXml")["xml"]
    late = pair(engine).late.run("return table.concat({ BRIDGE_MISC_COUNT.late, BRIDGE_MISC_COUNT.made, BRIDGE_MISC_COUNT.plain }, ' ')", "count")
    owed, made, plain = (int(x) for x in late[0].split())
    print("what-if base passes put off", owed, "made", made, "what-ifs without one", plain, "answers compared", pair(engine).compared)
    assert pair(engine).compared >= 30
    assert owed >= 10 and made == 2 and plain >= 4  # (made: gemDeltas alone, once each time round)


WAND = "\n".join(["Rarity: Rare", "Test Wand", "Volatile Wand", "Item Level: 82", "Implicits: 1", "Grants Skill: Level 20 Firebolt"])


def granted(engine):
    """(the granted gem's level in the gem list, in the saved code)"""
    listed = [gem["level"] for group in engine.call("groups")["groups"] for gem in group["gems"] if group.get("fromItem") and gem["name"] == "Firebolt"]
    saved = re.findall(r'<Skill\b[^>]*\bsource="[^"]*"[^>]*>\s*<Gem\b[^>]*?\blevel="(\d+)"[^>]*?\bnameSpec="Firebolt"', engine.call("exportXml")["xml"])
    assert len(listed) == len(saved) == 1, (listed, saved)
    return listed[0], int(saved[0])


def test_a_what_if_leaves_an_item_granted_gems_level_as_the_build_has_it(engine):
    engine.call("loadXml", xml=codes.decode(json.loads(BUILD.read_text(encoding="utf-8"))["rows"][0]["code"]))
    engine.call("equip", slot="Weapon 2", fields=FIELDS)
    engine.call("equip", slot="Weapon 1", raw=WAND, fields=FIELDS)
    clever = AMULET.replace("+100 to maximum Life", "+400 to Intelligence")
    engine.call("equip", slot="Amulet", raw=AMULET, fields=FIELDS)
    low = granted(engine)
    engine.call("itemDeltas", cases=[{"slot": "Amulet", "raw": clever}], fields=FIELDS)
    assert granted(engine) == low
    engine.call("itemDeltas", cases=[{"slot": "Amulet", "raw": clever}], fields=FIELDS)
    with pytest.raises(Exception, match="No Such Base"):  # (a call that fails after its first what-if leaves it too)
        engine.call("itemDeltas", cases=[{"slot": "Amulet", "raw": clever}, {"slot": "Amulet", "raw": clever.replace("Gold Amulet", "No Such Base")}], fields=FIELDS)
    assert granted(engine) == low
    engine.call("equip", slot="Amulet", raw=clever, fields=FIELDS)
    high = granted(engine)
    assert high[0] == high[1] > low[0] == low[1]  # (the attributes do decide it: the test would see a level left behind)
    engine.call("itemDeltas", cases=[{"slot": "Amulet", "raw": AMULET}], fields=FIELDS)
    assert granted(engine) == high


def test_the_cost_loop_shares_one_environment_and_answers_the_same(engine):
    def counted():
        got = pair(engine).late.run("return BRIDGE_COST_COUNT.shared .. ' ' .. BRIDGE_COST_COUNT.own", "count")
        return tuple(int(x) for x in got[0].split())

    rows = json.loads(BUILD.read_text(encoding="utf-8"))["rows"]
    for row in rows[:3]:
        before = counted()
        engine.call("loadXml", xml=codes.decode(row["code"]))
        engine.call("setConfig", vars={"enemyIsBoss": "Pinnacle"}, fields=FIELDS)
        engine.call("outputAll")  # (the cost lists among them, compared with PoB's own loop)
        shared, own = (b - a for a, b in zip(before, counted()))
        print(row.get("id") or row.get("name"), "skills on the shared environment", shared, "on their own", own)
        assert shared > 0


def test_the_lean_pob_draws_nothing_and_answers_the_same(engine):
    """(PERF193) POE2_CALCS_PASS=check's first PoB is lean (POE2_LEAN_POB): the same answers without the frame's drawing, and a
    module it loads again and again compiled once."""
    count = """
        local seen = { image = 0, compiled = 0 }
        local image, file = DrawImage, loadfile
        DrawImage = function(...) seen.image = seen.image + 1 return image(...) end
        loadfile = function(...) seen.compiled = seen.compiled + 1 return file(...) end
        LEAN_SEEN = function() DrawImage, loadfile = image, file return seen.image .. " " .. seen.compiled end
    """
    main = engine.call("groups")["mainSocketGroup"]
    pair(engine).run(count, "count")
    for boss in ("None", "Pinnacle", "None", "Pinnacle"):
        engine.call("setConfig", vars={"enemyIsBoss": boss}, fields=FIELDS)
        engine.call("setGroup", index=main, fullDPS=True, fields=FIELDS)
    engine.call("outputAll")
    lean, whole = ([int(x) for x in state.run("return LEAN_SEEN()", "count")[0].split()] for state in (pair(engine).late, pair(engine).now))
    print("pictures drawn", lean[0], "against", whole[0], "module files compiled", lean[1], "against", whole[1])
    assert whole[0] > 20 * lean[0] and whole[1] >= 8 and lean[1] <= 1
