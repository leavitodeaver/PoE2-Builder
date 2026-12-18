"""MECHR40 row 2: PoB scores both of 1.0's Mana Flare variants in a Full DPS group (probe POE2T33213: Spark + Mana
Flare, Spell 5.91 + Attack 3.56 of 33.17); the variant that doesn't fire for the supported skill is cut."""
from types import SimpleNamespace

from builder.search import assumptions, models

MF = models.MANA_FLARE
SPARK = [{"name": "Spark", "id": "SparkPlayer"}, {"name": MF, "id": "TriggeredManaFlarePlayer"},
         {"name": MF, "id": "TriggeredManaFlareAttackPlayer"}]
ARROW = [{"name": "Lightning Arrow", "id": "LightningArrowPlayer"}] + SPARK[1:]


def test_wrong_variants():
    assert models.mana_flare_wrong_variants(SPARK, False) == [3]
    assert models.mana_flare_wrong_variants(ARROW, True) == [2]
    one = [{"name": "Spark", "id": "SparkPlayer"}, {"name": MF, "id": "TriggeredManaFlarePlayer"}]  # (0.5: one entry)
    assert models.mana_flare_wrong_variants(one, False) == []
    assert models.mana_flare_wrong_variants(one, True) == []


class _Build:
    ctx = SimpleNamespace(gems={"Lightning Arrow": {"skillTypes": ["Attack"]}, "Spark": {"skillTypes": ["Spell"]}})

    def __init__(self):
        self.asked = []

    def call(self, method, **args):
        assert method == "useRates"
        self.asked.append(args["actives"])
        return {"rates": [{"TotalDPS": {2: 5.91, 3: 3.56}[a]} for a in args["actives"]]}


def _cuts(group, spell):
    holder = SimpleNamespace(build=_Build())
    return assumptions.Assumptions.mana_flare_variant_cuts(holder, [(group, spell, 1)]), holder.build.asked


def test_spell_cuts_the_attack_copy():
    cuts, asked = _cuts({"index": 4, "fullDPS": True, "skills": SPARK}, 1)
    assert cuts == {MF: 3.56} and asked == [[3]]


def test_attack_cuts_the_spell_copy():
    cuts, _ = _cuts({"index": 4, "fullDPS": True, "skills": ARROW}, 1)
    assert cuts == {MF: 5.91}


def test_no_cut_outside_full_dps():
    cuts, asked = _cuts({"index": 4, "fullDPS": False, "skills": SPARK}, 1)
    assert cuts == {} and asked == []
