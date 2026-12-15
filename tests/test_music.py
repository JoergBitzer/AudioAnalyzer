import pytest

from audioanalyzer.dsp.music import note_frequency, note_name


@pytest.mark.parametrize("f, name, cents", [
    (440.0, "A4", 0.0), (261.6256, "C4", 0.0), (466.1638, "Bb4", 0.0), (415.3047, "Ab4", 0.0),
    (184.9972, "F#3", 0.0), (8.1758, "C-1", 0.0), (4.0879, "C-2", 0.0), (27.5, "A0", 0.0), (4186.009, "C8", 0.0),
    (445.0, "A4", 19.56),
])
def test_note_names(f, name, cents):
    n, c = note_name(f)
    assert n == name and c == pytest.approx(cents, abs=0.01)


def test_reference_frequency_and_rounding_boundary():
    assert note_name(442.0, a4=442.0) == ("A4", pytest.approx(0.0, abs=1e-9))
    n, c = note_name(440.0, a4=442.0)
    assert n == "A4" and c == pytest.approx(-7.85, abs=0.01)
    assert note_name(0.0) is None and note_name(-5.0) is None
    assert note_frequency(9, 4) == pytest.approx(440.0) and note_frequency(0, -2) == pytest.approx(4.0879, abs=1e-4)
