"""GEMR38 (MECHR40 (2), an UNDERCOUNT): buried.blade_supply's Blade Plunge maker reads the build's Blades a plunge
(plunge.fissures_a_plunge: its count with quality, its supports' additional Fissures, the chance lines), not a fixed 3."""
from types import SimpleNamespace

from builder.preview import buried
from builder.search import models


def _build(level_stats, support_stats, group=3):
    def call(name, **_):
        if name == "activeSkills":
            return {"skills": [{"name": buried.PLUNGE, "group": group, "levelStats": level_stats,
                                "supportStats": support_stats}]}
        if name == "groups":
            return {"groups": [{"index": group, "gems": [{"name": buried.PLUNGE}]}]}
        return {}
    return SimpleNamespace(call=call)


def test_the_build_count_reaches_the_supply_maker():
    main = SimpleNamespace(name=buried.PLUNGE, group=3)
    b = _build({models.FISSURE_BASE_STAT: 4}, {models.FISSURE_EXTRA_STAT: 1})
    assert buried.plunge_fissures(b, main) == 5  # (4 with quality + Upheaval's 1)
    assert buried.plunge_fissures(b, None) == 5  # (its group, not the main)
    assert buried.plunge_fissures(_build({}, {}), main) == 3  # (no level stats: the base 3)


def test_unread_reads_the_old_three():
    assert buried.plunge_fissures(None, None) == buried.PLUNGE_BLADES
    assert buried.plunge_fissures(SimpleNamespace(), None) == buried.PLUNGE_BLADES
    other = SimpleNamespace(name=buried.PLUNGE, group=9)  # (no row in the main's group)
    assert buried.plunge_fissures(_build({models.FISSURE_BASE_STAT: 4}, {}), other) == buried.PLUNGE_BLADES
