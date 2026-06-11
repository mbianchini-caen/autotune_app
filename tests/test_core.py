"""Unit tests for autotune.core."""

import numpy as np
import pytest

from autotune import core


# ── parse_key ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name,expected", [
    ("C", 0), ("c", 0), ("C#", 1), ("Bb", 10), ("eb", 3),
    ("F#", 6), ("Gb", 6), ("B", 11),
])
def test_parse_key_valid(name, expected):
    assert core.parse_key(name) == expected


@pytest.mark.parametrize("name", ["H", "X#", "", "Do", "C##"])
def test_parse_key_invalid(name):
    with pytest.raises(core.AutotuneError):
        core.parse_key(name)


# ── build_scale_pcs ──────────────────────────────────────────────────────────

def test_build_scale_pcs_c_major():
    assert core.build_scale_pcs(0, core.SCALES["major"]) == [0, 2, 4, 5, 7, 9, 11]


def test_build_scale_pcs_wraps_around():
    # A major: A B C# D E F# G#
    assert sorted(core.build_scale_pcs(9, core.SCALES["major"])) == [1, 2, 4, 6, 8, 9, 11]


# ── nearest_scale_freq ───────────────────────────────────────────────────────

def test_nearest_scale_freq_snaps_to_scale_note():
    c_major = core.build_scale_pcs(0, core.SCALES["major"])
    # 450 Hz is between A4 (440) and A#4 (466); A is in C major, A# is not.
    target = core.nearest_scale_freq(450.0, c_major)
    assert target == pytest.approx(440.0, rel=1e-3)


def test_nearest_scale_freq_exact_note_is_stable():
    c_major = core.build_scale_pcs(0, core.SCALES["major"])
    target = core.nearest_scale_freq(440.0, c_major)
    assert target == pytest.approx(440.0, rel=1e-6)


def test_nearest_scale_freq_avoids_out_of_scale_note():
    # In C major, 466.16 Hz (A#4) must snap to A4 or B4, never stay on A#.
    c_major = core.build_scale_pcs(0, core.SCALES["major"])
    import librosa
    target = core.nearest_scale_freq(466.16, c_major)
    midi = round(librosa.hz_to_midi(target))
    assert midi % 12 in c_major


# ── process_file: validation ─────────────────────────────────────────────────

def test_process_file_rejects_bad_speed(tmp_path):
    with pytest.raises(core.AutotuneError, match="speed"):
        core.process_file(tmp_path / "x.wav", "C", speed=1.5)


def test_process_file_rejects_bad_scale(tmp_path):
    with pytest.raises(core.AutotuneError, match="scale"):
        core.process_file(tmp_path / "x.wav", "C", scale="dorian")


def test_process_file_rejects_missing_file(tmp_path):
    with pytest.raises(core.AutotuneError, match="not found"):
        core.process_file(tmp_path / "missing.wav", "C")


# ── process_file: end-to-end on a synthetic detuned tone ─────────────────────

def _write_sine(path, freq, sr=22050, duration=2.0):
    import soundfile as sf
    t = np.arange(int(sr * duration)) / sr
    y = 0.5 * np.sin(2 * np.pi * freq * t).astype(np.float32)
    sf.write(str(path), y, sr)
    return path


def test_process_file_corrects_detuned_tone(tmp_path):
    """A tone 30 cents flat of A4 must land on A4 with speed=1.0.

    30 cents (not 50) so the nearest scale note is unambiguously A4:
    at exactly -50 cents the tone is equidistant from G#4, also in A major.
    """
    import librosa

    detuned = 440.0 * 2 ** (-0.3 / 12)  # 30 cents below A4 (~432.4 Hz)
    wav = _write_sine(tmp_path / "detuned.wav", detuned)

    out = core.process_file(wav, "A", scale="major", speed=1.0)
    assert out.exists()

    y, sr = librosa.load(str(out), sr=None)
    f0, voiced, _ = librosa.pyin(
        y, fmin=librosa.note_to_hz("C2"), fmax=librosa.note_to_hz("C7"), sr=sr
    )
    detected = np.nanmedian(f0[voiced]) if np.any(voiced) else np.nan
    # Within 20 cents of A4 counts as corrected (was 30 cents off).
    cents_off = 1200 * np.log2(detected / 440.0)
    assert abs(cents_off) < 20, f"detected {detected:.1f} Hz, {cents_off:+.0f} cents"


def test_process_file_reports_progress(tmp_path):
    wav = _write_sine(tmp_path / "tone.wav", 440.0, duration=1.0)
    fractions = []
    core.process_file(wav, "C", speed=0.5, progress=lambda f, s: fractions.append(f))
    assert fractions[0] == 0.0
    assert fractions[-1] == 1.0
    assert all(0.0 <= f <= 1.0 for f in fractions)


def test_process_file_speed_zero_keeps_pitch(tmp_path):
    """speed=0 must not move the pitch."""
    import librosa

    detuned = 440.0 * 2 ** (-0.5 / 12)
    wav = _write_sine(tmp_path / "tone0.wav", detuned)
    out = core.process_file(wav, "A", speed=0.0)

    y, sr = librosa.load(str(out), sr=None)
    f0, voiced, _ = librosa.pyin(
        y, fmin=librosa.note_to_hz("C2"), fmax=librosa.note_to_hz("C7"), sr=sr
    )
    detected = np.nanmedian(f0[voiced])
    cents_off = 1200 * np.log2(detected / detuned)
    assert abs(cents_off) < 10
