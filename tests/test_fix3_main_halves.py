"""U406 / U407 / U408 (AUD1): a gem's hidden half, set off by something else you do, as the build's scored (main) skill: its own rule's
rate holds there too. (Black Powder Blitz as the main skill: U381, tests/test_mechr64_follow_ups.py.)"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, follow_ups, models, r10_gemr1


class Build:
    """A stand-in bridge with the real cut tally's needs: groups, a main group, Full DPS entries and the main's TotalDPS."""

    def __init__(self, groups, entries, rates=None, total=0.0, raw=()):
        self._groups, self.entries, self.rates, self.total, self.raw = groups, entries, rates or {}, total, list(raw)
        main = self.main_group()
        self.objective = SimpleNamespace(press_scales={}, entry_scales={}, full=True,
                                         main_entry=main["skills"][main.get("mainActiveSkill", 1) - 1]["name"])
        self.ctx = SimpleNamespace(gems={}, all_gems={}, request=None)

    def groups(self):
        return self._groups

    def main_group(self):
        return next(g for g in self._groups if g.get("main"))

    def call(self, what, **kw):
        if what == "useRates":
            return {"rates": [dict(self.rates[(i, a)], index=i) for i, a in zip(kw["indices"], kw["actives"])]}
        if what == "activeSkills":
            return {"skills": self.raw}
        if what == "stats":
            return {"SkillDPS": self.entries, "TotalDPS": self.total}
        raise KeyError(what)


def _rate(mods, name):
    """The trigger rate the mods give `name` in the main group; the whole cut of a rate of 0 must be there too."""
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate" and m["skill"] == name and m["group"] == 1)
    cut = [m["value"] for m in mods if m.get("name") == "DPS" and m["skill"] == name]
    assert cut == ([] if rate > 0 else [-100])
    return rate


def _me(build):
    me = SimpleNamespace(build=build)
    me.cut_entries = lambda cuts, side=False: assumptions.Assumptions.cut_entries(me, cuts, side)
    return me


WAVE = {"skills": [{"name": "Arcane Parry", "id": "ArcaneParryPlayer"}, {"name": "Arcane Wave", "id": r10_gemr1.ARCANE_WAVE_ID}],
        "fullDPS": True, "mainActiveSkill": 2}
STRIKE = {"skills": [{"name": "Boneshatter", "id": "BoneshatterPlayer"}], "fullDPS": True, "mainActiveSkill": 1}


def _wave(monkeypatch, main_is_wave: bool, parries: float):
    groups = ([{**WAVE, "index": 1, "main": True}, {**STRIKE, "index": 2}] if main_is_wave
              else [{**WAVE, "index": 1}, {**STRIKE, "index": 2, "main": True}])
    build = Build(groups, [{"name": "Arcane Wave", "dps": 1000.0}, {"name": "Boneshatter", "dps": 500.0}],
                  {(1, 2): {"speed": 1.5, "duration": 4.0, "TotalDPS": 1000.0}}, total=1000.0 if main_is_wave else 500.0)
    asked = []
    monkeypatch.setattr(r10_gemr1, "arcane_parry_source", lambda found, stats: True)
    monkeypatch.setattr(models, "parry_plan",
                        lambda found, stats, *a: asked.append(stats) or SimpleNamespace(parries=parries, how="the plan"))
    mods, _ = assumptions.Assumptions.arcane_wave(_me(build), [], SimpleNamespace(attack=True), {}, False, (), (), 0.0, 1.0)
    return mods, build.objective.entry_scales, asked[0]


def test_the_arcane_wave_comes_with_your_parries_as_the_main_skill_too(monkeypatch):
    """An OVERCOUNT: with the wave as the main skill the cut was lost, so Path of Building's 1.5 waves a second stayed."""
    waves = r10_gemr1.arcane_wave_rate(0.2, 1.0)[0]
    assert 0 < waves <= 0.25
    for parries, rate in ((0.0, 0.0), (0.2, waves)):
        mods, scales, asked = _wave(monkeypatch, True, parries)
        assert _rate(mods, "Arcane Wave") == pytest.approx(rate) and scales == {}
        assert asked[models.BARRIER_PARRY_KEY]  # (you play for the waves: the plan is asked to parry)
        mods, scales, asked = _wave(monkeypatch, False, parries)
        assert scales["Arcane Wave"] == pytest.approx(rate / 1.5) and not any(m.get("key") for m in mods) and not asked


