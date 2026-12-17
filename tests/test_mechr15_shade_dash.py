"""MECHR15 row 3: Shadow Assault's hidden Shade Dash (POE2T31225: PoB scored it at 2,735 as the player's own attack in
Full DPS, beside the preview model's Shade dashes; a ~x8.8 OVERCOUNT)."""
from types import SimpleNamespace

from builder.preview import skills as preview_skills
from builder.search.gems import Gems


def _group(main=1):
    return {"mainActiveSkill": main, "skills": [{"name": "Shadow Assault", "statSets": ["Strikes", "Hidden"], "parts": []},
                                                {"name": "Shade Dash", "statSets": ["Shade Dash"], "parts": []}]}


def test_shade_dash_never_the_calculated_skill():
    stub = SimpleNamespace(assumptions=SimpleNamespace(active=[]))
    never = Gems.never_sets(stub, _group())
    assert (2, "Shade Dash") in never and (1, "Strikes") not in never
    options = [o for o in Gems.active_options(_group()) if (o[0], o[3]) not in never]
    assert {o[3] for o in options} == {"Strikes", "Hidden"}


def test_shade_dash_alone_stays_a_choice():
    # (no parent skill in the group: the helper rule doesn't apply)
    stub = SimpleNamespace(assumptions=SimpleNamespace(active=[]))
    group = {"mainActiveSkill": 1, "skills": [{"name": "Shade Dash", "statSets": ["Shade Dash"], "parts": []}]}
    assert Gems.never_sets(stub, group) == set()


class _Build:
    def call(self, what, **_):
        return {"groups": [], "rates": [], "sets": [], "skills": [], "lines": []} if what else {}


def test_shadow_assault_note_zeroes_pob_shade_dash_entry(monkeypatch):
    from builder.preview import stealth

    monkeypatch.setattr(stealth, "shade_limit", lambda build: (3, "limit 3"))
    main = SimpleNamespace(name="Shadow Assault")
    _, notes, added = preview_skills.skill_model(_Build(), main, {"AverageHit": 100.0, "Speed": 3.0})
    note = next(n for n in notes if n["label"].startswith("Shadow Assault's Shade dashes"))
    assert note["full_dps"] == {"Shade Dash": 0.0}
    assert added > 0


def test_backstab_never_the_calculated_skill():
    stub = SimpleNamespace(assumptions=SimpleNamespace(active=[]))
    group = {"mainActiveSkill": 1, "skills": [{"name": "Shadow Extraction", "statSets": ["Shadow Extraction"], "parts": []},
                                              {"name": "Backstab", "statSets": ["Backstab"], "parts": []}]}
    assert Gems.never_sets(stub, group) == {(2, "Backstab")}


def test_seething_swords_replace_pobs_entry(monkeypatch):
    # (POE2T31233: PoB scored the hidden sword 2,651 at its own rate with no Buried Blade; the model makes the swords from
    # the build's Blades)
    from builder.preview import buried

    group = {"index": 2, "skills": [{"name": "Seething Metal"}, {"name": "Floating Sword Projectile"}]}
    monkeypatch.setattr("builder.preview.duplicity._group", lambda build, name: group if name == "Seething Metal" else None)

    class B:
        def call(self, what, **kw):
            assert what == "setRates" and kw == {"index": 2, "active": 2}
            return {"sets": [{"Speed": 3.0, "AverageDamage": 1000.0}]}

    monkeypatch.setattr(buried, "blade_supply", lambda *a, **k: buried.Supply(rate=0.2, makers=[("Rain of Steel", 0.2, "t")]))
    _, notes, added = buried.seething_model(B(), SimpleNamespace(name="Slicing Winds"), {})
    assert added == 0.2 * 1000.0 and notes[0]["full_dps"] == {"Floating Sword Projectile": 0.0}
    monkeypatch.setattr(buried, "blade_supply", lambda *a, **k: buried.Supply(rate=0.0, makers=[]))
    _, notes, added = buried.seething_model(B(), SimpleNamespace(name="Slicing Winds"), {})
    assert added == 0.0 and notes[0]["full_dps"] == {"Floating Sword Projectile": 0.0}


def test_grasp_entry_zeroed_whichever_makers(monkeypatch):
    from builder.search import models

    monkeypatch.setattr(models, "immobilise_rate", lambda stats, kinds: (0.0, ""))
    main = SimpleNamespace(name="Blade of Night")
    monkeypatch.setattr("builder.preview.duplicity._group", lambda build, name: None)
    _, notes, _ = preview_skills.skill_model(_Build(), main, {"AverageHit": 100.0, "Speed": 2.0})
    note = next(n for n in notes if n["label"].startswith("Blade of Night's Engulf"))
    assert note["full_dps"] == {"Grasp of Darkness": 0.0}
    monkeypatch.setattr("builder.preview.duplicity._group", lambda build, name: {"index": 3} if name == "Duplicity" else None)
    _, notes, _ = preview_skills.skill_model(_Build(), main, {"AverageHit": 100.0, "Speed": 2.0})
    note = next(n for n in notes if n["label"].startswith("Blade of Night's Engulf"))
    assert note["full_dps"] == {"Grasp of Darkness": 0.0}  # (POE2T31237: one entry per maker, none Immobilise-gated)
