# autotune.py

A Python CLI application for **automatic pitch correction (autotune)** of audio files.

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

---

## Installation

```bash
# Clone or download the repository
cd Autotune_program

# Install dependencies
pip install -r requirements.txt
```

---

## Usage

```
python autotune.py <input_file> <key> [--scale SCALE] [--speed 0.0-1.0] [--output OUTPUT]
```

### Examples

```bash
# Basic correction: voice in C major
python autotune.py voice.wav C

# T-Pain effect (instant snap, pentatonic scale)
python autotune.py voice.wav A --scale pentatonic --speed 1.0

# Subtle, natural-sounding correction
python autotune.py voice.wav F# --scale minor --speed 0.3

# Specify output file
python autotune.py track.mp3 G --scale major --speed 0.6 --output corrected.wav

# Blues scale with Ab root
python autotune.py take.wav Ab --scale blues --speed 0.8
```

---

## Parameters

### Positional arguments

| Parameter | Description |
|-----------|-------------|
| `input_file` | Input audio file (`.wav`, `.mp3`, `.flac`, `.ogg`, …) |
| `key` | Reference key (see table below) |

### Options

| Option | Default | Description |
|--------|---------|-------------|
| `--scale` | `major` | Scale type (see scale table below) |
| `--speed` | `0.5` | Correction speed: `0.0` = no correction, `1.0` = instant snap (robotic effect) |
| `--output` / `-o` | `<filename>_autotuned.wav` | Output file path |

### Supported keys (`key`)

```
C   C#   D   D#   E   F   F#   G   G#   A   A#   B
                              (also: Bb  Eb  Ab  Db  Gb)
```

### Available scales (`--scale`)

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

## How it works

The process runs in three phases:

### Phase 1 — Pitch detection
The **pYIN** algorithm (`librosa.pyin`), a probabilistic variant of YIN, estimates the fundamental frequency (F0) of the signal frame by frame (2048-sample frames, 512-sample hop).

### Phase 2 — Correction computation
For each detected voiced frame:
1. The **nearest note** belonging to the target scale is found
2. The semitone shift is computed: `shift = 12 × log₂(f_target / f_detected)`
3. The shift is **scaled by `--speed`** (blend between 0 and full correction)
4. The shift curve is **smoothed** with a uniform filter (smoother at low speed, snappier at high speed) to avoid artifacts

### Phase 3 — Pitch shifting via overlap-add
The signal is processed in **overlapping chunks** (32 hops each, ~0.37 s):
- Each chunk is pitch-shifted by the chunk's average shift value
- Chunks are blended back using **Hann windows** (overlap-add) to ensure smooth, artifact-free transitions

---

## Supported audio formats

All formats supported by `librosa` + `soundfile` are accepted as input:

- `.wav` — recommended (lossless)
- `.mp3`, `.flac`, `.ogg`, `.aiff`, `.m4a`

The output file is always saved as **WAV PCM 16-bit**.

---

## Performance notes

- The bottleneck is **pitch shifting** (per-chunk calls to `librosa.effects.pitch_shift`)
- Indicative processing times on a modern CPU (Intel i7 / Apple M1):

| Audio duration | Processing time |
|---------------|----------------|
| 30 s | ~15–25 s |
| 3 min | ~2–4 min |
| 10 min | ~7–12 min |

- **High sample rate** files (96 kHz) are slower; the signal is loaded at its native sample rate
- For batch processing or long files, consider downsampling to 44100 Hz before processing

---

## Project structure

```
Autotune_program/
├── autotune.py        # Main application
├── requirements.txt   # Python dependencies
└── README.md          # This file
```

---

## License

Free for personal and educational use.
