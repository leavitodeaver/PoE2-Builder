"""ITEMS14 (13 Dec 2026; AUDIT92 HOLD A67-286): a base the 1.0 export holds takes the export's implicit text and no
second copy of a line in the notes' wording (items10.implicit_10); A67-287: the 1.0 Pierce / Chain implicit wordings
reach PoB through the ledger."""
import re

from builder.search import items10, models


def lines(name: str, kind: str) -> list[str]:
    return [x for x in (items10.implicit_10({"name": name, "type": kind, "implicit": None}).get("implicit") or "").split("\n")
            if x]


def test_the_six_maces_carry_their_implicit_once(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert lines("Morning Star", "One Hand Mace") == ["(15-20)% chance to Sunder Fully Broken Armour on hit"]
    assert sum(bool(re.search(r"Sunder", x, re.I)) for x in lines("Morning Star", "One Hand Mace")) == 1
    assert lines("Brigand Mace", "One Hand Mace") == ["Breaks (15-25) Armour on Hit"]
    assert lines("Marauding Mace", "One Hand Mace") == ["Breaks (150-250) Armour on Hit"]
    for name in ("Plated Mace", "Marching Mace", "Runeforged Marching Mace", "Crown Mace"):
        got = lines(name, "One Hand Mace")
        assert got == ["(20-25)% Surpassing chance for Empowered Slams to cause an Aftershock"], name
        assert sum("Aftershock" in x for x in got) == 1, name
        assert models.EMPOWERED_AFTERSHOCK.match(got[0].replace("(20-25)", "22"))  # (the model reads the export's wording)


def test_no_base_the_export_holds_gets_an_added_line_but_a_stand_in(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    for (name, kind), rows in items10.BASE_IMPLICITS_10.items():
        held, text = items10.export_implicit_10(name)
        if name == "*" or not held:
            continue
        got = lines(name, kind)
        export = [x for x in (text or "").split("\n") if x]
        for old, new in rows:  # (an added line is the export's own, or a stand-in; replacements are rulings, kept)
            if old is None and new not in export:
                assert new not in got or new in items10.IMPLICIT_STANDINS_10, (name, new)
        assert len({x.lower() for x in got}) == len(got), (name, got)
    assert items10.RALLY_STANDIN_10 in lines("Commander Sword", "One Hand Sword")


def test_the_1_0_pierce_and_chain_wordings_translate_to_pobs():
    from builder.ledger import item_lines, translate

    entry, out = translate("+100% Surpassing chance to Pierce a target")
    assert entry is not None and item_lines(out) == ["100% chance to Pierce an Enemy"]
    entry, out = translate("Projectile Attacks have (25-35)% chance to Chain")
    assert entry is not None and item_lines(out) == ["Attacks have (25-35)% chance to Chain an additional time"]


def test_spinehail_reads_one_pierce_not_two(monkeypatch):
    # (AUDIT93 HOLD A67-290: the 1.0 implicit rebuild's stand-in + the gap pass's translation read 2 Pierces for 1)
    monkeypatch.setenv("POE2_RULES", "1.0")
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    ctx = Context(make_payload(BuildRequest(main_skill="Lightning Arrow", level=90)))
    for name in ("Spinehail", "Drillneck"):
        unique = next(u for u in ctx.data.uniques if u["name"] == name)
        final = ctx.corrected_raw(name, unique["raw"]).split("\n")
        assert sum(x.endswith("100% chance to Pierce an Enemy") for x in final) == 1, (name, final)


def test_a_rare_base_carries_one_stand_in():
    from builder.ledger.items import corrected_item

    raw = "\n".join(["Rarity: Rare", "Probe", "Penetrating Quiver", "Implicits: 2",
                     "+100% Surpassing chance to Pierce a target", "100% chance to Pierce an Enemy"])
    assert sum(x.endswith("100% chance to Pierce an Enemy") for x in corrected_item(raw).split("\n")) == 1


def test_the_overlay_path_adds_the_pierce_and_chain_stand_ins_too(monkeypatch):
    # (ITEMS15, the manager 13 Dec 16:25, an UNDERCOUNT) with PoB's 1.0 overlay on, base_10 skips implicit_10 (the overlay's
    # bases carry the export's text already), so its 1.0 Pierce / Chain wording read 0: the stand-in goes on there too, once
    monkeypatch.setenv("POE2_RULES", "1.0")
    quiver = {"name": "Penetrating Quiver", "type": "Quiver", "implicit": "+100% Surpassing chance to Pierce a target"}
    bow = {"name": "Warden Bow", "type": "Bow", "implicit": "Projectile Attacks have (25-35)% chance to Chain"}
    for pob10 in (True, False):
        got = items10.base_10(quiver, pob10)["implicit"].split("\n")
        assert got == ["+100% Surpassing chance to Pierce a target", "100% chance to Pierce an Enemy"], (pob10, got)
        got = items10.base_10(bow, pob10)["implicit"].split("\n")
        assert got == ["Projectile Attacks have (25-35)% chance to Chain",
                       "Attacks have (25-35)% chance to Chain an additional time"], (pob10, got)
    again = items10.base_10(items10.base_10(quiver, True), True)["implicit"].split("\n")
    assert sum(x == "100% chance to Pierce an Enemy" for x in again) == 1
    plain = {"name": "Long Bow", "type": "Bow", "implicit": None}
    assert items10.base_10(plain, True) == plain
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.base_10(quiver, True) == quiver


def test_the_crossbow_bolts_pierce_line_gets_a_bolt_scoped_stand_in(monkeypatch):
    # (ITEMS15, an UNDERCOUNT: 0.5's "(20-30)% chance to Pierce an Enemy" was read; 1.0's "Bolts Pierce 1 additional
    # target" isn't, under either data: POE2T26020. PoB's bolt rule (SkillType CrossbowSkill) keeps Spells, Grenades and
    # Charged Bolts out: POE2T26028-26030, RESEARCH113)
    monkeypatch.setenv("POE2_RULES", "1.0")
    from builder.ledger import item_lines, translate

    entry, out = translate("Bolts Pierce 1 additional target")
    assert entry is not None and entry.id == "items15-bolts-pierce"
    assert item_lines(out) == ["Bolts fired by Crossbow Attacks have 100% chance to Pierce an Enemy"]
    want = ["Bolts Pierce 1 additional target", "Bolts fired by Crossbow Attacks have 100% chance to Pierce an Enemy"]
    for name in ("Piercing Crossbow", "Elegant Crossbow"):
        assert lines(name, "Crossbow") == want, name
        overlay = {"name": name, "type": "Crossbow", "implicit": "Bolts Pierce 1 additional target"}
        assert items10.base_10(overlay, True)["implicit"].split("\n") == want, name


def test_ancestral_arbalest_reads_one_bolts_pierce_stand_in(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    ctx = Context(make_payload(BuildRequest(main_skill="Lightning Arrow", level=90)))
    unique = next(u for u in ctx.data.uniques if u["name"] == "Ancestral Arbalest")
    final = ctx.corrected_raw("Ancestral Arbalest", unique["raw"]).split("\n")
    assert sum(x.endswith("Bolts fired by Crossbow Attacks have 100% chance to Pierce an Enemy") for x in final) == 1, final
