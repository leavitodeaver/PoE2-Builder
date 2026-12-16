"""PARSE11: the unread 1.0 unique downsides (scratch/parse9/unread_10.tsv)."""
from __future__ import annotations

import json
from pathlib import Path

from builder import ledger

ROOT = Path(__file__).resolve().parents[1]


def _tool_raw(name: str) -> str:
    uniques = json.loads((ROOT / "builder/data/tool_uniques.json").read_text(encoding="utf-8"))["uniques"]
    u = next(u for u in uniques if u["name"] == name)
    return u.get("raw_1_0") or u["raw"]


def test_zerphis_less_regen_reads_as_less_not_more():
    """The tool's '(-50-0)% less' is PoB's 25% MORE at the mid roll (POE2T31119): the game's '(0-50)% less' instead."""
    entry, line = ledger.wrong("(-50-0)% less Life Regeneration Rate", "Zerphi's Serape")
    assert entry.id == "parse11-wrong-zerphi-less-regen" and line == "(0-50)% less Life Regeneration Rate"
    # the game's own text is left alone, and so is the plain reduced line
    assert ledger.wrong("(0-50)% less Life Regeneration Rate") is None
    assert ledger.wrong("(-30-30)% reduced Life Regeneration rate") is None


def test_zerphis_corrected_raw_keeps_the_range_tag():
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    raw = _tool_raw("Zerphi's Serape")
    if "(-50-0)% less Life Regeneration Rate" not in raw:  # (ITEMS wrote the game's text: the entry is dormant)
        return
    fixed = Context(make_payload(BuildRequest(main_skill="Spark"))).corrected_raw("Zerphi's Serape", raw).split("\n")
    assert "{range:0.5}(0-50)% less Life Regeneration Rate" in fixed
    assert not any("(-50-0)" in l for l in fixed)


# --- Hiltless: the self hit on every Attack use (parse11_lines.attack_self_hit) --------------------------------------
from builder.search import parse11_lines  # noqa: E402

SELF_HIT = "Take Physical Damage equal to 8% of your maximum Life when you use an Attack"
BLOOD = "Physical damage taken this way causes Blood Loss"


def test_attack_self_hit_from_the_builds_own_attack_uses():
    lost, notes = parse11_lines.attack_self_hit([SELF_HIT, BLOOD], 2.5, 2000, "the main skill 2.50/s")
    assert lost == 2.5 * 0.08 * 2000 == 400.0
    assert notes[0]["label"] == parse11_lines.ATTACK_SELF_HIT_LABEL and "Blood Loss" in notes[0]["basis"]
    # no Attack used: 0, said; no line: nothing
    lost0, notes0 = parse11_lines.attack_self_hit([SELF_HIT], 0.0, 2000, "no Attack skill used: 0")
    assert lost0 == 0.0 and "No Attack used: 0" in notes0[0]["basis"]
    assert parse11_lines.attack_self_hit(["+10 to Strength"], 3.0, 2000, "") == (0.0, [])
    # two copies add
    assert parse11_lines.attack_self_hit([SELF_HIT, SELF_HIT], 1.0, 1000, "")[0] == 160.0


class _Ctx:
    gems = {"Boneshatter": {"support": False}, "Fireball": {"support": False}, "Earthquake": {"support": False},
            "Brutality": {"support": True}}


class _UsesBuild:
    ctx = _Ctx()

    def call(self, name, **kw):
        if name == "groups":
            return {"mainSocketGroup": 1, "groups": [
                {"index": 1, "gems": [{"name": "Boneshatter"}, {"name": "Brutality"}]},
                {"index": 2, "gems": [{"name": "Earthquake"}]},
                {"index": 3, "gems": [{"name": "Fireball"}]}]}
        if name == "useRates":
            return {"rates": [{"index": i, "cooldown": 0, "duration": 0} for i in kw["indices"]]}
        raise AssertionError(name)


def test_skill_uses_typed_counts_the_main_and_other_attacks(monkeypatch):
    from builder.search import assumptions, conditions

    types = {"Boneshatter": ["Attack", "Melee"], "Earthquake": ["Attack", "Slam"], "Fireball": ["Spell"]}
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: types.get(name, []))
    monkeypatch.setattr(assumptions.models, "press_choices", lambda build: {})
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (0.5, "chosen", False))
    total, how = assumptions.skill_uses_typed(_UsesBuild(), "Boneshatter", 1.5, "Attack")
    assert total == 2.0 and "Earthquake" in how and "Fireball" not in how and "Attack skill uses/s" in how
    total, how = assumptions.skill_uses_typed(_UsesBuild(), "Boneshatter", 1.5, "Chaos")
    assert total == 0.0 and how == "no Chaos skill used: 0"


def test_the_self_hit_line_is_model_read_so_items_are_rescored():
    assert ledger.model_entry(SELF_HIT).id == "parse11-model-attack-self-hit"
