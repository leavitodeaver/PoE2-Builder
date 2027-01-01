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


def _silent(mods, name, group):
    return ([m["value"] for m in mods if m.get("key") == "triggerRate" and m["skill"] == name and m["group"] == group],
            [m["value"] for m in mods if m.get("name") == "DPS" and m["skill"] == name and m["group"] == group])


@pytest.mark.parametrize("groups, at", [([{**SNOW, "mainActiveSkill": 1}, SLAM], 1),  # (the throw itself is the main skill: build 6.5)
                                        ([{**SNOW, "main": False}, {**SLAM, "main": True, "fullDPS": True}], 1)])
def test_ice_burst_beside_another_main_skill_loses_path_of_buildings_own_entry(monkeypatch, groups, at):
    """An OVERCOUNT: 6,890 of build 6.5's 6,928 DPS were the hidden half's own entry beside the throw's 38 (POE2T40307)."""
    from builder.preview import master_at_arms as maa

    build = Build(groups, [{"name": "Ice Burst", "dps": 6890.0}], total=38.0)
    mods, names = follow_ups.beside(build, maa.THROWN_HALVES)
    assert names == ["Ice Burst"] and _silent(mods, "Ice Burst", at) == ([0.0], [-100])
    assert "taken out" == follow_ups.beside_note(names)[0]["value"]
    monkeypatch.setattr(follow_ups, "MAIN_HALF", False)
    assert follow_ups.beside(build, maa.THROWN_HALVES) == ([], [])


def test_the_scored_half_and_a_group_out_of_full_dps_are_left(monkeypatch):
    from builder.preview import knight, master_at_arms as maa

    for groups in ([SNOW, SLAM], [{**SNOW, "main": False, "fullDPS": False}, {**SLAM, "main": True}],
                   [{**SNOW, "main": False, "enabled": False}, {**SLAM, "main": True}]):
        assert follow_ups.beside(Build(groups, []), maa.THROWN_HALVES) == ([], [])
    assert follow_ups.beside_note([]) == []
    same = {"index": 1, "main": True, "fullDPS": True, "mainActiveSkill": 2, "skills": [  # (a Standard and what it makes share one name)
        {"name": "Kalguuran Standard", "id": "Maker"}, {"name": "Kalguuran Standard", "id": "CulturalBannerKalguurRunePlayer"}]}
    assert follow_ups.beside(Build([same], []), knight.STANDARD_HALVES) == ([], [])
    mods, names = follow_ups.beside(Build([{**same, "main": False}, {**SLAM, "main": True}], []), knight.STANDARD_HALVES)
    assert names == ["Kalguuran Standard"] and _silent(mods, "Kalguuran Standard", 1) == ([0.0], [-100])


def test_a_thrown_weapon_asks_for_a_second_one(monkeypatch):
    label = f"{LESSON}: you need a second weapon"
    assert label in _thrown(monkeypatch, [SNOW, SLAM])[1]
    assert label not in _thrown(monkeypatch, [SNOW, SLAM], swap=SimpleNamespace(type="Two Hand Mace"))[1]


# (U409) a Knight's Standard: what its Banner makes, as the main skill ------------------------------------------------------------------

def _standard(monkeypatch, skill_id, sources, cries=0.0):
    """standard_model for the hidden half `skill_id` as the main skill, its placements `sources`: (mods, the row, the added DPS)."""
    from builder.preview import knight, master_at_arms as maa
    from builder.search import missing10

    standard = knight.STANDARD_HALVES[skill_id]
    group = {"index": 1, "main": True, "mainActiveSkill": 2, "skills": [{"name": standard, "id": "Maker"}, {"name": "Made", "id": skill_id}]}
    build = Build([group], [])
    main = models.Skill("Made", 1, attack=True, skill_id=skill_id)
    assert knight.standard_half(build, main) == standard
    monkeypatch.setattr(knight, "STANDARD_SPREAD", False)  # (the rates; where the objects lie: test_fix5_standards)
    monkeypatch.setattr(knight, "standard_sources", lambda *a: (sources, ["stub"]))
    monkeypatch.setattr(knight, "_recovery", lambda b: (1.0, "stub"))
    monkeypatch.setattr(knight, "knight_level", lambda b: 15)
    monkeypatch.setattr(maa, "granted_weapon_hit", lambda *a, **k: (100.0, "stub"))
    monkeypatch.setattr(knight, "flat_attack_hit", lambda *a, **k: (100.0, "stub"))
    monkeypatch.setattr(missing10, "runemark_allies", lambda b, rate: ([], "none"))
    monkeypatch.setattr(assumptions, "warcries_used_recently", lambda b: (cries * 4, "stub", None))
    mods, notes, added = knight.standard_model(build, "Made", standard, {"Bannerlord"}, {}, {}, main)
    return mods, notes[-1], added


BANNER = [{"name": "War Banner", "uses": 0.1, "stands": 10.0, "charging": 0.0, "window": 10.0, "stay": 1.0}]
RUNE, STONE, WIND = "CulturalBannerKalguurRunePlayer", "CulturalBannerKaruiStonePlayer", "CulturalBannerMarakethWhirlwindPlayer"


