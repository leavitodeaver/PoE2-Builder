"""(MECHR13, AUDIT100 A67-394) Incinerate's fuel share reads the ledger's MAIN_SHARE in both modes."""
import pytest

from builder.search import models
from tests.test_mechr10_pooled_dot import FuelBuild, _fuel


@pytest.mark.parametrize("full", [True, False])
def test_fuel_share_is_the_same_in_both_modes(full):
    # Fireball 0.5/s x 104 Mana / 2 per fuel... 0.104 s of fuel a second; the ledger leaves the main 20%
    share, _, how = _fuel(FuelBuild(full, {models.MAIN_SHARE: 0.2}, busy=0.0))
    assert share == pytest.approx(0.104 / 0.2) and "20% left" in how


def test_outside_full_dps_busy_no_longer_decides_when_the_ledger_has_written():
    # busy 0 outside Full DPS (609a921d8: the ledger charges the press), so the old gate read share = fuel / 1
    off = _fuel(FuelBuild(False, {models.MAIN_SHARE: 0.2}, busy=0.0))[0]
    assert off != pytest.approx(0.104)
