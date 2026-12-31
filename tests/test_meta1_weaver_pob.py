"""META1 on real PoB (1.0 overlay): Weaver's Trap. The socketed throws cost 70% of their base cost (bridge
installWeaverTrapCost; PoB alone charged each in full: probe POE2T24420), the socketed traps keep their throw rate with
the hidden support's cooldown speed, and the Weaver's own Throw set is a no-damage set (SEARCH35). Skipped without the
1.0 overlay folder."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27335028"


@pytest.fixture(scope="module")
def engine10():
    if not (OVERLAY / "Data" / "Skills" / "act_dex.lua").exists():
        pytest.skip("no 1.0 PoB data overlay")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR")}
    os.environ.pop("POE2_RULES", None)
    os.environ["POE2_POB_DATA"] = "1.0"
    os.environ["POE2_POB_DATA_DIR"] = str(OVERLAY)
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()
        from builder.preview import traps

        traps.install(engine)
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _rows(engine, text):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw="Rarity: Normal\nSpike Trap\n")
    engine.call("addSkillGroup", text=text, main=True)
    group = next(g for g in engine.call("groups")["groups"] if g.get("main"))
    skills = group.get("skills") or []
    actives = list(range(1, len(skills) + 1))
    rates = engine.call("useRates", indices=[group["index"]] * len(actives), actives=actives)["rates"]
    return {r.get("skillId"): r for r in rates}, {s.get("id"): s for s in skills}


def test_weaver_s_socketed_throws_cost_70_percent_and_keep_their_rate(engine10):
    plain, _ = _rows(engine10, "Fire Trap 20/0 1")
    woven, skills = _rows(engine10, "Weaver's Trap 20/0 1\nFire Trap 20/0 1")
    cost, cost_woven = (float(r["FireTrapThrowPlayer"].get("manaCost") or 0) for r in (plain, woven))
    assert cost > 0 and cost_woven == pytest.approx(0.7 * cost, rel=0.03)  # (PoB rounds costs)
    # the hidden support's +10% cooldown speed at level 20: 6 s -> 5.45 s (POE2T24420)
    assert float(woven["FireTrapPlayer"]["speed"]) == pytest.approx(1.1 * float(plain["FireTrapPlayer"]["speed"]), rel=1e-3)
    assert skills["WeaverTrapThrowPlayer"].get("noDamageSets") == [1]  # (never the calculated skill: SEARCH35)


def _full(engine, *texts):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw="Rarity: Normal\nSpike Trap\n")
    for k, text in enumerate(texts):
        engine.call("addSkillGroup", text=text, main=k == len(texts) - 1)
    for g in engine.call("groups")["groups"]:
        engine.call("setGroup", index=g["index"], fullDPS=not g.get("fromItem"), fields=[])  # (U358: not the trap weapon's own throw)
    return engine.call("stats", fields=["FullDPS"])["FullDPS"]


def test_two_trap_groups_merged_into_one_weaver_group_keep_both_traps_in_full_dps(engine10):
    """(META2, Gems.weaver_merge) Poison Trap's own group moved into the Weaver group after it (its group removed, as
    the merge does): both traps still count in Full DPS, each at the Weaver's +10% throw rate (no supports here), and
    the main group is still the Weaver's. Probe POE2T24435: the merged group's Full DPS is the sum of each trap in a
    Weaver group of its own (Fire 9.22 -> 10.14, x1.10; Poison 74.1 -> 77.35, x1.04: PoB's Poison DPS isn't linear in
    the rate), so the merge counts nothing twice and loses nothing."""
    apart = _full(engine10, "Poison Trap 20/0 1", "Fire Trap 20/0 1")
    fire = _full(engine10, "Weaver's Trap 20/0 1\nFire Trap 20/0 1")
    poison = _full(engine10, "Weaver's Trap 20/0 1\nPoison Trap 20/0 1")
    _full(engine10, "Poison Trap 20/0 1", "Fire Trap 20/0 1")
    main = next(g for g in engine10.call("groups")["groups"] if g.get("main"))
    gems = [{"name": n, "level": 20, "quality": 0} for n in ("Weaver's Trap", "Fire Trap", "Poison Trap")]
    engine10.call("setGroup", index=main["index"], gems=gems, main=True, fullDPS=True, fields=[])
    other = next(g for g in engine10.call("groups")["groups"] if [x["name"] for x in g["gems"]] == ["Poison Trap"])
    engine10.call("removeGroup", index=other["index"], fields=[])
    groups = [g for g in engine10.call("groups")["groups"] if not g.get("fromItem")]  # (U358: the trap weapon's own throw is there too)
    assert len(groups) == 1 and groups[0].get("main") and groups[0]["gems"][0]["name"] == "Weaver's Trap"
    merged = engine10.call("stats", fields=["FullDPS"])["FullDPS"]
    assert apart > 0 and merged > apart and merged == pytest.approx(fire + poison, rel=0.01)
    skills = groups[0].get("skills") or []
    rates = engine10.call("useRates", indices=[groups[0]["index"]] * len(skills),
                          actives=list(range(1, len(skills) + 1)))["rates"]
    speed = {r.get("skillId"): float(r.get("speed") or 0) for r in rates}
    assert speed["FireTrapPlayer"] == pytest.approx(1.1 / 6, rel=1e-3)
    assert speed["PoisonTrapPlayer"] == pytest.approx(1.1 / 3, rel=1e-3)


def test_one_weaver_use_costs_70_percent_of_the_socketed_traps_summed_base_costs(engine10):
    """(META2, AUDIT93 A67-293: the game's wording read literally, UNVERIFIED) "This Skill's base cost is equal to 70% of
    the base costs of Socketed Skills": with Fire Trap and Poison Trap socketed, each throw (the main one is the one the
    Mana cap reads) costs 70% of BOTH base costs, not of its own (META1's reading); useRates' weaverOwnShare gives the
    other reading's row."""
    fire, _ = _rows(engine10, "Fire Trap 20/0 1")
    poison, _ = _rows(engine10, "Poison Trap 20/0 1")
    woven, _ = _rows(engine10, "Weaver's Trap 20/0 1\nFire Trap 20/0 1\nPoison Trap 20/0 1")
    base = {k: float(next(r for i, r in rows.items() if i.endswith("ThrowPlayer") and "Weaver" not in i)["manaCost"])
            for k, rows in (("fire", fire), ("poison", poison))}
    throws = {i: r for i, r in woven.items() if i.endswith("ThrowPlayer") and "Weaver" not in i}
    assert len(throws) == 2 and base["fire"] > 0 and base["poison"] > 0
    for skill_id, row in throws.items():
        assert float(row["manaCost"]) == pytest.approx(0.7 * (base["fire"] + base["poison"]), abs=1.01)
        own = base["fire"] if "Fire" in skill_id else base["poison"]
        assert float(row["weaverOwnShare"]) == pytest.approx(own / (base["fire"] + base["poison"]), rel=1e-3)
    # a throw on its own in a Weaver group: its own share is 1 (the two readings agree)
    alone, _ = _rows(engine10, "Weaver's Trap 20/0 1\nFire Trap 20/0 1")
    row = next(r for i, r in alone.items() if i.endswith("ThrowPlayer") and "Weaver" not in i)
    assert float(row["weaverOwnShare"]) == pytest.approx(1.0)
    assert float(row["manaCost"]) == pytest.approx(0.7 * base["fire"], abs=1.01)
