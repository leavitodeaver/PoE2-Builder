"""MECHR16 (the manager 17 Dec 03:43, rows 1-2): Null Trap's / a side Blade of Night's / the dagger mod's Engulf
explosions on the build's own Immobilises (engulf_side_model), and a SIDE Full DPS group's real Shade dashes and
Shadow Extraction Backstabs at its own use rate (side_shade_model). Pure: a stub build, the rates patched."""
from types import SimpleNamespace

import pytest

from builder.preview import duplicity as dup
from builder.preview import skills as ps
from builder.search import conditions, models


def _g(index, gems, skills=None, full=True):
    return {"index": index, "enabled": True, "fullDPS": full, "gems": [{"name": n} for n in gems],
            "skills": [{"name": n} for n in (skills or gems)]}


class _Build:
    """groups + useRates rows keyed by (group index, active skill name)."""

    def __init__(self, groups, main_index, rows, full=True):
        self.groups, self.main_index, self.rows = groups, main_index, rows
        self.objective = SimpleNamespace(full=full)

    def call(self, what, **kw):
        if what == "groups":
            return {"groups": self.groups, "mainSocketGroup": self.main_index}
        if what == "useRates":
            index, k = kw["indices"][0], (kw.get("actives") or [1])[0]
            group = next(g for g in self.groups if g["index"] == index)
            name = group["skills"][k - 1]["name"]
            return {"rates": [{"index": index, "name": name, **self.rows.get((index, name), {})}]}
        return {}


@pytest.fixture(autouse=True)
def _rates(monkeypatch):
    # a side skill's rate = its row's "rate" (the press model / cooldown stand-in); Immobilises 0.1/s
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices=None: (row.get("rate", 0.0), "stub", False))
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    monkeypatch.setattr(models, "immobilise_rate", lambda stats, events: (stats.get("_imm", 0.1), "stub Immobilise"))
    from builder.preview import stealth

    monkeypatch.setattr(stealth, "shade_limit", lambda build: (3, "limit 3"))


MAIN = SimpleNamespace(name="Earthquake")
STATS = {"Speed": 2.0}


def test_side_null_trap_explodes_on_immobilises():
    b = _Build([_g(1, ["Earthquake"]), _g(2, ["Null Trap"], ["Null Trap", "Grasp of Darkness"])], 1,
               {(2, "Null Trap"): {"rate": 0.1}, (2, "Grasp of Darkness"): {"speed": 0.2, "totalDPS": 20.0}})
    notes, dps = ps.engulf_side_model(b, MAIN, STATS)
    # 0.1 throws/s x 6 s = 60% Engulfed; 0.1 Immobilises/s x 60% x the Grasp hit 100
    assert dps == pytest.approx(0.1 * 0.6 * 100)
    assert "Null Trap" in notes[0]["label"]


def test_no_immobilise_no_explosion():
    b = _Build([_g(1, ["Earthquake"]), _g(2, ["Null Trap"], ["Null Trap", "Grasp of Darkness"])], 1,
               {(2, "Null Trap"): {"rate": 0.1}, (2, "Grasp of Darkness"): {"speed": 0.2, "totalDPS": 20.0}})
    assert ps.engulf_side_model(b, MAIN, {**STATS, "_imm": 0.0})[1] == 0.0


def test_unpressed_null_trap_adds_nothing():
    b = _Build([_g(1, ["Earthquake"]), _g(2, ["Null Trap"], ["Null Trap", "Grasp of Darkness"])], 1,
               {(2, "Grasp of Darkness"): {"speed": 0.2, "totalDPS": 20.0}})
    assert ps.engulf_side_model(b, MAIN, STATS)[1] == 0.0


def test_main_null_trap_reads_its_grasp_row():
    # (POE2T31242: PoB's Null Trap rows have Speed 0 and no cooldown; its Grasp row carries the 5 s cooldown)
    b = _Build([_g(1, ["Null Trap"], ["Null Trap", "Grasp of Darkness"])], 1,
               {(1, "Grasp of Darkness"): {"rate": 0.2, "speed": 1.0, "totalDPS": 50.0}})
    # 0.2 throws/s x 6 s = 100% Engulfed
    assert ps.engulf_side_model(b, SimpleNamespace(name="Null Trap"), {"Speed": 0.0})[1] == pytest.approx(0.1 * 50)


def test_null_trap_rate_prefers_its_own_row():
    g = _g(2, ["Null Trap"], ["Null Trap", "Grasp of Darkness"])
    own = _Build([g], 1, {(2, "Null Trap"): {"rate": 0.15}, (2, "Grasp of Darkness"): {"rate": 0.2}})
    assert dup.null_trap_rate(own, g)[0] == pytest.approx(0.15)
    grasp = _Build([g], 1, {(2, "Grasp of Darkness"): {"rate": 0.2}})
    rate, why = dup.null_trap_rate(grasp, g)
    assert rate == pytest.approx(0.2) and "Grasp of Darkness row" in why
    assert dup.null_trap_rate(_Build([g], 1, {}), g)[0] == 0.0


