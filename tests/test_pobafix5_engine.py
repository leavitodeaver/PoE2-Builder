"""POBAFIX5 on real PoB: the Movement Speed Penalty lines (POBA4 rank 221; ENGINE2B's 1.0 "increased" line)."""
from __future__ import annotations

import pytest

from tests.test_pobafix4_engine import _rare, _spark, engine  # noqa: F401  (one engine per module)

REDUCED = "30% reduced Movement Speed Penalty from using Skills while moving"
INCREASED = "20% increased Movement Speed Penalty from using Skills while moving"


def _read(build):
    from builder.search import models

    level = next((x.get("levelStats") or {} for x in build.call("activeSkills", levelStats=["Spark"])
                  ["skills"] if x.get("name") == "Spark"), {})
    stats = build.call("stats", fields=["MovementSpeedWhileUsingSkillPercent"])
    texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    return float(models.number(level.get(models.MOMENTUM_MOVE_STAT))), stats, texts


def test_penalty_lines_on_a_real_build(engine):
    from builder.search import models

    # (one engine: read each build before the next is made)
    _, plain_build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", "+10 to Strength"))
    plain = _read(plain_build)
    _, red_build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", "+10 to Strength", REDUCED))
    red = _read(red_build)
    _, inc_build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", "+10 to Strength", INCREASED))
    inc = _read(inc_build)
    print("PENALTY plain", plain[:2], "reduced", red[:2], "increased", inc[:2])
    print("PENALTY ours", [models.penalised_action_move(r[0], r[2])[0] for r in (plain, red, inc)])
    assert plain[0] < 0  # Spark's own in-action penalty (the game's -70)
    assert REDUCED in red[2] and INCREASED in inc[2]  # both lines reach our models through sourceLines
    # PoB: "reduced" moves its own MovementSpeedWhileUsingSkill, "increased" moves nothing (ModParser reads only reduced)
    pw = lambda r: float(r[1].get("MovementSpeedWhileUsingSkillPercent") or 0.0)  # noqa: E731
    assert pw(red) > pw(plain)
    assert pw(inc) == pytest.approx(pw(plain))
    # ours: the penalty scaled x0.7 and x1.2
    assert models.penalised_action_move(plain[0], plain[2])[0] == pytest.approx(plain[0])
    assert models.penalised_action_move(red[0], red[2])[0] == pytest.approx(red[0] * 0.7)
    assert models.penalised_action_move(inc[0], inc[2])[0] == pytest.approx(inc[0] * 1.2)


def test_light_radius_area_at_38_on_a_real_build(engine):
    """PoB parses the 38% line into nothing; ours adds 38% of the Light Radius increase as increased Area of Effect."""
    light = "30% increased Light Radius"
    line = "Increases and Reductions to Light Radius also apply to Area of Effect at 38% of their value"
    fields = ["AreaOfEffectMod", "LightRadiusMod"]
    _, plain_build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", light), main="Sunder")
    plain = plain_build.call("stats", fields=fields)
    _, lined_build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", light, line), main="Sunder")
    lined = lined_build.call("stats", fields=fields)
    print("LIGHT AREA plain", plain, "lined", lined)
    assert float(plain["LightRadiusMod"]) == pytest.approx(float(lined["LightRadiusMod"]))
    inc = 100 * (float(lined["LightRadiusMod"]) - 1)
    assert inc > 0
    # AreaOfEffectMod = (1 + INC / 100) x more: ours adds 0.38 x inc to INC (Sunder's own more, if any, within 2x)
    a, b = float(plain["AreaOfEffectMod"]), float(lined["AreaOfEffectMod"])
    assert 0.5 * 0.38 * inc / 100 <= b - a <= 2 * 0.38 * inc / 100


def test_decimal_thorns_from_body_armour_parses(engine):
    """ENGINE2B: the corruption upgrade's "... equal to 0.08% of Item Armour on Equipped Body Armour" (permyriad 5-10)
    left text over in PoB (ModParser 1615 takes whole numbers); the bridge now parses it as the whole-number line's
    PercentStat ArmourOnBody Armour, PhysicalMin / PhysicalMax under the Thorns flag."""
    lines = ["Gain Physical Thorns damage equal to 0.08% of Item Armour on Equipped Body Armour",
             "Gain Physical Thorns damage equal to 5% of Item Armour on Equipped Body Armour"]
    got = engine.call("parseLines", lines=lines)["results"]
    print("THORNS", got)
    assert got[0]["supported"] and not got[0].get("extra")
    assert [(m["name"], m["tags"], m["flags"]) for m in got[0]["parsed"]] == [
        (m["name"], m["tags"], m["flags"]) for m in got[1]["parsed"]]
    assert {m["name"] for m in got[0]["parsed"]} == {"PhysicalMin", "PhysicalMax"}


def test_chill_hit_shares_on_a_real_build(engine):
    """POBA4 rank 543 on real PoB: Frostbolt Chills the boss with its own hits; the resolver publishes (box, hits) and
    with no other Chill source the hits' share is the box's (PoB's add stands: no take-back)."""
    from builder.search import pobafix4

    line = "Enemies Chilled by your Hits increase damage taken by Chill Magnitude"
    _, build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", "+10 to Strength", line),
                      main="Frostbolt")
    shares = getattr(build, "chill_hit_shares", None)
    stats = build.call("stats", fields=["CurrentChill", "TotalDPS"])
    texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    print("CHILL shares", shares, stats)
    assert line in texts
    assert shares is not None and 0.0 <= shares[1] <= shares[0] <= 1.0
    mods, _ = pobafix4.chill_hit_lines(texts, float(stats.get("CurrentChill") or 0.0), shares)
    if shares[0] > 0 and shares[1] >= shares[0] - 1e-9:
        assert mods == []


def test_projectile_block_reaches_our_boss_hits(engine):
    """POBA4 rank 93 on real PoB: "N% chance to Block Projectile Attack Damage" raises PoB's
    EffectiveProjectileBlockChance only; our evade_block counts it on Olroth's projectile-attack share."""
    from builder.search import boss_hits, pobafix4

    line = "25% chance to Block Projectile Attack Damage"
    fields = ["EvadeChance", "EffectiveBlockChance", "EffectiveProjectileBlockChance"]
    _, build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", "+10 to Strength", line))
    stats = build.call("stats", fields=fields)
    print("PROJ BLOCK", stats)
    block, proj = float(stats.get("EffectiveBlockChance") or 0), float(stats.get("EffectiveProjectileBlockChance") or 0)
    assert proj > block
    olroth = "Olroth, Origin of the Fall"
    got = boss_hits.evade_block({**stats, "_boss": olroth})[1]
    assert got == pytest.approx(block / 100 + pobafix4.ATTACK_SHARE[olroth][1] * (proj - block) / 100)
