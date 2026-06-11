"""
autotune.gui — Desktop companion app for DAWs (Ableton Live, etc.).

Workflow:
    1. Drag an audio clip (exported from the DAW) onto the window
    2. Pick key / scale / correction speed
    3. Press "Process"
    4. Drag the result chip back into the DAW

Launch with:  python -m autotune --gui   (or run_gui.py)
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QMimeData, QThread, QUrl, Signal
from PySide6.QtGui import QDrag, QDragEnterEvent, QDropEvent, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from . import core

AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".aiff", ".aif", ".m4a"}

_STYLE = """
QWidget {
    background-color: #1e1e24;
    color: #d8d8e0;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
QLabel#title {
    font-size: 19px;
    font-weight: bold;
    color: #7ec8ff;
}
QLabel#subtitle { color: #8a8a96; }
QFrame#dropZone {
    border: 2px dashed #4a4a58;
    border-radius: 10px;
    background-color: #26262e;
}
QFrame#dropZone[active="true"] {
    border-color: #7ec8ff;
    background-color: #2a3340;
}
QFrame#resultChip {
    border: 1px solid #3f6e4f;
    border-radius: 8px;
    background-color: #233028;
}
QComboBox, QPushButton {
    background-color: #2e2e38;
    border: 1px solid #44444f;
    border-radius: 5px;
    padding: 5px 10px;
}
QPushButton#processBtn {
    background-color: #2d5d8f;
    font-weight: bold;
    padding: 8px;
}
QPushButton#processBtn:disabled { background-color: #2a2a33; color: #66666f; }
QPushButton:hover { border-color: #7ec8ff; }
QProgressBar {
    border: 1px solid #44444f;
    border-radius: 5px;
    background-color: #26262e;
    text-align: center;
}
QProgressBar::chunk { background-color: #2d5d8f; border-radius: 4px; }
QSlider::groove:horizontal {
    height: 5px; background: #44444f; border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 16px; margin: -6px 0; border-radius: 8px; background: #7ec8ff;
}
"""


def _is_audio_file(path: str) -> bool:
    return Path(path).suffix.lower() in AUDIO_EXTENSIONS


class ProcessWorker(QThread):
    """Runs core.process_file off the UI thread."""

    progressed = Signal(float, str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, input_path: Path, key: str, scale: str, speed: float):
        super().__init__()
        self._input = input_path
        self._key = key
        self._scale = scale
        self._speed = speed

    def run(self) -> None:
        try:
            out = core.process_file(
                self._input,
                self._key,
                scale=self._scale,
                speed=self._speed,
                progress=lambda f, s: self.progressed.emit(f, s),
            )
            self.finished_ok.emit(str(out))
        except core.AutotuneError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # unexpected DSP/IO failure
            self.failed.emit(f"Unexpected error: {exc}")


class DropZone(QFrame):
    """Accepts an audio file via drag & drop or click-to-browse."""

    file_selected = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(90)
        self.setCursor(Qt.PointingHandCursor)

        layout = QVBoxLayout(self)
        self._label = QLabel("Drop an audio clip here\n(or click to browse)")
        self._label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._label)

    def set_file_name(self, name: str) -> None:
        self._label.setText(name)

    def _set_active(self, active: bool) -> None:
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        urls = event.mimeData().urls()
        if urls and _is_audio_file(urls[0].toLocalFile()):
            self._set_active(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        self._set_active(False)

    def dropEvent(self, event: QDropEvent) -> None:
        self._set_active(False)
        urls = event.mimeData().urls()
        if urls and _is_audio_file(urls[0].toLocalFile()):
            self.file_selected.emit(urls[0].toLocalFile())
            event.acceptProposedAction()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            filters = "Audio files (*" + " *".join(sorted(AUDIO_EXTENSIONS)) + ")"
            path, _ = QFileDialog.getOpenFileName(self, "Choose audio file", "", filters)
            if path:
                self.file_selected.emit(path)


class ResultChip(QFrame):
    """Shows the processed file; draggable straight into the DAW."""

    def __init__(self):
        super().__init__()
        self.setObjectName("resultChip")
        self.setCursor(Qt.OpenHandCursor)
        self._path: Path | None = None

        layout = QHBoxLayout(self)
        self._label = QLabel("")
        self._label.setWordWrap(True)
        layout.addWidget(self._label, stretch=1)

        reveal = QPushButton("Show in folder")
        reveal.clicked.connect(self._reveal)
        layout.addWidget(reveal)

        self.hide()

    def set_result(self, path: str) -> None:
        self._path = Path(path)
        self._label.setText(
            f"✓ {self._path.name}\nDrag this box into Ableton (or any DAW)"
        )
        self.show()

    def _reveal(self) -> None:
        if self._path:
            import subprocess
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", str(self._path)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", str(self._path)])
            else:
                subprocess.Popen(["xdg-open", str(self._path.parent)])

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._path or not (event.buttons() & Qt.LeftButton):
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self._path))])
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction)


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Autotune — DAW companion")
        self.setMinimumWidth(440)
        self.setAcceptDrops(True)  # dropping anywhere on the window works too

        self._input_path: Path | None = None
        self._worker: ProcessWorker | None = None

        root = QVBoxLayout(self)
        root.setSpacing(12)

        title = QLabel("Autotune")
        title.setObjectName("title")
        subtitle = QLabel("Offline pitch correction · drag clips from/to your DAW")
        subtitle.setObjectName("subtitle")
        root.addWidget(title)
        root.addWidget(subtitle)

        self._drop = DropZone()
        self._drop.file_selected.connect(self._on_file_selected)
        root.addWidget(self._drop)

        # ── Parameters ────────────────────────────────────────────────────
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)

        grid.addWidget(QLabel("Key"), 0, 0)
        self._key = QComboBox()
        self._key.addItems(core.NOTES)
        grid.addWidget(self._key, 0, 1)

        grid.addWidget(QLabel("Scale"), 0, 2)
        self._scale = QComboBox()
        self._scale.addItems(list(core.SCALES.keys()))
        grid.addWidget(self._scale, 0, 3)

        grid.addWidget(QLabel("Speed"), 1, 0)
        self._speed = QSlider(Qt.Horizontal)
        self._speed.setRange(0, 100)
        self._speed.setValue(50)
        grid.addWidget(self._speed, 1, 1, 1, 2)
        self._speed_label = QLabel("0.50")
        self._speed.valueChanged.connect(
            lambda v: self._speed_label.setText(f"{v/100:.2f}")
        )
        grid.addWidget(self._speed_label, 1, 3)

        root.addLayout(grid)

        # ── Process / progress ────────────────────────────────────────────
        self._process_btn = QPushButton("Process")
        self._process_btn.setObjectName("processBtn")
        self._process_btn.setEnabled(False)
        self._process_btn.clicked.connect(self._start_processing)
        root.addWidget(self._process_btn)

        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.hide()
        root.addWidget(self._progress)

        self._status = QLabel("")
        self._status.setObjectName("subtitle")
        root.addWidget(self._status)

        self._result = ResultChip()
        root.addWidget(self._result)

    # Window-level drag & drop delegates to the drop zone logic.
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        urls = event.mimeData().urls()
        if urls and _is_audio_file(urls[0].toLocalFile()):
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        urls = event.mimeData().urls()
        if urls and _is_audio_file(urls[0].toLocalFile()):
            self._on_file_selected(urls[0].toLocalFile())

    def _on_file_selected(self, path: str) -> None:
        self._input_path = Path(path)
        self._drop.set_file_name(self._input_path.name)
        self._process_btn.setEnabled(True)
        self._result.hide()
        self._status.setText("")

    def _start_processing(self) -> None:
        if not self._input_path or self._worker:
            return
        self._process_btn.setEnabled(False)
        self._result.hide()
        self._progress.setValue(0)
        self._progress.show()

        self._worker = ProcessWorker(
            self._input_path,
            self._key.currentText(),
            self._scale.currentText(),
            self._speed.value() / 100.0,
        )
        self._worker.progressed.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.start()

    def _on_progress(self, fraction: float, stage: str) -> None:
        self._progress.setValue(int(fraction * 100))
        self._status.setText(stage + "…")

    def _on_done(self, output_path: str) -> None:
        self._progress.setValue(100)
        self._status.setText("Done")
        self._result.set_result(output_path)

    def _on_failed(self, message: str) -> None:
        self._progress.hide()
        self._status.setText("")
        QMessageBox.critical(self, "Processing failed", message)

    def _on_worker_finished(self) -> None:
        self._worker = None
        self._process_btn.setEnabled(self._input_path is not None)


def run_gui() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(_STYLE)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run_gui())