def test_blade_of_night_or_extraction_main_left_to_their_notes():
    b = _Build([_g(1, ["Blade of Night"]), _g(2, ["Null Trap"], ["Null Trap", "Grasp of Darkness"])], 1,
               {(2, "Null Trap"): {"rate": 0.1}})
    for name in ("Blade of Night", "Shadow Extraction", "Duplicity"):
        assert ps.engulf_side_model(b, SimpleNamespace(name=name), STATS) == ([], 0.0)


def test_side_blade_of_night_counts_beyond_duplicity(monkeypatch):
    # Duplicity's own note counts 50% uptime; a side Blade of Night at 0.1/s adds 60% of the rest: 1 - 0.5 x 0.4 - 0.5
    monkeypatch.setattr(dup, "_group", lambda build, name: {"index": 3} if name == dup.DUPLICITY else None)
    monkeypatch.setattr(dup, "duplicity_rate", lambda build, read: (0.5 / 6, {}))
    b = _Build([_g(1, ["Earthquake"]), _g(2, ["Blade of Night"], ["Blade of Night", "Grasp of Darkness"])], 1,
               {(2, "Blade of Night"): {"rate": 0.1}, (2, "Grasp of Darkness"): {"speed": 1.0, "totalDPS": 100.0}})
    assert ps.engulf_side_model(b, MAIN, STATS)[1] == pytest.approx(0.1 * 0.3 * 100)


def test_dagger_mod_engulfs_on_chaos_hits(monkeypatch):
    monkeypatch.setattr(ps, "chaos_hit_rate", lambda build, main, uses: (uses, "the main is a Chaos skill"))
    b = _Build([_g(1, ["Essence Drain"]), _g(2, ["Engulf in Darkness"], ["Grasp of Darkness"])], 1,
               {(2, "Grasp of Darkness"): {"speed": 1.0, "totalDPS": 80.0}})
    assert ps.engulf_side_model(b, SimpleNamespace(name="Essence Drain"), STATS)[1] == pytest.approx(0.1 * 80)


def test_side_shadow_assault_dashes():
    b = _Build([_g(1, ["Earthquake"]), _g(2, ["Shadow Assault"], ["Shadow Assault", "Shade Dash"])], 1,
               {(2, "Shadow Assault"): {"rate": 0.6, "speed": 4.0, "totalDPS": 400.0}})
    notes, dps = ps.side_shade_model(b, MAIN, STATS)
    finals, shades = ps.shade_dashes(0.6, 3)
    assert dps == pytest.approx(finals * shades * 100 * ps.DASH_PCT / ps.SHADOW_ASSAULT_PCT)
    assert dps > 0 and "side group" in notes[0]["label"]


def _live_ratios(level: int = 20) -> tuple[float, float]:
    """(the Backstab's, the Engulf explosion's Attack Damage over the hit's) at gem level `level` (Null Trap at 20) from the live
    build's files; 1.0.0's typed tables without them."""
    from builder.search import live_stats

    hit = live_stats.multipliers("ShadowExtractionPlayer", ps.EXTRACTION_MULT)[level - 1]
    return (live_stats.multipliers("ShadowExtractionBackstabPlayer", ps.BACKSTAB_MULT)[level - 1] / hit,
            live_stats.multipliers("EngulfedInDarknessPlayer", ps.GRASP_MULT)[19] / hit)


def test_side_extraction_backstabs_from_a_null_trap(monkeypatch):
    monkeypatch.setattr(dup, "_group", lambda build, name: next(
        (g for g in build.groups if any(x["name"] == name for x in g["gems"])), None))
    b = _Build([_g(1, ["Earthquake"]), _g(2, ["Shadow Extraction"], ["Shadow Extraction", "Backstab"]),
                _g(3, ["Null Trap"], ["Null Trap", "Grasp of Darkness"])], 1,
               {(2, "Shadow Extraction"): {"rate": 1.0, "speed": 2.0, "totalDPS": 200.0},
                (3, "Null Trap"): {"rate": 0.2}})
    dps = ps.side_shade_model(b, MAIN, STATS)[1]
    share = ps.backstab_share(0.2, 1.0)  # 0.2 Engulfs x 3 Consumes over 1 use/s
    # (MECHR17, A67-407 a: no gem levels in the stub -> level 20's ratios, 281 / 187 and 102 / 187)
    # (REL11: the live build's own multipliers: 1.0.1 raised the Backstab's; 281 / 187 and 102 / 187 are 1.0.0's)
    back, boom = _live_ratios()
    want = 1.0 * 100 * (ps.extraction_more(share, back) - 1 + share * boom)
    assert share == pytest.approx(0.6) and dps == pytest.approx(want)


