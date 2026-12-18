"""MECHPLAN1 (18 Dec 2026): the 47 1.0 mechanics that had lines and no plan over the overlay each take a plan (a
catalog entry's term or a family pattern), and Whispers of the Damned reads its gem's own Chaos gain."""

import re
from types import SimpleNamespace

import pytest
import yaml

from builder.ledger import mechanics

# FIXUP11's list (test_mechanics over the 1.0 overlay, 17 Dec)
FORTY_SEVEN = """Blades, Dash, Fire Infusion, Stealth, Main Hand, Ambushing Hits, Blocking, Dark Whispers, Ready Stance,
Empowered Slams, Rain Skills, Electrified, Doubled, Armour to Allies, Resistance of Enemies, Sunder Fully Broken,
Bleeding Duration, Vampirically Boosted, Lunaris Boosted, Chance to Rearm, Honour, Branch, Weapon Penetrate, Summoned
Totems, Hits Shatter, Fire Rune, Standard, Agnar, Hobble, Verisium Sentry, Whirlwinds, Broken Stance Magnitude, Shade
Limit, Link Skills, Bulwark, Tempered, Ancestral Bond, Avatar of Fire, Crimson Assault, Hinder Aura, Merging, Proximal
Tangibility, Shroud Walker, Umbral Souls, Unravelling, Weapon Set Passive Skill Points, Whispers of Doom"""


def _planned(name: str, entries: list[dict], families: dict) -> str | None:
    """The catalog id whose plan the automatic mechanic `name` takes (mechanics.build's rule), or None."""
    for entry in entries:
        if name.lower() in {n.lower() for n in [entry["name"], *(entry.get("terms") or [])]}:
            return entry["id"]
    ids = {e["id"] for e in entries}
    return next((fam for fam, pat in families.items() if fam in ids and re.fullmatch(pat, name, re.I)), None)


def test_every_one_of_the_47_takes_a_plan():
    entries = mechanics.catalog_entries()
    families = yaml.safe_load((mechanics.MECH_DIR / "families.yaml").read_text(encoding="utf-8"))
    names = [n.strip() for n in FORTY_SEVEN.replace("\n", " ").split(",")]
    assert len(names) == 47
    missing = [n for n in names if not _planned(n, entries, families)]
    assert not missing, missing
    by_id = {e["id"]: e for e in entries}
    # spot checks: each lands on the model that reads it (scratch/mechplan1/plans.tsv). (TRAIN186: main's UI14
    # bcd7cbe7a planned the same 47 first; the merge keeps its entries and adds MECHPLAN1's extra terms to them, so the
    # boosts land on UI14's strike-boosts-10 and Hobble on its hobble entry)
    assert _planned("Stealth", entries, families) == "stealth-ambush"
    assert _planned("Lunaris Boosted", entries, families) == "strike-boosts-10"
    assert _planned("Vampirically Boosted", entries, families) == "strike-boosts-10"
    assert _planned("Fire Infusion", entries, families) == "infusions"
    assert _planned("Sunder Fully Broken", entries, families) == "armour-break"
    assert _planned("Hobble", entries, families) == "hobble"
    assert all(by_id[_planned(n, entries, families)].get("plan") for n in names)


def test_the_new_family_patterns_take_no_older_mechanic_away():
    # the families are tried in file order: a pattern added at a family's end must not capture a name an EARLIER
    # family took before (their plans would change). Names from the existing patterns' own alternatives.
    entries = mechanics.catalog_entries()
    families = yaml.safe_load((mechanics.MECH_DIR / "families.yaml").read_text(encoding="utf-8"))
    for name, fam in (("Shatter", "ailment-thresholds"), ("Stun", "heavy-stun"), ("Totems", "minions-totems"),
                      ("Infusion", "infusions"), ("Aftershock", "aftershock"), ("Banner Skills", "glory")):
        assert _planned(name, entries, families) == fam, name


def _fake(levelstats: dict | None):
    rows = [{"name": "Whispers of the Damned", "levelStats": levelstats}] if levelstats is not None else []
    return SimpleNamespace(call=lambda name, **_: {"skills": rows})


def test_whispers_reads_its_gems_chaos_gain_by_level_and_quality():
    # 1.0 WhispersOfTheDamnedPlayer (overlay game-27491293 act_dex.lua 17775): 30 at level 1 .. 49 at 20, +0.5 a
    # quality point: a level-20 / 20% gem gains 59%, where the constant read 42% (the preview's level 13): an UNDER
    from builder.preview import whispers

    assert whispers.chaos_gain(_fake({whispers.WHISPERS_GAIN_STAT: 59}))[0] == 59
    assert whispers.chaos_gain(_fake({whispers.WHISPERS_GAIN_STAT: 30}))[0] == 30  # (level 1: was an OVER at 42)
    value, how = whispers.chaos_gain(_fake({}))
    assert value == pytest.approx(42.0) and "not read" in how  # (0.5 data / the preview gem: the old constant)
    assert whispers.chaos_gain(_fake(None))[0] == pytest.approx(42.0)
