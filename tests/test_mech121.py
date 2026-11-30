"""MECH121: Repulsion Wave's own buildup on the boss's bars at its waves a second (conditions.repulsion_wave_fill,
Conditions._repulsion_wave_fill; REPULSION_FRAGILITY's note): PoB gives the triggered wave no rate, so buildup_others
never counted it. Pure Python: a stand-in build answers the bridge calls."""
import pytest

from builder.search import conditions, models

WAVE_ROW = {"name": conditions.REPULSION_WAVE, "HitChance": 90, "HeavyStunBuildupAvg": 2.0, "PinBuildupAvg": 1.0,
            "FreezeBuildupAvg": 0, "ElectrocuteBuildupAvg": 0, "PhysicalHitAverage": 1000, "CritChance": 0}


def test_the_wave_fills_heavy_stun_x3_for_its_fragility_and_pin_plain():
    fill = conditions.repulsion_wave_fill(WAVE_ROW, 0.5, "x")
    hits = 0.5 * 0.9
    # (20 Fragility x 10% more Stun buildup each: x3 on the Heavy Stun bar only)
    assert fill["HeavyStun"] == pytest.approx(hits * 0.02 * 3)
    assert fill["Pin"] == pytest.approx(hits * 0.01)
    assert "Freeze" not in fill and "Electrocute" not in fill
    assert "x3" in fill["how"] and "without it 2.00%" in fill["how"]


def test_under_pin_the_fragility_raises_the_waves_pin_instead():
    # (Pin I-III: "Modifiers to Stun Buildup for Supported Skills instead apply to Pin Buildup"; PoB's row then reads
    # no Heavy Stun buildup, CannotStun)
    pinned = dict(WAVE_ROW, HeavyStunBuildupAvg=0)
    fill = conditions.repulsion_wave_fill(pinned, 0.5, "x", pin_instead=True)
    assert fill["Pin"] == pytest.approx(0.5 * 0.9 * 0.01 * 3) and "HeavyStun" not in fill
    assert "moved to Pin" in fill["how"]


def test_the_waves_cold_share_builds_no_heavy_stun():
    cold = dict(WAVE_ROW, PhysicalHitAverage=0, ColdHitAverage=1000, PinBuildupAvg=0)
    assert conditions.repulsion_wave_fill(cold, 0.5, "x") == {}


def test_no_waves_or_no_buildup_add_nothing():
    assert conditions.repulsion_wave_fill(WAVE_ROW, 0.0, "x") == {}
    assert conditions.repulsion_wave_fill({"HitChance": 100}, 1.0, "x") == {}


def test_merge_fills_sums_each_bar_and_joins_the_reasons():
    out = conditions.merge_fills({"HeavyStun": 0.01, "how": "a"}, {"HeavyStun": 0.02, "Pin": 0.1, "how": "b"})
    assert out == {"HeavyStun": pytest.approx(0.03), "Pin": 0.1, "how": "a; b"}
    assert conditions.merge_fills({}, {"Pin": 0.1, "how": "b"}) == {"Pin": 0.1, "how": "b"}


class StandIn:
    # (MECH123, R73-7) curseEffect: PoB's "Boss" preset halves curse effect on the Unique boss (MORE -50): 10 Fragility
    def __init__(self, rows, pin=False, effect=None):
        self.rows, self.calls, self.pin = rows, [], pin
        self.effect = effect or {"found": True, "inc": 0, "more": 1, "bossInc": 0, "bossMore": 0.5}

    def groups(self):
        return [{"index": 1, "enabled": True, "skills": [{"name": "Spark"}]},
                {"index": 4, "enabled": True, "skills": [{"name": models.REPULSION}, {"name": conditions.REPULSION_WAVE}]}]

    def call(self, name, **kw):
        if name == "activeSkills":
            assert kw == {"supportStats": [conditions.PIN_INSTEAD_OF_STUN]}
            return {"skills": [{"name": "Spark", "group": 1, "supportStats": {}},
                               {"name": conditions.REPULSION_WAVE, "group": 4,
                                "supportStats": {conditions.PIN_INSTEAD_OF_STUN: 1} if self.pin else {}}]}
        if name == "curseEffect":
            assert kw == {"skill": models.REPULSION}
            return self.effect
        assert name == "useRates"
        self.calls.append(kw)
        return {"rates": self.rows}


def conds(rows, pin=False):
    c = conditions.Conditions.__new__(conditions.Conditions)
    c.build, c.main_skill = StandIn(rows, pin), "Spark"
    return c


def stats(share=0.5):
    return {"Speed": 2.0, "HitChance": 100, "_curse_uses": [models.CurseUse(models.REPULSION, share, "x")]}


