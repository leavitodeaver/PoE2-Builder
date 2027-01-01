"""(OLD1, U449, U450) Wind skills over your own Blood Ground: Cyclone becomes Blood-Enhanced, an amulet line boosts four others. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, mechr1, missing8

LINE = ["Skills which can be boosted by Elemental Ground Surfaces can", "also be Boosted by Blood Ground"]
BAT = "Drop Blood Ground while moving, dealing 25% of your"
SEVIRA, NOVA = ("Sevira's Devotion", 0.8, ""), ("a Life Flask's Blood Nova", 20.0, 8.0, "")


def test_the_plain_time_over_blood_throws_the_waves():
    shares = {"plain": 0.5, "ready": 0.0, "both": 0.1, "blood": 0.2, "sand": 0.2}
    got = mechr1.spun_over_blood(shares, 0.5)
    assert got == pytest.approx({"plain": 0.25, "ready": 0.0, "both": 0.1, "blood": 0.45, "sand": 0.2}) and sum(got.values()) == pytest.approx(1)
    assert mechr1.spun_over_blood(shares, 0.0) == pytest.approx(shares)
    assert mechr1.spun_over_blood({"plain": 1.0}, 1.0) == {"plain": 0.0, "blood": 1.0}


def test_where_each_skill_meets_your_blood_ground():
    share, how = mechr1.blood_ground_share([SEVIRA], [NOVA], "Twister")
    assert share == pytest.approx(1 - 0.2 * 0.6) and "under the boss" in how and "at your feet" in how
    assert mechr1.blood_ground_share([SEVIRA], [NOVA], "Tornado")[0] == pytest.approx(0.8)  # (made at the boss)
    assert mechr1.blood_ground_share([], [NOVA], "Whirlwind Lance") == (0.0, "")
    # one trail, both at your feet and under him: once
    assert mechr1.blood_ground_share([("the Bat Idol's trail", 0.5, "")], [("the Bat Idol's trail", 8.0, 4.0, "")], "Cyclone")[0] == pytest.approx(0.5)
    assert mechr1.blood_ground_share([], [], "Cyclone", drops=True)[0] == 1.0  # (it drops the ground that it spins over)
    assert mechr1.blood_ground_share([], [], "Twister", drops=True)[0] == 0.0


def test_the_amulets_line_by_skill(monkeypatch):
    over = lambda skill: (0.8, "x")
    mods, notes = mechr1.blood_boost_mods(LINE, ["Twister", "Tornado", "Arctic Cyclone", "Spark", "Twister"], over)
    assert [(m["skill"], m["line"], m["scale"]) for m in mods] == [
        ("Twister", "Gain 1% of Damage as Extra Physical Damage", pytest.approx(40)), ("Tornado", "1% more Physical Damage", pytest.approx(80))]
    assert len(notes) == 2 and "80% of its time" in notes[0]["value"]
    none, why = mechr1.blood_boost_mods(LINE, ["Twister"], lambda skill: (0.0, ""))
    assert none == [] and "lays none" in why[0]["basis"]
    assert mechr1.blood_boost_mods(["+30 to maximum Life"], ["Twister"], over) == ([], [])
    monkeypatch.setattr(mechr1, "BLOOD_BOOST", False)
    assert mechr1.blood_boost_mods(LINE, ["Twister"], over) == ([], [])


def test_the_grounds_come_from_the_build(monkeypatch):
    monkeypatch.setattr(mechr1, "sevira_ground_up", lambda stats, hits: (0.9 if hits > 0 else 0.0, f"{hits:g}"))
    gems = [{"name": "Cyclone"}, {"name": mechr1.SEVIRA}]
    build = SimpleNamespace(groups=lambda: [{"index": 1, "gems": gems}], side_rows=None, vaal_blood_ground=(100.0, 0.5))
    main = SimpleNamespace(name="Cyclone", group=1)
    grounds, rows = assumptions.boss_blood_grounds(build, main, {"index": 1, "gems": gems}, {"Speed": 2.0, "HitChance": 50})
    assert [(g[0], g[1]) for g in grounds] == [(mechr1.SEVIRA, 0.9), ("Vaal Standard's Blood Fields", 0.5)] and rows == []
    over = assumptions.over_blood_ground(build, main, {"index": 1, "gems": gems}, {"Speed": 2.0, "HitChance": 50}, [])
    assert over("Cyclone")[0] == pytest.approx(1 - 0.1 * 0.5)
    drops = assumptions.over_blood_ground(build, main, None, {}, [BAT])
    assert drops("Cyclone")[0] == 1.0
    assert assumptions.over_blood_ground(build, main, None, {}, [BAT], {missing8.BAT_GROUND_ENTRY})("Cyclone")[0] == pytest.approx(0.5)


def test_the_words_are_the_live_games():
    import json
    from pathlib import Path

    import pytest

    root = Path(__file__).resolve().parents[1]
    table = next((q for p in (root, *root.parents)
                  if (q := p / "data" / "game-27643583" / "tables" / "KeywordPopups.json").is_file()), None)
    if table is None:
        pytest.skip("the game's tables are not on this PC")
    words = next(r["Definition"] for r in json.loads(table.read_text(encoding="utf-8")) if r["Id"] == "BloodGroundBoost")
    for name in mechr1.BLOOD_BOOST_GAIN:
        assert f"{name}: [Gain|Gains] 50% of" in words
    assert "Tornado: Deals 100% more [Physical] damage" in words and "Cyclone: Becomes Blood-Enhanced" in words and "Arctic" not in words
    held = json.loads((root / "builder" / "data" / "bloodforged_10.json").read_text(encoding="utf-8"))
    assert "can\\nalso be Boosted by Blood Ground" in json.dumps(held)
