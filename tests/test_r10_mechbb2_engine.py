"""R10 MECHBB2 (MECH-B2), on real PoB: the bridge fields MECHBB1 / MECHBB2 added for the 1.0 rules read as intended
(attackTimeAdded / speedMult / attackSpeedMultiplier / baseAttackTime: 1.0.0 lines 852 / 949 ff.; curseBase: 934 / 946
/ 978 / 987; gemLevel: 1004; pustuleLimitBase: 903), and the Mace lines' SkillData attackSpeedMultiplier 0 reaches
PoB's use rate."""
import faulthandler

import pytest

from builder.search import models


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _gem(name, level=20):
    return {"name": name, "support": False, "level": level, "quality": 0, "enabled": True}


def test_the_r10_bridge_fields_on_real_pob(engine, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Weapon 1", fields=[], raw="Rarity: Normal\nFelled Greatclub")
    for name in ("Sunder", "Leap Slam", "Vulnerability", "Volcano", "Toxic Growth"):
        build.call("setGroup", gems=[_gem(name)])
    # (a fresh setup's first pass reads a 25% slower attack speed that any setAssumptions call clears, the tool's own
    # state or not: POE2T14301's control; the tool reads its rows after one, so the test does too)
    build.call("setAssumptions", mods=[], fields=[])
    rows = build.call("activeSkills")["skills"]
    by = {r["name"]: r for r in rows}
    print({k: {f: v.get(f) for f in ("group", "attackTimeAdded", "speedMult", "attackSpeedMultiplier", "baseAttackTime",
                                      "curseBase", "gemLevel")} for k, v in by.items()})
    sunder, leap, vuln, volcano = by["Sunder"], by["Leap Slam"], by["Vulnerability"], by["Volcano"]
    # (E0: on the live 1.0.1 data the lines' numbers are PoB's own.) 852 / 965: Leap Slam's 0.65 s and Sunder's 0.7 s are
    # Added Attack Time in PoB's Speed BASE, no Total Attack Time, and Sunder's -60% is gone
    assert leap.get("attackTimeAdded") is None and leap["speedMult"] > 0
    assert sunder.get("attackTimeAdded") is None and not sunder.get("attackSpeedMultiplier") and sunder["speedMult"] > 0
    # curses: the base duration alone, the live data's 9 s at every level
    assert vuln["curseBase"] == pytest.approx(9.0)
    # every skill's gem level
    assert volcano["gemLevel"] == 20
    # Toxic Growth's Limit base (12 on the live data) beside its total
    tg_group = next(r["group"] for r in rows if r["name"] == "Toxic Growth")
    rate = build.call("useRates", indices=[tg_group])["rates"]
    print(rate)
    assert any(r.get("pustuleLimitBase") == 12 for r in rate), rate

    # the model on these rows: nothing left to correct, and PoB's own rate is 1 / (weapon time + 0.7 s) / speed
    skill = models.Skill.of(sunder)
    mods, notes = models.added_attack_time_1_0(skill)
    print(mods, notes)
    assert (mods, notes) == ([], [])
    speed = build.call("useRates", indices=[sunder["group"]])["rates"][0]["speed"]
    print("PROBE sunder", speed, skill.speed_mult)
    weapon = 1 / 1.2  # (the live Felled Greatclub: 1.2 attacks a second)
    assert 1 / speed == pytest.approx((weapon + 0.7) / skill.speed_mult, rel=0.03)


def test_1702_warcry_echoes_read_on_real_pob(engine):
    """Assumptions.warcry_echoes reads Echoing Cry's Echoes and delay on a Warcry's group, with its use rate."""
    from builder.request.schema import BuildRequest
    from builder.search.assumptions import Assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[_gem("Infernal Cry"), {**_gem("Echoing Cry", 1), "support": True}])
    build.call("setAssumptions", mods=[], fields=[])
    from types import SimpleNamespace

    cries, how = Assumptions.warcry_echoes(SimpleNamespace(build=build), set(), 1.0)
    print(cries, how)
    assert len(cries) == 1 and cries[0][1] == 2 and cries[0][2] == pytest.approx(1.3) and cries[0][0] > 0, how
