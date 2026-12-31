"""(OLD1, U402) What a copy's Spell needs: a Corpse, full Glory, damage. Align Fate's visages and Idle Hands' Puppets cast only
"damaging ... Spells you could cast"."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import missing6 as m6
from builder.search import missing10, models

TYPES = {"Spark": ["Spell", "Damage"], "Decompose": ["Spell", "Damage", "DamageOverTime"], "Detonate Dead": ["Spell", "Damage"],
         "Despair": ["Spell", "AppliesCurse"], "Skyfall": ["Spell", "Damage", "HasUsageCondition"], "Arc": ["Spell", "Damage"]}
LEVEL = {models.ALIGN_INTERVAL_STAT: 10_000, models.ALIGN_PER_SPELL_STAT: 25, models.ALIGN_MORE_STAT: 30}
ADDS = {models.ADD_KILLS_STAT: 0.06}  # (0.06 adds killed a second, each a Corpse)


def build(*names, pressed=(), glory=0.0):
    """(search, build, found): each Spell in a group of its own, `pressed` ones in Full DPS; the first is the main skill."""
    found = [models.Skill(n, group=i + 1, spell=True, corpses=n in ("Decompose", "Detonate Dead"), cast_time=1.0) for i, n in enumerate(names)]
    found.append(models.Skill(models.ALIGN_FATE, group=20, spell=True, cooldown_recovery=1.0))
    groups = [{"index": s.group, "enabled": True, "fullDPS": s.name in pressed, "gems": [{"name": s.name}]} for s in found]

    def call(what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": models.ALIGN_FATE, "levelStats": LEVEL}]}
        return {"sets": [{"label": None, "AverageDamage": 1000.0}]}
    made = SimpleNamespace(ctx=SimpleNamespace(skill_types=lambda n: TYPES.get(n, []), gems={k: {"skillTypes": v} for k, v in TYPES.items()}),
                           call=call, groups=lambda: groups)
    return SimpleNamespace(skill_spot=lambda group, name: (1, 1), glory_caps=lambda: {"Skyfall": (glory, "told")}), made, found


def shares(*names, stats=None, spent=None, **kw):
    search, made, found = build(*names, **kw)
    valid, level, hits, recovery = m6.copies_cast(search, made, found[0], found, models.ALIGN_FATE)
    return valid, hits, m6.copies_share(search, made, found[0], found, models.ALIGN_FATE, valid, level, recovery, stats or {}, spent)


def test_a_curse_is_no_spell_a_copy_casts():
    assert shares("Spark", "Despair", "Arc")[0] == ["Arc", "Spark"]


def test_a_corpse_spell_is_cast_with_a_corpse_or_not_at_all():
    valid, hits, told = shares("Spark", "Decompose")
    assert valid == ["Decompose", "Spark"] and told["Decompose"][0] == 0.0 and "Spark" not in told  # (a lone boss)
    each = 1.5 / 10 / 2
    told = shares("Spark", "Decompose", stats=ADDS)[2]
    assert told["Decompose"][0] == pytest.approx(0.06 / each)  # (0.06 Corpses for 0.075 turns a second)
    assert shares("Spark", "Decompose", stats={models.ADD_KILLS_STAT: 5.0})[2]["Decompose"][0] == 1.0
    # pressed in Full DPS too: your own casts have them (corpse_model counts them there)
    assert shares("Spark", "Decompose", stats=ADDS, pressed=("Decompose",))[2]["Decompose"][0] == 0.0
    # two of them, one pressed: an even split, the other half is left
    told = shares("Spark", "Decompose", "Detonate Dead", stats=ADDS, pressed=("Decompose",))[2]
    assert told["Detonate Dead"][0] == pytest.approx(0.03 / 2 / (1.75 / 10 / 3))


def test_your_main_skill_takes_its_corpses_first():
    assert shares("Decompose", "Spark", stats={**ADDS, "Speed": 0.8})[2]["Decompose"][0] == 0.0
    each = 1.5 / 10 / 2
    told = shares("Decompose", "Spark", stats={models.ADD_KILLS_STAT: 1.05, "Speed": 0.8})[2]
    assert told["Decompose"][0] == pytest.approx(0.05 / each)  # (its base cast a second: 1.05 - 1)


def test_the_second_owners_copies_get_what_is_left():
    spent: dict = {}
    first = shares("Spark", "Decompose", stats=ADDS, spent=spent)[2]["Decompose"][0]
    assert first > 0 and shares("Spark", "Decompose", stats=ADDS, spent=spent)[2]["Decompose"][0] == pytest.approx(0.0)


def test_skyfall_waits_for_its_glory():
    each = 1.5 / 10 / 2
    assert shares("Spark", "Skyfall", glory=0.02)[2]["Skyfall"][0] == pytest.approx(0.02 / each)
    assert shares("Spark", "Skyfall", glory=0.02, pressed=("Skyfall",))[2]["Skyfall"][0] == 0.0
    assert shares("Skyfall", "Spark", glory=0.02)[2]["Skyfall"][0] == 0.0


def test_the_models_count_the_shares():
    spark = models.Skill("Spark", 1, spell=True)
    hits, short = {"Decompose": 1000.0}, {"Decompose": (0.25, "a Corpse")}
    whole = models.align_fate_model(spark, ["Decompose", "Spark"], LEVEL, 2.0, hits=hits)[0]
    mods, (note,) = models.align_fate_model(spark, ["Decompose", "Spark"], LEVEL, 2.0, hits=hits, shares=short)
    assert models.added_total(mods) == pytest.approx(models.added_total(whole) / 4) and "a Corpse" in note["basis"]
    assert [m["value"] for m in mods[:2]] == [m["value"] for m in whole[:2]]  # (Spark's own turns stay)
    none, (note,) = models.align_fate_model(spark, ["Decompose", "Spark"], LEVEL, 2.0, hits=hits, shares={"Decompose": (0.0, "no Corpse")})
    assert models.added_total(none) == 0 and "Decompose: 0 (no Corpse)" in note["basis"]
    whole = m6.idle_hands(spark, ["Decompose", "Spark"], {}, 2.0, hits)[0]
    mods, (note,) = m6.idle_hands(spark, ["Decompose", "Spark"], {}, 2.0, hits, shares={"Decompose": (0.0, "no Corpse")})
    assert models.added_total(mods) == 0 < models.added_total(whole) and mods[0]["value"] == whole[0]["value"]
    assert 0 < mods[-1]["scale"] < whole[-1]["scale"] and "no Corpse" in note["basis"]  # (one Spell fewer speeds you up)
    # the main skill itself: no Corpse, no free cast and no Empower
    dead = models.align_fate_model(models.Skill("Decompose", 1, spell=True), ["Decompose"], LEVEL, 1.0, shares={"Decompose": (0.0, "x")})[0]
    assert [m["value"] for m in dead] == [0, 0]


def test_a_copys_cloud_needs_the_corpse_too():
    search, made, found = build("Spark", "Decompose")
    made.call = lambda what, **kw: {"sets": [{"label": None, "TotalDot": 500.0, "Duration": 4.0}]} if what == "setRates" else {"skills": []}
    made.objective = None

    def dots(short):
        mods, notes = missing10.copies_dots(search, made, found[0], found, models.ALIGN_FATE, ["Decompose", "Spark"], LEVEL, 1.0, shares=short)
        return sum(m["value"] for m in mods), notes[0]["basis"]
    whole, _ = dots(None)
    quarter, _ = dots({"Decompose": (0.25, "a Corpse")})
    none, said = dots({"Decompose": (0.0, "no Corpse")})
    assert whole > 0 and quarter == pytest.approx(whole / 4, rel=0.02) and none == 0 and "no Corpse" in said


def test_the_switch(monkeypatch):
    monkeypatch.setattr(m6, "COPIES_NEEDS", False)
    valid, _, told = shares("Spark", "Decompose", "Despair")
    assert valid == ["Decompose", "Despair", "Spark"] and told == {}
