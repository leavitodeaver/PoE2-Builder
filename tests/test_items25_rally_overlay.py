"""(ITEMS25, FIXUP9 17 Dec, an UNDERCOUNT) On the 1.0 overlay a Commander / Imperial Sword's base implicit is already the
game's "Rallies for (10-12)% of Weapon Damage", which PoB's parser can't read; base_10's overlay branch now adds the
uniq10-rally stand-in after it, as implicit_10 does off the overlay. Pure: no PoB."""
from builder.search import items10

RALLY = "Rallies for (10-12)% of Weapon Damage"


def test_the_overlay_base_gets_the_rally_stand_in(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    for name in ("Commander Sword", "Imperial Sword"):
        base = {"name": name, "type": "One Handed Sword", "implicit": RALLY}
        assert items10.base_10(base, pob10=True)["implicit"].splitlines() == [RALLY, items10.RALLY_STANDIN_10]


def test_the_stand_in_is_not_added_twice_and_other_implicits_are_left(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    base = {"name": "Commander Sword", "type": "One Handed Sword", "implicit": RALLY + "\n" + items10.RALLY_STANDIN_10}
    assert items10.base_10(base, pob10=True)["implicit"].splitlines() == [RALLY, items10.RALLY_STANDIN_10]
    plain = {"name": "Shortsword", "type": "One Handed Sword", "implicit": "+10% to Critical Hit Chance"}
    assert items10.base_10(plain, pob10=True)["implicit"] == plain["implicit"]
    assert "uniq10-rally" in items10.OVERLAY_LEDGER_10 and "uniq10-rally" not in items10.IMPLICIT_LEDGER_10
