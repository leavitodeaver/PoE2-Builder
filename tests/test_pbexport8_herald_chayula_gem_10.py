"""PBEXPORT8 (the manager 16 Dec 05:26 (a)): a socketed Herald of Chayula beside another main explodes the boss's Decay
(its own Decay a non-Herald Attack hit at the gem's level x the main's hits, plus the build's other Decay sources), 1
Chaos per Decay through the boss's Chaos resistance; none without attack hits, none while the Acolyte's Herald of the
Dreamer node (preview/new_nodes.py) counts it, none for a Herald main (herald_of_chayula_model's). Pure."""
import pytest

from builder.search import models


def test_the_gem_s_decay_and_the_build_s_other_decay_explode_once_each():
    dps, notes = models.herald_of_chayula_gem_model(20, 3.0, [("Contagion", 47.0, 0.5)], 20.0, "Lightning Arrow")
    own = 108 * 3.0  # (HERALD_CHAYULA_DECAY_10 at level 20 x 3 hits)
    assert dps == pytest.approx((own + 47.0 * 0.5) * 0.8)
    assert notes[0]["entry"] == models.HERALD_CHAYULA_GEM_ENTRY and "Contagion 23.5/s" in notes[0]["basis"]
    low, _ = models.herald_of_chayula_gem_model(1, 3.0, [], 0.0, "Lightning Arrow")
    assert low == pytest.approx(4 * 3.0)  # (the gem's level-1 Decay)


def test_no_attack_hits_or_the_node_or_a_herald_main_count_nothing_here(monkeypatch):
    dps, notes = models.herald_of_chayula_gem_model(20, 0.0, [("Contagion", 47.0, 1.0)], 0.0, "Contagion")
    assert dps == 0.0 and "no non-Herald Attack hits" in notes[0]["basis"]
    assert models.herald_of_chayula_gem_model(20, 3.0, [], 0.0, "Lightning Arrow", node_held=True) == (0.0, [])
    assert models.herald_of_chayula_gem_model(20, 3.0, [], 0.0, models.HERALD_OF_CHAYULA) == (0.0, [])
    assert models.herald_of_chayula_gem_model(20, 3.0, [], 0.0, "Lightning Arrow",
                                              forbidden={models.HERALD_CHAYULA_GEM_ENTRY}) == (0.0, [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.herald_of_chayula_gem_model(20, 3.0, [], 0.0, "Lightning Arrow") == (0.0, [])


def test_a_herald_main_s_own_hits_are_no_fuel():  # (AUDIT97 A67-338)
    for name in ("Herald of Blood", "Herald of the Royal Queen"):
        dps, notes = models.herald_of_chayula_gem_model(20, 3.0, [], 0.0, name, herald_main=True)
        assert dps == 0.0 and "is a Herald" in notes[0]["basis"]


def test_a_herald_main_still_explodes_the_builds_other_decay():  # (PBEXPORT9, AUDIT98 404u's NIT: was 0, an UNDER)
    dps, notes = models.herald_of_chayula_gem_model(20, 3.0, [("Contagion", 47.0, 1.0)], 20.0, "Herald of Blood",
                                                    herald_main=True)
    assert dps == pytest.approx(47.0 * 0.8)  # (Contagion's Decay only: none of the gem's from a Herald's hits)
    assert "is a Herald" in notes[0]["basis"] and "Contagion 47.0/s" in notes[0]["basis"]
    zero, _ = models.herald_of_chayula_gem_model(20, 0.0, [("Contagion", 47.0, 1.0)], 0.0, "Herald of Blood",
                                                 herald_main=True)
    assert zero == 0.0  # (no hits at all: A67-120's rule)


# --- MECHR65 row 3: the explosion takes the build's own damage modifiers ------------------------------------------------
def test_the_explosion_takes_the_builds_damage_modifiers():
    base, _ = models.herald_of_chayula_gem_model(20, 3.0, [], 20.0, "Lightning Arrow")
    more, notes = models.herald_of_chayula_gem_model(20, 3.0, [], 20.0, "Lightning Arrow", per_decay=6.4, per_how="With them")
    assert base == pytest.approx(108 * 3.0 * 0.8)
    assert more == pytest.approx(108 * 3.0 * 6.4)  # (PoB's hit holds the boss's resistance: not taken twice)
    assert "With them" in notes[0]["basis"] and f"{base:,.1f} DPS" in notes[0]["basis"]
    assert models.decay_worth(None, 20.0) == pytest.approx(0.8) and models.decay_worth(0.0, 20.0) == pytest.approx(0.8)


class _Bridge:
    def __init__(self, row):
        self.row, self.asked = row, []

    def call(self, what, **kw):
        assert what == "flatHitOf"
        self.asked.append(kw)
        if isinstance(self.row, Exception):
            raise self.row
        return self.row


def test_a_decays_worth_is_pobs_hit_over_its_base(monkeypatch):
    from builder.search import assumptions

    b = _Bridge({"AverageDamage": 640000.0, "CritChance": 21.0})
    per, how = assumptions.herald_explosion_per_decay(b, {"index": 4})
    assert per == pytest.approx(6.4) and "21% critical chance" in how
    assert b.asked[0]["index"] == 4 and b.asked[0]["amount"] == models.HERALD_EXPLOSION_BASE and "level" not in b.asked[0]
    assumptions.herald_explosion_per_decay(b, None, 17)  # (the passive, its skill in no enabled group)
    assert b.asked[1]["level"] == 17 and "index" not in b.asked[1]
    for row in ({}, {"reason": "PoB calculated no such skill"}, RuntimeError("no such call")):
        assert assumptions.herald_explosion_per_decay(_Bridge(row), None) == (None, "")
    monkeypatch.setattr(models, "HERALD_EXPLOSION_MODS", False)
    assert assumptions.herald_explosion_per_decay(b, None) == (None, "")
