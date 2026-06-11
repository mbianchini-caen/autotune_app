"""Headless smoke test for the GUI: load file -> process -> result chip."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

# Make the repo root importable regardless of where the script is run from.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import soundfile as sf
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer

from autotune.gui import MainWindow

sr = 22050
t = np.arange(sr * 2) / sr
detuned = 440.0 * 2 ** (-0.3 / 12)
y = 0.5 * np.sin(2 * np.pi * detuned * t).astype(np.float32)
wav = Path(tempfile.mkdtemp()) / "smoke.wav"
sf.write(str(wav), y, sr)

app = QApplication(sys.argv)
win = MainWindow()
win.show()

win._on_file_selected(str(wav))
assert win._process_btn.isEnabled(), "Process button should be enabled after file load"
win._key.setCurrentText("A")
win._scale.setCurrentText("major")
win._speed.setValue(100)
win._start_processing()

def check():
    if win._result.isVisible():
        out = win._result._path
        assert out and out.exists(), "result file missing"
        print(f"SMOKE_OK: {out.name} ({out.stat().st_size} bytes)")
        app.quit()

poll = QTimer()
poll.timeout.connect(check)
poll.start(200)

QTimer.singleShot(120_000, lambda: (print("SMOKE_TIMEOUT"), app.exit(2)))

sys.exit(app.exec())
