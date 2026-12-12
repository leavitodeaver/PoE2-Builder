"""COV73: coverage audit fixes (engine-free; no PoB boot)."""
import json

from builder.ledger import coverage


def _tables(tmp_path, words):
    (tmp_path / "Words.json").write_text(json.dumps(words), encoding="utf-8")
    (tmp_path / "UniqueStashLayout.json").write_text(json.dumps([{"WordsKey": i} for i in range(len(words))]),
                                                     encoding="utf-8")
    return tmp_path


def test_a_renamed_unique_is_known_by_its_shown_name(tmp_path):
    """(RESEARCH94 R93-12, HIGH) Words.Text is internal, Text2 is the shown name PoB uses: The Immortan = The Road
    Warrior. A unique is missing only when neither name is PoB's, and is reported under its shown name."""
    tables = _tables(tmp_path, [{"Text": "The Immortan", "Text2": "The Road Warrior"},
                                {"Text": "Husk of Dreams", "Text2": "Reverie"},
                                {"Text": "Plain", "Text2": ""},
                                {"Text": "Internal Only", "Text2": "Shown Only"}])
    known = frozenset({"The Road Warrior", "Reverie", "Plain"})
    assert coverage.missing_uniques(tables, known) == ["Shown Only"]


def test_the_real_tables_hold_no_seven_renames_as_missing():
    tables = coverage.game_tables_dir()
    assert tables is not None
    missing = set(coverage.missing_uniques(tables, coverage.pob_unique_names()))
    assert not missing & {"The Immortan", "Husk of Dreams", "Brynabas", "Sekhema's Resolve Fire", "Sekhema's Resolve Cold",
                          "Sekhema's Resolve Lightning", "Splinter of Loratta", "The Road Warrior", "Reverie", "Byrnabas"}


def test_feral_two_socketed_attacks_take_turns_and_say_the_first_only_row():
    """(RESEARCH94 R93-31 (b), UNVERIFIED headline) a round makes one visage of each socketed Attack; the row: only the
    first. (a) no Mana from the visages (MEDIUM-LOW), said with its row."""
    from builder.search import models
    x0 = {k: 0.0 for k in models.ENERGY_INPUTS}
    group = {"index": 4, "level": 20, "quality": 0, "supports": [], "cap": 500.0, "cap_how": "",
             "attacks": [("Rampage", 1.0, None), ("Maul", 0.5, None)]}
    _mods, notes, _full = models.feral_invocation_model([group], 40.0, "t", x0, False, 1)
    basis = notes[0]["basis"]
    assert "R93-31" in basis and "only the first socketed Attack: 0.0314" in basis  # (3.14 Energy / 100)
    assert "MEDIUM-LOW" in basis


def test_pacify_headline_keeps_a_windows_remainder_and_names_both_rows():
    from builder.search import models
    mods, notes = models.kalisas_pacify_model([{"name": "Enfeeble", "duration": 10.0, "final": 30, "lock": 8,
                                                "how": "cast"}])
    assert abs(mods[0]["value"] + 20.0) < 1e-9
    assert "lost whole, 15.0%" in notes[0]["basis"] and "pinnacle" in notes[0]["basis"]


LINE = "Enemies which are on Full Life cannot Evade your Hits"


def test_the_item_form_of_always_hit_on_full_life_raises_each_groups_damage_by_its_misses():
    from builder.search import models
    groups = [(1, ["Rake"], 80.0, False), (2, ["Spark"], 100.0, False), (3, ["Shred"], 50.0, True)]
    mods, notes = models.full_life_cannot_evade_more([LINE], 0.25, "shield 25%", groups)
    # 25% of the fight every hit lands instead of 80%: x(1 + 0.25 x (1 / 0.8 - 1)) = x1.0625; a spell x1; the gem form
    # (Heightened Accuracy II in group 3) counted by its own reader
    assert [(m["name"], m["type"], round(m["value"], 4), m.get("group")) for m in mods] == [("Damage", "MORE", 6.25, 1)]
    assert notes[0]["entry"] == "items-full-life-enemies-cannot-evade" and "x1.0625" in notes[0]["value"]
    assert "Heightened Accuracy II" in notes[0]["value"]
    assert models.full_life_cannot_evade_more([LINE], 0.0, "", groups)[0] == []
    assert models.full_life_cannot_evade_more(["other"], 0.25, "", groups) == ([], [])
    assert models.full_life_cannot_evade_more([LINE], 0.25, "", []) == ([], [])


