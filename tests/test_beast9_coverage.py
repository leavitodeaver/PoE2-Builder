"""BEAST9 (5 Dec 2026): coverage closures in BEAST's ground and the shared slices (ledger/entries/models-beast9.yaml).
Engine-free."""
import pytest
from pathlib import Path

from builder.ledger.coverage import stat_covered, stat_entries
from builder.search import models
from builder.search.models import Skill

OIL_SETS = [{"label": "Base", "TotalDPS": 100.0}, {"label": "Oil Ground", "TotalDPS": 0.0},
            {"label": "Empowered", "TotalDPS": 160.0}]


def test_oil_barrage_hidden_stats_are_rows_only():
    # (R92-9) the paused clock: headline 1.5 s a charge kept, the row 3 s a charge (share x2); the cap: a caveat
    oil = Skill("Oil Barrage", group=1, attack=True, stat_set="Base")
    notes = models.oil_barrage_hidden_rows(oil, {"ProjectileCount": 3}, OIL_SETS, 0.25)
    assert len(notes) == 1 and notes[0]["value"] == "x1.000" and notes[0]["entry"] == models.OIL_HIDDEN_ENTRY
    # priced through the two existing models at 25% and at the row's 50%
    def priced(s):
        g = models.gated_set_model(oil, "Base", OIL_SETS, s, "")[1][0]["value"]
        v = models.oil_barrage_volley_model(oil, {"ProjectileCount": 3}, OIL_SETS, s)[1][0]["value"]
        return float(g[1:]) * float(v[1:])
    ratio = priced(0.5) / priced(0.25)
    assert ratio > 1 and f"x{ratio:.3f}" in notes[0]["basis"] and "50% of the time" in notes[0]["basis"]
    assert "cap on extra explosions" in notes[0]["basis"] and "UNVERIFIED" in notes[0]["basis"]
    # a full share stays full; no charges: the clock moves nothing
    assert "x1.000" in models.oil_barrage_hidden_rows(oil, {"ProjectileCount": 3}, OIL_SETS, 1.0)[0]["basis"]
    assert "moves nothing" in models.oil_barrage_hidden_rows(oil, {"ProjectileCount": 3}, OIL_SETS, 0.0)[0]["basis"]
    assert models.oil_barrage_hidden_rows(Skill("Oil Grenade", group=1), {}, OIL_SETS, 0.5) == []
    assert models.oil_barrage_hidden_rows(oil, {}, OIL_SETS, 0.5, forbidden={models.OIL_HIDDEN_ENTRY}) == []


def test_oil_barrage_hidden_stats_are_covered_for_oil_barrage_only():
    covered = stat_entries()
    for stat in ("skill_do_not_elapse_channel_time_while_barraging", "electric_spit_maximum_secondary_explosions"):
        assert stat_covered(covered, stat, "Oil Barrage") == ("model", "model-beast9-oil-barrage-hidden-stats"), stat
        assert stat_covered(covered, stat, "Oil Grenade") is None


def test_arctic_howl_quality_raises_the_minions_freeze_buildup_at_the_buffs_uptime():
    howl = Skill("Arctic Howl", group=3, level_stats={"wolf_warcry_buff_freeze_buildup_+%": 20})
    # 0.125 uses/s x 8 s covers the fight; the boss Frozen 40%: +8% on average
    mods, notes = models.arctic_howl_ally_freeze(howl, 0.125, 8.0, 0.4, "x", ["Summon Wolf"])
    assert mods[0]["line"] == "Minions have 1% increased Freeze Buildup" and mods[0]["scale"] == pytest.approx(8.0)
    assert notes[0]["value"] == "+8.0%" and notes[0]["entry"] == "model-beast9-arctic-howl-ally-freeze"
    mods, _ = models.arctic_howl_ally_freeze(howl, 0.0625, 8.0, 0.4, "x", ["Summon Wolf"])  # half the cover
    assert mods[0]["scale"] == pytest.approx(4.0)
    mods, notes = models.arctic_howl_ally_freeze(howl, 0.125, 8.0, 0.0, "x", ["Summon Wolf"])  # never Frozen: 0
    assert mods == [] and notes[0]["value"] == "+0.0%"
    assert models.arctic_howl_ally_freeze(howl, 0.125, 8.0, 0.4, "x", []) == ([], [])  # no Allies
    assert models.arctic_howl_ally_freeze(Skill("Arctic Howl", group=3), 0.125, 8.0, 0.4, "x", ["W"]) == ([], [])
    assert stat_covered(stat_entries(), "wolf_warcry_buff_freeze_buildup_+%", "Arctic Howl") == (
        "model", "model-beast9-arctic-howl-ally-freeze")


