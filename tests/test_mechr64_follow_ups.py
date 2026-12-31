"""MECHR64 row 6: a skill's second part, which PoB's Full DPS counts as used nonstop (follow_ups), and 1.0's Toxic Pustule."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, follow_ups, gems, models, parse8_lines


class Build:
    """A stand-in bridge: `groups` and the useRates rows {(group, place): row}."""

    def __init__(self, groups, rates, press=None, entries=()):
        self._groups, self.rates, self.entries = groups, rates, list(entries)
        self.objective = SimpleNamespace(press_scales=press or {}, entry_scales={}, full=True)
        self.ward_sustain = {}
        self.ctx = SimpleNamespace(gems={}, request=None)

    def groups(self):
        return self._groups

    def call(self, what, **kw):
        if what == "useRates":
            spots = kw.get("actives") or [1] * len(kw["indices"])
            return {"rates": [dict(self.rates[(i, a)], index=i) for i, a in zip(kw["indices"], spots)]}
        if what == "activeSkills":
            return {"skills": [{"name": s["name"], "group": g["index"], "levelStats": s.get("stats") or {}}
                               for g in self._groups for s in g["skills"]]}
        if what == "groups":
            return {"mainSocketGroup": 1, "groups": self._groups}
        if what == "stats":
            return {"SkillDPS": self.entries}
        raise KeyError(what)


MAIN = {"index": 1, "main": True, "fullDPS": True, "skills": [{"name": "Boneshatter"}]}
THROW = {"index": 2, "fullDPS": True, "skills": [{"name": "Soaring Midnight"}, {"name": "Embrace The Fall"}]}
THROW_RATES = {(1, 1): {"name": "Boneshatter", "speed": 1.0, "TotalDPS": 56.0},
               (2, 1): {"name": "Soaring Midnight", "speed": 0.25, "cooldown": 4.0, "castRate": 1.0, "TotalDPS": 35.0},
               (2, 2): {"name": "Embrace The Fall", "speed": 2 / 3, "TotalDPS": 327.0}}


def _cut(build):
    got = {}
    me = SimpleNamespace(build=build, cut_entries=lambda c, side=False: got.update(c))
    return got, assumptions.Assumptions.child_entry_cuts(me, None)


def test_nightfalls_slam_comes_once_a_throw():
    """An OVERCOUNT: PoB slams each 1.5 s; a slam needs a throw in flight, and a throw has a 4 s cooldown."""
    build = Build([MAIN, THROW], THROW_RATES, {"Soaring Midnight": 1.0})
    got, notes = _cut(build)
    assert got["Embrace The Fall"] == pytest.approx(327.0 * (1 - 0.25 * 1.5))
    assert "one Embrace The Fall a Soaring Midnight" in notes[0]["value"]
    got, _ = _cut(Build([MAIN, THROW], THROW_RATES, {"Soaring Midnight": 0.5}))  # (thrown half as often)
    assert got["Embrace The Fall"] == pytest.approx(327.0 * (1 - 0.5 * 0.25 * 1.5))
    got, _ = _cut(Build([MAIN, THROW], THROW_RATES, {"Soaring Midnight": 0.0}))  # (never thrown)
    assert got["Embrace The Fall"] == pytest.approx(327.0)


def test_as_the_main_skill_the_slam_is_held_too_and_never_calculated():
    main = {**THROW, "index": 1, "main": True}
    rates = {(1, a): r for (_i, a), r in THROW_RATES.items() if _i == 2}
    got, _ = _cut(Build([main], rates))
    assert got["Embrace The Fall"] == pytest.approx(327.0 * (1 - 0.25 * 1.5))
    sets = {"skills": [{"name": n["name"], "statSets": [n["name"]]} for n in THROW["skills"]], "mainActiveSkill": 1}
    me = SimpleNamespace(assumptions=SimpleNamespace(active=[]))
    assert gems.Gems.never_sets(me, sets) == {(2, "Embrace The Fall")}


def test_a_press_takes_the_throws_and_the_slams_time():
    rows = [dict(THROW_RATES[(1, 1)], index=1), dict(THROW_RATES[(2, 1)], index=2)]
    follow_ups.mark_rows(Build([MAIN, THROW], THROW_RATES), rows, 1)
    assert models.press_action(rows[1]) == pytest.approx(1.0 + 1.5)
    assert models.press_use_rate(rows[1])[0] == pytest.approx(0.25) and models.FOLLOW_WAIT not in rows[1]
    assert models.press_action(rows[0]) == 1.0  # (the main's row is left alone)


SIEGE = {"index": 2, "fullDPS": True, "skills": [
    {"name": "Siege of Sands", "stats": {"sandstorm_waltz_max_stages": 9}}, {"name": "Sand Dash"}]}


def _siege_rates(main_dps):
    return {(1, 1): {"name": "Boneshatter", "speed": 1.0, "TotalDPS": main_dps},
            (2, 1): {"name": "Siege of Sands", "speed": 0.2, "cooldown": 5.0, "castRate": 1.0, "TotalDPS": 60.0},
            (2, 2): {"name": "Sand Dash", "speed": 1.0, "TotalDPS": 134.0}}


def test_a_side_sieges_mirages_come_with_its_uses():
    """An OVERCOUNT: PoB counts the Sand Mirages' Sand Dash as yours, nonstop, and a use as one attack a cooldown."""
    build = Build([MAIN, SIEGE], _siege_rates(1.0), {})
    rows = [dict(build.rates[(1, 1)], index=1), dict(build.rates[(2, 1)], index=2)]
    follow_ups.mark_rows(build, rows, 1)
    plan = build.siege_side_plans[2]
    use = sum(1 / k for k in range(1, 8)) + 0.81 + 1.61  # (1.0.1 ends the channel after 3.5 s: 0.81 + 2.59 s for 7 Stages)
    assert plan["stages"] == 7 and plan["use"] == pytest.approx(use)
    assert models.press_action(rows[1]) == pytest.approx(use)
    real = models.press_use_rate(rows[1])[0]
    assert real == pytest.approx(1 / (5 + use))  # (the cooldown from the release)
    build.objective.press_scales = {"Siege of Sands": real / 0.2}
    got, _ = _cut(build)
    assert 134.0 - got["Sand Dash"] == pytest.approx(134.0 * 7 * real)
    weak = follow_ups.siege_side(build, SIEGE, 1e6)  # (beside a strong main each Stage's channel costs more than it adds)
    assert weak["stages"] == 0
    assert follow_ups.child_keep(build, {**SIEGE, "main": True}, "Sand Dash", 1.0, True) is None  # (siege_for's)


