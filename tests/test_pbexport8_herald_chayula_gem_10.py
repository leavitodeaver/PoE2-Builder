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


def _parts(**kw):
    got = {"incTotal": 320.0, "moreTotal": 1.057, "output": {"CritEffect": 1.14},
           "increased": [{"value": 290.0, "source": "Tree:1:A Notable"}, {"value": 30.0, "source": "Tree:2:A Node"}],
           "more": [{"value": 5.7, "source": "Assumption"}], "gained": [{"value": 13.0, "source": "Item:9:A Sword"}],
           "resist": [{"value": 25.0}, {"value": -5.0}], "taken": [{"value": 20.0}, {"value": -45.0}, {"value": 45.0}]}
    return {**got, **kw}


def test_the_factors_multiply_to_the_hit_and_name_their_sources():
    want = 4.2 * 1.057 * 1.13 * 1.14 * 0.8 * 1.2
    row = {"AverageDamage": want * 1e5, "CritChance": 14.0, "parts": _parts()}
    said = models.flat_hit_factors(row, 1e5)
    for piece in ("x4.2 320% increased: A Notable +290%, A Node +30%", "x1.13 gained as extra: A Sword +13%",
                  "x1.14 critical hits, 14% of them", "x0.96 the boss: 20% Chaos resistance, +20% damage taken"):
        assert piece in said
    assert "doesn't name" not in said  # (they multiply to the hit)
    said = models.flat_hit_factors({**row, "AverageDamage": 2 * want * 1e5}, 1e5)
    assert "x2 modifiers this list doesn't name" in said  # (a factor the list misses is shown, not hidden)
    assert models.flat_hit_factors({"AverageDamage": 1.0}, 1e5) == "" == models.flat_hit_factors(None, 1e5)
    # penetration takes a positive resistance down, never a negative one further; "taken more" multiplies
    row = {"AverageDamage": 1e5, "parts": {"output": {}, "resist": [{"value": 30.0}], "penetration": [{"value": 10.0}],
                                           "takenMore": [{"value": 25.0}]}}
    assert models.flat_hit_factors(row, 1e5) == "x1 the boss: 20% Chaos resistance, +0% damage taken"
    row["parts"].update(resist=[{"value": -20.0}], takenMore=[])
    assert "x1.2 the boss: -20% Chaos resistance" in models.flat_hit_factors(row, 1e5)


def test_the_play_line_shows_both_readings():
    base, notes = models.herald_of_chayula_gem_model(20, 3.0, [], 20.0, "Lightning Arrow")
    assert "damage modifiers" not in notes[0]["play"]
    more, notes = models.herald_of_chayula_gem_model(20, 3.0, [], 20.0, "Lightning Arrow", per_decay=6.4, per_how="With them")
    assert f"with it {more:,.0f} DPS" in notes[0]["play"] and f"without them it would be {base:,.0f} DPS" in notes[0]["play"]


def test_the_row_carries_the_factors():
    from builder.search import assumptions

    per, how = assumptions.herald_explosion_per_decay(
        _Bridge({"AverageDamage": 5.49e5, "CritChance": 14.0, "parts": _parts()}), None)
    assert per == pytest.approx(5.49) and "x4.2 320% increased: A Notable +290%" in how
