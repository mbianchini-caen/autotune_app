#!/usr/bin/env python3
"""
autotune.py — Pitch correction (autotune) for audio files.

Usage:
    python autotune.py <input_file> <key> [options]

Examples:
    python autotune.py voice.wav C
    python autotune.py song.mp3 F# --scale minor --speed 0.8
    python autotune.py vocal.wav A --scale pentatonic --output corrected.wav
    python autotune.py take.wav G --scale major --speed 1.0   # T-Pain effect
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import librosa
import soundfile as sf
from scipy.ndimage import uniform_filter1d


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


# ── Helpers ──────────────────────────────────────────────────────────────────

def parse_key(key_str: str) -> int:
    """Convert a key name (e.g. 'F#', 'Bb') to a semitone index 0-11."""
    k = key_str.strip()
    k = k[0].upper() + k[1:] if len(k) > 1 else k.upper()
    k = _ALIASES.get(k, k)
    if k not in NOTES:
        valid = ", ".join(NOTES) + " (also Bb/Eb/Ab/Db/Gb)"
        sys.exit(f"[error] Unknown key '{key_str}'. Valid values: {valid}")
    return NOTES.index(k)


def build_scale_pcs(root: int, intervals: list[int]) -> list[int]:
    """Return the set of pitch-classes (0-11) that belong to the scale."""
    return [(root + i) % 12 for i in intervals]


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
) -> np.ndarray:
    """
    Apply a time-varying pitch shift to *y* using an overlap-add strategy.

    Each chunk of *_CHUNK_HOPS* frames is pitch-shifted by the chunk's
    average shift value, then blended with a Hann window.
    """
    output = np.zeros(len(y), dtype=np.float64)
    weight = np.zeros(len(y), dtype=np.float64)
    n_frames = len(shifts)

    for i in range(0, n_frames, _CHUNK_HOPS):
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


# ── CLI ──────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="autotune",
        description="Apply pitch correction (autotune) to an audio file.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument(
        "input",
        help="Input audio file (.wav, .mp3, .flac, .ogg, …)",
    )
    p.add_argument(
        "key",
        help="Root key: C C# D D# E F F# G G# A A# B  (or Bb Eb Ab Db Gb)",
    )
    p.add_argument(
        "--scale",
        default="major",
        choices=list(SCALES.keys()),
        help="Scale type (default: major)",
    )
    p.add_argument(
        "--speed",
        type=float,
        default=0.5,
        metavar="0.0-1.0",
        help=(
            "Correction speed (default: 0.5). "
            "0 = no correction  |  1 = instant snap (T-Pain/robotic effect)"
        ),
    )
    p.add_argument(
        "--output", "-o",
        default=None,
        help="Output file path (default: <input_stem>_autotuned.wav)",
    )
    return p


def main() -> None:
    args = build_parser().parse_args()

    # ── Validation ────────────────────────────────────────────────────────────
    if not 0.0 <= args.speed <= 1.0:
        sys.exit("[error] --speed must be between 0.0 and 1.0")

    input_path = Path(args.input)
    if not input_path.exists():
        sys.exit(f"[error] File not found: {args.input}")

    output_path = Path(args.output) if args.output else \
        input_path.with_name(input_path.stem + "_autotuned.wav")

    # ── Setup ─────────────────────────────────────────────────────────────────
    root      = parse_key(args.key)
    scale_pcs = build_scale_pcs(root, SCALES[args.scale])
    scale_note_names = [NOTES[pc] for pc in sorted(scale_pcs)]

    print(f"\n{'─'*52}")
    print(f"  autotune.py")
    print(f"{'─'*52}")
    print(f"  Input  : {input_path}")
    print(f"  Key    : {NOTES[root]} {args.scale}  ({', '.join(scale_note_names)})")
    print(f"  Speed  : {args.speed}  ({'instant snap' if args.speed == 1.0 else 'natural' if args.speed <= 0.4 else 'medium'})")
    print(f"  Output : {output_path}")
    print(f"{'─'*52}\n")

    # ── Load ──────────────────────────────────────────────────────────────────
    print("[1/3] Loading audio…")
    y, sr = librosa.load(str(input_path), sr=None, mono=True)
    duration = len(y) / sr
    print(f"      {duration:.1f} s  |  {sr} Hz  |  {len(y):,} samples")

    # ── Pitch detection ───────────────────────────────────────────────────────
    print("[2/3] Detecting pitch and computing corrections…")
    shifts = compute_shifts(y, sr, scale_pcs, args.speed)

    voiced_frames = int(np.sum(np.abs(shifts) > 0.05))
    total_frames  = len(shifts)
    print(f"      Voiced frames: {voiced_frames} / {total_frames}  "
          f"({100*voiced_frames/max(total_frames,1):.0f}%)")
    if voiced_frames > 0:
        active = shifts[np.abs(shifts) > 0.05]
        print(f"      Shift range  : {active.min():.2f} … {active.max():.2f} semitones")

    # ── Apply correction ──────────────────────────────────────────────────────
    print("[3/3] Applying pitch correction…")
    y_out = apply_shifts(y, sr, shifts)

    # ── Save ──────────────────────────────────────────────────────────────────
    sf.write(str(output_path), y_out, sr, subtype="PCM_16")
    print(f"\n  Saved → {output_path}")
    print("  Done!\n")


if __name__ == "__main__":
    main()
