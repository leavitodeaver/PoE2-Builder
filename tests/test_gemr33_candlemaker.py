"""GEMR33 (MECHPLAN1 row 1, an UNDERCOUNT): Candlemaker's Incinerate consumes a Fire Infusion an 8 s of channelling to
stay Infused (not one a 0.25 s cast); while Infused its cone applies Exposure (the 1.0 default 30%, halved on a Unique
boss by PoB's preset): an Exposure source at its Infused share of its channel time x its share of the fight."""
from __future__ import annotations

import pytest

from builder.search import conditions


def test_its_demand_is_one_infusion_an_8_s_of_channelling():
    # the main skill channelling the whole fight: 4 casts a second at its own speed 4 -> 1 s of channel a second
    assert conditions.candlemaker_infusion_uses(4.0, 4.0) == pytest.approx(1 / 8)
    # half the fight: 2 casts a second at speed 4
    assert conditions.candlemaker_infusion_uses(2.0, 4.0) == pytest.approx(0.5 / 8)
    # a side group's casts a second with no speed read: its 0.25 s cast time
    assert conditions.candlemaker_infusion_uses(2.0) == pytest.approx(0.5 / 8)
    assert conditions.candlemaker_infusion_uses(0.0, 4.0) == 0.0
    # (was: every cast a consume, 4/s: x32 its demand on the build's Infusions)


def test_exposure_source_at_its_infused_share():
    assert conditions.candlemaker_exposure({}) is None
    stats = {"_candle_infused": (0.6, "test supply"), "_main_share": 0.5}
    up, how = conditions.candlemaker_exposure(stats)
    assert up == pytest.approx(0.3) and "Infused" in how
    # through the Fire / Cold / Lightning boxes (Exposure lowers all three)
    for element in conditions.EXPOSURE_ELEMENTS:
        on, basis, up = conditions._exposure_uptime(element)([], stats)  # (_box: on, basis, uptime)
        assert on and up == pytest.approx(0.3) and "Candlemaker's Incinerate" in basis
    # no Infusion found: no Exposure
    on, basis, up = conditions._exposure_uptime("Fire")([], {"_candle_infused": (0.0, "none"), "_main_share": 1.0})
    assert not on and up == 0


def test_the_stats_it_reads_are_the_1_0_skills():
    from builder.pob import data10

    text = data10.pob_data_file("Skills/act_int.lua").read_text(encoding="utf-8")
    body = text[text.index('skills["CandlemakersIncineratePlayer"]'):]
    body = body[:body.index("\nskills[")]
    assert '{ "incinerate_channel_consume_fire_infusion_per_X_ms", 8000 }' in body
    assert '{ "incinerate_applies_%_exposure_if_consumed_fire_infusion", 30 }' in body
    assert "castTime = 0.25" in body and "active_skill_consumes_a_fire_infusion" in body
    assert conditions.CANDLE_INFUSION_S == 8.0 and conditions.CANDLE_CAST_S == 0.25
