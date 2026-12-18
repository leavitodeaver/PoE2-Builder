"""MECHR16 row 3 (real PoB POE2T31244, an OVERCOUNT x1/up): a totem placer whose built-in skill is in the group
(models.TOTEM_BUILT_IN: Shockwave Totem -> Shockwave Slam ...) is never the calculated skill, so the main-keyed totem
lines (the count's "Totems up", the Mana cap) land on the skill whose Full DPS entry holds the damage."""
from types import SimpleNamespace

from builder.search.gems import Gems
from builder.search.models import TOTEM_BUILT_IN


def _group(placer, built_in, main=1):
    return {"index": 1, "mainActiveSkill": main,
            "skills": [{"name": placer, "statSets": [placer], "parts": []},
                       {"name": built_in, "statSets": [built_in], "parts": []}]}


STUB = SimpleNamespace(assumptions=SimpleNamespace(active=[]))


def test_every_placer_gives_way_to_its_built_in():
    for placer, built_in in TOTEM_BUILT_IN.items():
        never = Gems.never_sets(STUB, _group(placer, built_in))
        assert never == {(1, placer)}, placer
        left = [o for o in Gems.active_options(_group(placer, built_in)) if (o[0], o[3]) not in never]
        assert left and all(o[0] == 2 for o in left)


def test_a_placer_alone_stays_a_choice():
    group = {"index": 1, "mainActiveSkill": 1, "skills": [{"name": "Shockwave Totem", "statSets": ["Shockwave Totem"]}]}
    assert Gems.never_sets(STUB, group) == set()


def test_other_skills_untouched():
    assert Gems.never_sets(STUB, _group("Earthquake", "Aftershock")) == set()


def test_full_dps_chooser_leaves_a_placer_for_its_built_in():
    # (POE2T31246: Full DPS kept the current skill's options only, so never_sets had nothing left to remove)
    group = _group("Shockwave Totem", "Shockwave Slam")
    calls = []
    build = SimpleNamespace(main_group=lambda: group, objective=SimpleNamespace(full=True),
                            stats={"FullDPS": 146.6, "TotalDPS": 0.0, "CombinedDPS": 146.6},
                            set_group=lambda **kw: calls.append(kw))
    stub = SimpleNamespace(build=build, assumptions=SimpleNamespace(active=[]), conditions=None)
    stub.never_sets = lambda g: Gems.never_sets(stub, g)
    stub.on_no_damage_set = Gems.on_no_damage_set
    stub.active_options = Gems.active_options
    Gems._choose_active_skill(stub, settle=False)
    assert calls and calls[-1]["mainActiveSkill"] == 2


def test_a_named_placer_names_its_built_in():
    # (POE2T31247: Shockwave Totem named as the main skill pinned the placer as the calculated skill)
    group = _group("Shockwave Totem", "Shockwave Slam")
    stub = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(main_skill="Shockwave Totem"), skill_types=None))
    options = Gems.active_options(group)
    assert [o[0] for o in Gems.named_options(stub, group, options)] == [2]
    alone = {"index": 1, "mainActiveSkill": 1,
             "skills": [{"name": "Shockwave Totem", "statSets": ["Shockwave Totem"], "parts": []}]}
    assert [o[0] for o in Gems.named_options(stub, alone, Gems.active_options(alone))] == [1]
