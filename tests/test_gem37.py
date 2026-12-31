"""GEM37: Hit and Run's row where the supported skill's own travel counts toward its 10 m (RESEARCH49 R49-6)."""
from __future__ import annotations

from builder.search.models import SHIELD_CHARGE_MIN_TRAVEL
from builder.search.usage import OWN_TRAVEL, Usage
from tests.test_usage import ComboBuild, FakeConditions, fresh_rules  # noqa: F401 (a fixture)


def _usage(skill: str, speed: float, movement: float = 1.0) -> Usage:
    rules = {"Hit and Run": {"addsUsageCondition": True, "stats": {"skill_unusable_until_moved_X_distance": 100}}}
    types = {"Hit and Run": [], skill: ["Attack", "Melee"]}
    build = ComboBuild(rules, types, [{"index": 0, "enabled": True, "gems": [
        {"name": skill, "support": False}, {"name": "Hit and Run", "support": True}]}], {skill: speed})
    build.stats = {"EffectiveMovementSpeedMod": movement}
    return Usage(build, FakeConditions())


def test_own_travel_row_walks_only_the_rest():
    """The headline (the full 10 m walked) is unchanged; the row walks 10 m minus the skill's own travel."""
    usage = _usage("Rake", 2.0, 1.2)
    walked = usage.travel_rate("Hit and Run")[0]
    assert abs(walked - 1 / (0.5 + 10 / (3.7 * 1.2))) < 1e-9  # (the headline, as before)
    uses, metres, skill, how = usage.own_travel_rate("Hit and Run")
    assert skill == "Rake" and metres == 5.0 and "base_melee_dash_range 50" in how
    assert abs(uses - 1 / (0.5 + 5 / (3.7 * 1.2))) < 1e-9 and uses > walked
    note = usage.play_note("Hit and Run")
    assert "if Rake's own travel counts toward the 10 m (UNVERIFIED, R49-6" in note and "walk 5 m" in note


def test_own_travel_absent_for_skills_without_travel():
    """A skill with no travel of its own (or one the table doesn't hold) has no row: the headline stands alone."""
    usage = _usage("Quarterstaff Strike", 2.0)
    assert usage.travel_rate("Hit and Run") is not None and usage.own_travel_rate("Hit and Run") is None
    assert "own travel" not in usage.play_note("Hit and Run")


def test_own_travel_table():
    """Read from the skills' stat sets: Vaulting Impact's 4.2 m, Rolling Slam's 2 m (the lower end of R49-6's 2-4 m),
    Shield Charge's minimum charge (its 80 is a % increase, not 8 m), Leap Slam's 3 m (LOW); none reaches 10 m."""
    assert OWN_TRAVEL["Vaulting Impact"][0] == 42 and OWN_TRAVEL["Rolling Slam"][0] == 20
    assert OWN_TRAVEL["Leap Slam"][0] == 30 and OWN_TRAVEL["Stampede"][0] == 45
    assert abs(OWN_TRAVEL["Shield Charge"][0] - 10 * SHIELD_CHARGE_MIN_TRAVEL) < 1e-9
    assert all(0 < d < 100 for d, _ in OWN_TRAVEL.values())


def test_shield_wall_one_hit_a_wall_and_kaoms_row():
    """Shield Wall: one hit a wall on the boss however many segments reach it (0.3.0, RESEARCH52 R52-1, HIGH: no segment
    rows); Kaom's Madness's extra Fissures: one hit a use (R82-10, a player's test), each one hitting a LOW note only."""
    from builder.search import models
    from builder.search.models import Skill
    sets = [{"label": "Shield Wall", "TotalDPS": 100.0, "AverageDamage": 100.0, "Speed": 1.0}]
    sw = Skill("Shield Wall", 1, attack=True)
    mods, notes = models.shield_wall_model(sw, "Shield Wall", sets, 1.0, 0.5, 0.0, 100.0, "slams")
    basis = notes[0]["basis"]
    assert not hasattr(models, "SHIELD_WALL_SEGMENT_ROWS")
    assert "One hit a wall on the boss however many segments reach it" in basis and "Kaom" not in basis
    mods3, notes3 = models.shield_wall_model(sw, "Shield Wall", sets, 1.0, 0.5, 0.0, 100.0, "slams", fissures=3)
    assert notes3[0]["value"] == notes[0]["value"] and mods3 == mods  # (the headline unchanged)
    # (GEM60, R82-10: one hit a use at Kaom's x0.8; GEM38's x4 upper-bound row is now a one-line LOW note, no DPS row)
    assert "3 extra Fissure(s) (Kaom's Madness): still one hit a use" in notes3[0]["basis"]
    assert notes3[0]["basis"].endswith("each of the 4 Fissures hitting would be x4.00") and " DPS" not in notes3[0]["basis"].rsplit("LOW note", 1)[1]


