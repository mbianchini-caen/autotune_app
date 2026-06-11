"""
autotune.core — Pitch-correction DSP engine.

Pure processing logic: no printing, no sys.exit. Errors are raised as
AutotuneError; long operations report progress through an optional callback.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

import numpy as np
import librosa
import soundfile as sf
from scipy.ndimage import uniform_filter1d


class AutotuneError(ValueError):
    """Raised for invalid parameters or unreadable input files."""


# ── Scale & note definitions ─────────────────────────────────────────────────

NOTES: list[str] = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

SCALES: dict[str, list[int]] = {
    "major":          [0, 2, 4, 5, 7, 9, 11],
    "minor":          [0, 2, 3, 5, 7, 8, 10],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11],
    "pentatonic":     [0, 2, 4, 7, 9],
    "blues":          [0, 3, 5, 6, 7, 10],
    "chromatic":      list(range(12)),
}

# Enharmonic aliases  (flat → sharp)
_ALIASES: dict[str, str] = {
    "Bb": "A#", "Eb": "D#", "Ab": "G#", "Db": "C#", "Gb": "F#",
}

# Progress callback: (fraction 0.0-1.0, stage description)
ProgressFn = Callable[[float, str], None]


# ── Helpers ──────────────────────────────────────────────────────────────────

def parse_key(key_str: str) -> int:
    """Convert a key name (e.g. 'F#', 'Bb') to a semitone index 0-11."""
    k = key_str.strip()
    if not k:
        raise AutotuneError("Empty key name")
    k = k[0].upper() + k[1:] if len(k) > 1 else k.upper()
    k = _ALIASES.get(k, k)
    if k not in NOTES:
        valid = ", ".join(NOTES) + " (also Bb/Eb/Ab/Db/Gb)"
        raise AutotuneError(f"Unknown key '{key_str}'. Valid values: {valid}")
    return NOTES.index(k)


def build_scale_pcs(root: int, intervals: list[int]) -> list[int]:
    """Return the set of pitch-classes (0-11) that belong to the scale."""
    return [(root + i) % 12 for i in intervals]


def scale_note_names(root: int, scale: str) -> list[str]:
    """Human-readable note names of the scale, sorted by pitch class."""
    return [NOTES[pc] for pc in sorted(build_scale_pcs(root, SCALES[scale]))]


def nearest_scale_freq(freq_hz: float, scale_pcs: list[int]) -> float:
    """
    Given a fundamental frequency, return the frequency of the nearest
    note that belongs to *scale_pcs*.
    """
    midi = librosa.hz_to_midi(freq_hz)
    center = int(round(midi))
    best_midi, best_dist = center, float("inf")
    for candidate in range(center - 7, center + 8):
        if candidate % 12 in scale_pcs:
            dist = abs(candidate - midi)
            if dist < best_dist:
                best_dist, best_midi = dist, candidate
    return float(librosa.midi_to_hz(best_midi))


# ── Pitch detection + shift computation ─────────────────────────────────────

_FRAME_LEN = 2048
_HOP       = 512


def compute_shifts(
    y: np.ndarray,
    sr: int,
    scale_pcs: list[int],
    correction_speed: float,
) -> np.ndarray:
    """
    Detect pitch frame-by-frame and compute how many semitones each frame
    must be shifted to land on the nearest scale note.

    Returns an array of shape (n_frames,) with shift values in semitones.
    """
    f0, voiced, _ = librosa.pyin(
        y,
        fmin=librosa.note_to_hz("C2"),
        fmax=librosa.note_to_hz("C7"),
        sr=sr,
        frame_length=_FRAME_LEN,
        hop_length=_HOP,
    )

    shifts = np.zeros(len(f0), dtype=np.float32)

    for i, (freq, v) in enumerate(zip(f0, voiced)):
        if v and freq > 0 and not np.isnan(freq):
            target = nearest_scale_freq(freq, scale_pcs)
            raw_shift = 12.0 * np.log2(target / freq)
            shifts[i] = raw_shift * correction_speed

    # Smooth the curve: higher speed → less smoothing (snappier correction)
    smooth = max(1, int(11 * (1.0 - correction_speed)))
    if smooth > 1:
        shifts = uniform_filter1d(shifts, size=smooth)

    return shifts


# ── Pitch correction via overlap-add chunking ────────────────────────────────

_CHUNK_HOPS = 32   # frames per processing chunk (~0.37 s at sr=44100, hop=512)


def apply_shifts(
    y: np.ndarray,
    sr: int,
    shifts: np.ndarray,
    progress: Optional[ProgressFn] = None,
) -> np.ndarray:
    """
    Apply a time-varying pitch shift to *y* using an overlap-add strategy.

    Each chunk of *_CHUNK_HOPS* frames is pitch-shifted by the chunk's
    average shift value, then blended with a Hann window.
    """
    output = np.zeros(len(y), dtype=np.float64)
    weight = np.zeros(len(y), dtype=np.float64)
    n_frames = len(shifts)
    n_chunks = max(1, -(-n_frames // _CHUNK_HOPS))

    for chunk_idx, i in enumerate(range(0, n_frames, _CHUNK_HOPS)):
        if progress:
            progress(chunk_idx / n_chunks, "Applying pitch correction")
        j = min(i + _CHUNK_HOPS, n_frames)
        avg_shift = float(np.mean(shifts[i:j]))

        s = i * _HOP
        e = min(j * _HOP + _FRAME_LEN, len(y))
        seg_len = e - s
        if seg_len < 256:
            continue

        seg = y[s:e].copy()
        if abs(avg_shift) > 0.05:
            seg = librosa.effects.pitch_shift(seg, sr=sr, n_steps=avg_shift)

        win = np.hanning(seg_len)
        output[s:e] += seg * win
        weight[s:e] += win

    # Normalise overlap-add
    mask = weight > 1e-8
    output[mask] /= weight[mask]
    # Fill any uncovered edges with the original signal
    output[~mask] = y[~mask]

    return output.astype(np.float32)


# ── High-level entry point ───────────────────────────────────────────────────

def process_file(
    input_path: str | Path,
    key: str,
    scale: str = "major",
    speed: float = 0.5,
    output_path: str | Path | None = None,
    progress: Optional[ProgressFn] = None,
) -> Path:
    """
    Run the full autotune pipeline on an audio file.

    Returns the path of the written WAV file (PCM 16-bit).
    Raises AutotuneError on invalid parameters or unreadable input.
    """
    if not 0.0 <= speed <= 1.0:
        raise AutotuneError("speed must be between 0.0 and 1.0")
    if scale not in SCALES:
        raise AutotuneError(
            f"Unknown scale '{scale}'. Valid values: {', '.join(SCALES)}"
        )

    input_path = Path(input_path)
    if not input_path.exists():
        raise AutotuneError(f"File not found: {input_path}")

    out = Path(output_path) if output_path else \
        input_path.with_name(input_path.stem + "_autotuned.wav")

    root = parse_key(key)
    scale_pcs = build_scale_pcs(root, SCALES[scale])

    def report(fraction: float, stage: str) -> None:
        if progress:
            progress(min(max(fraction, 0.0), 1.0), stage)

    report(0.0, "Loading audio")
    try:
        y, sr = librosa.load(str(input_path), sr=None, mono=True)
    except Exception as exc:
        raise AutotuneError(f"Cannot read audio file: {exc}") from exc
    if len(y) == 0:
        raise AutotuneError("Input file contains no audio")

    # Pitch detection is one opaque librosa call: report it as a fixed band.
    report(0.05, "Detecting pitch")
    shifts = compute_shifts(y, sr, scale_pcs, speed)

    # apply_shifts reports 0-1 over its chunks; map onto the 0.40-0.98 band.
    def apply_shifts_progress(fraction: float, stage: str) -> None:
        report(0.40 + fraction * 0.58, stage)

    y_out = apply_shifts(
        y, sr, shifts,
        progress=apply_shifts_progress if progress else None,
    )

    report(0.98, "Saving output")
    sf.write(str(out), y_out, sr, subtype="PCM_16")
    report(1.0, "Done")
    return out