def test_the_wave_as_the_main_skill_has_the_parries_of_a_player_who_wants_them():
    """A Spell main gains nothing from Parried, so the plan didn't parry at all: with the wave as the main that would always be 0."""
    parry, wave = models.Skill("Parry", 2, attack=True), models.Skill("Arcane Wave", 1, spell=True)
    stats = {"Speed": 1.5, "HitChance": 100.0}
    assert models.parry_plan([parry, wave], stats, False).parries == 0
    plan = models.parry_plan([parry, wave], {**stats, models.BARRIER_PARRY_KEY: "its Arcane Waves"}, False)
    assert plan.parries == pytest.approx(1 / models.PARRY_EVERY) and plan.how.startswith("for its Arcane Waves: ")
    assert "Barrier" not in plan.how


def test_switched_off_the_main_wave_stays_whole(monkeypatch):
    monkeypatch.setattr(follow_ups, "MAIN_HALF", False)
    mods, scales, _ = _wave(monkeypatch, True, 0.0)
    assert not any(m.get("key") for m in mods) and scales["Arcane Wave"] == pytest.approx(1.0)


FIRE = {"skills": [{"name": r10_gemr1.SPIRITS_OF_SOLERAI, "id": "SpiritsOfSoleraiPlayer"},
                   {"name": r10_gemr1.SPIRITFIRE, "id": r10_gemr1.SPIRITFIRE_ID}], "fullDPS": True, "mainActiveSkill": 2}


@pytest.mark.parametrize("main_is_it", [True, False])
@pytest.mark.parametrize("casts, kept", [(0.0, 0.0), (0.05, 0.6), (2.0, 1.0)])
def test_spiritfire_needs_your_fire_spells_as_the_main_skill_too(monkeypatch, main_is_it, casts, kept):
    from builder.preview import buried

    groups = ([{**FIRE, "index": 1, "main": True}] if main_is_it else [{**FIRE, "index": 1}, {**STRIKE, "index": 2, "main": True}])
    build = Build(groups, [{"name": r10_gemr1.SPIRITFIRE, "dps": 300.0}], total=300.0 if main_is_it else 0.0)
    build.ctx.gems = {"Fireball": {"skillTypes": ["Spell", "Fire", "Projectile", "Damage"]}}
    monkeypatch.setattr(buried, "_uses", lambda b, m, s, name: (casts, "its rate", 0))
    fireball = models.Skill("Fireball", 1, spell=True)
    mods, _ = assumptions.Assumptions.spirits_of_solerai(_me(build), [fireball], fireball, {})
    if main_is_it:  # (its Ignites follow: Path of Building takes them by the same factor)
        assert [(m["value"], m["group"]) for m in mods] == ([] if kept == 1 else [(pytest.approx((kept - 1) * 100), 1)])
        assert build.objective.entry_scales == {}
    else:
        assert mods == [] and build.objective.entry_scales.get(r10_gemr1.SPIRITFIRE, 1.0) == pytest.approx(kept)


FLAME = {"skills": [{"name": "Spirits of Ngamahu", "id": "x"}, {"name": follow_ups.FLAME, "id": follow_ups.FLAME_ID}],
         "fullDPS": True, "mainActiveSkill": 2}


