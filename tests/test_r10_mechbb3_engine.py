"""R10 MECHBB3 (MECH-B2), on real PoB: AUDIT66 A66-9 (1.0.0 line 854), a cooldown starts when the effect begins: the
useRates fields cooldown_at_effect_1_0 reads, and its CooldownRecovery BASE lengthening PoB's Cooldown by one use."""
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


def test_854_cooldown_at_effect_on_real_pob(engine, monkeypatch):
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
    for name in ("Frost Bomb", "Infernal Cry"):
        build.call("setGroup", gems=[_gem(name)])
    build.call("setAssumptions", mods=[], fields=[])
    skills = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s.get("disabled")]
    cd = {s.name: s for s in skills if s.name in ("Frost Bomb", "Infernal Cry")}
    groups = sorted(s.group for s in cd.values())
    before = {r["name"]: r for r in build.call("useRates", indices=groups)["rates"]}
    print({k: {f: v.get(f) for f in ("cooldown", "castRate", "speed", "cooldownRecoveryMod", "cooldownAdded10",
                                      "storedUses", "cooldownTriggered", "cooldownChannel", "cooldownNoLimit", "warcry")}
           for k, v in before.items()})
    for name in cd:
        assert before[name]["cooldown"] > 0 and before[name]["castRate"] > 0
        assert before[name]["cooldownRecoveryMod"] == pytest.approx(1.0)
        assert not before[name].get("cooldownAdded10") and not before[name].get("cooldownTriggered")
    mods, notes = models.cooldown_at_effect_mods(build.call, skills)
    print(mods, notes)
    assert {m["skill"] for m in mods} == set(cd)
    build.call("setAssumptions", mods=mods, fields=[])
    after = {r["name"]: r for r in build.call("useRates", indices=groups)["rates"]}
    print({k: {f: v.get(f) for f in ("cooldown", "castRate", "speed", "cooldownAdded10")} for k, v in after.items()})
    for name in cd:
        use = 1 / before[name]["castRate"]
        # (PoB rounds a cooldown up to server ticks: within one tick)
        assert after[name]["cooldown"] == pytest.approx(before[name]["cooldown"] + use, abs=0.04)
        assert after[name]["cooldownAdded10"] == pytest.approx(use, rel=0.01)
        assert after[name]["castRate"] == pytest.approx(before[name]["castRate"], rel=1e-6)
    # Frost Bomb's own PoB rate (its group as main) now one use per cooldown + use time
    fb = after["Frost Bomb"]
    assert fb["speed"] == pytest.approx(1 / fb["cooldown"], rel=0.01)
    # a later pass gives the same seconds (no feedback)
    again, _ = models.cooldown_at_effect_mods(build.call, skills)
    assert [round(m["value"], 4) for m in again] == [round(m["value"], 4) for m in mods]
    build.call("setAssumptions", mods=[], fields=[])
