"""(MISSING1 for TRAIN193, the MISSING_LIST's O rows: mechanics that read too high) O1: the Demon Magus' Spells cost YOUR Mana.
O2: a skill socketed in Animus Splinters counted as used nonstop where its group is the main one or in Full DPS. No PoB."""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models, press_charge
from builder.search.assumptions import Assumptions, side_mana_spend
from tests.test_model25_cap_children import _Build

ROOT = Path(__file__).resolve().parents[1]
MAGUS = "Summon Demon Magus"
GROUPS = [{"index": 1, "enabled": True, "main": True, "gems": [{"name": "Spark"}], "skills": [{"name": "Spark"}]},
          {"index": 2, "enabled": True, "gems": [{"name": "Demon Magus"}, {"name": "Fireball"}],
           "skills": [{"name": MAGUS}, {"name": "Fireball"}]}]
# (a Fireball of 40 Mana at 50% less, 0.8 casts a second, 200 DPS)
ROW = {"index": 2, "name": MAGUS, "companionMana": 16.0, "companionDPS": 200.0, "minionSpeed": 0.8, "manaCost": 0.0}


# O1 -------------------------------------------------------------------------------------------------------------------
def lua_function(name: str) -> str:
    """One `function bridge.<name>` of engine/bridge.lua, to its closing `end` in the first column."""
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    return re.search(rf"^function bridge\.{name}\(.*?^end$", text, re.M | re.S).group(0)


def test_the_bridge_reads_what_a_paid_for_companion_costs():
    from builder.pob.engine import POB_DIR
    from builder.pob.lua import LuaState

    code = ("bridge = { socketCompanions = { Magus = { paid = true, costMore = -50 }, Keeper = { more = 20 } } }\n"
            + lua_function("companionPaid") + """
local function show(kind, output)
    local mana, dps = bridge.companionPaid({ minion = kind and { type = kind, output = output } or nil })
    return tostring(mana) .. "|" .. tostring(dps)
end
return show("Magus", { ManaPerSecondCost = 32, CombinedDPS = 200, TotalDPS = 150 }),
    show("Magus", { ManaCost = 40, Speed = 0.8, TotalDPS = 150 }),
    show("Keeper", { ManaPerSecondCost = 32, CombinedDPS = 200 }), show("Zombie", { ManaPerSecondCost = 32 }),
    show("Magus", { }), show(nil)
""")
    lua = LuaState(POB_DIR / "runtime")
    try:
        got = [x.decode() for x in lua.run(code, "companionPaid")]
    finally:
        lua.close()
    # half the copy's cost; the cost x its casts where PoB's per-second field went to Energy Shield; nobody else pays
    assert got == ["16|200", "16|150", "nil|nil", "nil|nil", "0|0", "nil|nil"]


def test_the_bridge_takes_who_pays_from_the_games_own_stats():
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    install = text[text.index("function bridge.installSocketCompanions()"):]
    assert 'kind.paid = kind.paid or name == "parent_pays_for_me"' in install
    assert 'row[1] == "active_skill_minion_mana_cost_+%_final"' in install
    data = ROOT / "data" / "pob-data-1_0" / "game-27491293" / "Data" / "Skills" / "other.lua"
    if data.exists():
        magus = data.read_text(encoding="utf-8").split('skills["DemonMagusPlayer"] = {')[1].split("\nskills[")[0]
        assert '"parent_pays_for_me"' in magus and '{ "active_skill_minion_mana_cost_+%_final", -50 }' in magus


def test_the_magus_spends_your_mana_beside_your_own_skills(monkeypatch):
    build = _Build({}, GROUPS, {(2, 1): ROW})
    rows, uses, infos = [], [], []
    total, how = side_mana_spend(build, {}, owned={}, rows=rows, uses=uses, infos=infos)
    assert total == pytest.approx(16.0) and "paid by you" in how
    assert rows == [(MAGUS, pytest.approx(16.0))] and uses == [0.8] and infos[0]["companionDPS"] == 200.0
    assert side_mana_spend(build, {}, owned={}, field="lifeCost")[0] == 0.0
    monkeypatch.setattr(models, "COMPANION_MANA", False)
    assert side_mana_spend(build, {}, owned={})[0] == 0.0  # (before: free)


def cap(monkeypatch, income, damage, cost=12.0, main=models.Skill("Ice Strike", group=1, attack=True), rows=((ROW, 16.0),),
        stats=None, call=None):
    """mana_cap with `rows` [(useRates row, its Mana a second)] beside the main: (its mods, notes, the build)."""
    monkeypatch.setattr(press_charge, "PAY_ORDER", True)
    monkeypatch.setattr(assumptions, "named_mains", lambda request: [])
    monkeypatch.setattr(Assumptions, "press_mana",
                        lambda self, main, found=None, skip=None: (sum(s for _r, s in rows), "p"))
    build = SimpleNamespace(
        stats={"ManaPerSecondCost": cost, "ManaRegenRecovery": income, "CombinedDPS": damage, **(stats or {})},
        call=call or (lambda m, **kw: {"lines": [], "rates": []}), objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0),
        ctx=SimpleNamespace(gems={}, request=None), player_time_shares={}, groups=lambda: GROUPS,
        press_mana_rows=[(r["name"], s) for r, s in rows], press_mana_uses=[r["minionSpeed"] for r, _s in rows],
        press_mana_infos=[r for r, _s in rows])
    mods, notes = Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]), main, {})
    return mods, notes, build


