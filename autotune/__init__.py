"""autotune — pitch-correction engine, CLI and GUI companion app for DAWs."""

from .core import (
    NOTES,
    SCALES,
    AutotuneError,
    process_file,
)

__all__ = ["NOTES", "SCALES", "AutotuneError", "process_file"]
__version__ = "0.2.0"
