"""R10 MODEL17 (the manager 02:48; FINALIZE7's POE2T20737-20740, an OVERCOUNT): the main skill's EFFECTIVE use rate =
PoB's x the Mana cost cap's cut PoB holds (assumptions.COST_CUT_READERS). Before, the cap's DPS MORE line left PoB's
Speed / useRates speed at the full pace, so Arc held at x0 still made Living Lightning's 188 DPS and its Life Remnants.
One shared cut (Assumptions.held_cost_cut -> build.main_cost_cut), read through main_time_share (every reader of the
main's share), main_use_cut (a useRates row) and models.at_cost_cut (PoB's plain stats); each reader at x0 / x0.5 / x1.
Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, objective
from builder.search.assumptions import MANA_CAP_TAG, Assumptions

CUTS = [0.0, 0.5, 1.0]


def _line(cut, skill="Arc"):
    return [models.raw_mod("DPS", "MORE", 100 * (cut - 1), skill, tag=MANA_CAP_TAG)] if cut < 1 else []


def _build(cut, name="Arc", group=1):
    obj = SimpleNamespace(press_scales={}, busy=lambda: 0.0, main_entry=name)
    b = SimpleNamespace(objective=obj, main_cost_cut_of=(name, group), main_hit_cut=None)
    assumptions.publish_cost_cut(b, _line(cut, name))
    return b


@pytest.mark.parametrize("cut", CUTS)
def test_the_held_cut_is_read_from_the_cap_line(cut):
    assert Assumptions.held_cost_cut(_line(cut), "Arc") == pytest.approx(cut)
    assert Assumptions.held_cost_cut(_line(cut), "Spark") == 1.0  # (another skill's line isn't the main's)
    assert Assumptions.held_cost_cut(_line(cut), None) == 1.0


def test_a_totem_main_with_no_totem_up_reads_zero():
    # (a count cut at x0: "100% less Damage" leaves PoB's Speed at one totem's; above 0 its speed line slows Speed itself)
    less = [models.line("1% more Damage", -100.0, skill="Shockwave Totem", tag=models.TOTEM_COUNT_TAG)]
    assert Assumptions.held_cost_cut(less, models.Skill("Shockwave Totem")) == 0.0
    faster = [models.line("1% more Attack and Cast Speed", -50.0, skill="Shockwave Totem", tag=models.TOTEM_COUNT_TAG)]
    assert Assumptions.held_cost_cut(faster, "Shockwave Totem") == 1.0


@pytest.mark.parametrize("cut", CUTS)
def test_main_time_share_takes_the_cut_for_hits_and_uses(cut):
    b = _build(cut)
    main = models.Skill("Arc")
    assert assumptions.main_time_share(b, main) == pytest.approx(cut)
    assert assumptions.main_time_share(b, main, hits=False) == pytest.approx(cut)
    # (cost=False: a share on damage PoB's own output already cuts, or an income the cap scales with the pace itself)
    assert assumptions.main_time_share(b, main, cost=False) == pytest.approx(1.0)
    assert assumptions.with_main_share(b, {"Speed": 2.0}, main)["_main_share"] == pytest.approx(cut)


@pytest.mark.parametrize("cut", CUTS)
def test_main_use_cut_only_on_the_main(cut):
    b = _build(cut)
    assert assumptions.main_use_cut(b) == pytest.approx(cut)
    assert assumptions.main_use_cut(b, "Arc", 1) == pytest.approx(cut)
    assert assumptions.main_use_cut(b, "Arc", 2) == 1.0  # (a copy in another group isn't the main)
    assert assumptions.main_use_cut(b, "Spark", 1) == 1.0
    assert assumptions.main_use_cut(SimpleNamespace()) == 1.0  # (no pass yet: no cut)


@pytest.mark.parametrize("cut", CUTS)
def test_plain_stats_readers_take_the_cut(cut):
    stats = {"Speed": 0.86, "HitSpeed": 0.86, "HitChance": 100.0, "CritChance": 30.0, "IgniteChancePerHit": 50.0}
    got = models.at_cost_cut(stats, cut)
    assert models.hits_per_second(got) == pytest.approx(0.86 * cut)  # (the Energy metas, marks, Ignite self-damage)
    assert got["HitSpeed"] == pytest.approx(0.86 * cut)
    assert models.at_cost_cut(stats, 1.0) is stats


class LLBuild(SimpleNamespace):
    """A stand-in for living_lightning's PoB reads: Arc (group 1, position 1, its 0.86 casts) supporting Living Lightning."""

    def groups(self):
        return [{"index": 1, "enabled": True, "mainActiveSkill": 1,
                 "skills": [{"name": "Arc"}, {"name": models.LIVING_LIGHTNING}]}]

    def call(self, method, **kw):
        if method == "useRates":
            return {"rates": [{"name": "Arc", "speed": 0.86, "HitChance": 100, "AverageHit": 381,
                               "LightningHitAverage": 381},
                              {"name": models.LIVING_LIGHTNING, "cooldown": 0.25}]}
        if method == "activeSkills":
            return {"skills": [{"name": models.LIVING_LIGHTNING, "group": 1, "levelStats": {}},
                               {"name": "Arc", "group": 1, "gemLevel": 20, "spell": True}]}
        if method == "stats":
            return {"SkillDPS": []}
        return {}


@pytest.mark.parametrize("cut", CUTS)
def test_living_lightning_reads_the_mains_effective_casts(cut, monkeypatch):
    seen = {}
    monkeypatch.setattr(models, "living_lightning_model", lambda parts, ten=True: (seen.setdefault("parts", parts), [])
                        and (0.0, []))
    b = LLBuild(main_cost_cut=cut, main_cost_cut_of=("Arc", 1))
    assumptions.living_lightning(b)
    assert seen["parts"][0]["uses"] == pytest.approx(0.86 * cut)  # (before: 0.86 whatever the cap held)


@pytest.mark.parametrize("cut", CUTS)
def test_survival_keeps_only_the_paid_share_of_the_mains_hit_recovery(cut):
    # 100 Life a second of recovery, 60 of it from the main's own hits (Life Remnants): at x0 none of those 60 is made
    base = {"LifeRegenRecovery": 100.0, f"{objective.MAIN_HIT_INCOME}:LifeRegenRecovery": 60.0, "Life": 1000.0}
    if cut < 1:
        base[objective.COST_CAP_PAID] = cut
    else:
        base.pop(f"{objective.MAIN_HIT_INCOME}:LifeRegenRecovery")  # (published only while the cap pays below 1)
    got = objective.boss_recovery(base, rows=False)
    life = got.get("parts", got).get("Life") if isinstance(got.get("parts", got), dict) else None
    assert life == pytest.approx(100.0 - 60.0 * (1 - cut))