def test_short_of_mana_the_magus_and_the_main_slow_together(monkeypatch):
    # 12 + 16 a second on 14: the Magus deals 200 / 16 = 12.5 a Mana, the main 600 / 12 = 50: both at 14 / 28
    mods, notes, build = cap(monkeypatch, 14.0, 600.0)
    assert 1 + mods[0]["value"] / 100 == pytest.approx(0.5, rel=1e-3) and not mods[0].get("minion")
    assert build.press_mana_held == {MAGUS: pytest.approx(0.5, rel=1e-3)}
    note = next(n for n in notes if n["label"].startswith(MAGUS))
    assert note["value"].startswith("8.0 a second (x0.50") and "Mana" in note["play"]
    assert note["entry"] == models.COMPANION_MANA_ENTRY


def test_a_magus_worth_more_a_mana_is_paid_first(monkeypatch):
    # the main 24 / 12 = 2 a Mana against the Magus' 12.5: you hold your own casts for it
    mods, _notes, build = cap(monkeypatch, 20.0, 24.0)
    assert not build.press_mana_held
    assert 1 + mods[0]["value"] / 100 == pytest.approx((20.0 - 16.0) / 12.0, rel=1e-3)


def test_enough_mana_moves_nothing(monkeypatch):
    mods, notes, build = cap(monkeypatch, 40.0, 600.0)
    assert mods == [] and not build.press_mana_held
    assert "x1.00" in next(n for n in notes if n["label"].startswith(MAGUS))["value"]


def test_a_main_magus_is_capped_by_your_mana_on_the_minion_itself(monkeypatch):
    main = models.Skill(MAGUS, group=2, minion={"limit": 1})

    def call(method, **kw):
        return {"rates": [ROW] if kw.get("indices") == [2] else []} if method == "useRates" else {"lines": []}

    # PoB's own fields are the player's output (no cost, no damage): the Magus' 16 a second against 4
    mods, notes, _build = cap(monkeypatch, 4.0, 0.0, cost=0.0, main=main, rows=(), call=call)
    assert mods[0]["minion"] and mods[0]["skill"] == MAGUS and mods[0]["group"] == 2
    assert 1 + mods[0]["value"] / 100 == pytest.approx(0.25, rel=1e-3)
    assert next(n for n in notes if n.get("entry") == models.COMPANION_MANA_ENTRY)["value"].startswith("4.0 a second")


def test_another_minion_main_pays_nothing_itself_but_the_magus_beside_it_does(monkeypatch):
    main = models.Skill("Raise Zombie", group=1, minion={"limit": 3})
    mods, _notes, build = cap(monkeypatch, 4.0, 0.0, cost=9.0, main=main)
    assert mods == [] and build.press_mana_held == {MAGUS: pytest.approx(0.25)}
    # with no companion you pay for, a minion main is read as before: not at all
    monkeypatch.setitem(GROUPS[1]["gems"][0], "enabled", False)
    assert cap(monkeypatch, 4.0, 0.0, cost=9.0, main=main)[:2] == ([], [])


def test_the_magus_curses_come_at_the_casts_your_mana_pays():
    groups = [{"index": 2, "gems": [{"name": "Demon Magus"}, {"name": "Despair"}]}]
    build = SimpleNamespace(groups=lambda: groups, call=lambda m, **kw: {"rates": [ROW]}, press_mana_held={MAGUS: 0.25},
                            ctx=SimpleNamespace(gems={"Despair": {"skillTypes": ["Spell", "AppliesCurse"]}}))
    assert conditions.companion_curse_casts(build) == {"Despair": pytest.approx(0.2)}
    build.press_mana_held = {}
    assert conditions.companion_curse_casts(build) == {"Despair": pytest.approx(0.8)}


def test_the_guide_no_longer_calls_the_magus_free():
    assert "NOT yet charged" not in models.COMPANION_ASSUMED[MAGUS] + models.OTHER_METAS["Demon Magus"]
    assert "cost YOU their Mana" in models.COMPANION_ASSUMED[MAGUS]


# O2 -------------------------------------------------------------------------------------------------------------------
BOLT = {"name": "Fireball", "totalDPS": 1000.0, "speed": 1.0, "baseCost": 40.0, "eligible": True, "why": ""}
SLAM = {"name": "Supercharged Slam", "totalDPS": 900.0, "speed": 0.5, "baseCost": 30.0, "eligible": False, "why": "Channelled"}


