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


# --- Zerphi's Serape's Soul lines (parse11_lines.soul_life; soul_eater_average's held share) --------------------------
LOSS = "Lose 1% of Life per second while you have a Soul"
REGEN = "3% increased Life Regeneration Rate per Soul"


def test_soul_life_lines_from_the_souls_held():
    lines, notes = parse11_lines.soul_life([LOSS, REGEN], 12.0, 0.6, 20.0, 0.9)
    assert lines == [("Lose 1% of Life per second", 0.6), ("1% increased Life Regeneration Rate", 36.0)]
    assert notes[0]["label"] == parse11_lines.SOUL_LIFE_LABEL and "90%" in notes[0]["basis"]
    # the game's wording of the loss line too; no Soul held: no loss, said
    lines, notes = parse11_lines.soul_life(["Lose 1% of maximum Life per second while you have a Soul"], 0.0, 0.0)
    assert lines == [] and "No Soul held" in notes[0]["basis"]
    assert parse11_lines.soul_life(["Soul Eater"], 5.0, 1.0) == ([], [])


def test_soul_eater_average_reports_the_share_holding_a_soul():
    from builder.search import assumptions

    out: dict = {}
    # one soul eaten every 2 s all fight: never 4 s without, so a soul is held from the first eat on (t = 2 s of 100 s)
    avg = assumptions.soul_eater_average(100.0, None, 0.5, 0.5, out=out)
    assert avg > 0 and 0.97 <= out["held"] <= 0.99
    # nothing eaten, nothing carried: none held
    out = {}
    assert assumptions.soul_eater_average(100.0, None, 0.0, 0.0, out=out) == 0.0 and out["held"] == 0.0
    # 10 carried in, none eaten: lost one every 0.5 s from the start (the walk-in's 4 s long over): held 5 s of 100
    out = {}
    assumptions.soul_eater_average(100.0, None, 0.0, 0.0, start=10, out=out)
    assert 0.04 <= out["held"] <= 0.06


def test_the_soul_lines_are_model_read():
    assert ledger.model_entry(LOSS).id == "parse11-model-soul-life-loss"
    assert ledger.model_entry("Lose 1% of maximum Life per second while you have a Soul").id == "parse11-model-soul-life-loss"
    assert ledger.model_entry(REGEN).id == "parse11-model-soul-regen-per"


# --- Seske's Spoon: Mana when you Kill with a Critical Hit (recovery.on_kill's crit_kill) -----------------------------
def test_crit_kill_mana_from_the_builds_add_kills_and_crits():
    from builder.search import recovery

    line = "Recover 27 Mana when you Kill an Enemy with a Critical Hit"
    income = recovery.Income()
    recovery.on_kill(income, {"Life": 1000, "Mana": 500}, [line], 2.0, (0.25, "test"))
    assert income.rates["ManaOnKillRecovery"] == 27 * 2.0 * 0.25
    # a lone boss: no kills, 0; no crit read: 0
    income = recovery.Income()
    recovery.on_kill(income, {"Life": 1000, "Mana": 500}, [line], 0.0, (0.25, "test"))
    assert income.rates["ManaOnKillRecovery"] == 0.0
    income = recovery.Income()
    recovery.on_kill(income, {"Life": 1000, "Mana": 500}, [line], 2.0)
    assert income.rates["ManaOnKillRecovery"] == 0.0


# --- Hand of Weeping Black's "Has No Spirit", The Leviathan's "You have no Lightning Resistance" ----------------------
def test_no_spirit_and_no_lightning_resistance_stand_ins():
    entry, lines = ledger.translate("Has No Spirit")
    assert entry.id == "parse11-gap-no-local-spirit" and lines == ["100% reduced Spirit"] and entry.on_items
    entry, lines = ledger.translate("You have no Lightning Resistance")
    assert entry.id == "parse11-gap-no-lightning-resistance" and lines == ["mod:LightningResist OVERRIDE 0"]
    assert ledger.item_lines(lines) == ["LedgerMod:LightningResist OVERRIDE 0"]
    assert ledger.RAW_MOD.match("mod:LightningResist OVERRIDE 0")


# --- Ako's Answer: its Hits don't count towards a Tempest Bell's Hit cap (models.BELL_WEAPON_UNCOUNTED) ----------------
AKO = "Hits with this weapon do not count towards the number of Hits Bells take to destroy"


def test_akos_answer_lifts_the_bell_hit_cap_to_its_duration():
    from builder.search import models

    # a fast Area builder: 10 Hits a Bell bind (6 s / 0.3 s = 20 shockwaves possible)
    args = (0.5, 2.0, ("Tempest Flurry", 20.0, 100.0, True), 100.0, 50.0, 6.0)
    _, capped = models.tempest_bell_model(*args, [])
    _, ako = models.tempest_bell_model(*args, [AKO])
    assert float(ako[0]["value"].lstrip("x")) > float(capped[0]["value"].lstrip("x"))
    assert "20 shockwaves" in ako[0]["basis"] and "10-Hit cap: 10" in ako[0]["basis"]
    # a slow builder never reaches the cap: the line moves nothing
    slow = (0.1, 2.0, ("Tempest Flurry", 0.6, 100.0, True), 100.0, 50.0, 6.0)
    assert models.tempest_bell_model(*slow, [AKO])[0] == models.tempest_bell_model(*slow, [])[0]