def test_side_shades_only_in_full_dps_and_only_side_groups():
    rows = {(2, "Shadow Assault"): {"rate": 0.6, "speed": 4.0, "totalDPS": 400.0}}
    groups = [_g(1, ["Earthquake"]), _g(2, ["Shadow Assault"], ["Shadow Assault", "Shade Dash"])]
    assert ps.side_shade_model(_Build(groups, 1, rows, full=False), MAIN, STATS) == ([], 0.0)
    off = [_g(1, ["Earthquake"]), _g(2, ["Shadow Assault"], ["Shadow Assault", "Shade Dash"], full=False)]
    assert ps.side_shade_model(_Build(off, 1, rows), MAIN, STATS) == ([], 0.0)
    assert ps.side_shade_model(_Build(groups, 2, rows), SimpleNamespace(name="Shadow Assault"), STATS) == ([], 0.0)


def test_a67_404_side_extraction_takes_its_engulfs_first(monkeypatch):
    # (A67-404: one Engulf, one consumer) Null Trap 0.2 Engulfs/s; a side Shadow Extraction 0.3 uses/s Consumes 0.1 of
    # them (3 Consumes each on a Unique): 0.1/s left x 6 s = 60% Engulfed for the Immobilises (0.1/s) -> 0.06/s
    monkeypatch.setattr(dup, "_group", lambda build, name: next(
        (g for g in build.groups if any(x["name"] == name for x in g["gems"])), None))
    groups = [_g(1, ["Earthquake"]), _g(2, ["Null Trap"], ["Null Trap", "Grasp of Darkness"]),
              _g(3, ["Shadow Extraction"], ["Shadow Extraction", "Backstab"])]
    rows = {(2, "Null Trap"): {"rate": 0.2}, (2, "Grasp of Darkness"): {"speed": 1.0, "totalDPS": 100.0},
            (3, "Shadow Extraction"): {"rate": 0.3, "speed": 2.0, "totalDPS": 200.0}}
    f, engulfs, how = ps.engulfs_left(_Build(groups, 1, rows), MAIN, STATS)
    assert engulfs == pytest.approx(0.2) and f == pytest.approx(0.5) and "A67-404" in how
    assert ps.engulf_side_model(_Build(groups, 1, rows), MAIN, STATS)[1] == pytest.approx(0.06 * 100)
    # every Engulf Consumed: no explosion left
    rows[(3, "Shadow Extraction")]["rate"] = 0.9
    assert ps.engulf_side_model(_Build(groups, 1, rows), MAIN, STATS)[1] == 0.0


def test_a67_404_at_most_one_explosion_an_engulf():
    # Immobilises 1/s on a boss Engulfed 60% of the fight by 0.1 throws/s: 0.6/s asked, only 0.1 Engulfs to explode
    b = _Build([_g(1, ["Earthquake"]), _g(2, ["Null Trap"], ["Null Trap", "Grasp of Darkness"])], 1,
               {(2, "Null Trap"): {"rate": 0.1}, (2, "Grasp of Darkness"): {"speed": 1.0, "totalDPS": 100.0}})
    assert ps.engulf_side_model(b, MAIN, {**STATS, "_imm": 1.0})[1] == pytest.approx(0.1 * 100)


def test_side_engulfs_feed_the_ambush_darkness():
    # (the manager 04:08 item 3) Null Trap 0.1/s: 60% Engulfed, 0.06 explosions/s (+3 Darkness each) and 2 hits/s x 50%
    # Impale chance x 60% Engulfed (+1 each): 0.18 + 0.6 = 0.78 Darkness a second
    b = _Build([_g(1, ["Earthquake"]), _g(2, ["Null Trap"], ["Null Trap", "Grasp of Darkness"])], 1,
               {(2, "Null Trap"): {"rate": 0.1}, (2, "Grasp of Darkness"): {"speed": 1.0, "totalDPS": 100.0}})
    booms, gain, how = ps.side_engulf_darkness(b, "Earthquake", {**STATS, "HitChance": 100, "LedgerImpaleChance": 50})
    assert booms == pytest.approx(0.06) and gain == pytest.approx(0.06 * 3 + 0.6) and "Null Trap" in how
    assert ps.side_engulf_darkness(b, "Blade of Night", STATS) == (0.0, 0.0, "")
    assert ps.side_engulf_darkness(_Build([_g(1, ["Earthquake"])], 1, {}), "Earthquake", STATS) == (0.0, 0.0, "")
