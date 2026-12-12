"""(TREADM1) One owner per 1.0 tree line: the four TREAD lanes (tree10read-a / -b / -c / -d) each read part of the 1.0
preview tree's lines PoB can't parse, and merged they claimed some lines twice (AUDIT76: A67-125 / A67-127 / A67-128).
A line claimed twice is either SHADOWED (the ledger takes the first active entry in sorted file order, so the other
lane's reading never runs: A67-125's false "no form" entry beat the right one, A67-127 hid PoB's own rearm MORE) or
COUNTED TWICE (two model tables reading the same line, A67-128's flask / Fissure lines). This test fails if any line
of GGG's 1.0.0 preview export (73854d1) is matched by:
- two active `pob_gap` entries that may translate a tree line (ledger.translate(line, tree=True) semantics), or two
  active `pob_wrong` entries (wrong_tree_lines takes the first);
- two of the code readers in READERS (the model tables the TREAD lanes added or widened);
except the pairs in KNOWN, each with its reason (older, main's, untouched by the TREAD lanes). Pure: no PoB.
The scratch driver scratch/treadm1/tools/overlap_all.py prints every double with these helpers."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / "data" / "ggg-tree" / "1.0.0-preview-73854d1" / "data.json"


def _plain(s: str) -> str:
    """GGG's markup off: "<tag>{text}" -> text, "[Id|Shown]" -> Shown, "[Shown]" -> Shown (AUDIT76's overlap.py)."""
    s = re.sub(r"<[^>]*>\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\[([^\]|]*)\|([^\]]*)\]", r"\2", s)
    return re.sub(r"\[([^\]]*)\]", r"\1", s)


@lru_cache(maxsize=1)
def tree_lines() -> frozenset[str]:
    """Every stat line of the 1.0 export's nodes, plain text, one per game line break."""
    if not EXPORT.exists():
        pytest.skip(f"no 1.0 export at {EXPORT}")
    found: set[str] = set()

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "stats" and isinstance(v, list):
                    for s in v:
                        if isinstance(s, str):
                            for part in s.split("\n"):
                                if part.strip():
                                    found.add(_plain(part).strip())
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(json.loads(EXPORT.read_text(encoding="utf-8")))
    return frozenset(found)


def ledger_claims(text: str) -> dict[str, list[str]]:
    """{"pob_gap" / "pob_wrong": [entry ids whose match covers this tree line]} (active entries only)."""
    from builder.ledger import entries

    found: dict[str, list[str]] = {"pob_gap": [], "pob_wrong": []}
    for e in entries():
        if e.kind == "pob_gap" and e.on_tree and e.matches(text):
            found["pob_gap"].append(e.id)
        elif e.kind == "pob_wrong" and e.pattern is not None and e.pattern.search(text):
            found["pob_wrong"].append(e.id)
    return found


def readers() -> list[tuple[str, re.Pattern]]:
    """(name, pattern) of each code table that reads tree lines into a number on its own (not through the ledger)."""
    from builder.preview import stealth
    from builder.search import models, passive_models, r10_tread_b

    found = [(f"passive_models.FLASK_USED_LINES[{k}]", row[0]) for k, row in passive_models.FLASK_USED_LINES.items()]
    found += [("models.FISSURE_CHANCE", models.FISSURE_CHANCE), ("models.FISSURE_SURPASSING", models.FISSURE_SURPASSING),
              ("models.HAZARD_REARM_LINE", models.HAZARD_REARM_LINE), ("models.FRENZY_PAST_8S", models.FRENZY_PAST_8S),
              ("models.FRENZY_SKILL_GAIN", models.FRENZY_SKILL_GAIN),
              ("models.HEAT_CONSUMING_GAIN", models.HEAT_CONSUMING_GAIN),
              ("models.CORPSE_KEEP_LINE", models.CORPSE_KEEP_LINE), ("models.REPEAT_LINE", models.REPEAT_LINE),
              ("models.BANNER_RES", models.BANNER_RES), ("r10_tread_b.CHARGE_8S", r10_tread_b.CHARGE_8S)]
    found += [(f"models.AFTERSHOCK_LINES[{i}]", row[0]) for i, row in enumerate(models.AFTERSHOCK_LINES)]
    found += [(f"stealth.STEALTH_SIDE_LINES[{i}]", row[0]) for i, row in enumerate(stealth.STEALTH_SIDE_LINES)]
    # (R10 NEWS4) the Ambush's Darkness cap and the detection-range note (stealth.ambush_inputs / stealth_side)
    found += [("stealth.MAX_DARKNESS_LINE", stealth.MAX_DARKNESS_LINE), ("stealth.DETECTION_LINE", stealth.DETECTION_LINE)]
    return found