@pytest.mark.parametrize("main_is_it", [True, False])
def test_the_ancestral_flame_needs_your_boosted_hits_as_the_main_skill_too(main_is_it):
    groups = ([{**FLAME, "index": 1, "main": True}] if main_is_it else [{**FLAME, "index": 1}, {**STRIKE, "index": 2, "main": True}])
    build = Build(groups, [{"name": follow_ups.FLAME, "dps": 100.0}], total=100.0 if main_is_it else 0.0)
    build.fire_infusion_boost = (1.0, "stub", "")  # (its own flames aren't Fire Spells you cast, Boosted by an Infusion)
    main = models.Skill(follow_ups.FLAME if main_is_it else "Boneshatter", 1, spell=main_is_it)
    build.ctx.gems = {follow_ups.FLAME: {"skillTypes": ["Spell", "Fire", "Damage"]}, "Boneshatter": {"skillTypes": ["Attack"]}}
    mods: list[dict] = []
    notes = follow_ups.ngamahu_flame(_me(build), main, {"Speed": 1.0}, [], mods)
    if main_is_it:
        assert [m["value"] for m in mods] == [-100] and notes[0]["value"].startswith("x0.00")
    else:
        assert mods == [] and build.objective.entry_scales[follow_ups.FLAME] == pytest.approx(0.0)
        assert notes[0]["value"].startswith("0.0 DPS")


TIPPED = {"skills": [{"name": models.ICE_TIPPED, "id": "IceTippedArrowsPlayer"},
                     {"name": models.ICE_TIPPED_FRAGMENT, "id": models.ICE_TIPPED_FRAGMENT_ID}],
          "gems": [{"name": models.ICE_TIPPED}], "fullDPS": True, "mainActiveSkill": 2, "index": 1, "main": True}
BOW = {"index": 2, "gems": [{"name": "Bow Shot"}], "skills": [{"name": "Bow Shot", "id": "MeleeBowPlayer"}], "mainActiveSkill": 1}


def _tipped(groups, disabled=False, **bow):
    ita = {"name": models.ICE_TIPPED, "group": 1, "disabled": disabled, "cooldown": 12.0, "cooldownRecovery": 1.0, "castTime": 0.7,
           "levelStats": {models.ICE_TIPPED_EMPOWERS: 4, models.ICE_TIPPED_CONVERT: 100}}
    build = Build(groups, [{"name": models.ICE_TIPPED_FRAGMENT, "dps": 600.0}],
                  {(1, 2): {"speed": 1.2, "TotalDPS": 600.0, "triggered": True}, (1, 1): {"speed": 0.08, "TotalDPS": 0.0},
                   (2, 1): {"speed": 1.5, "HitChance": 100.0, **bow}}, total=600.0, raw=[ita])
    build.ctx.gems = {"Bow Shot": {"skillTypes": ["Attack", "Projectile"], "weaponTypes": ["Bow"]},
                      "Boneshatter": {"skillTypes": ["Attack", "Melee"], "weaponTypes": ["One Handed Mace"]}}
    added, mods, notes = assumptions.ice_tipped(build, models.Skill(models.ICE_TIPPED_FRAGMENT, 1, attack=True))
    assert added == 0 and "entry_cut" not in notes[0]
    return build, _rate(mods, models.ICE_TIPPED_FRAGMENT), notes[0]


def test_ice_tipped_arrows_as_the_main_skill_bursts_only_at_the_attacks_it_empowers():
    """An OVERCOUNT: Path of Building throws the Ice Fragments 1.2 times a second, no Bow Attack asked."""
    build, rate, note = _tipped([TIPPED, BOW])
    assert rate == pytest.approx(4 / 12, abs=1e-3) and "Bow Shot" in note["play"] and "166.7 DPS" in note["value"]
    assert build.ice_tipped_hits == (pytest.approx(4 / 12), 1)
    assert _tipped([TIPPED, BOW], HitChance=50.0)[1] == pytest.approx(2 / 12, abs=1e-3)  # (a burst needs a Hit)
    assert _tipped([TIPPED, BOW], speed=0.2)[1] == pytest.approx(4 / 20.7, abs=1e-3)  # (four slow attacks: longer than its cooldown)


@pytest.mark.parametrize("groups, disabled", [([TIPPED], False), ([TIPPED, {**BOW, "enabled": False}], False), ([TIPPED, BOW], True),
                                              ([TIPPED, {**BOW, "skills": [{"name": "Boneshatter", "id": "BoneshatterPlayer"}]}], False)])
