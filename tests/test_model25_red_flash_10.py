"""MODEL25: the 1.0 red flash is evadable (boss_hits.RED_FLASH_NO_EVADE_10's comment; game 27353744, an UNDERCOUNT of
evasion builds before): only Block / Parry are barred; Zarokh's Death Touch still always hits. The 0.5 rules unchanged."""
import pytest

from builder.search import boss_hits, bosses

ASH = "Arbiter of Ash"


def _stats(boss, evade=0.0, block=0.0):
    return {"_boss": boss, "EvadeChance": evade, "EffectiveBlockChance": block}


@pytest.fixture
def r05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def r10(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


def test_05_shares_unchanged(r05):
    assert boss_hits.shares(_stats(ASH)) == pytest.approx((7 / 20, 0.0))
    assert boss_hits.shares(_stats("The Bodach")) == pytest.approx((3 / 20, 1 / 20))


def test_10_red_flash_evadable(r10):
    assert boss_hits.shares(_stats(ASH)) == pytest.approx((0.0, 7 / 20))
    assert boss_hits.shares(_stats("The Bodach")) == pytest.approx((0.0, 4 / 20))
    assert boss_hits.shares(_stats("Vessel of Kulemak")) == pytest.approx((0.0, 2 / 9))
    # Death Touch: global_always_hit, still no evade
    assert boss_hits.shares(_stats("Zarokh, the Temporal")) == pytest.approx((1 / 22, 0.0))


def test_10_land_share_takes_evasion_on_red(r10, monkeypatch):
    s = _stats(ASH, evade=50.0)
    assert boss_hits.land_share(s) == pytest.approx(0.5)  # every hit evadable
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert boss_hits.land_share(s) == pytest.approx(7 / 20 + 13 / 20 * 0.5)  # the 0.5 rules: red always lands


def test_block_unchanged_by_rules(r10, monkeypatch):
    s = _stats(ASH, evade=30.0, block=40.0)
    b10 = boss_hits.block_share(s)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert boss_hits.block_share(s) == pytest.approx(b10)
    assert b10 == pytest.approx(13 / 20 * 0.7 * 0.4)


def test_10_stun_share_evaded_red(r10):
    assert boss_hits.stun_land_share(_stats(ASH, evade=40.0)) == pytest.approx(0.6)


def test_10_red_kept_tanky_row(r10, monkeypatch):
    s = _stats(ASH, evade=25.0)
    assert boss_hits.red_kept(s) == pytest.approx(0.75)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert boss_hits.red_kept(s) == pytest.approx(1.0)


def test_10_worst_case(r10):
    u, e = boss_hits.shares(_stats(bosses.WORST))
    assert u == pytest.approx(1 / 22)  # Zarokh's Death Touch: the highest no-evade share
    assert u + e == pytest.approx(4 / 11)  # Xesht's: the highest REAL unblockable share (the manager, 13 Dec 07:56)
    assert "1.0" in boss_hits._worst_shares10()[2]


def test_worst_case_05_keeps_its_composite(r05):
    assert boss_hits.shares(_stats(bosses.WORST)) == pytest.approx((4 / 11, 2 / 9))


def test_10_note_and_roll_row(r10):
    n = boss_hits.note(_stats("The Aberration"))
    assert "evasion applies" in n["label"]
    assert "59%" in n["value"]  # 10 of 17 damaging skills a dodge roll avoids
    assert boss_hits.roll_share(_stats("The Aberration"))[0] == pytest.approx(10 / 17)
    assert boss_hits.roll_share(_stats(bosses.WORST))[0] == 0.0  # the fewest of any real preset