def reader_claims(text: str) -> list[str]:
    return [name for name, pattern in readers() if pattern.match(text)]


# Doubles older than the TREAD lanes (main's, AUDIT76 pass 313: "13 other doubly-claimed lines are older"), each kept
# with its reason; a new double is not allowed here without one.
KNOWN: dict[frozenset, str] = {
    frozenset({"model-mechc82-recovery-per-missing-life", "passives-mechc82-wildwood-persistence"}):
        "main's (MECHC82, on ggg-1 2dce2cd40): both replace [] for the same recovery.py Wildwood model; one reader",
    frozenset({"play-row-sprint-lines", "no-effect-movement-speed"}):
        "main's (items-cov45 / pob-gaps-no-effect): both read nothing into PoB (a play row / no effect on a boss fight)",
    frozenset({"model-read-poba4-killed-recently", "no-effect-movement-speed"}):
        "main's (pob-audit-4 / pob-gaps-no-effect): Movement Speed, no PoB modifier either way",
    frozenset({"archon-no-boss-damage", "no-effect-movement-speed"}):
        "main's (custom-models / pob-gaps-no-effect): Movement Speed, no PoB modifier either way",
    frozenset({"model-read-reloaded-recently-ammunition", "uniques-rampart-raptor-ammo"}):
        "main's (MECHB31): PoB's split first half; the model-read entry sorts first and reloaded_recently_model reads "
        "the joined line (its note: Rampart Raptor's two-line form too); the unique's rewording never runs on the tree",
}


def doubles() -> list[tuple[str, str, list[str]]]:
    out = []
    for text in sorted(tree_lines()):
        for kind, ids in ledger_claims(text).items():
            if len(ids) > 1 and frozenset(ids) not in KNOWN:
                out.append((kind, text, ids))
        names = reader_claims(text)
        if len(names) > 1 and frozenset(names) not in KNOWN:
            out.append(("reader", text, names))
    return out


def test_one_owner_per_1_0_tree_line():
    found = doubles()
    assert not found, "1.0 tree lines claimed twice:\n" + "\n".join(f"{k} | {t} -> {ids}" for k, t, ids in found)


# Readers that may read a line whose winning ledger entry ALSO gives PoB lines, each by design (TREADM1, checked
# 11 Dec 2026 on the merged tree10read-all): a new reader reading a line PoB already counts must be added here with
# its reason, or it counts the line twice (AUDIT77 A67-130's shape).
READER_WITH_POB = {
    "r10_tread_b.CHARGE_8S": "charge_8s_model adds only (window share - PoB's stopgap share) on the tread-b stopgaps",
    "models.AFTERSHOCK_LINES[0]": "aftershock_chance feeds Jagged Ground's uptime (assumptions.py's Jagged II), not DPS",
    # (RECHECK2: 1.0's Mace / any-Slam words drop "additional" (27312575 stat_descriptions.csd); aftershock_model's DPS
    # "more" brings the hits to 1 + A AGAINST the ledger's tread3-aftershock-*-surpassing "more DPS" (ledger_slam_mores),
    # as it does for 0.5's aftershock-chance-mace / -any: one count, plus the ailment / delay corrections)
    "models.AFTERSHOCK_LINES[2]": "aftershock_model replaces the ledger's more DPS (ledger_slam_mores), not on top",
    "models.AFTERSHOCK_LINES[4]": "aftershock_model replaces the ledger's more DPS (ledger_slam_mores), not on top",
    "models.AFTERSHOCK_LINES[5]": "aftershock_model replaces the ledger's more DPS (ledger_slam_mores), not on top",
    "models.HAZARD_REARM_LINE": "hazard_rearm counts Hazard triggers (hazard_sources); 0 for the Permafrost cone",
    "models.REPEAT_LINE": "repeat_echo_model's Repeat / Echo interaction correction (REPEAT_ECHO_ENTRIES names it)",
}


def test_readers_skip_lines_pob_already_counts():
    from builder.ledger import translate

    found = []
    for text in sorted(tree_lines()):
        names = [n for n in reader_claims(text) if n not in READER_WITH_POB]
        hit = translate(text, tree=True) if names else None
        if hit and hit[1]:
            found.append(f"{text} | readers {names} | ledger {hit[0].id} {hit[1]}")
    assert not found, "1.0 tree lines a code reader reads while PoB gets the ledger's lines too:\n" + "\n".join(found)
