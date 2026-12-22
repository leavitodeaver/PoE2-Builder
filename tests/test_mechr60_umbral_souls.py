"""(MECHR60, FRESH_AUDIT C7) Umbral Well's eight Umbral Souls give 1.0's buffs, not PoB's 0.5 kinds: pure checks of the
bridge's table and the row's words against the game's own keyword text (LichSkeletalBuff) of the build PoB's 1.0 data is
made from. Real PoB: test_mechr60_umbral_souls_engine.py."""
import json
import re
from pathlib import Path

import pytest

from builder.search import models

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
WELL = ["Skeletal Minions you would create instead grant you Umbral Souls for each Minion you would have created"]
KINDS = {  # the buff's words -> the PoB modifier its own parser gives the same words
    "Block chance": ("BlockChance", "INC"), "Pierce a target": ("PierceChance", "BASE"),
    "maximum Energy Shield": ("EnergyShield", "INC"), "Ignite Magnitude": ("AilmentMagnitude", "INC"),
    "Mana Regeneration Rate": ("ManaRegen", "INC"), "Extra Cold Damage": ("DamageGainAsCold", "BASE"),
    "Immobilisation buildup": ("EnemyImmobilisationBuildup", "INC"), "Impale Magnitude": ("ImpaleEffect", "INC")}


def _bridge_souls():
    block = BRIDGE.split("BRIDGE_R10.UMBRAL_SOULS = {", 1)[1].split("\n}\n", 1)[0]
    rows = re.findall(r'(\w+) = \{ stat = "(\w+)", kind = "(\w+)", size = (\d+),(?: keyword = "(\w+)",)? words = "([^"]+)"',
                      block)
    return {r[0]: {"stat": r[1], "kind": r[2], "size": float(r[3]), "keyword": r[4], "words": r[5]} for r in rows}


def _game_souls():
    current = ROOT / "data" / "pob-data-1_0" / "current.txt"
    if not current.is_file():
        pytest.skip("no 1.0 PoB data")
    build = current.read_text(encoding="utf-8").strip().removeprefix("game-")
    for folder in (f"game-{build}", f"snapshot-{build}"):
        path = ROOT / "data" / folder / "tables" / "KeywordPopups.json"
        if path.is_file():
            break
    else:
        pytest.skip(f"no KeywordPopups for {build}")
    text = next(r["Definition"] for r in json.loads(path.read_text(encoding="utf-8")) if r["Id"] == "LichSkeletalBuff")
    text = re.sub(r"\[([^\]|]*\|)?([^\]]*)\]", r"\2", text)
    rows = re.findall(r"Skeletal ([A-Z][A-Za-z ]+?)s grant (\+?(\d+)% [^.]+)\.", text)
    return {f"Skeletal {name}": (words, float(size)) for name, words, size in rows}


def test_the_bridge_gives_the_games_eight_buffs():
    souls, game = _bridge_souls(), _game_souls()
    assert len(souls) == len(game) == 8
    for gem, (words, size) in game.items():
        soul = souls[gem.replace(" ", "")]
        assert soul["size"] == size, gem
        kind = next(v for k, v in KINDS.items() if words.endswith(k))
        assert (soul["stat"], soul["kind"]) == kind, (gem, words)
        assert soul["words"].replace("%g%%", f"{size:g}%") == words, gem
    assert souls["SkeletalArsonist"]["keyword"] == "Ignite"


def test_no_soul_gives_speed_or_damage_increases():
    """0.5's Reaver gave Skill Speed, its Warrior and Storm Mage Damage: none of the 1.0 eight does."""
    assert not {s["stat"] for s in _bridge_souls().values()} & {"Speed", "Damage", "AreaOfEffect", "ProjectileSpeed"}


def test_the_call_sits_in_front_of_pobs_own_list():
    path = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Modules" / "CalcPerform.lua"
    if not path.is_file():
        pytest.skip("no PoB checkout")
    source = path.read_text(encoding="utf-8")
    assert source.count('if variantId == "SkeletalWarrior" then') == 1  # what installCharmCap's patch looks for
    at = source.index('if variantId == "SkeletalWarrior" then')
    before = source[source.rindex("UmbralWell\")", 0, at):at]
    for name in ("local variantId", "local buffValue", "local count", "local minionName"):
        assert name in before  # the call's arguments are in reach


@pytest.mark.parametrize("rules,want,never", [
    ("1.0", "20% increased Impale Magnitude", "Skill Speed"), ("0.5", "6% increased Skill Speed", "Impale Magnitude")])
def test_the_row_says_what_each_soul_gives(monkeypatch, rules, want, never):
    monkeypatch.setenv("POE2_RULES", rules)
    reaver = models.Skill.of({"name": "Skeletal Reaver", "group": 2, "types": ["Minion"],
                              "summon": {"limit": 3, "persistent": True}})
    _, notes = models.umbral_gone([reaver], WELL)
    assert want in notes[0]["basis"] and never not in notes[0]["basis"]


def test_the_row_names_every_kind_of_soul():
    table = models.UMBRAL_SOULS_10 if models.rules10.on() else models.UMBRAL_SOULS_05
    skills = [models.Skill.of({"name": gem, "group": i, "types": ["Minion"], "summon": {"limit": 1, "persistent": True}})
              for i, gem in enumerate(table, 1)]
    _, notes = models.umbral_gone(skills, WELL)
    for gem, words in table.items():
        assert f"{gem} {words}" in notes[0]["basis"]


def test_the_rows_words_are_the_games(monkeypatch):
    for gem, (words, size) in _game_souls().items():
        ours = models.UMBRAL_SOULS_10[gem]
        assert f"{size:g}%" in ours
        assert next(k for k in KINDS if words.endswith(k)).split()[0].lower() in ours.lower()