def test_the_spirits_of_ngamahu_come_from_boosted_hits():
    """PoB counts one Spirit always up; it needs your Ancestrally Boosted Fire Spell Hits."""
    group = {"index": 2, "fullDPS": True, "skills": [{"name": "Spirits of Ngamahu"}, {"name": "Ancestral Flame", "id": follow_ups.FLAME_ID}]}
    cuts = {}
    me = SimpleNamespace(build=Build([MAIN, group], {}, entries=[{"name": "Ancestral Flame", "dps": 114.5}]),
                         cut_entries=lambda c, side=False: cuts.update(c))
    notes = follow_ups.ngamahu_flame(me, None, {"Speed": 1.0}, [])
    assert cuts == {"Ancestral Flame": pytest.approx(114.5)} and notes[0]["value"].startswith("0.0 DPS")
    # (MECHR65, A67-548, an UNDERCOUNT) Kaom's Blessing: one Boosted Fire Spell a Warcry
    me.warcry_uses, main = (lambda: (0.05, "stub")), models.Skill("Fireball", 1, spell=True)
    me.build.ctx = SimpleNamespace(gems={"Fireball": {"skillTypes": ["Spell", "Fire", "Projectile", "Damage"]}}, all_gems={})
    kaom = ["The next Fire Spell you cast yourself after using a Warcry is Ancestrally Boosted"]
    assert not follow_ups.ngamahu_flame(me, main, {"Speed": 1.0}, kaom)[0]["value"].startswith("0.0 DPS")
    assert follow_ups.ngamahu_flame(me, main, {"Speed": 1.0}, [])[0]["value"].startswith("0.0 DPS")
    group["fullDPS"] = False  # (PoB counts none: nothing to cut)
    assert follow_ups.ngamahu_flame(me, None, {"Speed": 1.0}, []) == []
    assert parse8_lines.spirits_held(["+1 to maximum Fire Infusions"], 0.05)[0] == pytest.approx(0.6)
    assert parse8_lines.spirits_held(["+1 to maximum Fire Infusions"], 2.0)[0] == 4.0


