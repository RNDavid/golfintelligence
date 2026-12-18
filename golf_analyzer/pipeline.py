"""One analysis run, shared by the command line and the local web UI."""

from __future__ import annotations

import csv
import json
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from .analysis import EVENT_KEYS, Analysis, analyze
from .checks import Guide, load_guides
from .tour import compare as tour_compare
from .pose import PoseTrack, iter_frames, track_pose, video_info

# progress(stage, fraction 0..1)
Progress = Callable[[str, float], None]


@dataclass
class Options:
    height_in: float
    hand: str = "auto"                   # "R", "L" or "auto"
    view: str = "auto"                   # "face_on", "dtl" or "auto"
    capture_fps: float | None = None     # slow-motion capture rate
    speed: float | None = None           # output playback speed; None = automatic
    freeze_s: float = 1.0
    takeaway: int | None = None
    top: int | None = None
    impact: int | None = None
    finish: int | None = None
    render: bool = True
    guides_path: str | None = None
    guides: list[Guide] | None = field(default=None, repr=False)

    def overrides(self) -> dict:
        return {k: getattr(self, k) for k in EVENT_KEYS}


def is_iphone_slow_motion(path: Path) -> bool:
    """iPhone slow-motion exports carry this QuickTime tag."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(path)],
            capture_output=True, text=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return False
    tags = json.loads(out or "{}").get("format", {}).get("tags", {})
    return str(tags.get("com.apple.quicktime.full-frame-rate-playback-intent")) == "0"


def probe(path: Path) -> dict:
    info = video_info(path)
    return {
        "fps": round(info.fps, 3),
        "frames": info.frames,
        "duration_s": round(info.duration, 2),
        "width": info.width,
        "height": info.height,
        "orientation": "portrait" if info.height > info.width else "landscape",
        "slow_motion": is_iphone_slow_motion(path),
    }


def output_names(stem: str) -> dict:
    return {
        "video": f"{stem}_breakdown.mp4",
        "key_frames": f"{stem}_key_frames.jpg",
        "metrics": f"{stem}_metrics.json",
        "frames_csv": f"{stem}_frames.csv",
        "pose_cache": f"{stem}_pose.npz",
    }


def run(video: Path, out_dir: Path, opts: Options, stem: str | None = None,
        progress: Progress | None = None) -> dict:
    """Analyse one clip; returns the summary that is also written as JSON."""
    progress = progress or (lambda stage, f: None)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = stem or video.stem
    names = output_names(stem)

    info = video_info(video)
    cache = out_dir / names["pose_cache"]
    track = PoseTrack.load(cache) if cache.exists() else None
    if track is not None and info.frames and abs(track.n_frames - info.frames) > 5:
        track = None  # cache is from a different clip with the same name
    if track is None:
        total = max(1, info.frames)
        progress("Tracking the body", 0.0)
        track = track_pose(iter_frames(video), info.fps, total,
                           progress=lambda i, n: progress("Tracking the body", min(1.0, i / n) * 0.7))
        track.save(cache)

    progress("Measuring", 0.72)
    slow_mo = is_iphone_slow_motion(video)
    guides = opts.guides if opts.guides is not None else load_guides(
        Path(opts.guides_path) if opts.guides_path else None)
    a = analyze(track, opts.height_in, opts.hand, opts.view, opts.capture_fps, slow_mo,
                opts.overrides(), guides)
    summary = build_summary(video, a, opts, slow_mo)
    summary["files"] = {k: v for k, v in names.items() if k != "pose_cache"}
    (out_dir / names["metrics"]).write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    write_frames_csv(a, out_dir / names["frames_csv"])

    from .render import render_key_frames, render_video

    progress("Drawing key frames", 0.74)
    render_key_frames(video, a, out_dir / names["key_frames"])
    if opts.render:
        speed = opts.speed if opts.speed is not None else (1.0 if slow_mo else 0.5)
        render_video(video, a, out_dir / names["video"], speed=speed, freeze_s=opts.freeze_s,
                     progress=lambda i, n: progress("Drawing the video", 0.75 + 0.25 * i / n))
    else:
        summary["files"].pop("video")
    progress("Done", 1.0)
    return summary


def _r(v, nd=1):
    return None if v is None else round(v, nd)


def build_summary(video: Path, a: Analysis, opts: Options, slow_mo: bool) -> dict:
    ev = a.events
    return {
        "video": video.name,
        "height_in": round(opts.height_in, 1),
        "hand": a.sides.hand,
        "hand_detected": a.hand_detected,
        "camera_view": a.camera_view,
        "view_detected": a.view_detected,
        "slow_motion": slow_mo,
        "capture_fps": opts.capture_fps,
        "fps": round(a.track.fps, 3),
        "n_frames": a.track.n_frames,
        "events": ev.as_dict(),
        "events_auto": ev.auto,
        "checkpoints": {"address": ev.address, "lead_arm_parallel_back": ev.p3,
                        "lead_arm_parallel_down": ev.p5},
        "address_window": list(a.address_window),
        "values": {m: {k: _r(v, 2 if m == "tempo" else 1) for k, v in vals.items()}
                   for m, vals in a.values.items()},
        "tempo": a.tempo,
        "sequence": a.sequence,
        "timing_note": a.timing_note,
        "checks": [
            {"key": r.guide.key, "label": r.guide.label, "moment": r.guide.moment,
             "value": _r(r.value, 2 if r.guide.moment == "tempo" else 1), "unit": r.guide.unit,
             "display": r.value_text(), "guide": r.range_text(), "status": r.status,
             "low_confidence_for_angle": r.low_confidence,
             "tour": tour_compare(r.guide.key, r.value)}
            for r in a.checks
        ],
        "notes": a.warnings,
        "options": {k: v for k, v in asdict(opts).items() if k != "guides"},
    }


def write_frames_csv(a: Analysis, path: Path) -> None:
    cols = list(a.series)
    with open(path, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["frame", "phase"] + cols)
        for t in range(a.track.n_frames):
            wr.writerow([t, a.events.phase(t)] + [f"{a.series[c][t]:.2f}" for c in cols])
