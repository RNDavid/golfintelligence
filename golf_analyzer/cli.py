"""Command line: golf-analyzer VIDEO --height 5ft10 [options]"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from .checks import load_guides
from .pipeline import Options, run


def parse_height(s: str) -> float:
    """Height in inches from '66', '66in', '5ft6', "5'6", '5-6' or '168cm'."""
    s = s.strip().lower().replace('"', "").replace(" ", "")
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)cm", s):
        return float(m.group(1)) / 2.54
    if m := re.fullmatch(r"(\d)(?:ft|'|-)(\d{1,2}(?:\.\d+)?)?(?:in)?", s):
        return int(m.group(1)) * 12 + float(m.group(2) or 0)
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)(?:in)?", s):
        return float(m.group(1))
    raise argparse.ArgumentTypeError(f"Can't read height '{s}'. Try 70, 5ft10, 5-10 or 178cm.")


VIEW_ARGS = {"face-on": "face_on", "dtl": "dtl", "down-the-line": "dtl", "auto": "auto"}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="golf-analyzer",
        description="Break down one golf swing from a phone video.",
    )
    p.add_argument("video", type=Path, help="video file with one swing")
    p.add_argument("--height", type=parse_height, required=True,
                   help="golfer's height, e.g. 70, 5ft10, 5-10 or 178cm")
    p.add_argument("--hand", choices=["R", "L", "auto"], default="auto",
                   help="right- or left-handed golfer (default: detect from the top of the backswing)")
    p.add_argument("--view", choices=list(VIEW_ARGS), default="auto",
                   help="camera angle: face-on or dtl (down the line). Default: detect")
    p.add_argument("--capture-fps", type=float, default=None,
                   help="for slow-motion clips: the capture rate (e.g. 120 or 240) so tempo is in seconds")
    p.add_argument("--out", type=Path, default=Path("out"), help="output folder (default: out)")
    p.add_argument("--speed", type=float, default=None,
                   help="playback speed of the output video (default 0.5, or 1.0 for slow-motion clips)")
    p.add_argument("--freeze", type=float, default=1.0,
                   help="seconds to hold on the top and impact (0 to turn off)")
    p.add_argument("--guides", type=Path, default=None, help="JSON file overriding the check ranges")
    for name in ("takeaway", "top", "impact", "finish"):
        p.add_argument(f"--{name}", type=int, default=None, metavar="FRAME",
                       help=f"set the {name} frame by hand (see the key frames image)")
    p.add_argument("--no-video", action="store_true", help="skip the video; write numbers and key frames only")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.video.exists():
        print(f"No such file: {args.video}", file=sys.stderr)
        return 2
    opts = Options(
        height_in=args.height, hand=args.hand, view=VIEW_ARGS[args.view],
        capture_fps=args.capture_fps, speed=args.speed, freeze_s=args.freeze,
        takeaway=args.takeaway, top=args.top, impact=args.impact, finish=args.finish,
        render=not args.no_video, guides=load_guides(args.guides),
    )
    last = {"stage": None}

    def progress(stage: str, frac: float) -> None:
        if stage != last["stage"]:
            print(f"{stage} ...")
            last["stage"] = stage

    summary = run(args.video, args.out, opts, progress=progress)
    ev = summary["events"]
    view = {"face_on": "face-on", "dtl": "down the line", "angled": "angled"}[summary["camera_view"]]
    print(f"Golfer: {'right' if summary['hand'] == 'R' else 'left'}-handed"
          f"{' (detected)' if summary['hand_detected'] else ''}   "
          f"Camera: {view}{' (detected)' if summary['view_detected'] else ''}   "
          f"Slow motion: {'yes' if summary['slow_motion'] else 'no'}")
    print("Key frames: " + ", ".join(
        f"{k} {v}{'' if summary['events_auto'][k] else ' (set by hand)'}" for k, v in ev.items()))
    for c in summary["checks"]:
        if c["value"] is None:
            continue
        flag = " ?" if c["low_confidence_for_angle"] else ""
        extra = [f"guide {c['guide']}"] if c["guide"] else []
        if c.get("tour"):
            extra.append(f"tour {c['tour']['text']}")
        extra = f"  ({'; '.join(extra)})" if extra else ""
        print(f"  {c['moment']:8s} {c['label']:38s} {c['display']}{flag}{extra}")
    for w in summary["notes"]:
        print(f"Note: {w}")
    print(f"Files are in {args.out}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
