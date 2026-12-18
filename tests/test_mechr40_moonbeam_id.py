"""MECHR40 row 3: 1.0 names three more skills "Moonbeam"; Lunar Blessing's beam is found by its id."""
from builder.search import models

MB = models.MOONBEAM


def test_lunar_blessing_beam_by_id():
    bombard = [{"name": "Herald of Ice", "id": "HeraldOfIcePlayer"},
               {"name": MB, "id": "TriggeredLunarBombardmentPlayer"}]
    assert models.lunar_beam_at(bombard) == 0  # another source's Moonbeam is not Lunar Blessing's
    blessing = [{"name": models.LUNAR_BLESSING, "id": "WolfLunarBlessingPlayer"},
                {"name": MB, "id": "TriggeredLunarBombardmentPlayer"}, {"name": MB, "id": models.LUNAR_BEAM_ID}]
    assert models.lunar_beam_at(blessing) == 3


def test_by_name_without_ids():
    assert models.lunar_beam_at([{"name": models.LUNAR_BLESSING}, {"name": MB}]) == 2
    assert models.lunar_beam_at([{"name": "Spark"}]) == 0