def test_r51_4_breakers_segments():
    """RESEARCH51 R51-4: Fragmentation Rounds ~2, Gelid Palm ~4, Embrace The Fall the whole wall (GEM36 took them at 1);
    the rows 1 / 3 / 5 / 9 cover R51-4's (1 / 3, 3 / 5, 5 / 9)."""
    from builder.search import models
    seg = models.BREAK_SEGMENTS
    assert seg["Fragmentation Rounds"] == 2.0 and seg["Gelid Palm"] == 4.0 and seg["Embrace The Fall"] == models.WALL_SEGMENTS
    assert set(models.ICE_BREAKERS) <= set(seg) and models.VERGLAS_SEGMENT_ROWS == (1, 3, 5, 9)


def test_every_player_skill_whose_hits_destroy_ice_crystals_is_a_breaker():
    """(OLD1, U211) The live data's own list of skills with "Hits destroy Ice Crystals": every player skill on it is one of
    the breakers and says how much of a wall it takes. Fangs of Agnar came with 1.0 and was missing."""
    import pathlib
    import re
    from builder.search import models
    skills = pathlib.Path(__file__).resolve().parent.parent / "data/pob-data-1_0/game-27643583/Data/Skills"
    if not skills.is_dir():
        import pytest
        pytest.skip("the game data isn't here")
    named = set()
    for path in sorted(skills.glob("*.lua")):
        if path.stem in ("minion", "spectre"):
            continue
        for block in re.split(r'(?m)^skills\["', path.read_text(encoding="utf-8"))[1:]:
            if '"destroy_frost_wall_segment_on_hit"' in block:
                named.add(re.search(r'name = "([^"]+)"', block).group(1))
    assert "Fangs of Agnar" in named and named == set(models.ICE_BREAKERS)
    assert models.BREAK_SEGMENTS["Fangs of Agnar"] == models.WALL_SEGMENTS  # (a 5 m Slam on the boss: the whole wall)


def test_rend_buff_mods_multiply_to_the_mix():
    """Rend's buff (GEM37): on either scored set, the DPS MORE and the gain multiply to s x C x (1 + 0.5 k) + (1 - s) x N
    for any Lightning scaling k (C, N PoB's set DPS: POE2T7283's 79.7 / 74.6); with no buff a scored Lightning-Charged
    set is steered 10% under Normal Strikes (the probe's OVERCOUNT: it was scored with no Power Charge source)."""
    import math
    from builder.search import models
    from builder.search.models import Skill
    rend = Skill("Rend", 1, attack=True, melee=True)
    C, N = 79.7, 74.6
    sets = [{"label": "Normal Strikes", "TotalDPS": N}, {"label": "Lightning-Charged", "TotalDPS": C}]
    for scored, S in (("Normal Strikes", N), ("Lightning-Charged", C)):
        for s in (0.3, 0.7, 1.0) + ((0.0,) if scored == "Normal Strikes" else ()):
            mods, notes = models.rend_buff_model(rend, scored, sets, s, s, "test")
            more = 1 + sum(m["value"] for m in mods if m["name"] == "DPS") / 100
            gain = sum(m["value"] for m in mods if m["name"] == "DamageGainAsLightning") / 100
            for k in (0.5, 1.0, 2.0):
                assert abs(S * more * (1 + gain * k) - (s * C * (1 + 0.5 * k) + (1 - s) * N)) < 1e-3  # (raw_mod rounds)
    mods, notes = models.rend_buff_model(rend, "Lightning-Charged", sets, 0.0, 0.0, "no source")
    assert abs(C * (1 + mods[0]["value"] / 100) - N * models.FIRESTORM_BOLTS_MARGIN) < 1e-3 and len(mods) == 1
    assert "held 10% under Normal Strikes" in notes[0]["basis"]
    assert models.rend_buff_model(rend, "Normal Strikes", sets, 0.5, 0.5, "t", {models.REND_ENTRY}) == ([], [])
    assert models.rend_buff_model(Skill("Rake", 1), "Normal Strikes", sets, 0.5, 0.5, "t") == ([], [])
    head, row = models.rend_buff_share(0.05, 1.2)
    assert abs(head - (1 - math.exp(-0.5))) < 1e-12 and row == 0.5
    assert models.rend_buff_share(0.0, 1.0) == (0.0, 0.0) and models.rend_buff_share(5.0, 0.05)[1] == 0.5
