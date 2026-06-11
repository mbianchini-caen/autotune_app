# Autotune

A Python application for **automatic pitch correction (autotune)** of audio files, usable both as a **CLI** and as a **desktop GUI companion for DAWs** (Ableton Live, etc.).

> **Why a companion app and not a real-time plugin?** The pitch-detection
> algorithm used here (pYIN) is too slow for real-time use inside a DAW, so
> processing is done offline on audio clips. The GUI is built around a simple
> drag & drop workflow with Ableton: drag a clip in, process, drag the result
> back onto a track.
>
> A **real-time VST3 plugin** (C++/JUCE, insertable directly on an Ableton
> track) is being developed in [`vst3/`](vst3/README.md) — see its README
> for build and install instructions.

---

## Architecture

The project contains **two independent implementations** of the same musical
idea (snap the detected pitch to the nearest note of a key/scale), optimised
for two different workflows:

```
                            ┌──────────────────────────────────────────┐
                            │            Musical model                  │
                            │  12 notes · 6 scales · nearest-note snap  │
                            │  Python: autotune/core.py                 │
                            │  C++:    vst3/src/Scales.h (mirror)       │
                            └─────────────┬────────────────────────────┘
                                          │
            ┌─────────────────────────────┴─────────────────────────────┐
            │                                                           │
   OFFLINE — Python (clip-based)                              REAL-TIME — C++/JUCE (track insert)
            │                                                           │
┌───────────▼─────────────────┐                       ┌─────────────────▼────────────────┐
│ autotune/core.py            │                       │ vst3/src/PluginProcessor         │
│  DSP engine                 │                       │  VST3 audio callback             │
│  · librosa pYIN (accurate,  │                       │  · PitchDetector.h               │
│    slow, ~46 ms frames)     │                       │    simplified YIN, ~46 ms window │
│  · nearest scale note       │                       │  · nearest scale note + one-pole │
│  · overlap-add pitch shift  │                       │    glide (Retune Speed)          │
│  · progress callbacks,      │                       │  · PitchShifter.h                │
│    exceptions (no I/O UI)   │                       │    dual-tap delay line, ~20 ms   │
└───────┬─────────────┬───────┘                       │    latency (host-compensated)    │
        │             │                               └─────────────────┬────────────────┘
┌───────▼──────┐ ┌────▼─────────────┐                 ┌─────────────────▼────────────────┐
│ cli.py       │ │ gui.py (PySide6) │                 │ PluginEditor                     │
│ python -m    │ │ drag & drop      │                 │ Key/Scale/Speed/Mix + detected-  │
│ autotune     │ │ clip ↔ Ableton   │                 │ note readout                     │
└──────────────┘ └──────────────────┘                 └──────────────────────────────────┘

        Ableton workflow:                                    Ableton workflow:
        export clip → process → drag result back             insert on track → sing → hear
                                                             correction live
```

Why two implementations? The Python engine (pYIN + phase-vocoder shifting) is
accurate but far too slow and block-oriented for a live audio callback; the
C++ side trades some accuracy for guaranteed real-time behaviour. The note
tables and scale definitions are kept identical on both sides.

---

## Project structure

```
Autotune_program/
├── autotune/
│   ├── __init__.py     # Package exports
│   ├── __main__.py     # `python -m autotune` entry point
│   ├── core.py         # DSP engine (pitch detection + correction)
│   ├── cli.py          # Command-line interface
│   └── gui.py          # PySide6 desktop GUI
├── run_gui.py          # Double-click GUI launcher
├── Autotune.bat        # Double-click launcher (no console window)
├── tests/
│   ├── test_core.py    # Unit + end-to-end tests for the DSP engine
│   └── smoke_gui.py    # Headless GUI smoke test (run manually)
├── vst3/               # Real-time VST3 plugin (C++/JUCE) — see vst3/README.md
├── requirements.txt
└── README.md
```

---

## Requirements

- Python 3.10+
- The following libraries (see `requirements.txt`):

| Library | Min version | Purpose |
|---------|-------------|---------|
| `librosa` | 0.10.0 | Audio loading, pitch detection (pYIN) |
| `soundfile` | 0.12.0 | WAV output file writing |
| `scipy` | 1.11.0 | Correction curve smoothing |
| `numpy` | 1.24.0 | Numerical signal processing |
| `PySide6` | 6.5.0 | Desktop GUI |

## Installation

```bash
cd Autotune_program
pip install -r requirements.txt
```

---

## GUI usage (Ableton workflow)

