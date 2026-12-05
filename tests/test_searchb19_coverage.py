"""SEARCHB19 coverage batch 1 (pure: no PoB engine): Amanamu's Gaze's Command-use ailment removal and the three
weight-0 flask removal suffixes (ledger/entries/items-searchb19.yaml)."""
from builder.ledger import model_entry, translate
from builder.ledger.coverage import ignored_line_status
from builder.search import assumptions, boss_hits, models

AMANAMU = "Remove a Damaging Ailment when you use a Command Skill"
WARCRY = "Remove Ignite when you Warcry"


def test_amanamu_line_is_read_by_the_ignite_removals(monkeypatch):
    assert boss_hits.REMOVE_AILMENT_ON_COMMAND.match(AMANAMU)
    assert ignored_line_status(AMANAMU, on_passive=False)[:2] == ("model", "model-read-searchb19-remove-ailment-on-command")
    monkeypatch.setattr(models, "command_uses", lambda skills: (0.25, ["Pounce every 4 s"]))
    warcry = lambda: (0.1, "Infernal Cry 0.1/s")  # noqa: E731
    rate, how = assumptions.ignite_removals(warcry, [], [AMANAMU])["Ignite"]
    assert rate == 0.25 and "Amanamu's Gaze" in how and "Pounce every 4 s" in how
    rate, how = assumptions.ignite_removals(warcry, [], [AMANAMU, WARCRY])["Ignite"]
    assert abs(rate - 0.35) < 1e-12 and "Extinguishing Exhalation" in how
    assert assumptions.ignite_removals(warcry, [], ["+10 to Strength"]) is None


def test_no_command_means_no_removal(monkeypatch):
    monkeypatch.setattr(models, "command_uses", lambda skills: (0.0, []))
    rate, how = assumptions.ignite_removals(lambda: (0.0, ""), [], [AMANAMU])["Ignite"]
    assert rate == 0.0 and "no Command this model maps, 0" in how
    assert boss_hits.removed_length(4.0, 0.0) == 4.0  # (0 removals: the Ignite keeps its length)
    assert boss_hits.removed_length(4.0, 0.25) == 2.0  # (every 4 s, a 4 s Ignite: half on average)


def test_weight_zero_flask_suffixes_are_marked_and_add_nothing():
    for line in ("Removes Burning on use", "Removes all Burning when used",
                 "Grants Immunity to Corrupted Blood for (6-8) seconds if used while affected by Corrupted Blood",
                 "Grants Immunity to Corrupted Blood for 7 seconds if used while affected by Corrupted Blood"):
        entry, lines = translate(line)
        assert entry.id == "unreachable-searchb19-flask-burning-bleed-suffixes" and lines == [], line
        assert model_entry(line) is None
    assert translate("Grants Immunity to Bleeding for 7 seconds if used while Bleeding") is None or \
        translate("Grants Immunity to Bleeding for 7 seconds if used while Bleeding")[0].id != \
        "unreachable-searchb19-flask-burning-bleed-suffixes"
