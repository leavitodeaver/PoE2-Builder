"""FIX2's small mends of 30 Dec: the Critical Hit in the past 8 seconds (U343), the Glory a banner brings to the fight (U345), Maim and
its like from your other skills' hits (U353), and what holds at once inside an Open Weakness (U354). No Path of Building."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, missing3
from builder.search.conditions import Conditions

# --- U343: "if you've dealt a Critical Hit in the past 8 seconds"

RARE_CRITS = {"Speed": 0.5, "HitChance": 100.0, "CritChance": 2.5}  # a Critical Hit every 80 s


def test_a_critical_hit_in_the_past_8_seconds_has_its_own_share():
    four, eight = conditions.crit_recently_share(RARE_CRITS), conditions.crit_recently_share(RARE_CRITS, 8.0)
    assert 0 < four < conditions.SWITCH_ON < eight < 2 * four + 1e-9  # (the line gave nothing here before)
    assert conditions.crit_in_eight_share({**RARE_CRITS, "_crit_eight_line": True}) == eight
    assert conditions.crit_in_eight_share(RARE_CRITS) == 0.0  # no line of the build asks


def test_another_skills_critical_hits_count_for_the_8_seconds():
    side = {"name": "Bone Cage", "hits": 0.2, "crits": 0.02}
    alone = conditions.crit_recently_share(RARE_CRITS, 8.0)
    assert conditions.crit_recently_share({**RARE_CRITS, "_side_rows": [side]}, 8.0) > alone


@pytest.mark.parametrize("line, asks", [
    ("30% increased Spell Damage if you've dealt a Critical Hit in the past 8 seconds", True),
    ("Skills that have dealt a Critical Hit in the past 8 seconds deal 20% more Damage", True),
    ("20% increased Attack Speed if you've crit in the past 8 seconds", True),
    ("30% increased Spell Damage if you've dealt a Critical Hit Recently", False),
    ("30% increased Damage if you haven't dealt a Critical Hit in the past 4 seconds", False),
])
def test_which_lines_ask_for_the_8_seconds(line, asks):
    assert bool(conditions.CRIT_EIGHT_LINE.search(line)) is asks


def test_the_8_seconds_box_stays_off_beside_a_4_seconds_box():
    """Each of those sets the same condition in Path of Building, so the line comes with it."""
    assert conditions.CRIT_EIGHT_VAR in {c.var for c in conditions.CONDITIONS}
    assert conditions.crit_eight_covered({"conditionCritRecently": (True, "x")})
    assert conditions.crit_eight_covered({"conditionSkillCritRecently": (True, "x")})
    assert not conditions.crit_eight_covered({"conditionCritRecently": (False, "x")})
    assert not conditions.crit_eight_covered({conditions.CRIT_EIGHT_VAR: (True, "x")})


# --- U345: the Glory a banner brings to the fight

def _banner_build(monkeypatch, dps):
    calls = {
        "activeSkills": {"skills": [{"name": "Mace Strike", "group": 1, "attack": True, "disabled": False}]},
        "stats": {"Speed": 0.4, "HitChance": 100},
        "groups": {"mainSocketGroup": 1, "groups": [{"index": 1, "gems": [{"name": "Mace Strike"}]},
                                                     {"index": 2, "gems": [{"name": "War Banner"}]}]},
        "useRates": {"rates": [{"index": 2, "duration": 9.8, "durationMod": 1.0}]},
        "sourceLines": {"lines": []},
    }
    build = SimpleNamespace(call=lambda what, **_: calls[what], stats={"FullDPS": dps})
    build.main_group = lambda: calls["groups"]["groups"][0]
    cond = Conditions.__new__(Conditions)
    cond.build, cond.main_skill, cond.main_types = build, "Mace Strike", set()
    return cond


def test_a_banner_counts_the_glory_brought_to_the_fight(monkeypatch):
    from builder.search import bosses

    pool = conditions.boss_pool(bosses.of({}).name)
    minute, short = (_banner_build(monkeypatch, pool / seconds).banner_placements(["War Banner"])[0][0]
                     for seconds in (60.0, 10.0))
    unread = _banner_build(monkeypatch, 0.0).banner_placements(["War Banner"])[0][0]
    assert "no fight length yet" in unread["how"] and "no fight length yet" not in short["how"]
    # the bank at the start, over few seconds (x1.3; x2.1 before U605 doubled the Glory a hit gives: the same bank beside more)
    assert short["uses"] > 1.25 * unread["uses"]
    # (over a minute the worst boss's time off the field, 45 s, drains a little more than the bank at the start gave)
    assert 0.8 * unread["uses"] < minute["uses"] < unread["uses"] and "off-field gaps" in minute["how"]


# --- U353: Maim and its like from your other skills' hits

MAIM = "Attacks have 25% chance to Maim on Hit"
OTHER = {"name": "Shield Charge", "index": 2, "hits": 0.5, "crits": 0.1, "kinds": ["Attack", "Melee"]}
SPELL = {"name": "Bone Cage", "index": 3, "hits": 0.5, "crits": 0.1, "kinds": ["Spell"]}
MAIN = {"_main_types": {"Attack", "Melee"}, "Speed": 1.0, "HitChance": 100.0, "CritChance": 5.0}


def _up(line, stats, var="conditionEnemyMaimed"):
    got = conditions.debuff_uptime(var)([line], stats)
    return (got[2] if len(got) > 2 else float(got[0])), got[1]


def test_your_other_attacks_maim_too():
    alone, _ = _up(MAIM, MAIN)
    both, how = _up(MAIM, {**MAIN, "_own_side_hits": [OTHER]})
    side, _ = conditions.side_debuff(MAIM, "conditionEnemyMaimed", [MAIM], {"_own_side_hits": [OTHER]})
    assert side == pytest.approx(1 - 0.75 ** (0.5 * conditions.DEBUFF_DURATIONS.get("conditionEnemyMaimed", conditions.DEBUFF_DURATION)))
    assert both == pytest.approx(1 - (1 - alone) * (1 - side)) and "Shield Charge" in how


def test_a_spell_main_skill_no_longer_hides_an_attack_beside_it():
    caster = {"_main_types": {"Spell"}, "Speed": 1.0, "HitChance": 100.0}
    assert _up(MAIM, caster) == (0.0, "")
    assert _up(MAIM, {**caster, "_own_side_hits": [OTHER]})[0] > 0.2
    assert _up(MAIM, {**caster, "_own_side_hits": [SPELL]}) == (0.0, "")  # a Spell isn't an Attack


def test_a_line_that_names_no_kind_takes_the_other_attacks_alone():
    """It may be a weapon's own line, which a Spell doesn't roll."""
    line = "20% chance to Maim on Hit"
    read = lambda rows: conditions.side_debuff(line, "conditionEnemyMaimed", [line], {"_own_side_hits": rows})
    assert read([SPELL]) is None and read([OTHER])[0] == read([OTHER, SPELL])[0] > 0


def test_critical_hits_are_counted_for_a_critical_line():
    line = "Intimidate Enemies for 4 seconds on Critical Hit"
    up, how = conditions.side_debuff(line, "conditionEnemyIntimidated", [line], {"_own_side_hits": [OTHER]})
    assert up == pytest.approx(0.1 * 4.0) and "crits/s" in how


@pytest.mark.parametrize("line", [
    "Supported Attacks have 25% chance to Maim on Hit",
    "25% chance to Maim Enemies on Block",
    "25% chance to Maim Enemies on Kill",
    "Attacks have 25% chance to Maim on Hit against Rare Enemies",
    "Minions have 25% chance to Maim on Hit with Attacks",
    "Boosted Skills Maim Enemies on Hit",
])
def test_lines_that_other_skills_do_not_roll(line):
    assert conditions.side_debuff(line, "conditionEnemyMaimed", [line], {"_own_side_hits": [OTHER]}) is None


def test_nothing_changes_without_another_skill():
    assert _up(MAIM, {**MAIN, "_own_side_hits": []}) == _up(MAIM, MAIN)


# --- U354: what holds at once inside an Open Weakness

def test_the_parts_inside_an_open_weakness_multiply():
    share, more, inherent, ratio = 0.35, 0.5, 0.2, 0.9
    joint = conditions.weakness_joint(share, ratio, more, inherent)
    fight = share * (1 + more) * (1 + inherent) + (1 - share) * ratio  # the DPS over the fight's time, 1 = inside without the two
    parts = (share + (1 - share) * ratio) * (1 + share * more) * (1 + share * inherent)
    assert joint == pytest.approx(fight / parts) and joint > 1
    assert conditions.weakness_joint(share, 1.0, 0.0, inherent) == pytest.approx(1.0)  # the 20% alone: as it was
    assert conditions.weakness_joint(0.0, ratio, more, inherent) == pytest.approx(1.0)
    assert conditions.weakness_joint(1.0, ratio, more, inherent) == pytest.approx(1.0)


def test_the_20_percent_line_carries_the_joint_value():
    alone = missing3.open_weakness_damage(0.35, "how")[0][0]["value"]
    joint = missing3.open_weakness_damage(0.35, "how", 1.02)
    assert (1 + joint[0][0]["value"] / 100) == pytest.approx((1 + alone / 100) * 1.02, abs=2e-4)
    assert "at the same time" in str(joint[1])
    assert missing3.open_weakness_damage(0.35, "how", 1.0) == missing3.open_weakness_damage(0.35, "how")
    assert missing3.open_weakness_damage(0.0, "how", 1.5) == ([], [])


def test_the_probe_keeps_the_joint_value_beside_the_share():
    line = "50% more damage against enemies with an Open Weakness"

    def call(what, vars=None, **_):
        if what == "getConfig":
            return {"input": {}}
        return {"stats": {"FullDPS": 1000.0 if vars and all(vars.values()) else 900.0}}

    me = SimpleNamespace(build=SimpleNamespace(call=call))
    share, _ = Conditions._open_weakness(me, [line], inherent=0.2)  # (the boxes move 10%: the 50% is a stand-in's)
    assert me.build.open_weakness_joint == pytest.approx(conditions.weakness_joint(share, 0.9, 0.5, 0.2))
    assert me.build.open_weakness_joint > 1
    Conditions._open_weakness(me, [], inherent=0.0)
    assert me.build.open_weakness_joint == pytest.approx(1.0)


# --- U339: The Hallowed Monarch's Modifiers go to each Linked minion, whoever the main skill is

def test_the_monarch_counts_for_a_linked_squire_beside_any_main_skill():
    from builder.search import models

    line = ["On Killing a Rare monster, a random Linked Minion gains its Modifiers for 60 seconds"]
    old, _ = models.hallowed_monarch_model(line, True, 0.05, 1, "test")
    alone, notes = models.hallowed_monarch_model(line, True, 0.05, 0, "test", copies={("Summon Squire", 3): (1, 1.0)})
    assert [(m["name"], m["value"]) for m in alone] == [(m["name"], m["value"]) for m in old]
    assert all(m["skill"] == "Summon Squire" and m["group"] == 3 and m["minion"] for m in alone)
    assert "Summon Squire" in notes[0]["basis"]
    both, _ = models.hallowed_monarch_model(line, True, 0.05, 4, "test", copies={("Skeletal Arsonist", 1): (1, 4.0), ("Summon Squire", 3): (1, 1.0)})
    of = lambda name: [m["value"] for m in both if m["skill"] == name]
    assert of("Skeletal Arsonist") == pytest.approx([v / 4 for v in of("Summon Squire")], rel=0.02, abs=0.02)
    assert models.hallowed_monarch_model(line, True, 0.05, 0, "test", copies={})[0] == []
