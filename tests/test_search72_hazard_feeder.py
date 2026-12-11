"""(SEARCH72; MECHD32's routed question) The complement table reads Escalating Mayhem's line as a Hazard read and ranks
the models' hazard skills as its builders, so the complement step trials a side Hazard skill by the main's gain."""
from __future__ import annotations

from builder.data import GameData
from builder.search import complements, models

MAYHEM = "10% increased Damage for each Hazard triggered Recently, up to 50%"


def _gems():
    return {g["name"]: g for g in GameData().gems}


def test_the_mayhem_line_is_a_hazard_read():
    gems = _gems()
    reads = complements.main_reads([gems["Explosive Spear"]], [MAYHEM])
    assert "Hazard" in reads and "Escalating" not in reads["Hazard"] and "Hazard triggered" in reads["Hazard"]
    assert models.ESCALATING_MAYHEM.search(MAYHEM)  # (the line the model counts is the line read here)
    assert "Hazard" not in complements.main_reads([gems["Explosive Spear"]], [])


def test_hazard_skills_build_it_and_others_dont():
    gems = _gems()
    for name in ("Spearfield", "Conductive Runes"):
        assert complements.builds(gems[name], ["Hazard"])["Hazard"][0] == complements.EXPLICIT, name
    assert "Hazard" not in complements.builds(gems["Spark"], ["Hazard"])


def test_the_tables_builders_are_the_models_hazard_skills():
    state = next(s for s in complements.STATES if s.name == "Hazard")
    assert state.build_names == frozenset(models.HAZARD_SKILLS)


def test_relevance_offers_spearfield_for_a_mayhem_build():
    gems = _gems()
    pool = {n: gems[n] for n in ("Spearfield", "Spark", "Lightning Spear") if n in gems}
    reads = complements.main_reads([gems["Explosive Spear"]], [MAYHEM])
    names = {r.name for r in complements.relevance(pool, reads, {}) if "Hazard" in r.states}
    assert "Spearfield" in names and "Spark" not in names
