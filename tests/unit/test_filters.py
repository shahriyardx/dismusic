import pytest

from dismusic import PRESETS, Filter
from dismusic.playback.filters import EQ_MAX_GAIN, combine, search, speed_factor


def test_combine_empty_clears_everything() -> None:
    assert combine([]) == {}


def test_object_filters_merge_field_by_field_later_wins() -> None:
    payload = combine([PRESETS["nightcore"], Filter.speed(1.5)])
    assert payload["timescale"] == {"speed": 1.5, "pitch": 1.25}


def test_different_filters_stack() -> None:
    payload = combine([PRESETS["8d"], PRESETS["soft"], PRESETS["bassboost"]])
    assert set(payload) == {"rotation", "lowPass", "equalizer"}


def test_equalizer_gains_sum_and_clamp() -> None:
    a = Filter.equalizer("a", "", {0: 0.6, 1: 0.1})
    b = Filter.equalizer("b", "", {0: 0.6, 1: -0.1, 2: 0.2})
    bands = {b["band"]: b["gain"] for b in combine([a, b])["equalizer"]}
    assert bands == {0: EQ_MAX_GAIN, 2: 0.2}  # band 1 cancels out and is dropped


def test_scalar_filters_replace() -> None:
    assert combine([Filter.volume(0.5), Filter.volume(0.8)]) == {"volume": 0.8}


def test_speed_factor() -> None:
    assert speed_factor([]) == 1.0
    assert speed_factor([PRESETS["nightcore"]]) == pytest.approx(1.2)
    assert speed_factor([Filter("r", "", {"timescale": {"speed": 2.0, "rate": 0.5}})]) == 1.0


def test_presets_are_well_formed() -> None:
    assert len(PRESETS) >= 20
    for name, flt in PRESETS.items():
        assert flt.name == name and flt.description and flt.payload
        for band in flt.payload.get("equalizer", []):
            assert 0 <= band["band"] <= 14
            assert -0.25 <= band["gain"] <= 1.0


@pytest.mark.parametrize("name", ["", "Bass", "has space", "x" * 33, "-lead", "emoji🎵"])
def test_invalid_filter_names_rejected(name: str) -> None:
    with pytest.raises(ValueError, match="Invalid filter name"):
        Filter(name, "desc", {})


def test_search_ranking() -> None:
    names = [f.name for f in search(PRESETS.values(), "bass")]
    assert names[:2] == ["bassboost", "superbass"]  # prefix beats substring
    assert search(PRESETS.values(), "vocals")[0].name == "vocal"  # description word match
    assert [f.name for f in search(PRESETS.values(), "  8D ")] == ["8d"]
    assert search(PRESETS.values(), "zzz") == []
    assert len(search(PRESETS.values(), "", limit=5)) == 5
