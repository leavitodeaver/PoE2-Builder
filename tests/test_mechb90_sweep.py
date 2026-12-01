"""MECHB90 (AUDIT50 A50-35): the Spell Totem's lines scoped to the totem's own group. Pure."""
from builder.search import models
from builder.search.models import Skill


def test_a_same_named_copy_outside_the_totem_keeps_its_own_lines():
    main = Skill("Comet", group=1, spell=True)
    copy = Skill("Comet", group=3, spell=True)
    mods = [models.line("1% more Attack and Cast Speed", 200, skill="Comet")]
    assert models.in_group(mods, 1, models.shared_names([main, copy], 1, {"Comet"}))[0]["group"] == 1
    assert "group" not in models.in_group(mods, 1, models.shared_names([main], 1, {"Comet"}))[0]  # (one copy: as before)
