"""(MISSING1, 24 Dec 2026) Skills an item grants that nothing read: U2 Transience, U3 Oaksworn Flame, U8 Blood Sacrifice, U9
Warmth. No PoB: the bridge's two aura maps are read as text here and checked in real PoB later."""
import re
from pathlib import Path

import pytest

from builder import rules10
from builder.search import missing1, models

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / "data/pob-data-1_0/game-27491293/Data/Skills"


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


def skill_block(skill: str) -> str:
    for name in ("act_int.lua", "other.lua"):
        path = OVERLAY / name
        if path.exists() and (got := re.search(rf'(?ms)^skills\["{skill}"\] = \{{.*?(?=^skills\["|\Z)',
                                               path.read_text(encoding="utf-8"))):
            return got.group(0)
    pytest.skip("no 1.0 overlay here")


@pytest.mark.parametrize("skill", ["TransiencePlayer", "WarmthPlayer"])
def test_the_bridge_maps_only_stats_the_aura_carries_and_pob_leaves_out(skill):
    bridge = (ROOT / "engine/bridge.lua").read_text(encoding="utf-8")
    block = bridge.split("function bridge.installItemAuras10()", 1)[1].split("\nend\n", 1)[0]
    ours = re.findall(r'\["(base_skill[^"]+)"\]', block.split(f"{skill} = {{", 1)[1].split("\n\t\t},", 1)[0])
    game = skill_block(skill)
    assert ours and all(f'"{s}"' in game and f'["{s}"] = {{' not in game for s in ours)


def test_transience_and_warmth_say_what_pob_counts():
    mods, notes = missing1.item_skill_models({
        "Transience": {"base_skill_aura_buff_skill_speed_+%_to_apply": 8.0,
                       "base_skill_aura_buff_cooldown_recovery_speed_+%_to_apply": 17.0},
        "Warmth": {"base_skill_buff_damage_taken_goes_to_life_%_to_apply": 30.0,
                   "base_skill_buff_damage_taken_goes_to_mana_%_to_apply": 15.0,
                   "base_skill_buff_life_regeneration_rate_per_minute_to_apply": 2400.0,
                   "base_skill_buff_recoup_speed_%_to_apply": 50.0}})
    assert mods == []  # (PoB counts both through the bridge)
    assert notes[0]["value"].startswith("8% increased Skill Speed, 17%")
    assert "30% of damage taken" in notes[1]["value"] and "40 Life Regeneration" in notes[1]["value"]
    assert "5.3 s instead of 8 s" in notes[1]["basis"]


OAK = {missing1.OAKSWORN_GAIN: 50.0, missing1.OAKSWORN_ON: 4000.0, missing1.OAKSWORN_OFF: 8000.0}


def test_oaksworn_flame_is_a_third_of_the_fight():
    mods, notes = missing1.item_skill_models({"Oaksworn Flame": OAK})
    assert [(m["name"], m["type"]) for m in mods] == [("DamageGainAsFire", "BASE")]
    assert mods[0]["value"] == pytest.approx(50 / 3, abs=0.01)
    assert notes[0]["rows"][2] == ["on a path", 50.0] and "33%" in notes[0]["basis"]


def test_oaksworn_flame_can_be_forbidden_or_switched_off(monkeypatch):
    assert missing1.item_skill_models({"Oaksworn Flame": OAK}, {missing1.OAKSWORN_ENTRY}) == ([], [])
    monkeypatch.setattr(missing1, "OAKSWORN", False)
    assert missing1.item_skill_models({"Oaksworn Flame": OAK}) == ([], [])


BLOOD = {missing1.SACRAMENT_BLOOD: 130.0, missing1.SACRAMENT_LIFE: 25.0, missing1.SACRAMENT_LONGER: 1000.0,
         "base_skill_effect_duration": 8000.0}


def blood(dps=100_000.0, life=5000.0, main=None, near=True, **more):
    stats = {"FullDPS": dps, "CombinedDPS": dps, "TotalDPS": dps, "Life": life}
    return missing1.blood_sacrifice_model(BLOOD, stats, 0.0, 1.0, dps if main is None else main, near, "at 1 m", **more)


def test_blood_sacrifice_lasts_by_the_life_it_takes():
    mods, notes, rate, spent = blood(main=0.0)
    assert 1 / rate == pytest.approx(8 + 12.5)  # (25% of 5,000 Life = 1,250: + 12.5 s)
    assert spent == pytest.approx(1250 / 20.5)
    assert notes[0]["cb_inflict"] == pytest.approx(6500)
    assert 0 < models.added_total(mods) <= 6500 + 1


def test_the_cast_is_taken_off_and_a_loss_is_not_pressed():
    free, paid = blood(main=0.0), blood(dps=100_000.0)
    assert models.added_total(free[0]) - models.added_total(paid[0]) == pytest.approx(100_000 / 20.5, abs=2)
    mods, notes, rate, spent = blood(dps=5_000_000.0)
    assert (mods, rate, spent) == ([], 0.0, 0.0) and "not pressed" in notes[0]["basis"]


def test_out_of_your_presence_it_gives_nothing():
    mods, notes, rate, _ = blood(near=False)
    assert mods == [] and rate == 0 and "Presence" in notes[0]["basis"]


def test_attacks_bleed_only_while_it_is_pressed():
    assert any(m.get("name") == "BleedChance" and m.get("modFlags") == ["Attack"] for m in blood(main=0.0, attack=True)[0])
    assert not any(m.get("name") == "BleedChance" for m in blood(main=0.0)[0])
    assert blood(dps=5_000_000.0, attack=True)[0] == []


def test_it_shares_one_pool_with_other_corrupted_blood():
    alone, beside = blood(main=0.0), blood(main=0.0, other_inflict=100_000.0)
    assert models.added_total(beside[0]) < models.added_total(alone[0])


def test_more_duration_means_fewer_presses():
    longer = missing1.blood_sacrifice_model(BLOOD, {"FullDPS": 1e5, "TotalDPS": 1e5, "CombinedDPS": 1e5, "Life": 5000.0},
                                            12.0, 1.0, 0.0, True, "")
    assert 1 / longer[2] == pytest.approx(20.5 * 1.5)


def test_a_base_with_more_maximum_sockets_gets_one_more_rune():
    """U17: "+1 to maximum Sockets" (Runic / Kalguuran Shortsword): two runes on a one-hander; the others keep one."""
    from builder.search.rares import socket_count, socket_limit

    plain = {"type": "One Hand Sword", "socketLimit": 3, "implicit": None}
    more = {**plain, "implicit": "+1 to maximum Sockets"}
    assert (socket_limit(plain), socket_count(plain, False)) == (3, 1)
    assert (socket_limit(more), socket_count(more, False)) == (4, 2)
    assert socket_limit({"type": "Ring", "implicit": "+1 to maximum Sockets"}) == 0  # (takes no sockets at all)