def test_a_standards_half_as_the_main_skill_goes_at_the_banners_rate(monkeypatch):
    """An OVERCOUNT of about x9: PoB rates a Runemark at the weapon's speed, and our own count came on top."""
    from builder.preview import knight

    made, every, _ = knight.STANDARD_RATES["Kalguuran Standard"]
    mods, row, added = _standard(monkeypatch, RUNE, BANNER)
    assert added == 0 and _rate(mods, "Made") == pytest.approx(0.1 * (made + 10 / every), abs=1e-3)
    assert "isn't added" in row["basis"] and row["value"] != "0 DPS"


def test_a_standard_without_a_banner_deals_nothing(monkeypatch):
    for skill in (RUNE, STONE, WIND):
        mods, row, added = _standard(monkeypatch, skill, [], cries=0.2)
        assert added == 0 and _rate(mods, "Made") == 0 and "Nothing in the build sets it off" in row["basis"]


def test_earthen_protrusions_need_a_warcry(monkeypatch):
    assert _rate(_standard(monkeypatch, STONE, BANNER, cries=0.0)[0], "Made") == 0
    assert _rate(_standard(monkeypatch, STONE, BANNER, cries=0.2)[0], "Made") > 0


def test_whirlwinds_as_the_main_skill_keep_their_stages(monkeypatch):
    """PoB's Whirlwind is one at stage 1; those that reach 3 stages deal x4."""
    from builder.preview import knight

    mods, _, _ = _standard(monkeypatch, WIND, BANNER)
    made, every, _ = knight.STANDARD_RATES["Maraketh Standard"]
    rate, full = 0.1 * (made + 10 / every), knight.maraketh_stage3_rate(BANNER, made, every, 1.0)
    assert 0 < full < rate
    more = next(m["value"] for m in mods if m.get("name") == "DPS")
    assert next(m["value"] for m in mods if m.get("key") == "triggerRate") == pytest.approx(rate, abs=1e-3)
    assert more == pytest.approx(100 * ((full * 4 + rate - full) / rate - 1), abs=0.01)


def test_a_blood_field_as_the_main_skill_burns_for_its_share(monkeypatch):
    field = "CulturalBannerVaalBloodPoolPlayer"
    mods, _, added = _standard(monkeypatch, field, BANNER)
    cut = next(m for m in mods if m.get("name") == "Damage" and m.get("type") == "MORE")
    assert added == 0 and -100 <= cut["value"] < 0 and cut["skill"] == "Made"
    assert next(m for m in _standard(monkeypatch, field, [])[0] if m.get("name") == "Damage")["value"] == -100


def test_the_switch_leaves_a_standard_as_it_was(monkeypatch):
    from builder.preview import knight

    build = Build([{"index": 1, "main": True, "mainActiveSkill": 1, "skills": [{"name": "Made", "id": RUNE}]}], [])
    main = models.Skill("Made", 1, attack=True, skill_id=RUNE)
    assert knight.standard_half(build, main) == "Kalguuran Standard"
    monkeypatch.setattr(follow_ups, "MAIN_HALF", False)
    assert knight.standard_half(build, main) is None


# (U410) Lunar Blessing's Moonbeams ------------------------------------------------------------------------------------------------------

BLESSING = {"index": 1, "main": True, "enabled": True, "fullDPS": True, "mainActiveSkill": 2, "skills": [
    {"name": "Lunar Blessing", "id": "WolfLunarBlessingPlayer"}, {"name": "Moonbeam", "id": models.MOONBEAM_ID}]}
CLAW = {"index": 2, "enabled": True, "fullDPS": True, "skills": [{"name": "Shred", "id": "WolfShredPlayer"}]}
LUNAR = [{"name": "Lunar Blessing", "group": 1, "skillId": "WolfLunarBlessingPlayer", "cooldown": 22.0, "levelStats": {}},
         {"name": "Moonbeam", "group": 1, "skillId": models.MOONBEAM_ID, "cooldown": 1.0, "cooldownRecovery": 1.0}]


class Moon(Build):
    def call(self, what, **kw):
        if what == "setRates":
            return {"sets": [{"Speed": 1.0, "TotalDPS": 865.0, "AreaOfEffectRadius": 16}]}
        if what == "stats":
            return {"MaximumRage": 30.0, "Speed": 1.0, "HitChance": 100.0}
        return super().call(what, **kw)


