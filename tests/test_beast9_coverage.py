"""BEAST9 (5 Dec 2026): coverage closures in BEAST's ground and the shared slices (ledger/entries/models-beast9.yaml).
Engine-free."""
import pytest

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
    assert stat_covered(stat_entries(), "ring_of_bone_maximum_number_of_rings", "Bone Cage") == (
        "ledger", "gem-stat-beast9-bone-cage-one-ring")
