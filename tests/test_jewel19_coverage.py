"""(JEWEL19) Engine-free tests: the manager's A62-30 ruling, Toxic Growth's Pustule impacts a use on the boss follow the
landing model (one rule for every landed hit), never above PoB's one a use (an UPPER row)."""
import pytest

from builder.search import bosses, models


def test_impacts_a_use_rise_with_boss_radius_and_never_pass_one():
    radii = [0.0, 0.3, 0.4, 0.5, 0.6, 1.0, 1.1, 2.0, 5.0]
    hits = [models.pustule_impacts(5, r) for r in radii]
    assert hits == sorted(hits)  # (rise with the boss's radius)
    assert all(0.0 < h <= 1.0 for h in hits)  # (never pass PoB's one)
    assert hits[-1] == 1.0
    assert models.pustule_impacts(5, 0.3) == pytest.approx(5 * (1.1 / 4.5) ** 2)  # (0.30, the worst-case boss)
    assert models.pustule_impacts(5, 1.0) == pytest.approx(5 * (1.8 / 4.5) ** 2)  # (0.80, the Fell Serpent)
    # the build's area scales the impact and the spread alike: a wider rain, fewer impacts on a small boss
    assert models.pustule_impacts(5, 0.3, 1.5) < models.pustule_impacts(5, 0.3)
    assert models.pustule_impacts(5, 0.3, 1.5) == pytest.approx(5 * ((0.3 + 1.2) / 6.75) ** 2)


def test_toxic_impacts_model_cuts_only_the_pustules_set_and_keeps_pobs_one_as_upper_row():
    worst = bosses.HIT_RADIUS[bosses.WORST]
    largest = bosses.HIT_RADIUS[bosses.LARGEST_RADIUS]
    assert worst == pytest.approx(0.3) and largest == pytest.approx(1.0)
    k, notes = models.toxic_impacts_model("Toxic Growth", "Pustules", 0.8, worst, largest)
    assert k == pytest.approx(0.2988, abs=1e-3)
    assert notes and notes[0]["value"] == f"x{k:.3f}" and "UPPER row: x1" in notes[0]["basis"]
    assert "aim floor" in notes[0]["basis"] and "x0.800" in notes[0]["basis"]
    # radius 0: the base 0.8 m
    assert models.toxic_impacts_model("Toxic Growth", "Pustules", 0.0, worst)[0] == pytest.approx(k)
    # its Explosion set and other skills: untouched
    assert models.toxic_impacts_model("Toxic Growth", "Explosion", 0.8, worst) == (1.0, [])
    assert models.toxic_impacts_model("Vine Arrow", "Pustules", 0.8, worst) == (1.0, [])
    # a boss big enough for one a use: nothing written
    assert models.toxic_impacts_model("Toxic Growth", "Pustules", 0.8, 5.0) == (1.0, [])


def test_main_mod_is_a_hits_per_use_cut():
    k, _ = models.toxic_impacts_model("Toxic Growth", "Pustules", 0.8, 0.3)
    mod = models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (k - 1), "Toxic Growth"), k)
    assert models.hits_per_use_of([mod], None, "Toxic Growth") == pytest.approx(k)


def test_forbidding_the_entry_gives_pobs_one():
    """A probe's "before" arm (forbid_ledger_entries) and the ledger id the note carries."""
    assert models.toxic_impacts_model("Toxic Growth", "Pustules", 0.8, 0.3,
                                      forbidden={models.TOXIC_IMPACTS_ENTRY}) == (1.0, [])
    _, notes = models.toxic_impacts_model("Toxic Growth", "Pustules", 0.8, 0.3)
    assert notes[0]["entry"] == models.TOXIC_IMPACTS_ENTRY == "model-jewel19-toxic-growth-impacts"
