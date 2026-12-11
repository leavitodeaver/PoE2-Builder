"""COV81 (9 Dec 2026): coverage templates closed on TRAIN172's tree (scratch/manager/r10/coverage172_open.tsv)."""
from __future__ import annotations

import pytest

from builder.search import bosses, models

PLACE = {"melee": True, "range": 10.0}


def _kills(shield):
    return models.minion_boss_kills({}, 3000.0, 0.0, PLACE, "Skeletal Warrior", bosses.DEFAULT, player=1.5,
                                    shield=shield)


def test_bone_offering_quality_after_loss_read_under_0_5(monkeypatch):
    """0.5: the quality stat "Shielded Minions take {0}% more Damage for 1 second after Shield is lost" (-30 at 20
    quality) rides as the shield's 5th part; no quality: MECHB109's 4 parts, unchanged."""
    monkeypatch.setenv("POE2_RULES", "0.5")
    stats = {models.BONE_OFFERING_TAKEN: -25, models.BONE_OFFERING_THRESHOLD: 25}
    assert models.bone_offering_shield(stats, 3000.0, 8.0) == (1.0, 0.75, 750.0, 8.0)
    assert models.bone_offering_shield({**stats, models.BONE_OFFERING_AFTER_LOSS: -30}, 3000.0, 8.0) == \
        pytest.approx((1.0, 0.75, 750.0, 8.0, 0.7))


