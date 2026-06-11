"""
autotune.cli — Command-line interface for the autotune engine.

Usage:
    python -m autotune <input_file> <key> [options]

Examples:
    python -m autotune voice.wav C
    python -m autotune song.mp3 F# --scale minor --speed 0.8
    python -m autotune vocal.wav A --scale pentatonic --output corrected.wav
    python -m autotune take.wav G --scale major --speed 1.0   # T-Pain effect
"""

import argparse
import sys
from pathlib import Path

from . import core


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
        choices=list(core.SCALES.keys()),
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
    p.add_argument(
        "--gui",
        action="store_true",
        help="Ignore other arguments and launch the graphical interface",
    )
    return p


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv

    # `python -m autotune --gui` (or no args at all) launches the GUI.
    if argv == ["--gui"] or not argv:
        from .gui import run_gui
        sys.exit(run_gui())

    args = build_parser().parse_args(argv)

    try:
        root = core.parse_key(args.key)
        if not 0.0 <= args.speed <= 1.0:
            raise core.AutotuneError("--speed must be between 0.0 and 1.0")
    except core.AutotuneError as exc:
        sys.exit(f"[error] {exc}")

    input_path = Path(args.input)
    output_path = Path(args.output) if args.output else \
        input_path.with_name(input_path.stem + "_autotuned.wav")

    notes = ", ".join(core.scale_note_names(root, args.scale))
    speed_label = ("instant snap" if args.speed == 1.0
                   else "natural" if args.speed <= 0.4 else "medium")

    # Plain ASCII output: Windows consoles often default to cp1252,
    # which cannot encode box-drawing characters.
    print(f"\n{'-'*52}")
    print(f"  autotune")
    print(f"{'-'*52}")
    print(f"  Input  : {input_path}")
    print(f"  Key    : {core.NOTES[root]} {args.scale}  ({notes})")
    print(f"  Speed  : {args.speed}  ({speed_label})")
    print(f"  Output : {output_path}")
    print(f"{'-'*52}\n")

    last_stage = ""

    def progress(fraction: float, stage: str) -> None:
        nonlocal last_stage
        if stage != last_stage:
            last_stage = stage
            suffix = "" if fraction >= 1.0 else "..."
            print(f"  [{fraction*100:3.0f}%] {stage}{suffix}")

    try:
        out = core.process_file(
            input_path,
            args.key,
            scale=args.scale,
            speed=args.speed,
            output_path=output_path,
            progress=progress,
        )
    except core.AutotuneError as exc:
        sys.exit(f"[error] {exc}")

    print(f"\n  Saved -> {out}")
    print("  Done!\n")


if __name__ == "__main__":
    main()
