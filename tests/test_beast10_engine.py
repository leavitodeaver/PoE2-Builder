"""BEAST10 on real PoB: the companions' own Maim (models.minion_maim_uptime), the Wild Bear Spirit's Maul Armour Break
(models.minion_hit_breaks) and its Slam (bridge minionSkillHit with CompanionBearSlam chosen, models.bear_slam_model) on
real minion rows (conditions.side_minion_rows, as MECH124's engine test builds them)."""
import faulthandler

import pytest

from builder.search import conditions, models


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    pob = PobEngine()
    yield pob
    pob.close()
    if enabled:
        faulthandler.enable()


@pytest.fixture(scope="module")
def built(engine):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    for gem in ("Wild Protector", "Cackling Companions", "Azmerian Wolf"):
        # (BEAST13: PoB's PasteSocketGroup turns any name holding "Companion" into Tamed Companion (SkillsTab 714-717),
        # so a pasted "Cackling Companions" became a Tamed Companion group: added by name through setGroup, the tool's path)
        engine.call("setGroup", gems=[{"name": gem, "level": 20}], fields=[])
    raw = engine.call("groups")
    groups, main = raw["groups"], raw.get("mainSocketGroup")
    found = {(s["group"], s["name"]): models.Skill.of(s) for s in engine.call("activeSkills")["skills"]}
    spots = {}
    for g in groups:
        for n, s in enumerate(g.get("skills") or [], 1):
            if (g["index"], s["name"]) in found and found[(g["index"], s["name"])].summon:
                spots[(g["index"], n)] = found[(g["index"], s["name"])]
    order = list(spots)
    rates = engine.call("useRates", indices=[i for i, _ in order], actives=[a for _, a in order])["rates"]
    rows, side_groups, how = conditions.side_minion_rows(rates, spots, main)
    names = {g["gems"][0]["name"] for g in side_groups}
    side = conditions.side_hit_rows(rows, side_groups, names, main)
    print(how, [(r["name"], r["hits"]) for r in side], [(g["index"], [(s["name"], s.get("id")) for s in g["skills"]])
                                                        for g in groups])
    return engine, groups, side


def test_the_companions_own_maim_reaches_the_boss(built):
    engine, groups, side = built
    labels = {r["name"] for r in side}
    assert {"Cackling Companions (minions)", "Azmerian Wolf (minions)"} <= labels, labels
    up, how = models.minion_maim_uptime(side, groups)
    assert 0 < up <= 1 and "HyenaCompanionMelee 25% a hit" in how and "MeleeAtAnimationSpeedWolfPackleader 100%" in how, how


def test_the_bears_maul_breaks_armour(built):
    engine, groups, side = built

    def hit_of(group, active):
        got = engine.call("useRates", indices=[group], actives=[active])["rates"]
        return models.number(((got[0] if got else {}).get("minion") or {}).get("AverageHit"))

    out = models.minion_hit_breaks(side, groups, hit_of)
    assert len(out) == 1 and out[0][0].endswith("CompanionBearMaul") and out[0][1] > 0, out


def test_the_bears_slam_is_scored_with_it_chosen(built):
    engine, groups, side = built
    group = next(g for g in groups if any(s["name"] == models.WILD_PROTECTOR for s in g["skills"]))
    active = next(n for n, s in enumerate(group["skills"], 1) if s["name"] == models.WILD_PROTECTOR)
    slam = engine.call("minionSkillHit", index=group["index"], active=active, skill=models.BEAR_SLAM)
    print(slam)
    assert slam.get("name") == "Slam" and (slam.get("AverageDamage") or slam.get("AverageHit") or 0) > 0, slam
    assert slam.get("Cooldown") == pytest.approx(models.BEAR_SLAM_COOLDOWN, rel=0.05), slam
    dps, mods, notes = models.bear_slam_model(slam, models.number(slam.get("baseDPS")), True)
    assert dps > 0 and models.added_total(mods) == pytest.approx(dps, abs=0.01), notes


def test_acidic_concoction_reads_a_poisoning_main_skill(engine):
    """(BEAST10, R93-19) The fields Assumptions.acidic_burst_lines reads exist on a Poisoning main skill (PoB's
    PoisonChance, PoisonStacksMax, PoisonDuration, PoisonDPS) and the model runs on them."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    # (BEAST13: PoB has no "Poisonous Concoction" gem, so the pasted group held no skill: a chaos spell with Poison I)
    engine.call("setGroup", gems=[{"name": "Essence Drain", "level": 20}, {"name": "Poison I", "level": 20}],
                main=True, fields=[])
    engine.call("addSkillGroup", text="Acidic Concoction 20/0 1")
    names = {s["name"] for s in engine.call("activeSkills")["skills"]}
    assert models.ACIDIC_CONCOCTION in names, names
    stats = engine.call("stats", fields=["PoisonDPS", "PoisonStacksMax", "PoisonDuration", "Speed", "HitChance",
                                         "PoisonChance", "PoisonChanceOnHit", "TotalDPS", "AverageHit"])
    print(stats, engine.call("groups"))
    # (BEAST13: PoB names the main skill's chance PoisonChanceOnHit, as acidic_burst_lines reads it first)
    stats["PoisonChance"] = stats.get("PoisonChanceOnHit") or stats.get("PoisonChance", 0)
    assert stats.get("PoisonChance", 0) > 0 and stats.get("PoisonDPS", 0) > 0 and stats.get("PoisonDuration", 0) > 0
    assert stats.get("PoisonStacksMax", 0) >= 1, stats
    h = stats["Speed"] * min(stats.get("HitChance") or 100, 100) / 100 * min(stats["PoisonChance"], 100) / 100
    factor, burst, note = models.acidic_burst_model(0.5, h, stats["PoisonStacksMax"], stats["PoisonDuration"],
                                                    stats["PoisonDPS"])
    assert 0 < factor <= 1 and burst >= 0 and note["entry"] == models.ACIDIC_ENTRY, note
