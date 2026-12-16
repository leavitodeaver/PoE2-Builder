"""HOTMECH1: the mechanics game build 27404403's hotfixes changed (1.0.0 Hotfix 9, 1.0.0b; pure tests)."""
import math

import pytest

from builder.search import models as M

L20 = {"tornado_shot_number_of_hits_allowed": 8, "tornado_shot_projectile_damage_+%_final": -41,
       "base_skill_effect_duration": 15000}
STATS = {"ProjectileCount": 3, "Speed": 2.0}


def _skill(name, **kw):
    return M.Skill.of({"name": name, "attack": True, "group": kw.pop("group", 1), **kw})


def _tornado(**kw):
    return M.tornado_copy_model(_skill("Lightning Arrow"), {"Attack", "Projectile"}, STATS, _skill("Tornado Shot", group=2),
                                L20, 1.5, [], {"Bow"}, **kw)


def _parts(s):
    """(copies, left, den) of the 3-arrow build: 8 / 3 uses of arrows, fired as 3 whole volleys."""
    uses = 8 / 3
    return 3 * 0.59 * uses * (1 - s), 3 - uses, 3 + 2.0 / 1.5


def test_without_a_return_nothing_changes(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    copies, left, den = _parts(0)
    mods, _ = _tornado()
    assert mods[0]["scale"] == pytest.approx(100 * ((copies + left) / den - 1), abs=1e-3)
    assert M.TORNADO_RETURN_KEEP not in mods[0]


def test_0_5_rules_keep_the_copies_returns(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    plain, _ = _tornado()
    back, _ = _tornado(returning=1.0, return_more=100.0)
    assert back[0]["scale"] == plain[0]["scale"] and M.TORNADO_RETURN_KEEP not in back[0]


def test_1_0_copies_of_returning_projectiles_deal_nothing(monkeypatch):
    """(1.0.0b line 26) Breachlord's Amalgam: every arrow Returns, so every copy deals nothing: shoot the boss."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = _tornado(returning=1.0, return_more=100.0)
    assert mods == [] and notes[0]["value"].startswith("x1")
    assert "deal no damage" in notes[0]["basis"]


def test_1_0_cadiros_share_of_copies_is_cut(monkeypatch):
    """Cadiro's 1 in 6: 5 / 6 of the copies left; here that falls below shooting the boss (was x1.17 counted)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    copies, left, den = _parts(0)
    assert (copies + left) / den > 1.1  # the old reading counted it
    mods, notes = _tornado(returning=1 / 6, return_more=100 / 6)
    copies, left, den = _parts(1 / 6)
    assert (copies + left) / den < 1 and mods == []
    assert "x1" in notes[0]["value"]


def test_1_0_only_the_direct_arrows_keep_the_return(monkeypatch):
    """No copy returns (s = 0), a +10% return: the line is the through-Tornado factor, and the caller keeps the return
    on the last volley's direct arrows only (TORNADO_RETURN_KEEP), so the total is (copies + left x 1.1) / den."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    copies, left, den = _parts(0)
    mods, notes = _tornado(returning=0.0, return_more=10.0)
    keep = mods[0][M.TORNADO_RETURN_KEEP]
    assert keep == pytest.approx(left / (copies + left))
    total = (1 + mods[0]["scale"] / 100) * (1 + 0.10 * keep)
    assert total == pytest.approx((copies + left * 1.1) / den, abs=1e-4)
    assert float(notes[0]["value"][1:]) == pytest.approx(total / 1.1, abs=1e-3)
    # a big return beats the Tornado: shoot the boss
    big, _ = _tornado(returning=0.0, return_more=50.0)
    assert big == []
    assert not math.isnan(keep)


def test_festering_wounds_last_8_seconds(monkeypatch):
    """(1.0.0b line 24; KeywordPopups 27404403 "lasts for 8 seconds by default") 1 Extraction a second on a boss
    Poisoned all the time: 8 wounds (was 4), Poison 16% more; 0.5 has no Festering Wounds."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert M.FESTERING_SECONDS == 8.0
    assert M.festering_wounds(1.0, 1.0) == (pytest.approx(8.0), pytest.approx(16.0))
    assert M.festering_wounds(3.0, 1.0) == (20.0, 40.0)  # the 20 cap now reached at 2.5 a second, not 5
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert M.festering_wounds(1.0, 1.0) == (0.0, 0.0)


STAR = "Defend against Hits as though you had 1% more Armour per 1% current Energy Shield"


def test_the_mutable_star_takes_pobs_max_under_1_0(monkeypatch):
    """(1.0.0b Hotfix line 56; how GGG fixed it UNVERIFIED) the lower reading leads: no mod (PoB's MAX, x2.000 for a
    200% Defend with line beside 80% more), the multiplied x3.600 a labelled row; 0.5 keeps R105-4's multiplied mod."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    parts = {"found": True, "others": 100.0, "star": 80.0}
    mods, notes = M.mutable_star_armour([STAR], parts)
    assert mods == [] and "x2.000" in notes[0]["value"] and "x3.600" in notes[0]["basis"]
    assert "UNVERIFIED" in notes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    mods, _ = M.mutable_star_armour([STAR], parts)
    assert mods[0]["value"] == pytest.approx(260.0)
