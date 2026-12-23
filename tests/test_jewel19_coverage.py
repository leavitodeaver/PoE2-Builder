"""(JEWEL19) Engine-free tests: the manager's A62-30 ruling, Toxic Growth's Pustule impacts a use on the boss follow the
landing model (one rule for every landed hit), never above PoB's one a use (an UPPER row)."""
import pytest

from builder.search import bosses, models


@pytest.fixture(autouse=True)
def _rules_0_5(monkeypatch):
    """JEWEL19's numbers are 0.5's 5 Pustules; 1.0's 4 are test_mechd23's (MECHR65)."""
    monkeypatch.setenv("POE2_RULES", "0.5")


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


def test_rows_tight_spread_and_uncapped_count():
    """RESEARCH98 R98-2's ~3 m spread row (0.67 / 0.80 / 0.94 / 1.80 at 0.3 / 0.4 / 0.5 / 1.0 m) and AUDIT63 A63-20's
    uncapped (more than one landing) row; the headline stays the 4.5 m landing, at most one."""
    for r, want in ((0.3, 0.67), (0.4, 0.80), (0.5, 0.94), (1.0, 1.80)):
        assert 5 * ((r + 0.8) / models.TOXIC_TIGHT_SPREAD) ** 2 == pytest.approx(want, abs=0.006)
    k, notes = models.toxic_impacts_model("Toxic Growth", "Pustules", 0.8, 0.3, 1.0)
    basis = notes[0]["basis"]
    assert k == pytest.approx(5 * (1.1 / 4.5) ** 2)
    assert "~3.0 m spread" in basis and "x0.672" in basis and "1.80 impacts a use" in basis
    assert "MORE than one Pustule landing" in basis and "uncapped 0.30 here" in basis


def test_detonation_has_no_one_a_fuse_floor():
    """The Detonation (pustule_cap's reach) takes the same landing rule: no floor of one a fuse (A62-30, R98-2)."""
    assert models.pustules_on_boss(5, 0.3) == pytest.approx(0.2988, abs=1e-3)
    assert models.pustules_on_boss(5, 0.3) < 1.0
    assert models.pustules_on_boss(5, 0.3, 2.3) == pytest.approx(5 * (2.6 / 4.5) ** 2)  # (R98-2's 1.67 at full size)
    assert models.pustules_on_boss(5, 10.0) == 5.0