def test_the_wave_joins_the_other_skills_buildup_at_its_detonations(monkeypatch):
    monkeypatch.setattr(conditions, "repulsion_minion_hits", lambda build, s: (0.0, ""))
    c = conds([WAVE_ROW])
    out = c._repulsion_wave_fill(stats(), {"HeavyStun": 0.01, "how": "Frost Bomb ..."})
    waves = 0.5 * 2.0  # (the curse's share x the main skill's hits a second)
    # (MECH123: 10 Fragility on the Unique boss, x2; the 20-flat row x3 in the note)
    assert out["HeavyStun"] == pytest.approx(0.01 + waves * 0.9 * 0.02 * 2)
    assert "x2:" in out["how"] and "row: 20 flat Fragility" in out["how"]
    assert out["Pin"] == pytest.approx(waves * 0.9 * 0.01)
    assert out["how"].startswith("Frost Bomb ...; Repulsion Wave")
    assert c.build.calls == [{"indices": [4], "actives": [2]}]  # (the wave's own row, not the curse's)
    # (Pin II on the wave's group: the x2 on its Pin, as the game moves Stun buildup modifiers there)
    pinned = conds([dict(WAVE_ROW, HeavyStunBuildupAvg=0)], pin=True)._repulsion_wave_fill(stats(), {})
    assert pinned["Pin"] == pytest.approx(waves * 0.9 * 0.01 * 2) and "HeavyStun" not in pinned


def test_no_curse_on_the_boss_or_a_wave_poB_already_rated_adds_nothing(monkeypatch):
    monkeypatch.setattr(conditions, "repulsion_minion_hits", lambda build, s: (0.0, ""))
    base = {"HeavyStun": 0.01, "how": "Frost Bomb ..."}
    assert conds([WAVE_ROW])._repulsion_wave_fill(stats(0.0), base) is base
    rated = {"HeavyStun": 0.05, "how": "Repulsion Wave 0.30 hits/s at PoB's trigger rate x HeavyStun 2.00% ..."}
    c = conds([WAVE_ROW])
    assert c._repulsion_wave_fill(stats(), rated) is rated and c.build.calls == []
    # (a row buildup_others couldn't rate is filled here)
    unrated = {"how": "Repulsion Wave not counted (no uses: no cooldown, duration or press chosen)"}
    assert "HeavyStun" in conds([WAVE_ROW])._repulsion_wave_fill(stats(), unrated)


def test_the_blind_reading_keeps_mech111s_waves(monkeypatch):
    monkeypatch.setattr(conditions, "repulsion_minion_hits", lambda build, s: (0.0, ""))
    waves, how = conds([])._repulsion_waves(stats(0.25))
    assert waves == pytest.approx(0.5) and "Repulsion curses it" in how
    assert conds([])._repulsion_waves({"Speed": 2.0}) is None


# (MECH121, the manager 30 Nov ~01:10) GEM26's wave-damage reader, assumptions.repulsion_wave: a curse not cast by hand
# detonates at the same waves a second as the Blind / buildup readers (conditions.repulsion_waves), not once a fight.
class WaveBuild:
    def __init__(self, ward_cost=277.0, ward_regen=14.4):
        self.ward_cost, self.ward_regen = ward_cost, ward_regen

    def groups(self):
        return [{"index": 5, "enabled": True, "skills": [{"name": "Blasphemy"}, {"name": models.REPULSION},
                                                          {"name": conditions.REPULSION_WAVE}]}]

    def call(self, name, **kw):
        if name == "useRates":
            return {"rates": [{"AverageHit": 10_000.0, "HitChance": 100}, {"wardCost": self.ward_cost}]}
        assert name == "stats"
        return {"WardRegenRecovery": self.ward_regen, "CombinedDPS": 500_000.0}


def wave_dps(use, monkeypatch, build=None):
    from builder.search import assumptions
    monkeypatch.setattr(conditions, "repulsion_minion_hits", lambda b, s: (5.0, "the side skills 5.00 hits/s"))
    return assumptions.repulsion_wave(build or WaveBuild(), object(), [], [use], {"Speed": 1.0, "HitChance": 100,
                                                                                  "FullDPS": 500_000.0})


def test_an_auras_repulsion_waves_at_each_recurse_not_once_a_fight(monkeypatch):
    aura = models.CurseUse(models.REPULSION, 0.05, "an Aura (Blasphemy) on enemies; reapplied")
    dps, mods, notes = wave_dps(aura, monkeypatch)
    # (0.05 of the fight x (1 + 5) hits/s = 0.30 waves/s x 10,000 a wave; no Ward spent under the Aura, so its 0.052
    # casts a second don't cap it)
    assert dps == pytest.approx(0.30 * 10_000) and mods == []
    assert "Repulsion curses it" in notes[0]["basis"] and "re-cursed by its Aura" in notes[0]["basis"]


def test_a_meta_triggered_repulsion_keeps_the_ward_cap(monkeypatch):
    meta = models.CurseUse(models.REPULSION, 0.05, "triggered by Cast on Crit")
    dps, _, _ = wave_dps(meta, monkeypatch)
    assert dps == pytest.approx(14.4 / 277.0 * 10_000)  # (Runic Ward pays 0.052 casts a second < 0.30 waves)


def test_a_hand_cast_repulsion_keeps_gem26s_recast_choice(monkeypatch):
    hand = models.CurseUse(models.REPULSION, 0.2, "cast by hand", by_hand=True, duration=3.0)
    dps, _, notes = wave_dps(hand, monkeypatch)
    assert dps > 0 and ("Recast fast" in notes[0]["basis"] or "Once a duration" in notes[0]["basis"])
    assert "Repulsion curses it" not in notes[0]["basis"]  # (the hand path never takes the hold's rate)
