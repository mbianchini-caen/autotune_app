# Autotune VST3 (work in progress)

A real-time pitch-correction plugin for Ableton Live (and any VST3 host),
written in C++ with [JUCE](https://juce.com). Unlike the Python companion
app (offline, clip-based), this runs **live on a track**: insert it on an
audio track and the correction is applied while the audio plays.

> Status: early sketch. The DSP works but is intentionally simple; see
> "Known limitations" below.

## How it works

```
 audio in ──┬──────────────────────────────────────────────┐
            │                                              │ (dry)
            ▼                                              │
   channel average (mono)                                  │
            ▼                                              ▼
   PitchDetector (YIN)            PitchShifter ──────► mix ──► audio out
     f0 + voiced flag               ratio = 2^(shift/12)
            ▼                              ▲
   nearest scale note                      │
     (Key + Scale params)                  │
            ▼                              │
   one-pole glide (Retune Speed) ── shift ─┘
```

| Stage | Technique |
|-------|-----------|
| Pitch detection | Simplified YIN (CMNDF + absolute threshold + parabolic refinement) on a ~46 ms sliding window, input decimated ×2 |
| Correction | Nearest scale note, one-pole glide whose time constant is set by **Retune Speed** (1.0 ≈ instant snap / T-Pain) |
| Pitch shifting | Dual-tap crossfaded delay line (classic harmonizer design), 40 ms sweep window |

Scales and note tables mirror `autotune/core.py`.

Reported plugin latency: ~20 ms (half the shifter window). Ableton
compensates automatically on playback.

## Parameters

- **Key** — root note (C … B), default A
- **Scale** — major, minor, harmonic_minor, pentatonic, blues, chromatic
- **Retune Speed** — 0 = off, low = natural glide (~200 ms), 1 = instant snap
- **Mix** — dry/wet blend

The editor shows the detected note and the correction currently applied.

## Building (Windows)

Requirements: Visual Studio 2022 (C++ workload), CMake ≥ 3.22, internet
access for the first configure (downloads JUCE via FetchContent).

```powershell
cd vst3
cmake -S . -B build
cmake --build build --config Release
```

Outputs:

- VST3: `build\AutotuneVST_artefacts\Release\VST3\Autotune.vst3`
- Standalone test app: `build\AutotuneVST_artefacts\Release\Standalone\Autotune.exe`

## Installing into Ableton Live

1. Copy the **whole** `Autotune.vst3` folder to `C:\Program Files\Common Files\VST3\`
   (needs admin rights), or to any folder configured as a custom VST3
   location in Live's *Options → Preferences → Plug-Ins*.
2. In Live: *Preferences → Plug-Ins → Rescan*.
3. The plugin appears in the browser under *Plug-Ins → VST3 → Matteo Bianchini → Autotune*.
4. Drag it onto an audio track like any other effect.

Tip: the **Standalone** build is handy for quick tests with a microphone,
no DAW needed.

## Known limitations (sketch stage)

- The delay-line shifter introduces slight chorusing on large corrections
  (> 2–3 semitones); fine for typical correction amounts.
- Monophonic sources only (voice, lead instruments) — like every autotune.
- No formant preservation yet (strong shifts sound slightly "chipmunky").
- Stereo channels share one detector (analysis on the channel average).

## Possible next steps

- Formant preservation (cepstral envelope correction)
- PSOLA-based shifter for cleaner large shifts
- Per-note enable grid in the editor (like Auto-Tune's keyboard)
- MIDI input to force target notes