def share(mods, name):
    return next(1 + m["value"] / 100 for m in mods if m["skill"] == name and m["name"] == "DPS")


def test_a_socketed_skill_counts_at_the_copys_presses_not_nonstop():
    presses, bound, _ward, _how = models.animus_presses(20, 0, 8.0, [BOLT, SLAM], 1e6, 0.0)
    assert presses == pytest.approx(1 / 8) and "8 s cooldown" in bound
    mods, notes = models.animus_copy_held(3, [BOLT, SLAM], presses, bound)
    assert share(mods, "Fireball") == pytest.approx(1 / 8) and all(m["group"] == 3 for m in mods)
    assert share(mods, "Supercharged Slam") == pytest.approx(models.ANIMUS_HELD_FLOOR)
    # the copy's use costs the gem's Runic Ward, not the skill's Mana
    assert {m["skill"] for m in mods if m["name"] == "Cost" and m["value"] == -100.0} == {"Fireball", "Supercharged Slam"}
    assert "0.125 presses a second" in notes[0]["basis"] and "Channelled" in notes[0]["value"] and notes[0]["play"]


def test_too_little_runic_ward_presses_it_less():
    ward = models.animus_presses(20, 0, 8.0, [BOLT], 1e6, 0.0)[2]
    presses, bound, _ward, _how = models.animus_presses(20, 0, 8.0, [BOLT], ward / 40 + 5.0, 5.0)
    assert presses == pytest.approx(1 / 40) and "Runic Ward" in bound


def test_a_main_skill_socketed_there_is_the_copys_pick():
    big = {**BOLT, "name": "Comet", "totalDPS": 9000.0}
    mods, _ = models.animus_copy_held(1, [BOLT, big], 0.125, "its cooldown")
    assert share(mods, "Comet") == pytest.approx(0.125) and share(mods, "Fireball") < 0.001
    mods, _ = models.animus_copy_held(1, [BOLT, big], 0.125, "its cooldown", "Fireball", assumptions.PRESS_CAP_TAG)
    assert share(mods, "Fireball") == pytest.approx(0.125) and share(mods, "Comet") < 0.001
    # and whatever reads the main skill's uses reads the copy's
    assert assumptions.main_press_share(mods, "Fireball") == pytest.approx(0.125)


def splinters(monkeypatch, group, mods=(), dps=1000.0):
    """Assumptions.animus_splinters on one group holding Fireball: (mods, notes)."""
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: ["Spell"])
    rates = [{"active": 2, "totalDPS": dps, "speed": 1.0, "baseManaCost": 40.0},
             {"active": 1, "cooldown": 8.0, "costMods": {}}]
    build = SimpleNamespace(
        groups=lambda: [{"index": 1, "enabled": True, "gems": [{"name": models.ANIMUS_SPLINTERS, "level": 20}, {"name": "Fireball"}],
                         "skills": [{"name": models.ANIMUS_SPLINTERS}, {"name": "Fireball"}], **group}],
        call=lambda m, **kw: {"rates": rates} if m == "useRates" else {"stats": {}, "Ward": 0.0},
        ward_sustain={"WardRecoveryPerSecond": 1e6}, ctx=SimpleNamespace(), objective=SimpleNamespace(set_added=lambda parts: None))
    skills = [{"name": "Fireball", "group": 1}, {"name": models.ANIMUS_SPLINTERS, "group": 1}]
    return Assumptions.animus_splinters(SimpleNamespace(build=build, mods=list(mods)), skills, [], "Fireball")


def test_a_main_or_full_dps_group_is_held_and_any_other_still_adds_the_copy(monkeypatch):
    mods, notes = splinters(monkeypatch, {"main": True})
    assert share(mods, "Fireball") == pytest.approx(0.125) and notes[0]["entry"] == models.ANIMUS_COPY_ENTRY
    again, _ = splinters(monkeypatch, {"main": True}, mods, dps=125.0)  # (PoB holding the last pass's line)
    assert again == mods
    mods, _ = splinters(monkeypatch, {"fullDPS": True})
    assert share(mods, "Fireball") == pytest.approx(0.125) and mods[0]["tag"] == models.ANIMUS_COPY_TAG
    mods, notes = splinters(monkeypatch, {})
    assert [m.get("name") for m in mods] != ["DPS"] and notes[0]["value"] == "+125 DPS"


def test_animus_splinters_keeps_its_own_8_second_cooldown():
    # (Animus Exchange's 4 s had the same constant name, further down: PoB giving no cooldown read twice the presses)
    assert models.animus_presses(1, 0, None, [BOLT], 1e6, 0.0)[0] == pytest.approx(1 / 8)
    assert models.ANIMUS_COOLDOWN == 4.0