def test_the_item_line_is_fed_to_the_model_by_its_ledger_entry():
    from builder.ledger import model_entry
    entry = model_entry(LINE)
    assert entry is not None and entry.id == "items-full-life-enemies-cannot-evade"


def test_doedres_dark_design_has_no_grantor_so_its_open_rows_are_unreachable():
    """(RESEARCH93 R93-4, HIGH; checked again by COV73 in game 26650308's tables; patch 0.5.0)"""
    assert "TriggeredCurseZoneHazardExplosionPlayer" in coverage.NO_GRANTOR_SKILLS
    assert "0.5.0" in coverage.NO_GRANTOR_SKILLS["TriggeredCurseZoneHazardExplosionPlayer"]


def test_the_full_life_hook_takes_wanteds_own_names():
    """(COV73 fix; TRAIN169 / POE2T13219 / 12812) the hook sits in Assumptions.wanted(), where `main` is the main skill's
    NAME (main_skill()) and the build's lines are `texts`: db8088ee read `main.name` and `line_texts` there."""
    import ast
    import inspect
    import textwrap

    from builder.search.assumptions import Assumptions

    tree = ast.parse(textwrap.dedent(inspect.getsource(Assumptions.wanted)))
    assigned = {t.id for node in ast.walk(tree) if isinstance(node, ast.Assign) for t in node.targets
                if isinstance(t, ast.Name)}
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and getattr(node.func, "id", None) == "full_life_cannot_evade"]
    assert len(calls) == 1
    args = [a.id for a in calls[0].args[1:] if isinstance(a, ast.Name)]
    assert args == ["main", "texts"] and {"main", "texts"} <= assigned


def test_the_full_life_reader_takes_a_skill_name():
    from builder.search import assumptions

    class Fake:
        enemy_full_life_up = (0.5, "test")

        def call(self, name, **_kw):
            assert name == "useRates"
            return {"rates": [{"index": 1, "HitChance": 50.0}, {"index": 2}]}

        def groups(self):
            return [{"index": 1, "enabled": True, "gems": [{"name": "Rake"}, {"name": "Bleed III", "support": True}]},
                    {"index": 2, "enabled": True, "gems": [{"name": "Spark"}]},
                    {"index": 3, "enabled": False, "gems": [{"name": "Shred"}]}]

    mods, notes = assumptions.full_life_cannot_evade(Fake(), "Rake", [LINE])
    # group 1 hits 50%: x(1 + 0.5 x 1) = 50% more on Rake only; group 2 no hit chance read: 100%, x1; group 3 disabled
    assert [(m["name"], round(m["value"], 6), m["group"]) for m in mods] == [("Damage", 50.0, 1)]


def test_a_concoction_throw_at_the_ignited_boss_sends_one_mini_flask_at_its_level_ratio():
    """(RESEARCH95 R95-5b) one Mini Flask a throw at a lone Ignited boss; game sets 7613 / 7612 base multipliers."""
    from builder.search import models
    added, notes = models.mini_flask_model(1000.0, 0.8, "Explosive Concoction 80%")
    assert abs(added - 1000.0 * models.mini_flask_share(20) * 0.8) < 1e-9  # (COV78: by gem level, 20 unread)
    assert notes[0]["entry"] == "gem-stat-cov72-concoction-mini-flask-never-ignites"
    assert models.mini_flask_model(1000.0, 0.0, "none")[0] == 0.0
    from builder.ledger import entries
    assert any(e.id == models.MINI_FLASK_ENTRY for e in entries())


def test_the_mini_flask_hook_reads_the_main_flask_and_the_ignite_share(monkeypatch):
    from builder.search import assumptions

    monkeypatch.setenv("POE2_RULES", "0.5")  # (GAP3: 0.5's 1.45 / 1.85; 1.0's ratio in test_gap3)

    class Fake:
        objective = None

        def main_group(self):
            return {"index": 1}

        def groups(self):
            return [{"index": 1, "enabled": True}, {"index": 2, "enabled": True, "fullDPS": False}]

        def call(self, name, **kw):
            if name == "useRates":
                assert kw["indices"] == [1]
                return {"rates": [{"index": 1, "name": "Explosive Concoction", "stackPotential": {"Ignite": 1e9}}]}
            return {"TotalDPS": 510.0}

    added, notes, factor = assumptions.concoction_mini_flask(Fake())
    assert abs(added - 510.0 * 1.45 / 1.85) < 1e-6 and abs(factor - 1.45 / 1.85) < 1e-9  # (COV78: gem level 20)
