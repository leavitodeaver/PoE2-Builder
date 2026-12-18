"""(FIXUP10; FIXUP9's known-failures row for test_searchc9) 1.0 wands and staves roll their own spell damage group
(WandMoreSpellDamage / StaffMoreSpellDamage) and weigh WeaponSpellDamage 0, so the package-matched enchant rows read
"no package for this class". enchant_prices now tries each class's candidate packages in order (0.5's group first)."""
from __future__ import annotations

import pytest

from builder.report import enchant_prices
from tests.test_searchc9_glimpse import ctx  # noqa: F401 (fixture)
from tests.test_searchc9_prices import trade_stats


def test_candidates_keep_the_05_group_first():
    for category in ("weapon.wand", "weapon.staff"):
        candidates = enchant_prices.package_candidates(category)
        assert candidates[0] == enchant_prices.SPELL_PACKAGE and len(candidates) == 2
        assert enchant_prices.package_groups(category) == enchant_prices.SPELL_PACKAGE
    assert enchant_prices.package_candidates("weapon.bow") == []


@pytest.mark.parametrize("category", ["weapon.wand", "weapon.staff"])
def test_wands_and_staves_find_a_spell_damage_package_on_the_data_in_use(ctx, category):
    found = enchant_prices.package_filters(ctx.data, category, trade_stats(ctx.data))
    assert found is not None, f"{category}: no package"
    filters, texts = found
    assert filters and len(texts) == 2 and any("Spell Damage" in t for t in texts)