def test_bone_offering_1_0_threshold_and_after_loss(monkeypatch):
    """RECHECK1 (the 1.0 export, BoneOfferingPlayer): the first hit over 5% of the minion's Life absorbed, and after
    the loss the level's own less (-15 at L1 ... -25 at L20, = its damage-taken stat), not a flat 30%, for 3 s (0.5's
    quality stat not added on top)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    stats = {models.BONE_OFFERING_TAKEN: -25, models.BONE_OFFERING_THRESHOLD: 25, models.BONE_OFFERING_AFTER_LOSS: -30}
    # (quality 20, read back from PoB 0.5's -30 quality line: 3 s + 20 x 0.1 s = 5 s)
    assert models.bone_offering_shield(stats, 3000.0, 8.0) == pytest.approx((1.0, 0.75, 150.0, 8.0, 0.75, 5.0))
    assert models.bone_offering_shield({models.BONE_OFFERING_TAKEN: -15}, 3000.0, 8.0) ==         pytest.approx((1.0, 0.85, 150.0, 8.0, 0.85, 3.0))
    assert models.bone_offering_after_seconds() == 3.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.bone_offering_after_seconds() == 1.0


def test_the_second_after_a_lost_shield_moves_deaths_by_its_multiplier():
    """Each absorbed big hit loses the shield; the 1 s after is walked at the after-loss multiplier with nothing
    absorbed: immune then (x0) dies no more than without the window, x5 no less; the how says so."""
    plain = _kills((1.0, 0.75, 150.0, 8.0))[0]
    assert models._SHIELD_LOSSES[0] >= 0
    safe, how = _kills((1.0, 0.75, 150.0, 8.0, 0.0))
    worse = _kills((1.0, 0.75, 150.0, 8.0, 5.0))[0]
    if models._SHIELD_LOSSES[0] > 0:  # (the default preset has hits over 150)
        assert safe <= plain <= worse and "shields lost a second" in how
    else:
        assert safe == pytest.approx(plain) == pytest.approx(worse)
    assert models._SHIELD_NOW == [1.0, 0.0, 0.0]


def test_window_share_is_losses_times_one_second():
    """A shield lasting T s absorbs at most one hit, so the window share is at most 1 / T."""
    _kills((1.0, 0.75, 1.0, 8.0, 0.7))  # (every hit is over 1 Life: big hits come often)
    assert 0 < models._SHIELD_LOSSES[0] <= 1 / 8.0 + 1e-9


def test_tecrod_speed_over_the_undying_share():
    """Tecrod's Revenge: the undying share min(1, rate x N) of the minion's time at +X% speed (+ Souls with Soul Eater);
    no boss deaths: nothing; no adds dying: 0 Souls."""
    from builder.search import cov81

    inc, share, souls = cov81.undying_speed(0.1 / 1.4, 4.0, 30.0, True, 0.0)
    assert share == pytest.approx(0.4 / 1.4) and souls == 0.0 and inc == pytest.approx(share * 30.0)
    assert cov81.undying_speed(0.0, 4.0, 30.0, True, 1.0)[0] == 0.0
    inc2, _, souls2 = cov81.undying_speed(0.1 / 1.4, 4.0, 30.0, True, 2.0)
    assert souls2 == pytest.approx(4.0) and inc2 == pytest.approx(share * 34.0)  # (2 kills/s x 2 s held)
    assert cov81.undying_souls(100.0, 20.0) == cov81.SOUL_MAX
    assert cov81.undying_souls(1.0, 20.0) == pytest.approx(cov81.SOUL_HOLD)  # (decay past 4.5 s)


class _Build:
    def __init__(self, kills, support):
        self.minion_boss_kills = kills
        self._support = support
        self.ctx = None

    def call(self, what, **kw):
        assert what == "activeSkills"
        return {"skills": self._support}


def test_tecrod_mods_go_on_the_supported_group(monkeypatch):
    from builder.search import assumptions, cov81, models as m

    copy = ("Summon Skeletal Warriors", 3)
    build = _Build({copy: (0.05, "how", {})},
                   [{"name": copy[0], "group": 3, "supportStats": {m.LAST_GASP_STAT: 4000.0, m.LAST_GASP_SPEED_STAT: 30.0,
                                                                   cov81.TECROD_SOULS_STAT: 1}}])
    mods, notes = cov81.tecrod_undying_mods(build)
    assert len(mods) == 1 and mods[0]["group"] == 3 and mods[0]["minion"] and mods[0]["name"] == "Speed"
    assert mods[0]["value"] == pytest.approx(0.2 * 30.0, rel=1e-3)
    assert "no adds dying" in notes[0]["basis"]
    plain = _Build({copy: (0.05, "how", {})},
                   [{"name": copy[0], "group": 3, "supportStats": {m.LAST_GASP_STAT: 4000.0}}])
    assert cov81.tecrod_undying_mods(plain) == ([], [])
    assert cov81.tecrod_undying_mods(_Build({}, [])) == ([], [])


class _InnBuild:
    def __init__(self, shocked):
        self.ailment_uptimes = {"Shocked": shocked} if shocked is not None else {}

    def groups(self):
        return [{"index": 1, "enabled": True, "gems": [{"name": "Spark"}, {"name": "Innervate"}]}]


def test_innervate_0_5_from_killing_shocked_adds(monkeypatch):
    """0.5: the buff on killing a Shocked add: up 1 - e^(-K x s x T); PoB's box gain taken back; a lone boss or an
    unread Shocked share: 0; under 1.0 nothing (GEM77's innervate_10 reads it)."""
    import math

    from builder.search import bosses, cov81
    from builder.search.models import Skill

    monkeypatch.setenv("POE2_RULES", "0.5")
    main = Skill("Spark", group=1)
    skills = [{"name": "Spark", "group": 1, "supportStats": {cov81.INNERVATE_GAIN_STAT: 25,
                                                             cov81.INNERVATE_SECONDS_STAT: 5000}}]
    stats = {bosses.KILLS_STAT: 0.1}
    mods, notes = cov81.innervate_05_mods(_InnBuild(0.5), skills, main, stats)
    up = 1 - math.exp(-0.1 * 0.5 * 5)
    assert mods[0]["value"] == -25 and mods[0]["condition"] == "KilledShockedLast3Seconds"
    assert mods[1]["value"] == pytest.approx(25 * up, rel=1e-3) and "Shocked" in notes[0]["basis"]
    lone = cov81.innervate_05_mods(_InnBuild(0.5), skills, main, {bosses.KILLS_STAT: 0.0})
    assert len(lone[0]) == 1 and "no adds die" in lone[1][0]["basis"]
    assert len(cov81.innervate_05_mods(_InnBuild(None), skills, main, stats)[0]) == 1
    side = cov81.innervate_05_mods(_InnBuild(0.5), skills, Skill("Arc", group=2), stats)
    assert len(side[0]) == 1 and "side group" in side[1][0]["basis"]
    monkeypatch.delenv("POE2_RULES")
    assert cov81.innervate_05_mods(_InnBuild(0.5), skills, main, stats) == ([], [])


def test_preview_uniques_lines_pob_ignores_get_their_ledger_stand_ins():
    """Blueflame Bracers' 1.0 rework (1.0.0 line 222): its "Cold Damage from Hits also Contributes to Flammability and
    Ignite Magnitudes" is a line PoB ignores; the preview uniques' gaps now carry it, so context.corrected_raw adds the
    ledger's stand-in ("Your Cold Damage can Ignite", PoB's ColdCanIgnite); the Rarity line and base aren't lines."""
    from builder.ledger import coverage, item_lines, translate

    gaps = coverage.preview_unique_gaps()
    line = "Cold Damage from Hits also Contributes to Flammability and Ignite Magnitudes"
    assert line in gaps["Blueflame Bracers"]
    assert not any(t.startswith(("Rarity:", "Goldcast Cuffs")) for t in gaps["Blueflame Bracers"])
    entry, values = translate(line)
    assert entry.on_items and item_lines(values) == ["Your Cold Damage can Ignite"]
    assert coverage.tool_unique_gaps() is not None  # (the tool uniques' reading unchanged in shape)
