"""COV76 (coverage worker, list coverage82_A, 9 Dec 2026): pure tests (no PoB)."""
import pytest

from builder.search import models


def test_lightning_mirage_body_grows_its_hit_with_the_beasts_level():
    one = models.beast_mirage_body("MonsterLightningMirage1", None)
    assert one["type"] == "mirage" and one["hit"] == {"Lightning": [8.0, 23.0]} and one["cooldown"] == 2.0
    high = models.beast_mirage_body("MonsterLightningMirage2", 80)
    assert high["skill"] == "GSMonsterModLightningMirageAOE2" and high["hit"]["Lightning"][0] > 8.0 * 10


def test_lightning_mirage_explodes_once_a_cooldown_after_the_next_landed_hit():
    """Manager's ruling 9 Dec 00:27: 'it works' is the headline. One landed hit a second on the beast: a clone every
    2 + 1 = 3 s; the fewest landed hits of several presets (the lower reading); no hit: 0."""
    body = {"hit": {"Lightning": [100.0, 300.0]}, "cooldown": 2.0}
    presets = {"a": (2.0, [(1.0, 500.0), (1.0, 200.0)]), "b": (4.0, [(0.5, 900.0)])}
    dps, how = models.beast_mirage_model(body, presets, {"Lightning": 50}, 1.0)
    # preset b: 0.125 hits a second -> a clone every 2 + 8 = 10 s; 200 x 0.5 = 100 a clone
    assert dps == pytest.approx(100 / 10) and "b lands" in how and "row: 0" in how
    assert models.beast_mirage_model(body, {"a": (2.0, [(1.0, 1.0)])}, {}, 0.5)[0] == pytest.approx(200 / 4 * 0.5)  # (0.5 hits a second: every 2 + 2 s)
    assert models.beast_mirage_model(body, {}, {}, 1.0)[0] == 0.0


def test_beast_grounds_carries_a_mirage_body_for_the_mod():
    catalog = {"mods": {"MonsterLightningMirage1": {"kind": "reported", "label": "Lightning Mirage"}}, "monsters": {}}
    out = models.beast_grounds([{"mods": ["MonsterLightningMirage1"], "group": 3, "level": 1, "beast": "Wolf"}], catalog)
    assert [g["type"] for g in out] == ["mirage"] and out[0]["group"] == 3