def _moon(monkeypatch, groups, speed=0.6):
    from builder.search import bosses

    build = Moon(groups, [], {(2, 1): {"speed": speed, "HitChance": 100.0}, (1, 2): {"speed": 1.0, "TotalDPS": 865.0}, (1, 1): {"speed": 1.0}},
                 raw=LUNAR)
    types = {"Shred": {"Attack", "Melee", "Wolf", "Shapeshift"}, "Fireball": {"Spell"}}
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: types.get(name, set()))
    monkeypatch.setattr(assumptions, "pressed_group", lambda g, gems, granted=None: bool(g.get("fullDPS")))
    monkeypatch.setattr(models, "lunar_blessing_uptime", lambda skill, stats: (0.5, "stub", ""))
    monkeypatch.setattr(bosses, "still_there", lambda *a, **k: (0.8, "stub"))
    main = build.main_group()
    skill = main["skills"][main["mainActiveSkill"] - 1]
    return assumptions.moonbeam(build, models.Skill(skill["name"], main["index"], attack=True, skill_id=skill["id"]), {})


def test_moonbeams_as_the_main_skill_fall_on_your_werewolf_hits(monkeypatch):
    added, notes = _moon(monkeypatch, [BLESSING, CLAW])
    assert added == 0 and _rate(notes[0]["mods"], "Moonbeam") == pytest.approx(0.6 * 0.5 * 0.8, abs=1e-3) and "Shred" in notes[0]["play"]
    assert _rate(_moon(monkeypatch, [BLESSING, CLAW], speed=3.0)[1][0]["mods"], "Moonbeam") == pytest.approx(0.4, abs=1e-3)  # (one a cooldown)


def test_moonbeams_without_a_werewolf_attack_are_none(monkeypatch):
    """An OVERCOUNT: 865 DPS on a build whose only other skill was a Warcry."""
    for groups in ([BLESSING], [BLESSING, {**CLAW, "skills": [{"name": "Fireball", "id": "FireballPlayer"}]}], [BLESSING, {**CLAW, "enabled": False}]):
        assert _rate(_moon(monkeypatch, groups)[1][0]["mods"], "Moonbeam") == 0


def test_a_spell_beside_lunar_blessing_takes_its_moonbeams_out(monkeypatch):
    spell = {"index": 2, "main": True, "enabled": True, "fullDPS": True, "mainActiveSkill": 1, "skills": [{"name": "Fireball", "id": "FireballPlayer"}]}
    side = {k: v for k, v in BLESSING.items() if k != "main"}
    monkeypatch.setattr(assumptions, "_child_left", lambda build, group: 1.0)
    added, notes = _moon(monkeypatch, [side, spell])
    assert added == 0 and notes[0]["entry_cut"] == {"Moonbeam": 865.0}
    monkeypatch.setattr(follow_ups, "MAIN_HALF", False)
    assert not _moon(monkeypatch, [side, spell])[1][0]["entry_cut"]


# (U411) a trap weapon's own skill -------------------------------------------------------------------------------------------------------

CONDUIT = {"index": 1, "main": True, "fullDPS": True, "mainActiveSkill": 1, "skills": [{"name": "Conduit", "id": "TrapConduitBeamPlayer"}]}
TRAP = {"index": 2, "fullDPS": True, "skills": [{"name": "Fire Trap", "id": "FireTrapPlayer"}, {"name": "Fire Trap", "id": "FireTrapThrowPlayer"}]}


def _conduit(monkeypatch, groups, base="Conduit Trap", throws=0.4, rearm=0.0):
    from builder.preview import traps

    build = Build(groups, [], {(2, 2): {"speed": throws}, (2, 1): {"speed": 9.0}},
                  raw=[{"name": "Conduit", "group": 1, "skillId": "TrapConduitBeamPlayer", "cooldown": 1.0}])
    build.equipped = {"Weapon 1": SimpleNamespace(base=base)}
    monkeypatch.setattr(assumptions, "pressed_group", lambda g, gems, granted=None: bool(g.get("fullDPS")))
    main = models.Skill("Conduit", 1, skill_id="TrapConduitBeamPlayer")
    mods, notes, added = traps.granted_model(build, main, {"HazardRearmChance": rearm})
    assert added == 0
    return _rate(mods, "Conduit"), notes[-1]


def test_conduit_as_the_main_skill_fires_when_a_trap_goes_off(monkeypatch):
    assert _conduit(monkeypatch, [CONDUIT, TRAP])[0] == pytest.approx(0.4)
    assert _conduit(monkeypatch, [CONDUIT, TRAP], rearm=100.0)[0] == pytest.approx(0.8)
    assert _conduit(monkeypatch, [CONDUIT, TRAP], throws=5.0)[0] == pytest.approx(1.0)  # (its cooldown)


def test_conduit_without_a_trap_or_its_weapon_does_nothing(monkeypatch):
    """An OVERCOUNT, the whole number: 488 DPS on a build with a staff and no Trap."""
    rate, note = _conduit(monkeypatch, [CONDUIT])
    assert rate == 0 and "no Trap skill" in note["basis"]
    rate, note = _conduit(monkeypatch, [CONDUIT, TRAP], base="Gelid Staff")
    assert rate == 0 and "Conduit Trap or Voltaic Trap" in note["play"]
    assert _conduit(monkeypatch, [{**CONDUIT, "fromItem": True}, TRAP], base="Some Unique")[0] == pytest.approx(0.4)
