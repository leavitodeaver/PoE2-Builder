"""(U320) Every gem the search or the request form offers under the 1.0 rules is one the live game has: an item of its name in the
game's files, or a live source in our own reading of them."""
import json
import unicodedata

import pytest

from builder import ROOT, preview, rules10
from builder.pob import data10
from tests.test_search import context

ITEMS = ROOT / "data" / f"game-{data10.manifest().get('game_build')}" / "tables" / "BaseItemTypes.json"
pytestmark = pytest.mark.skipif(not (rules10.on() and data10.active() and ITEMS.is_file()),
                                reason="the 1.0 rules, on the live build's exported tables")


def plain(name: str) -> str:
    """Without accents: the game writes Mórrigan's Insight and Oisín's Oath, Path of Building Morrigan's and Oisin's."""
    return "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))


@pytest.fixture(scope="module")
def there():
    rows = [r for r in json.loads(ITEMS.read_text(encoding="utf-8")) if "/SkillGem" in r["Id"] or "/SupportGem" in r["Id"]]
    names = {plain(r["Name"]) for r in rows}
    templates = {r["Id"].rsplit("/", 1)[-1] for r in rows if "{0}" in r["Name"]}  # ("Spectre: {0}", "Companion: {0}")
    live = data10._live_table()[1] or {}

    def known(name: str, gem_id: str = "") -> bool:
        return plain(name) in names or gem_id.rsplit("/", 1)[-1] in templates or bool(
            str((live.get(name) or {}).get("status")).startswith("live") and live[name].get("sources"))

    assert len(names) > 1000 and known("Fireball") and not known("Rending Blade") and not known("Galvanising Blades")
    return known


def test_every_gem_the_search_offers_is_in_the_game(there):
    gems = context(level=90).gems
    assert len(gems) > 800
    assert not sorted(name for name, gem in gems.items() if not there(name, str(gem.get("id") or "")))


def test_every_preview_gem_is_in_the_game(there):
    names = preview.names()
    assert not sorted(n for n in names if not there(n)) and not preview.OLD_NAMES & names
    listed = preview.option_lists()
    assert set(listed["skills"]) | set(listed["supports"]) == names
    assert {"Impaling Blade II", "Impaling Blade III"} <= names


def test_the_old_names_are_the_earlier_rules_own(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert preview.OLD_NAMES <= preview.names()
