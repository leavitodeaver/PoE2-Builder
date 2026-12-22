"""MECHR60 row 3: the 12 boss presets against 1.0's own rows (game 27491293). Engine-free."""
import json
from pathlib import Path

import pytest

from builder.search import bosses

TABLES = Path(__file__).resolve().parents[1] / "data" / "snapshot-27491293" / "tables"
FORMS = {  # preset: its MonsterVarieties row(s), the id's last part
    "Arbiter of Ash": ["DemonClawBoss"], "Arbiter of Divinity": ["ArbiterofDivinity_"],
    "Xesht, We That Are One": ["ItThatReturned"], "The King in the Mists": ["VoodooKingBoss2MAP", "VoodooKingBoss3MAP"],
    "Zarokh, the Temporal": ["SilentSpiresApparitionSTANDALONE"], "The Raven Trickster": ["TangmazuBoss"],
    "The Bodach": ["RitualWendigoBoss"], "Olroth, Origin of the Fall": ["Olroth"], "The Aberration": ["CyclopsSpiderBoss"],
    "Vessel of Kulemak": ["KulemakBoss"], "Atziri, the Red Queen": ["AtziriBossPhaseOne"],
    "Atziri, the Fell Serpent": ["AtziriBossPhaseTwo______"]}


def test_the_aberration_resists_cold_in_1_0():
    b = bosses.PRESETS["The Aberration"]
    assert (b.fire, b.cold, b.lightning, b.chaos) == (45, 45, 0, 0)
    assert "Cold: Olroth and the Aberration" in bosses.WORST_SOURCES["resistances"]


def test_the_worst_case_keeps_the_highest_of_each_element():
    worst, real = bosses.PRESETS[bosses.WORST], [bosses.PRESETS[n] for n in bosses.REAL]
    assert len(real) == 12 and set(FORMS) == {b.name for b in real}
    assert (worst.fire, worst.cold, worst.lightning) == tuple(max(getattr(b, e) for b in real)
                                                              for e in ("fire", "cold", "lightning"))


def _at(row, element, level):
    """The row's by-level value: its fourth column's entry for the last area level (fifth column) at or under `level`."""
    values, starts = row[f"{element}4"], row[f"{element}5"]
    return [v for v, s in zip(values, starts) if s <= level][-1]


@pytest.mark.skipif(not (TABLES / "MonsterVarieties.json").exists(), reason="1.0's tables aren't here")
def test_every_preset_matches_the_1_0_tables():
    def table(name):
        return json.loads((TABLES / f"{name}.json").read_text(encoding="utf-8"))
    kinds, resists = table("MonsterTypes"), table("MonsterResistances")
    rows = {r["Id"].split("/")[-1]: r for r in table("MonsterVarieties")}
    for name, forms in FORMS.items():
        b, (armour, evasion, _) = bosses.PRESETS[name], bosses.BOSS_DEFENCES[name]
        for form in forms:
            row = rows[form]
            kind = kinds[row["MonsterType"]]
            for element in ("Fire", "Cold", "Lightning", "Chaos"):
                got = sum(_at(resists[i], element, b.level) for i in kind["MonsterResistances"])
                assert got == getattr(b, element.lower()), (name, form, element)
            assert row["PoiseThreshold"] == b.poise and kind["EnergyShieldFromLife"] == b.es_from_life, (name, form)
            if len(forms) == 1:  # (the King's two forms are blended by their share of the fight)
                assert (kind["Armour"], kind["Evasion"]) == (armour, evasion), name
