"""The priced-on league is an explicit setting (the manager, 18 Nov 14:50; SEARCH28): poe.ninja listed the event league
"Forbidden Rites" first, and default_league() took poe.ninja's first non-hardcore, non-Standard league."""
import json

from builder.data import prices


def _feed(tmp_path, listed=("Forbidden Rites", "Runes of Aldur", "HC Runes of Aldur", "Standard")):
    (tmp_path / "leagues.json").write_text(json.dumps({"fetched_at": 0, "etag": None, "url": "",
                                                       "payload": [{"id": name} for name in listed]}), encoding="utf-8")
    return prices.PriceFeed(tmp_path)


def test_the_default_league_is_the_setting_not_poe_ninjas_first(tmp_path, monkeypatch):
    monkeypatch.delenv("POE2_LEAGUE", raising=False)
    feed = _feed(tmp_path)
    # (the manager's ruling, 18 Nov 17:50: an explicit setting; R10 REL4, 13 Dec: switched to 1.0's league, step 6)
    assert feed.default_league() == prices.DEFAULT_LEAGUE == "Conquerors of Wraeclast"
    monkeypatch.setenv("POE2_LEAGUE", "Runes of Aldur")
    assert feed.default_league() == "Runes of Aldur"


def test_a_table_says_what_is_wrong_with_its_league(tmp_path, monkeypatch):
    monkeypatch.delenv("POE2_LEAGUE", raising=False)
    monkeypatch.setenv("POE2_RULES", "0.5")  # (REL6) its leagues are 0.5's: the samples' league is Forbidden Rites
    feed = _feed(tmp_path)
    table = feed.table("Runes of Aldur", refresh=False)  # (nothing cached for it: no prices, no fitted rare model)
    assert table.league == "Runes of Aldur" and not table.exchange and not table.uniques
    assert any("no local poe.ninja prices for 'Runes of Aldur'" in w for w in table.warnings)
    assert any("rare price model isn't fitted on 'Runes of Aldur'" in w for w in table.warnings)
    assert not any("isn't in poe.ninja's league list" in w for w in table.warnings)
    # a league poe.ninja doesn't list
    assert any("isn't in poe.ninja's league list" in w for w in feed.league_warnings("Necropolis", priced=True))
    # a league with prices and a fitted model: nothing to say
    (tmp_path / "Runes of Aldur").mkdir()
    (tmp_path / "Runes of Aldur" / prices.RARE_MODEL_FILE).write_text("{}", encoding="utf-8")
    assert feed.league_warnings("Runes of Aldur", priced=True) == [prices.samples_note()]  # (only the fixed samples)
    (tmp_path / prices.samples_league()).mkdir(exist_ok=True)
    (tmp_path / prices.samples_league() / prices.RARE_MODEL_FILE).write_text("{}", encoding="utf-8")
    assert feed.league_warnings(prices.samples_league(), priced=True) == []  # (the samples' own league: nothing to say)


def test_a_result_on_the_new_league_says_the_fixed_samples_are_forbidden_rites(tmp_path, monkeypatch):
    """(R10 REL4) Until RELEASE_DAY step 4 re-fits them, a result priced on 1.0's league says which fixed trade samples
    were taken on Forbidden Rites; the uncalibrated rare model says so too. (REL6, 16 Dec) Step 4 re-fitted them for the
    1.0 rules, so this stands for the 0.5 rules only (pinned here); the 1.0 test is below."""
    monkeypatch.delenv("POE2_LEAGUE", raising=False)
    monkeypatch.setenv("POE2_RULES", "0.5")
    feed = _feed(tmp_path, listed=("Conquerors of Wraeclast", "HC Conquerors of Wraeclast", "Standard"))
    table = feed.table(None, refresh=False)
    assert table.league == "Conquerors of Wraeclast"
    assert prices.SAMPLES_NOTE in table.warnings and "'Forbidden Rites'" in prices.SAMPLES_NOTE
    assert any("rare price model isn't fitted on 'Conquerors of Wraeclast'" in w for w in table.warnings)
    # (the manager 13 Dec 16:39) the unfitted default is the INTERIM there, labelled so; other leagues keep the old line
    assert any("interim, until the re-fit" in w for w in table.warnings)
    assert not any("interim" in w for w in feed.league_warnings("Runes of Aldur", priced=False))


def test_the_interim_line_goes_once_the_league_has_a_fitted_model(tmp_path, monkeypatch):
    """(R10 REL6, RELEASE_DAY step 6 step 4) The re-fit saves data/prices/<league>/rare_model.json; from then on a result
    on 1.0's league prices rares with that model and no longer says "interim" or "isn't fitted"."""
    monkeypatch.delenv("POE2_LEAGUE", raising=False)
    feed = _feed(tmp_path, listed=("Conquerors of Wraeclast", "HC Conquerors of Wraeclast", "Standard"))
    assert any("interim, until the re-fit" in w for w in feed.league_warnings(prices.RELEASE_LEAGUE, priced=True))
    (tmp_path / prices.RELEASE_LEAGUE).mkdir()
    (tmp_path / prices.RELEASE_LEAGUE / prices.RARE_MODEL_FILE).write_text("{}", encoding="utf-8")
    warnings = feed.league_warnings(prices.RELEASE_LEAGUE, priced=True)
    assert not any("interim" in w or "isn't fitted" in w for w in warnings)
    assert warnings == []  # (REL6: under 1.0 the other fixed samples are Conquerors' own too)


def test_1_0_fixed_samples_are_the_conquerors_ones(tmp_path, monkeypatch):
    """(REL6, RELEASE_DAY step 6 step 4) Under the 1.0 rules the fixed samples were taken on Conquerors of Wraeclast
    (16 Dec): a result there says nothing about them; one on another league names Conquerors, not Forbidden Rites."""
    monkeypatch.delenv("POE2_LEAGUE", raising=False)
    monkeypatch.setenv("POE2_RULES", "1.0")
    feed = _feed(tmp_path, listed=("Conquerors of Wraeclast", "Runes of Aldur", "Standard"))
    assert prices.samples_league() == prices.RELEASE_LEAGUE
    for league in (prices.RELEASE_LEAGUE, "Runes of Aldur"):
        (tmp_path / league).mkdir()
        (tmp_path / league / prices.RARE_MODEL_FILE).write_text("{}", encoding="utf-8")
    assert feed.league_warnings(prices.RELEASE_LEAGUE, priced=True) == []
    assert feed.league_warnings("Runes of Aldur", priced=True) == [prices.SAMPLES_NOTE_10]
    assert "'Conquerors of Wraeclast'" in prices.SAMPLES_NOTE_10 and "Forbidden Rites" not in prices.SAMPLES_NOTE_10


def test_league_warnings_never_ask_poe_ninja(tmp_path, monkeypatch):
    feed = prices.PriceFeed(tmp_path)  # (no cached league list)
    monkeypatch.setattr(feed, "_fetch", lambda *a, **k: (_ for _ in ()).throw(AssertionError("fetched")))
    assert any("isn't cached" in w for w in feed.league_warnings("Runes of Aldur", priced=False))