```bash
python run_gui.py        # or: python -m autotune --gui
```

1. **Export / locate the clip.** In Ableton, either drag the audio clip from
   the Live browser onto the Autotune window, or right-click the clip →
   *Show in Explorer/Finder* and drag the file in. (You can also click the
   drop zone to browse.)
2. **Set the parameters.** Choose the **Key**, the **Scale** and the
   correction **Speed** (0 = off, 1 = instant snap / T-Pain effect).
3. **Press Process.** A progress bar tracks the work; processing time is
   roughly comparable to the clip duration.
4. **Drag the result back.** When done, a green result chip appears: drag it
   straight onto an Ableton track (or use *Show in folder*). The corrected
   file is saved as `<name>_autotuned.wav` next to the input file.

---

## CLI usage

```
python -m autotune <input_file> <key> [--scale SCALE] [--speed 0.0-1.0] [--output OUTPUT]
```

### Examples

```bash
# Basic correction: voice in C major
python -m autotune voice.wav C

# T-Pain effect (instant snap, pentatonic scale)
python -m autotune voice.wav A --scale pentatonic --speed 1.0

# Subtle, natural-sounding correction
python -m autotune voice.wav F# --scale minor --speed 0.3

# Specify output file
python -m autotune track.mp3 G --scale major --speed 0.6 --output corrected.wav
```

### Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `input_file` | — | Input audio file (`.wav`, `.mp3`, `.flac`, `.ogg`, …) |
| `key` | — | Root key (see table below) |
| `--scale` | `major` | Scale type (see scale table below) |
| `--speed` | `0.5` | Correction speed: `0.0` = no correction, `1.0` = instant snap |
| `--output` / `-o` | `<name>_autotuned.wav` | Output file path |

### Supported keys

```
C   C#   D   D#   E   F   F#   G   G#   A   A#   B
                              (also: Bb  Eb  Ab  Db  Gb)
```

### Available scales

| Value | Notes (from C) | Description |
|-------|----------------|-------------|
| `major` | C D E F G A B | Major scale (default) |
| `minor` | C D Eb F G Ab Bb | Natural minor scale |
| `harmonic_minor` | C D Eb F G Ab B | Harmonic minor (raised VII) |
| `pentatonic` | C D E G A | Pentatonic (pop, jazz, R&B) |
| `blues` | C Eb F F# G Bb | Blues (pentatonic + blue note) |
| `chromatic` | all 12 notes | No tonal correction |

### `--speed` guide

| Value | Effect |
|-------|--------|
| `0.0` | No correction applied |
| `0.1 – 0.3` | Subtle, transparent correction |
| `0.4 – 0.6` | Standard correction (default `0.5`) |
| `0.7 – 0.9` | Strong, slightly artificial correction |
| `1.0` | Instant snap to note: T-Pain / robotic effect |

---

## Using the engine from Python

```python
from autotune import process_file

out = process_file(
    "voice.wav", "A",
    scale="minor",
    speed=0.7,
    progress=lambda fraction, stage: print(f"{fraction:4.0%} {stage}"),
)
print("written:", out)
```

`process_file` raises `autotune.AutotuneError` on invalid parameters or
unreadable files — no `sys.exit`, no printing — so it is safe to embed in
GUIs or servers.

---

## How it works

The process runs in three phases:

1. **Pitch detection** — the **pYIN** algorithm (`librosa.pyin`) estimates the
   fundamental frequency frame by frame (2048-sample frames, 512-sample hop).
2. **Correction computation** — each voiced frame is mapped to the nearest
   note of the target scale (`shift = 12 × log₂(f_target / f_detected)`),
   scaled by `speed`, and the resulting curve is smoothed to avoid artifacts.
3. **Pitch shifting via overlap-add** — the signal is processed in
   overlapping ~0.37 s chunks, each shifted by its average correction and
   blended back with Hann windows.

The output file is always **WAV PCM 16-bit** at the input's sample rate.

---

## Tests

```bash
pip install pytest
pytest tests/
```

The suite covers key/scale parsing, scale quantisation, parameter validation,
progress reporting, and an end-to-end check that a synthetically detuned tone
is pulled back onto the target note.

---

## Performance notes

- The bottleneck is **pitch shifting** (per-chunk calls to `librosa.effects.pitch_shift`)
- Indicative processing times on a modern CPU: ~15–25 s for 30 s of audio
- High-sample-rate files (96 kHz) are slower; the signal is loaded at its native sample rate

---

## License

Free for personal and educational use.