def test_ice_tipped_arrows_with_nothing_to_empower_throw_none(groups, disabled):
    _, rate, note = _tipped(groups, disabled)
    assert rate == 0 and note["value"] == "0 DPS"


SNOW = {"index": 1, "main": True, "fullDPS": True, "mainActiveSkill": 2, "skills": [
    {"name": "Tempest of the Snowy Peaks", "id": "MutewindTempestPlayer"}, {"name": "Ice Burst", "id": "MutewindTempestSnowballPlayer"}]}
SLAM = {"index": 2, "skills": [{"name": "Boneshatter", "id": "BoneshatterPlayer"}]}
LESSON = "Tempest of the Snowy Peaks"


def _thrown(monkeypatch, groups, swap=None, held="Two Hand Mace"):
    from builder.preview import master_at_arms as maa

    build = Build(groups, [{"name": "Ice Burst", "dps": 8000.0}], {(2, 1): {"speed": 2.0}, (3, 1): {"speed": 1.0}}, total=8000.0)
    build.virtual_ascendancy = maa.ASCENDANCY
    build.equipped = {"Weapon 1": SimpleNamespace(type=held), **({"Weapon 1 Swap": swap} if swap else {})}
    build.maa_alloc = {**maa.default_allocation(), "tradition": None, "lessons": LESSON, "fan": []}
    build.ctx.gems = {"Boneshatter": {"tags": ["Slam", "Melee"], "skillTypes": ["Attack", "Melee", "Slam"]},
                      "Spear Stab": {"tags": ["Strike"], "skillTypes": ["Attack", "Melee"]}}
    monkeypatch.setattr(maa, "granted_weapon_hit", lambda *a, **k: (100.0, "stub"))
    monkeypatch.setattr(maa, "weapon_base_rate", lambda b: 1.5)
    main = models.Skill("Ice Burst", 1, attack=True)
    mods, notes, _ = maa.maa_model(build, main, {"Speed": 1.74, "AverageHit": 4000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 1.0})
    return mods, {n["label"].split("*")[0]: n for n in notes}


def test_ice_burst_as_the_main_skill_comes_with_your_slams(monkeypatch):
    """An OVERCOUNT: Path of Building rates the thrown Tempest's Ice Burst as an attack of yours, 1.74 times a second."""
    from builder.preview import master_at_arms as maa

    mods, notes = _thrown(monkeypatch, [SNOW, SLAM])
    throws = maa.lesson_throws(LESSON, [], {"slam", "melee"}, 2.0, 1.5)
    want = dict(maa.thrown_parts(LESSON, [], {"slam"}, 2.0 - throws, 1.5)[0])["Ice Burst"]
    assert 0 < want <= 5 / 6 + 1e-9 and _rate(mods, "Ice Burst") == pytest.approx(want, abs=1e-3)
    assert "Boneshatter" in notes["Ice Burst: only at what sets it off"]["play"]


def test_ice_burst_with_nothing_to_set_it_off_deals_nothing(monkeypatch):
    stab = {"index": 3, "skills": [{"name": "Spear Stab", "id": "MeleeSpearPlayer"}]}
    for groups in ([SNOW], [SNOW, stab], [SNOW, {**SLAM, "enabled": False}]):
        mods, notes = _thrown(monkeypatch, groups)
        assert _rate(mods, "Ice Burst") == 0 and "none" in notes["Ice Burst: only at what sets it off"]["play"]
    mods, _ = _thrown(monkeypatch, [SNOW, SLAM], held="Bow")  # (no Melee Martial Weapon: no throw)
    assert _rate(mods, "Ice Burst") == 0


def test_a_thrown_weapon_asks_for_a_second_one(monkeypatch):
    label = f"{LESSON}: you need a second weapon"
    assert label in _thrown(monkeypatch, [SNOW, SLAM])[1]
    assert label not in _thrown(monkeypatch, [SNOW, SLAM], swap=SimpleNamespace(type="Two Hand Mace"))[1]
