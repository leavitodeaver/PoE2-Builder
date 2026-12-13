"""RECHECK2 (11 Dec 2026): pure tests for the 1.0 readings re-checked against the installed build 27312575."""
from __future__ import annotations

import pytest


def test_poison_on_you_lasts_4_seconds_under_1_0(monkeypatch):
    """KeywordPopups Poison "lasts 4 seconds by default" and GameConstants BasePoisonDuration 4 in 27312575 (0.5: 2 s in
    both). A Poison on you (an item's "+N% chance to be Poisoned" downside) lasts 4 s under the 1.0 rules, 2 s under 0.5's;
    the share a second (PoisonHitDamagePercentPerMinute 1200 = 20%) is unchanged."""
    from builder.search import boss_hits

    monkeypatch.setattr(boss_hits, "skill_hits", lambda name=None, adds=False: [])
    monkeypatch.setattr(boss_hits, "kind_hit", lambda stats, kind, name=None: (1.0 if kind == "Physical" else 0.0, 0.0))
    monkeypatch.setattr(boss_hits, "type_shares", lambda name: {"Physical": 1.0})
    monkeypatch.setattr(boss_hits, "mean_hits", lambda name: {"Physical": 1000.0})
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 1.0)
    monkeypatch.setattr(boss_hits, "deflect_kept", lambda stats, what: (1.0, ""))
    monkeypatch.setattr(boss_hits, "life_reach", lambda stats, kind="Physical": (1.0, 1.0, ""))
    texts, stats = ["+20% chance to be Poisoned"], {"enemySkillTime": 2.0}

    def length() -> float:
        notes = boss_hits.self_ailments(texts, stats)[3]
        return next(n[boss_hits.DOT_UPTIME_KEY][2] for n in notes if boss_hits.DOT_UPTIME_KEY in n)

    monkeypatch.setenv("POE2_RULES", "1.0")
    assert boss_hits.poison_seconds() == 4.0 and length() == pytest.approx(4.0)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert boss_hits.poison_seconds() == 2.0 and length() == pytest.approx(2.0)


def test_movement_speed_penalty_lines_have_one_owner():
    """(RECHECK2, the manager 10:32: an overcount risk) the plain "N% increased / reduced / more / less Movement Speed
    Penalty from using Skills while moving" lines belong to POBAFIX5's model entry alone; no-effect-movement-speed keeps
    the conditional wordings and the other movement-only lines."""
    import re
    from pathlib import Path

    import yaml

    root = Path(__file__).resolve().parents[1] / "ledger" / "entries"
    entries = {e["id"]: e for f in ("models-pobafix5.yaml", "pob-gaps-no-effect.yaml")
               for e in yaml.safe_load((root / f).read_text(encoding="utf8"))}
    model = re.compile(entries["model-pobafix5-action-move-penalty-lines"]["match"])
    none = re.compile(entries["no-effect-movement-speed"]["match"])
    for line in ("5% increased Movement Speed Penalty from using Skills while moving",
                 "(10-15)% reduced Movement Speed Penalty from using Skills while moving",
                 "40% less Movement Speed Penalty from using Skills while moving"):
        assert model.search(line) and not none.search(line), line
    for line in ("5% reduced Movement Speed Penalty from using Fire Skills while moving", "10% increased Movement Speed",
                 "20% reduced Movement Speed Penalty from using Skills while moving while Actively Blocking"):
        assert none.search(line) and not model.search(line), line


def test_freeze_surpassing_consume_line_counts_once(monkeypatch):
    """(the manager's 12:55 ruling for TRAIN178) "N% Surpassing chance per monster Power for Freeze you inflict to be
    Consumable +1 time" had two readers once main met RECHECK4's conditions.consume_extras: now ONE (main's
    r10_models10.freeze_extra_consumes in models.consumes_to_remove); consume_extras skips it. A build carrying it and a
    fixed +1 line: 3 + 1 + 1 = 5 Consumes (not 6). Surpassing at its expected value (7.5% x 20 = 1.5, no floor). One
    ledger owner per line."""
    import re
    from pathlib import Path

    import pytest
    import yaml

    from builder import rules10
    from builder.search import conditions, models

    monkeypatch.setattr(rules10, "on", lambda: True)
    surpass = "5% Surpassing chance per monster Power for Freeze you inflict to be Consumable +1 time before being removed"
    fixed = "Freeze you inflict can be Consumed +1 times before being removed"
    texts = [surpass, fixed]
    stats = {"_texts": texts, conditions.CONSUME_EXTRA: conditions.consume_extras(texts)}
    assert stats[conditions.CONSUME_EXTRA] == {"Freeze": 1}
    assert models.consumes_to_remove("Freeze", stats) == pytest.approx(5.0)
    assert models.consumes_to_remove("Pin", stats) == pytest.approx(3.0)
    half = "7.5% Surpassing chance per monster Power for Freeze you inflict to be Consumable +1 time before being removed"
    assert models.consumes_to_remove("Freeze", {"_texts": [half]}) == pytest.approx(4.5)  # (150%: 1.5, not 1)
    assert models.consumes_to_remove("Freeze", 2) == 5  # (RECHECK4's callers: a number is `extra`)
    owners = []
    for f in sorted((Path(__file__).resolve().parents[1] / "ledger" / "entries").glob("*.yaml")):
        for e in yaml.safe_load(f.read_text(encoding="utf8")) or []:
            if isinstance(e, dict) and e.get("match") and e.get("status") != "retired" \
                    and not e.get("skill"):  # (skill-scoped gem_stat entries own no tree line)
                try:
                    if re.search(e["match"], surpass):
                        owners.append(e["id"])
                except re.error:
                    pass
    assert owners == ["tree10-models-freeze-extra-consume"], owners


def test_ascendancy_budget_leaves_choose_one_options_out(monkeypatch):
    """(AUDIT83 A80-29, the manager's 21:17) the ascendancy round's over-budget check (21d415923) and new_nodes.choose
    count the points an allocation costs: a choose-one OPTION node (isMultipleChoiceOption) is its parent's choice,
    no point of its own, so an in-budget Acolyte of Chayula holding an option isn't over budget."""
    import pytest

    from builder.data import GameData
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.tree import Tree

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    ctx = Context(make_payload(BuildRequest(main_skill="Ice Shot")))
    tree = Tree.__new__(Tree)
    tree.ctx = ctx
    start, adjacency = ctx.ascendancy_graph("Acolyte of Chayula")
    nodes = ctx.nodes
    parent = next(i for i in adjacency if nodes[i].get("isMultipleChoice"))
    option = next(j for j in adjacency[parent] if nodes[j].get("isMultipleChoiceOption"))
    plain = [i for i in adjacency if i not in (start, parent) and not nodes[i].get("isMultipleChoiceOption")
             and not nodes[i].get("isMultipleChoice")][:3]
    assert tree.ascendancy_spent([parent, option, *plain]) == 1 + len(plain)
    assert tree.ascendancy_spent([]) == 0