def test_bone_cage_ring_cap_is_covered():
    # (TRAIN 170: GEM66's model-gem66-read-limits-and-counts reads the cap too; a model entry ranks before a ledger one)
    assert stat_covered(stat_entries(), "ring_of_bone_maximum_number_of_rings", "Bone Cage") == (
        "model", "model-gem66-read-limits-and-counts")


def test_mist_raven_culls_at_your_threshold_where_nothing_else_does():
    from builder.search import conditions
    # a 100 s fight (pool 1e6, 1e4 DPS), threshold 5%: a 5 s window, a raven hit every 1.5 s saves 5 - 0.75 s
    factor, note = models.mist_raven_cull_gain(0.05, 1.0, 1e6, 1e4, 1 / 1.5, 0.0)
    saved = (5 - 0.75) / 100
    assert factor == pytest.approx(1 / (1 - saved)) and note["value"] == f"+{saved / (1 - saved):.2%} DPS"
    assert conditions.empowered_cull_saving(0.05, 1e6, 1e4, 1 / 1.5)[0] == pytest.approx(saved)
    # the build's own Cull already gains more: nothing added
    factor, note = models.mist_raven_cull_gain(0.05, 1.0, 1e6, 1e4, 1 / 1.5, 0.06)
    assert factor == 1.0 and note["value"] == "+0%" and "adds nothing" in note["basis"]
    # a smaller own gain: only the difference
    factor, _ = models.mist_raven_cull_gain(0.05, 1.0, 1e6, 1e4, 1 / 1.5, 0.02)
    assert factor == pytest.approx((1 + saved / (1 - saved)) / 1.02)
    # two Life bars: the window is half
    factor, _ = models.mist_raven_cull_gain(0.05, 2.0, 1e6, 1e4, 1 / 1.5, 0.0)
    assert factor == pytest.approx(1 / (1 - (2.5 - 0.75) / 100))
    assert stat_covered(stat_entries(), "use_owners_culling_threshold_instead_of_your_own", "Mist Raven") == (
        "model", "model-beast9-mist-raven-cull")


def test_rate_presses_adds_the_raven_cull_after_cull_window():
    from pathlib import Path
    src = (Path(models.__file__).parent / "assumptions.py").read_text(encoding="utf-8")
    assert src.count("self.cull_window()") == src.count("self.cull_window() + self.mist_raven_cull()") == 3


def test_undermine_stats_are_covered_as_unobtainable():
    covered = stat_entries()
    for stat in ("consume_maim_on_hit_to_break_%_armour", "cannot_inflict_maim"):
        assert stat_covered(covered, stat, "Undermine") == ("ledger", "gem-stat-beast9-undermine-unobtainable"), stat


def test_object_beast_mods_that_hit_the_boss_are_bursts():
    # (BEAST9; COVU4's family 3) the object families whose daemon places a hit off a cooldown at the target
    import json
    from builder.search import bosses, conditions
    mods = json.loads((Path(models.__file__).parents[1] / "data" / "beast_mods.json").read_text(encoding="utf-8"))["mods"]
    want = {"MonsterLightningStorms1": (3.25, {"Lightning": [170, 510]}, 1.0),
            "MonsterElementalWaller1": (3.25, {"Lightning": [170, 510]}, 1.0),  # (BEAST10, R94 R93-25: its storm's own clock)
            "MonsterAbyssalCrystalMineWall1": (15.0, {"Physical": [218, 327]}, 1.9),
            "MonsterBombardier1": (6.0, {"Fire": [6, 9]}, 1.2)}
    for mid, (every, hit, radius) in want.items():
        m = mods[mid]
        assert m["kind"] == "burst" and m["burst"]["every"] == every and m["burst"]["hit"] == hit, mid
        assert m["burst"]["radius"] == radius and m["burst"]["origin"] == 4 and "lower reading" in m["basis"], mid
    for mid in ("MonsterAbyssSoulcano1", "MonsterAbyssMeteor"):  # no cooldown in their daemons: no rate, still 0
        assert mods[mid]["kind"] == "object", mid
    # the reader adds Storm Herald's hit: mean 340 x (1 - the preset's Lightning resistance) x the boss there / 3.25 s
    g = {**mods["MonsterLightningStorms1"]["burst"], "type": "burst", "beast": "B", "label": "Storm Herald"}
    stats = {"_boss": bosses.DEFAULT}
    dps, parts = conditions.beast_ground_damage(stats, [g])
    there = bosses.still_there(stats, 1.0, 0.175)[0]
    res = getattr(bosses.of(stats), "lightning", 0)
    assert dps == pytest.approx(340 * (1 - res / 100) * there / 3.25) and dps > 0 and "Storm Herald" in parts[0]