@pytest.mark.parametrize("ticked, metres, kept", [(True, 1.0, 0.1 * 400), (True, 9.0, 0.0), (False, 1.0, 0.1 * 400), (False, 9.0, 0.0)])
def test_black_powder_blitz_blasts_at_your_dodge_rolls(monkeypatch, ticked, metres, kept):
    group = {"index": 2, "fullDPS": ticked, "skills": [{"name": "Black Powder Blitz"}, {"name": "Black Powder Blitz", "id": follow_ups.BLITZ_ID}]}
    build = Build([MAIN, group], {(2, 2): {"speed": 0.25, "TotalDPS": 100.0}}, entries=[{"name": "Black Powder Blitz", "dps": 100.0}])
    monkeypatch.setattr(assumptions, "roll_rate", lambda b, t, **k: {"rolls": 0.1, "how": "the fight's rolls"})
    monkeypatch.setattr("builder.search.packs.is_mapping_build", lambda b: False)
    cuts = {}
    me = SimpleNamespace(build=build, cut_entries=lambda c, side=False: cuts.update(c), fight_metres=lambda: (metres, "stub"))
    mods, notes = follow_ups.black_powder_blitz(me, [])
    if ticked:
        assert mods == [] and 100.0 - cuts["Black Powder Blitz"] == pytest.approx(kept)
    else:
        assert cuts == {} and models.added_total(mods) == pytest.approx(kept)
    assert notes[0]["value"] == f"{kept:,.1f} DPS"


@pytest.mark.parametrize("rolls, cooldown, every", [
    ({"rolls": 0.67 / 2.33, "share": 0.67, "every": 2.33}, 3.5, 2.33 * (2 + 1 / 0.67 - 1)),  # (the fight's: AUDIT108's 1.67x)
    ({"rolls": 0.5, "share": 1.0, "every": 2.0}, 3.5, 4.0), ({"rolls": 1.0, "share": 1.0, "every": 1.0}, 3.5, 4.0),  # (on purpose)
    ({"rolls": 0.1, "share": 1.0, "every": 10.0}, 4.5, 10.0),  # (slower than the cooldown: every roll)
    ({"rolls": 0.25}, 3.5, 3.5 + 4.0), ({"rolls": 0.25, "share": 1.0, "every": 9.0}, 0.0, 4.0)])  # (no pattern; no cooldown)
def test_the_blast_waits_for_its_cooldown(rolls, cooldown, every):
    """A67-549 (an OVERCOUNT up to x4 with a roll every second): the first roll once the 3.5-4.5 s cooldown is over."""
    assert follow_ups.blitz_rate(rolls, cooldown) == pytest.approx(1 / every)
    assert follow_ups.blitz_rate({"rolls": 0.0}, cooldown) == 0.0


def test_the_blasts_dps_at_its_cooldown(monkeypatch):
    group = {"index": 2, "fullDPS": True, "skills": [{"name": "Black Powder Blitz"}, {"name": "Black Powder Blitz", "id": follow_ups.BLITZ_ID}]}
    build = Build([MAIN, group], {(2, 2): {"speed": 1 / 0.7, "cooldown": 3.5, "TotalDPS": 100.0 / 0.7}},
                  entries=[{"name": "Black Powder Blitz", "dps": 100.0 / 0.7}])
    monkeypatch.setattr(assumptions, "roll_rate", lambda b, t, **k: {"rolls": 1.0, "share": 1.0, "every": 1.0, "how": "on purpose"})
    monkeypatch.setattr("builder.search.packs.is_mapping_build", lambda b: False)
    cuts = {}
    me = SimpleNamespace(build=build, cut_entries=lambda c, side=False: cuts.update(c), fight_metres=lambda: (1.0, "stub"))
    _, notes = follow_ups.black_powder_blitz(me, [])
    assert notes[0]["value"] == "25.0 DPS" and 100.0 / 0.7 - cuts["Black Powder Blitz"] == pytest.approx(25.0)  # (was 100.0)
    assert "3.50 s cooldown" in notes[0]["basis"]


