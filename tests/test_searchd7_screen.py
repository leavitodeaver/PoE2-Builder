"""SEARCHD7 (AUDIT49 A49-6 / A49-7): the open main-skill screen's reach. No PoB engine."""
from __future__ import annotations

from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.skeletons import (SCREEN_HELD, TRIGGER_RATED, candidate_skills, enumerate_skeletons, granted_candidates,
                                      skill_problems, triggered_held_names)

OPEN = {"schema_version": 1, "name": "open", "level": 99, "main_skill": None,
        "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}


def context(cls: str, ascendancy: str, **more) -> Context:
    return Context(make_payload(BuildRequest(**{**OPEN, "class_name": cls, "ascendancies": [ascendancy], **more})))


# The socketable gems PoB marks HasUsageCondition (vendor PathOfBuilding-PoE2 Data/Skills skillTypes; checked 30 Nov on
# a level 99 Titan's ctx.gems): Glory (Ancestral Cry, Hammer of the Gods, Skyfall, Spear of Solaris, Walking Calamity),
# Combo (Mantra of Destruction, Tempest Bell), charges (Charged Staff, Wind Serpent's Fury). The rest of AUDIT49's 14
# (Apocalypse, Archon of Chayula, Compose Requiem, Pinnacle of Power, Unbound Avatar) are granted, not gems.
USAGE_GEMS = {"Ancestral Cry", "Hammer of the Gods", "Skyfall", "Spear of Solaris", "Walking Calamity",
              "Mantra of Destruction", "Tempest Bell", "Charged Staff", "Wind Serpent's Fury"}
# (FIXUP11) PoB 1.0's data (the approved overlay) marks HasUsageCondition on these too
USAGE_GEMS_10 = {"Blood Rage", "Echoing Strikes", "Eclipse", "Eviscerate", "Nightmare", "Rain of Steel", "Sandblast",
                 "Shock and Awe", "Slicing Winds"}


def test_the_open_screen_lists_the_usage_condition_gems():
    """A49-6: the blanket HasUsageCondition skip is gone; inner.screen_task meets each with Usage.blockers."""
    from builder.pob import data10

    ctx = context("Warrior", "Titan")
    usage = {n for n, g in ctx.gems.items() if "HasUsageCondition" in g["skillTypes"] and not g["support"]
             and "Meta" not in g["skillTypes"]}
    # (FIXUP11) over the approved 1.0 data overlay (the shipping default) PoB 1.0's skillTypes mark 9 more: each must be
    # screened too (checked: the overlay's ctx.gems, 18 Dec)
    assert usage == (USAGE_GEMS | USAGE_GEMS_10 if data10.active() else USAGE_GEMS)
    names = candidate_skills(ctx)
    assert usage <= set(names)
    # (SEARCHD10) Walking Calamity too: MECH-C's 84b7a310 scores its meteors at the uptime the build's Glory gives (0 with
    # nothing feeding it), no longer PoB's always-on, so SCREEN_HELD is empty
    # (RECHECK7) Shroud is held now: GGG's Hotfix 4, TEMPORARY (tests/test_recheck7.py)
    # (MISSING11, U209) and Shadow Illusion: its explosions are counted beside the main skill (tests/test_missing11.py)
    assert USAGE_GEMS <= set(names) and set(SCREEN_HELD) == {"Shroud", "Shadow Illusion"} and "Shroud" not in names
    assert not skill_problems(ctx, "Walking Calamity")
    assert not any(ctx.gems[n]["support"] or "Meta" in ctx.gems[n]["skillTypes"] for n in names)
    banned = context("Warrior", "Titan", forbid={"skills": ["Hammer of the Gods"]})
    assert "Hammer of the Gods" not in candidate_skills(banned) and "Tempest Bell" in candidate_skills(banned)


def test_the_open_screen_lists_skills_items_and_passives_grant():
    """A49-7: skills no gem gives but a base, a unique or a passive grants are screened from their source's setups."""
    ctx = context("Sorceress", "Stormweaver")
    names = granted_candidates(ctx)
    # (SEARCHD10) triggered ones a model rates as the main skill, by skill id (TRIGGER_RATED: Hollow Resonance and
    # models.GRANTED_MAINS, MECH-B's e42142f1): Choir of the Storm's Lightning Bolt (whose name Voltaic Staff's and
    # Earthbound's untriggered Lightning Bolt share), Brutus' Molten Shower, Tempest Caller's Elemental Storm
    assert {"Coiling Bolts", "Chaos Bolt", "Firebolt", "Hollow Resonance", "Lightning Bolt", "Elemental Storm",
            "Molten Shower"} <= set(names)
    # the rest wait for a model of their trigger (their rate would be the cooldown fallback's flat guess)
    assert "Valako's Charge" not in names and "Valako's Charge" in triggered_held_names(ctx, "Stormweaver")
    held = set(triggered_held_names(ctx, "Stormweaver"))
    assert not {"Lightning Bolt", "Elemental Storm", "Molten Shower"} & held
    assert "Elemental Expression" not in held  # (an Invoker passive's)
    assert not [n for n in names if "Triggered" in ctx.all_gems[n]["skillTypes"]
                and ctx.all_gems[n]["grantedEffectId"] not in TRIGGER_RATED]
    assert not set(names) & set(ctx.gems)  # (a gem is candidate_skills')
    assert "Cast on Block" not in names and "Spellslinger" not in names  # (meta skills: they trigger others)
    assert all(n in ctx.all_gems for n in names)  # (PoB scores only what it has gem data for)
    # each comes with its source: the passive in the right ascendancy, the unique worn, the base held
    storm = [s for s in enumerate_skeletons(ctx, ["Elemental Storm"])[0] if s.ascendancy == "Stormweaver"]
    assert storm and all(s.granted_by == "passive:Tempest Caller" for s in storm)  # (named, it's still set up)
    coil = enumerate_skeletons(ctx, ["Coiling Bolts"])[0]
    assert coil and all(s.granted_by == "unique:Liminal Coil" for s in coil)
    # another ascendancy's passive grant gets no setup there (Run.skeletons keeps the request's ascendancy's only)
    titan = context("Warrior", "Titan")
    assert not [s for s in enumerate_skeletons(titan, ["Elemental Storm"])[0] if s.ascendancy == "Titan"]


def test_a_banned_source_or_skill_keeps_a_granted_skill_out():
    ctx = context("Sorceress", "Stormweaver", forbid={"skills": ["Coiling Bolts"], "uniques": ["The Last Lament"]})
    names = granted_candidates(ctx)
    assert "Coiling Bolts" not in names
    assert "Requiem" not in names and "Compose Requiem" not in names


def test_run_screens_granted_skills_from_their_sources(monkeypatch):
    """Run.skeletons adds two setups per granted skill, each holding its source, to the shuffled screen."""
    from builder.search import run as run_module

    request = BuildRequest(**{**OPEN, "class_name": "Sorceress", "ascendancies": ["Stormweaver"]})
    run = run_module.Run(request, seconds=60.0, workers=1)
    seen: list[dict] = []

    class Pool:
        def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
            out = []
            for _, args in tasks if not seen else []:  # (SEARCHB46: the screen's own call, not its extension)
                seen.extend(args["skeletons"])
                out.append([])
            return out

    run.skeletons(Pool())
    mains = {s["main_skill"]: s for s in seen}
    assert "Walking Calamity" in mains and not any(n.startswith("Walking Calamity isn't screened") for n in run.notes)
    assert "Hammer of the Gods" in mains and "Coiling Bolts" in mains and "Elemental Storm" in mains
    assert mains["Coiling Bolts"]["granted_by"] == "unique:Liminal Coil"
    assert mains["Elemental Storm"]["granted_by"] == "passive:Tempest Caller"
    # (FIXUP11) the note names the first 6 held skills: over the 1.0 data overlay 15 are held and Valako's Charge isn't
    # among the first 6, so it's checked in the held list the note counts
    held = triggered_held_names(run.ctx, "Stormweaver")
    assert "Valako's Charge" in held and "Elemental Storm" not in held
    assert any(n.startswith(f"Not screened as the main skill: {len(held)} triggered skills ")
               and ("Valako's Charge" in n or len(held) > 6) and "Elemental Storm" not in n for n in run.notes)
    assert all(s["ascendancy"] == "Stormweaver" for s in seen)
    assert sum(1 for s in seen if s["main_skill"] == "Firebolt") <= 2

