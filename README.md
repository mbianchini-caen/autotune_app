# autotune.py

Applicazione CLI in Python per la **correzione automatica del pitch** (autotune) di file audio.

---

## Requisiti

- Python 3.10+
- Le seguenti librerie (vedi `requirements.txt`):

| Libreria | Versione minima | Utilizzo |
|----------|----------------|----------|
| `librosa` | 0.10.0 | Caricamento audio, rilevamento pitch (pYIN) |
| `soundfile` | 0.12.0 | Salvataggio file WAV in output |
| `scipy` | 1.11.0 | Smoothing della curva di correzione |
| `numpy` | 1.24.0 | Elaborazione numerica dei segnali |

---

## Installazione

```bash
# Clona o scarica il repository
cd Autotune_program

# Installa le dipendenze
pip install -r requirements.txt
```

---

## Utilizzo

```
python autotune.py <input_file> <key> [--scale SCALE] [--speed 0.0-1.0] [--output OUTPUT]
```

### Esempi

```bash
# Correzione base: voce in Do maggiore
python autotune.py voce.wav C

# Effetto T-Pain (snap istantaneo, scala pentatonica)
python autotune.py voce.wav A --scale pentatonic --speed 1.0

# Correzione naturale e quasi impercettibile
python autotune.py voce.wav F# --scale minor --speed 0.3

# Specificare file di output
python autotune.py traccia.mp3 G --scale major --speed 0.6 --output corretta.wav

# Scala blues con tonica La bemolle
python autotune.py take.wav Ab --scale blues --speed 0.8
```

---

## Parametri

### Argomenti posizionali

| Parametro | Descrizione |
|-----------|-------------|
| `input_file` | File audio di ingresso (`.wav`, `.mp3`, `.flac`, `.ogg`, …) |
| `key` | Tonalità di riferimento (vedi tabella sotto) |

### Opzioni

| Opzione | Default | Descrizione |
|---------|---------|-------------|
| `--scale` | `major` | Tipo di scala (vedi tabella scale) |
| `--speed` | `0.5` | Velocità di correzione: `0.0` = nessuna correzione, `1.0` = snap istantaneo (effetto robotico) |
| `--output` / `-o` | `<nome_file>_autotuned.wav` | Percorso del file di output |

### Tonalità supportate (`key`)

```
C   C#   D   D#   E   F   F#   G   G#   A   A#   B
                                  (anche: Bb  Eb  Ab  Db  Gb)
```

### Scale disponibili (`--scale`)

| Valore | Note (da C) | Descrizione |
|--------|-------------|-------------|
| `major` | C D E F G A B | Scala maggiore (default) |
| `minor` | C D Eb F G Ab Bb | Scala minore naturale |
| `harmonic_minor` | C D Eb F G Ab B | Minore armonica (VII alzato) |
| `pentatonic` | C D E G A | Pentatonica (pop, jazz, R&B) |
| `blues` | C Eb F F# G Bb | Blues (pentatonica + blue note) |
| `chromatic` | tutte le 12 note | Nessuna correzione tonale |

### Guida alla scelta di `--speed`

| Valore | Effetto |
|--------|---------|
| `0.0` | Nessuna correzione applicata |
| `0.1 – 0.3` | Correzione impercettibile, suono naturale |
| `0.4 – 0.6` | Correzione standard (default `0.5`) |
| `0.7 – 0.9` | Correzione evidente, leggermente artificiale |
| `1.0` | Snap istantaneo alla nota: effetto T-Pain / robotico |

---

## Come funziona

Il processo si articola in tre fasi:

### Fase 1 — Rilevamento del pitch
Viene usato l'algoritmo **pYIN** (`librosa.pyin`), una versione probabilistica di YIN, per stimare la frequenza fondamentale (F0) del segnale frame per frame (frame da 2048 campioni, hop da 512).

### Fase 2 — Calcolo della correzione
Per ogni frame vocale rilevato:
1. Si trova la **nota più vicina** appartenente alla scala target
2. Si calcola la differenza in semitoni: `shift = 12 × log₂(f_target / f_rilevata)`
3. Lo shift viene **scalato per `--speed`** (blending tra 0 e la correzione piena)
4. La curva di shift viene **smoothata** con un filtro uniforme (più smooth a bassa speed, più scattante ad alta speed) per evitare artefatti

### Fase 3 — Pitch shifting con overlap-add
Il segnale viene processato in **chunk sovrapposti** (32 hop ciascuno, ~0.37 s):
- Ogni chunk viene traslato in pitch del valore medio di shift nel chunk
- I chunk vengono ricomposti tramite **finestre di Hann** (overlap-add) per garantire transizioni fluide senza discontinuità udibili

---

## Formati audio supportati

In ingresso sono supportati tutti i formati gestiti da `librosa` + `soundfile`:

- `.wav` — consigliato (nessuna perdita di qualità)
- `.mp3`, `.flac`, `.ogg`, `.aiff`, `.m4a`

Il file di output è sempre salvato in **WAV PCM 16-bit**.

---

## Note sulle performance

- Il collo di bottiglia è il **pitch shifting** (chiamate a `librosa.effects.pitch_shift` per chunk)
- Tempi indicativi su CPU moderna (Intel i7 / Apple M1):

| Durata audio | Tempo di elaborazione |
|-------------|----------------------|
| 30 s | ~15–25 s |
| 3 min | ~2–4 min |
| 10 min | ~7–12 min |

- File a **sample rate elevato** (96 kHz) sono più lenti; il segnale viene caricato al sample rate nativo
- Per elaborazioni batch o file lunghi, considerare la riduzione del sample rate a 44100 Hz prima del processing

---

## Struttura del progetto

```
Autotune_program/
├── autotune.py        # Applicazione principale
└── requirements.txt   # Dipendenze Python
```

---

## Licenza

Uso libero a scopo personale e didattico.
