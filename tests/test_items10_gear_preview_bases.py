"""ITEMS10 (TRAINFIX_12DEC (1)): Gear installs the 1.0 preview content, its item bases too, into its engine's PoB, so a
preview unique on a 1.0-only base (Seven-League Step on Featherweight Boots) never reaches itemDeltas with no base
(CalcSetup 1229). The real-PoB proof is test_searchc1_sockets.test_fill_empty_sockets_the_items_it_adds."""
from __future__ import annotations

import random
from types import SimpleNamespace

from builder import preview
from builder.search.gear import Gear, SlotSpec


def _build(engine):
    ctx = SimpleNamespace(request=SimpleNamespace(preview_1_0=True))
    return SimpleNamespace(engine=engine, ctx=ctx)


def test_gear_installs_the_preview_content_into_a_lua_engine(monkeypatch):
    seen = []
    monkeypatch.setattr(preview, "install", lambda engine, request: seen.append((engine, request)) or True)
    engine = SimpleNamespace(lua=SimpleNamespace(run=lambda *a: None))
    build = _build(engine)
    try:
        Gear(build, SlotSpec("Wand"), None, random.Random(0))
    except Exception:  # (the rest of the constructor reads a real context; only the install matters here)
        pass
    assert seen and seen[0][0] is engine and seen[0][1] is build.ctx.request


def test_a_stand_in_engine_without_lua_is_left_alone(monkeypatch):
    seen = []
    monkeypatch.setattr(preview, "install", lambda engine, request: seen.append(engine) or True)
    try:
        Gear(_build(SimpleNamespace()), SlotSpec("Wand"), None, random.Random(0))
    except Exception:
        pass
    assert not seen


def test_every_preview_base_row_names_a_template_base():
    rows = preview.base_rows()
    assert {"Featherweight Boots", "Chronal Sceptre"} <= {row["name"] for row in rows}
    assert all(row.get("like") for row in rows)


def test_a_template_base_is_offered_under_both_its_names():
    """(TRAIN179B 13 Dec 01:10, 'preview_1_0: no base Montante') the install tries the name as given, then its 1.0 and
    0.5 names (GAP4's table where the branch has it), so an engine on either PoB data finds the template."""
    from builder.preview.lua import installer, like_names

    assert like_names("Rawhide Boots") == ["Rawhide Boots"]  # (not renamed)
    try:
        from builder.renames10 import base_renames
    except ImportError:
        base_renames = None
    if base_renames is not None:
        assert like_names("Ultra Greatsword") == ["Ultra Greatsword", "Montante"]
        assert like_names("Montante") == ["Montante", "Ultra Greatsword"]
    assert "likes" in installer()


def test_no_template_is_a_name_1_0_swaps():
    """(AUDIT91 A67-248) A base name that is both a 0.5 name and a DIFFERENT base's 1.0 name (Greatbow <-> Double Limb
    Bow ...) would make like_names' 'first name the engine holds' copy the wrong base on the other data version: no
    preview template may be one. Read from GAP4's table where the branch has it (none to check without it)."""
    import pytest

    try:
        from builder.renames10 import base_renames
    except ImportError:
        pytest.skip("no GAP4 base table on this branch")
    table = base_renames()
    swapped = set(table) & set(table.values())
    assert len(swapped) == 11  # (AUDIT91's count on t179g: Arcane Raiment ... Spike Trap)
    likes = {row["like"] for row in preview._uniques_file().get("bases") or [] if row.get("like")}
    assert not likes & swapped, f"preview templates that 1.0 swaps: {sorted(likes & swapped)}"
