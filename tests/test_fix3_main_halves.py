"""U407 / U408 (AUD1): a gem's hidden half, set off by something else you do, as the build's scored (main) skill: its own rule's
cut reaches the main skill's entry too. (Black Powder Blitz as the main skill: U381, tests/test_mechr64_follow_ups.py.)"""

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
    monkeypatch.setattr(r10_gemr1, "arcane_parry_source", lambda found, stats: True)
    monkeypatch.setattr(models, "parry_plan", lambda *a: SimpleNamespace(parries=parries, how="the plan"))
    assumptions.Assumptions.arcane_wave(_me(build), [], SimpleNamespace(attack=True), {}, False, (), (), 0.0, 1.0)
    return build.objective.entry_scales


@pytest.mark.parametrize("main_is_wave", [True, False])
def test_the_arcane_wave_comes_with_your_parries_as_the_main_skill_too(monkeypatch, main_is_wave):
    """An OVERCOUNT: with the wave as the main skill the cut was lost, so Path of Building's 1.5 waves a second stayed."""
    assert _wave(monkeypatch, main_is_wave, 0.0)["Arcane Wave"] == pytest.approx(0.0)
    waves = r10_gemr1.arcane_wave_rate(0.2, 1.0)[0]
    assert 0 < waves <= 0.25
    assert _wave(monkeypatch, main_is_wave, 0.2)["Arcane Wave"] == pytest.approx(waves / 1.5)


def test_switched_off_the_main_wave_stays_whole(monkeypatch):
    monkeypatch.setattr(follow_ups, "MAIN_HALF", False)
    assert _wave(monkeypatch, True, 0.0)["Arcane Wave"] == pytest.approx(1.0)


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
    assumptions.Assumptions.spirits_of_solerai(_me(build), [fireball], fireball, {})
    assert build.objective.entry_scales.get(r10_gemr1.SPIRITFIRE, 1.0) == pytest.approx(kept)


FLAME = {"skills": [{"name": "Spirits of Ngamahu", "id": "x"}, {"name": follow_ups.FLAME, "id": follow_ups.FLAME_ID}],
         "fullDPS": True, "mainActiveSkill": 2}


@pytest.mark.parametrize("main_is_it", [True, False])
def test_the_ancestral_flame_needs_your_boosted_hits_as_the_main_skill_too(main_is_it):
    groups = ([{**FLAME, "index": 1, "main": True}] if main_is_it else [{**FLAME, "index": 1}, {**STRIKE, "index": 2, "main": True}])
    build = Build(groups, [{"name": follow_ups.FLAME, "dps": 100.0}], total=100.0 if main_is_it else 0.0)
    build.fire_infusion_boost = (1.0, "stub", "")  # (its own flames aren't Fire Spells you cast, Boosted by an Infusion)
    main = models.Skill(follow_ups.FLAME if main_is_it else "Boneshatter", 1, spell=main_is_it)
    build.ctx.gems = {follow_ups.FLAME: {"skillTypes": ["Spell", "Fire", "Damage"]}, "Boneshatter": {"skillTypes": ["Attack"]}}
    notes = follow_ups.ngamahu_flame(_me(build), main, {"Speed": 1.0}, [])
    assert build.objective.entry_scales[follow_ups.FLAME] == pytest.approx(0.0)
    assert notes[0]["value"].startswith("0.0 DPS")