def test_as_the_main_skill_the_blast_is_rolled_for_on_purpose(monkeypatch):
    """(U381) Known build 1517: the note said 0 DPS at 5 m beside a main skill's number that counts a blast each cooldown."""
    from builder.search import conditions

    group = {"index": 1, "main": True, "fullDPS": True, "skills": [{"name": "Black Powder Blitz", "id": follow_ups.BLITZ_ID}]}
    build = Build([group], {(1, 1): {"speed": 1 / 0.7, "cooldown": 3.63, "TotalDPS": 100.0 / 0.7}},
                  entries=[{"name": "Black Powder Blitz", "dps": 100.0 / 0.7}])
    monkeypatch.setattr(assumptions, "roll_rate", lambda b, t, **k: {"rolls": 0.19, "how": "the fight's rolls"})
    monkeypatch.setattr("builder.search.packs.is_mapping_build", lambda b: False)
    cuts = {}
    me = SimpleNamespace(build=build, cut_entries=lambda c, side=False: cuts.update(c), fight_metres=lambda: (5.0, "stub"))
    mods, notes = follow_ups.black_powder_blitz(me, [])
    assert mods == [] and cuts == {} and notes[0]["value"] == f"{100.0 / 3.63:,.1f} DPS" and "on purpose" in notes[0]["basis"]
    assert notes[0]["rows"][0].endswith(f"{100.0 * follow_ups.blitz_rate({'rolls': 0.19}, 3.63):,.1f} DPS")
    assert conditions.natural_distance({"Attack", "Area"}, "Black Powder Blitz") == conditions.MELEE_DISTANCE
    assert conditions.natural_distance({"Attack", "Area"}, "Explosive Growth") == conditions.RANGED_DISTANCE


def test_toxic_domains_pustule_is_one_a_fuse_over_the_1_0_data(monkeypatch):
    """An OVERCOUNT: 1.0 names it "Toxic Pustule", its own skill, so the one-a-fuse cap (keyed on 0.5's name) never read it."""
    name = models.PUSTULE_DOMAIN_1_0
    assert models.pustule_groups([models.Skill(name, 2, stat_set=name)], name) == [2]
    mods, notes = models.pustule_cap([{"speed": 1.0, "detonationTime": 15}], name)
    assert mods == [models.raw_mod("DPS", "MORE", 100 * (1 / 15 - 1), name)] and "one Pustule on the boss" in notes[0]["label"]
    monkeypatch.setattr(models.rules10, "on", lambda: True)
    row = models.pustule_rates_1_0([{"index": 2, "speed": 1.0}], name, [2], {2: {"gems": [{"name": "Toxic Domain", "level": 13}]}})[0]
    assert row["pustuleExpirePer"] == pytest.approx(3.26)  # (its gem's level: poe2db's 3.26-17.61 at 13-20)


@pytest.mark.parametrize("hits, inside, keep", [(1.5, 1.0, 15 / (15 + 1 / 1.5)), (1.5, 0.5, 7.5 / (15 + 1 / 1.5)), (0.0, 1.0, 0.0)])
def test_the_pustule_needs_your_projectile_attacks_in_the_bloom(hits, inside, keep):
    me = SimpleNamespace(bloom_share=lambda main: (inside, "a Bloom"), projectile_attack_hits=lambda s, m, skip: (hits, "stub"))
    mods, notes = assumptions.Assumptions.domain_pustule_feed(me, None, {}, 15.0)
    assert mods[0]["value"] == pytest.approx(100 * (keep - 1), rel=1e-4) and mods[0]["skill"] == models.PUSTULE_DOMAIN_1_0
    assert notes[0]["value"] == f"x{keep:.3f}"


@pytest.mark.parametrize("poison, over", [(0.0, 1.0), (5000.0, 1.2), (100000.0, 1.9)])
def test_a_stored_poison_bursts_the_pustule_sooner(poison, over):
    """A67-547 (an OVERCOUNT up to x1.98): the wait for the next Hit against the Pustule's own shorter life."""
    row = {"detonationTime": 15.0, "pustuleExpirePer": 17.61, "pustuleExpireScale": 1.0}
    burst = models.pustule_burst_time(row, poison)
    assert burst == pytest.approx(models.pustule_fuse_with_store(poison, 15.0, 17.61)) and burst <= 15.0
    before, after = (t / (t + 1 / 1.5) for t in (15.0, burst))
    assert before / after == pytest.approx(over, rel=0.35) if poison else before == after
    assert models.pustule_burst_time({}, 0.0) == models.PUSTULE_FUSE
