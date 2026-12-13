"""Draw the annotated video: the swing with a skeleton, the hands' path and
angle tags, and a live panel beside it (phase, turn and movement charts,
checkpoints, tempo)."""

from __future__ import annotations

import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import landmarks as L
from .analysis import PHASES, Analysis
from .pose import iter_frames

VIDEO_H = 1280
PANEL_W = 640
M = 28  # panel margin

BG = (17, 20, 24)
CARD = (27, 31, 37)
GRID = (52, 58, 66)
TEXT = (232, 234, 237)
MUTED = (154, 160, 166)
FAINT = (95, 101, 110)
TRAIL = (242, 169, 0)      # trail side
LEAD = (79, 195, 247)      # lead side
SPINE = (240, 240, 240)
OK = (52, 199, 89)
OUTSIDE = (255, 159, 10)
HIPS_C = (0, 200, 160)
SHOULDERS_C = (180, 140, 255)
HEAD_C = (255, 130, 170)
PATH_BACK = (242, 169, 0)
PATH_DOWN = (90, 220, 255)
PHASE_COLORS = [(70, 76, 84), (88, 101, 242), (242, 169, 0), (0, 168, 150), (190, 90, 120)]

FONT_PATHS = {
    "regular": [
        "/usr/share/fonts/opentype/inter/Inter-Regular.otf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "bold": [
        "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
}


@lru_cache(maxsize=None)
def font(size: int, weight: str = "regular") -> ImageFont.ImageFont:
    for p in FONT_PATHS[weight]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def _text(draw, xy, s, size=18, weight="regular", fill=TEXT, anchor="la"):
    draw.text(xy, s, font=font(size, weight), fill=fill, anchor=anchor)


def _pill(draw, xy, s, color, size=17, anchor_center=True):
    f = font(size, "bold")
    l, t, r, b = draw.textbbox((0, 0), s, font=f)
    w, h = r - l + 14, b - t + 10
    x, y = xy
    if anchor_center:
        x, y = x - w / 2, y - h / 2
    draw.rounded_rectangle([x, y, x + w, y + h], radius=7, fill=(15, 15, 15), outline=color, width=2)
    draw.text((x + 7 - l, y + 5 - t), s, font=f, fill=color)


def _dashed(draw, p, q, color, width=2, dash=10):
    p, q = np.asarray(p, float), np.asarray(q, float)
    n = max(1, int(np.linalg.norm(q - p) // dash))
    for k in range(0, n, 2):
        a = p + (q - p) * k / n
        b = p + (q - p) * min(k + 1, n) / n
        draw.line([tuple(a), tuple(b)], fill=color, width=width)


def spine_label(a: Analysis) -> tuple[str, str]:
    """Which trunk angle to show for this camera angle: (series key, short label)."""
    return ("spine_tilt", "tilt") if a.camera_view == "face_on" else ("spine_forward", "spine")


# ------------------------------------------------------------------ body

def draw_body(img: Image.Image, a: Analysis, t: int, scale: float) -> None:
    d = ImageDraw.Draw(img, "RGBA")
    p = a.img[t] * scale
    s = a.sides
    ev = a.events
    a0, a1 = a.address_window

    # Address references: the spine line and a circle around the head.
    hip0 = np.median((a.img[a0:a1 + 1, L.L_HIP] + a.img[a0:a1 + 1, L.R_HIP]) / 2, axis=0) * scale
    sh0 = np.median((a.img[a0:a1 + 1, L.L_SHOULDER] + a.img[a0:a1 + 1, L.R_SHOULDER]) / 2, axis=0) * scale
    _dashed(d, hip0 - 0.15 * (sh0 - hip0), sh0 + 0.35 * (sh0 - hip0), (255, 255, 255, 110))
    head0 = np.median(a.img[a0:a1 + 1, L.NOSE], axis=0) * scale
    r = 4.5 * a.px_per_in * scale
    d.ellipse([head0[0] - r, head0[1] - r, head0[0] + r, head0[1] + r], outline=(255, 255, 255, 110), width=2)

    # The hands' path so far: backswing, then downswing and through.
    hands = a.hands * scale
    end = min(t, ev.finish)
    if end > ev.takeaway:
        back = [tuple(q) for q in hands[ev.takeaway:min(end, ev.top) + 1]]
        if len(back) > 1:
            d.line(back, fill=PATH_BACK + (200,), width=4, joint="curve")
        if end > ev.top:
            down = [tuple(q) for q in hands[ev.top:end + 1]]
            if len(down) > 1:
                d.line(down, fill=PATH_DOWN + (220,), width=4, joint="curve")

    for i, j in L.BONES:
        if s.is_trail_side(i) and s.is_trail_side(j):
            c = TRAIL
        elif i in (L.L_SHOULDER, L.L_HIP) and j in (L.R_SHOULDER, L.R_HIP):
            c = SPINE
        else:
            c = LEAD
        d.line([tuple(p[i]), tuple(p[j])], fill=c, width=5)
    hip_mid = (p[L.L_HIP] + p[L.R_HIP]) / 2
    sh_mid = (p[L.L_SHOULDER] + p[L.R_SHOULDER]) / 2
    d.line([tuple(hip_mid), tuple(sh_mid)], fill=SPINE, width=4)
    for idx in range(11, 33):
        if idx in (17, 18, 19, 20, 21, 22):  # skip finger points
            continue
        x, y = p[idx]
        c = TRAIL if s.is_trail_side(idx) else LEAD
        d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=c, outline=(0, 0, 0), width=1)
    x, y = p[L.NOSE]
    d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=SPINE, outline=(0, 0, 0))

    ser = a.series
    side = -1 if p[s.lead_knee][0] < p[s.trail_knee][0] else 1  # tags on the outside
    _pill(d, (p[s.lead_knee][0] + side * 58, p[s.lead_knee][1]), f"{ser['lead_knee_flex'][t]:.0f}°", LEAD)
    _pill(d, (p[s.trail_knee][0] - side * 58, p[s.trail_knee][1]), f"{ser['trail_knee_flex'][t]:.0f}°", TRAIL)
    key, label = spine_label(a)
    away = -np.sign(a.ball_dir[0]) if a.camera_view != "face_on" else np.sign(a.target_dir[0])
    mid = (hip_mid + sh_mid) / 2
    _pill(d, (mid[0] + (away or 1) * 100, mid[1]), f"{label} {_num(ser[key][t])}°", SPINE)
    e = p[s.lead_elbow]
    out = np.sign(e[0] - mid[0]) or 1  # away from the trunk, clear of the spine tag
    _pill(d, (e[0] + out * 70, e[1] - 30), f"lead arm {ser['lead_elbow'][t]:.0f}°", LEAD, size=15)


# ------------------------------------------------------------------ panel

def _num(v, decimals=0, sign=""):
    """A number for display, never "-0"."""
    v = round(float(v), decimals) + 0.0
    return f"{v:{sign}.{decimals}f}"


def _label_spots(marks, min_gap):
    """Where to put the labels of event marks [(name, x), ...]: centered on
    the mark, or pushed apart (first ends left of its mark, second starts
    right of its mark) when two are closer than min_gap. Returns
    [(dx, horizontal anchor), ...]."""
    spots = [(0, "m")] * len(marks)
    for k in range(len(marks) - 1):
        if abs(marks[k + 1][1] - marks[k][1]) < min_gap:
            spots[k], spots[k + 1] = (-3, "r"), (3, "l")
    return spots


def _chart(d, box, lines, t, events, title, unit, n):
    """lines: list of (values, color, label)."""
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, radius=12, fill=CARD)
    _text(d, (x0 + 16, y0 + 12), title, 17, "bold", TEXT)
    lx = x1 - 16
    for values, color, label in reversed(lines):
        s = f"{label} {_num(values[t], 0, '+')}{unit}" if unit == "°" else f"{label} {_num(values[t], 1, '+')} {unit}"
        f = font(15, "bold")
        w = d.textlength(s, font=f)
        _text(d, (lx, y0 + 14), s, 15, "bold", color, anchor="ra")
        lx -= w + 18
    px0, py0, px1, py1 = x0 + 46, y0 + 46, x1 - 16, y1 - 14
    allv = np.concatenate([v for v, _, _ in lines])
    lo, hi = float(np.nanmin(allv)), float(np.nanmax(allv))
    lo, hi = min(lo, 0), max(hi, 0)
    pad = max(1.0, (hi - lo) * 0.12)
    lo, hi = lo - pad, hi + pad

    def X(i):
        return px0 + (px1 - px0) * i / max(1, n - 1)

    def Y(v):
        return py1 - (py1 - py0) * (v - lo) / (hi - lo)

    d.line([(px0, Y(0)), (px1, Y(0))], fill=GRID, width=1)
    for v in (lo + pad, hi - pad):
        _text(d, (px0 - 8, Y(v)), _num(v), 13, fill=FAINT, anchor="rm")
    spots = _label_spots([(name, X(fi)) for name, fi in events], 40)
    for (name, fi), (dx, anchor) in zip(events, spots):
        xi = X(fi)
        for yy in range(int(py0), int(py1), 8):
            d.line([(xi, yy), (xi, yy + 4)], fill=GRID, width=1)
        _text(d, (xi + dx, py0 - 2), name, 12, fill=FAINT, anchor=anchor + "b")
    for values, color, _ in lines:
        pts = [(X(i), Y(values[i])) for i in range(0, t + 1)]
        if len(pts) > 1:
            d.line(pts, fill=color, width=3, joint="curve")
        cx, cy = X(t), Y(values[t])
        d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=color, outline=BG, width=2)


ROW = 25


def _row(d, x0, y, w, r, reached):
    g = r.guide
    if not reached:
        dot, vcol, val = GRID, FAINT, "—"
    else:
        dot = {"ok": OK, "outside": OUTSIDE, "info": MUTED}[r.status]
        vcol, val = TEXT, r.value_text()
    d.ellipse([x0, y + 5, x0 + 10, y + 15], fill=dot)
    _text(d, (x0 + 20, y), g.label, 15, fill=TEXT if reached else MUTED)
    _text(d, (x0 + w - 92, y), val, 15, "bold", vcol, anchor="ra")
    _text(d, (x0 + w, y + 1), r.range_text(), 14, fill=FAINT, anchor="ra")


def _check_rows(d, x0, y, w, title, results, reached, y_max):
    _text(d, (x0, y), title, 17, "bold", TEXT)
    _text(d, (x0 + w, y + 2), "guide", 13, fill=FAINT, anchor="ra")
    y += 28
    for r in results:
        if y + ROW > y_max:
            break
        _row(d, x0, y, w, r, reached)
        y += ROW
    return y


def movement_lines(a: Analysis):
    """The second chart's lines, chosen for what this camera angle sees."""
    ser = a.series
    if a.camera_view == "face_on":
        return "Movement toward target", [(ser["hip_sway"], HIPS_C, "hips"), (ser["head_sway"], HEAD_C, "head")]
    if a.camera_view == "dtl":
        return "Hips toward ball · head height", [(ser["hip_thrust"], HIPS_C, "hips"),
                                                  (ser["head_height"], HEAD_C, "head")]
    return "Hips toward target · head height", [(ser["hip_sway"], HIPS_C, "hips"),
                                                (ser["head_height"], HEAD_C, "head")]


def draw_panel(a: Analysis, t: int, height: int) -> Image.Image:
    img = Image.new("RGB", (PANEL_W, height), BG)
    d = ImageDraw.Draw(img)
    ev = a.events
    n = a.track.n_frames
    w = PANEL_W - 2 * M

    # Header: phase + timeline
    hand = {"R": "Right-handed", "L": "Left-handed"}[a.sides.hand]
    view = {"face_on": "Face-on", "dtl": "Down the line", "angled": "Angled view"}[a.camera_view]
    _text(d, (M, 24), f"SWING BREAKDOWN  ·  {hand}  ·  {view}", 15, "bold", MUTED)
    phase = ev.phase(t)
    _text(d, (M, 48), phase, 40, "bold", PHASE_COLORS[PHASES.index(phase)])
    bounds = [0, ev.takeaway, ev.top, ev.impact, ev.finish, n - 1]
    by = 112
    for k in range(5):
        xa = M + w * bounds[k] / (n - 1)
        xb = M + w * bounds[k + 1] / (n - 1)
        col = PHASE_COLORS[k] if bounds[k] <= t else tuple(int(c * 0.45) for c in PHASE_COLORS[k])
        d.rectangle([xa, by, xb, by + 12], fill=col)
    marks = [("top", M + w * ev.top / (n - 1)), ("impact", M + w * ev.impact / (n - 1))]
    for (name, xi), (dx, anchor) in zip(marks, _label_spots(marks, 70)):
        d.line([(xi, by - 4), (xi, by + 16)], fill=TEXT, width=2)
        _text(d, (xi + dx, by + 20), name, 13, fill=MUTED, anchor=anchor + "a")
    xc = M + w * t / (n - 1)
    d.polygon([(xc - 7, by - 10), (xc + 7, by - 10), (xc, by - 1)], fill=TEXT)

    # Live angles
    ty = 152
    key, _ = spine_label(a)
    tiles = [
        ("Hip turn", a.series["hip_turn"][t], HIPS_C),
        ("Shoulder turn", a.series["shoulder_turn"][t], SHOULDERS_C),
        ("X-factor", a.series["x_factor"][t], TEXT),
        ("Spine tilt" if key == "spine_tilt" else "Spine angle", a.series[key][t], SPINE),
    ]
    tw = (w - 3 * 10) / 4
    for k, (label, v, col) in enumerate(tiles):
        x = M + k * (tw + 10)
        d.rounded_rectangle([x, ty, x + tw, ty + 74], radius=12, fill=CARD)
        _text(d, (x + 12, ty + 10), label, 13, fill=MUTED)
        _text(d, (x + 12, ty + 30), f"{_num(v)}°", 28, "bold", col)

    # Charts
    marks = [("TOP", ev.top), ("IMP", ev.impact)]
    _chart(d, (M, 238, M + w, 392), [(a.series["hip_turn"], HIPS_C, "hips"),
                                     (a.series["shoulder_turn"], SHOULDERS_C, "shoulders")],
           t, marks, "Turn from address", "°", n)
    title, lines = movement_lines(a)
    _chart(d, (M, 402, M + w, 556), lines, t, marks, title, "in", n)

    # Checks (only those this camera angle measures well; the rest are in the app)
    y_max = height - 160
    shown = [r for r in a.checks if not r.low_confidence]
    y = 574
    for title, moment, fi in (("At address", "address", ev.takeaway), ("At the top", "top", ev.top),
                              ("At impact", "impact", ev.impact)):
        rows = [r for r in shown if r.guide.moment == moment]
        if rows:
            y = _check_rows(d, M, y, w, title, rows, t >= fi, y_max) + 10

    # Tempo
    _text(d, (M, y), "Tempo", 17, "bold", TEXT)
    y += 28
    reached = t >= ev.impact

    def secs(span):
        return f"{span['seconds']:.2f} s" if span["seconds"] is not None else f"{span['frames']} fr"

    line = (f"Backswing {secs(a.tempo['backswing'])}  ·  Downswing {secs(a.tempo['downswing'])}"
            if reached else "Backswing —  ·  Downswing —")
    _text(d, (M + 20, y), line, 15, fill=TEXT if reached else MUTED)
    y += ROW
    for r in (r for r in a.checks if r.guide.moment == "tempo"):
        _row(d, M, y, w, r, reached)
        y += ROW

    # Footer
    fy = height - 64
    d.line([(M, fy - 10), (M + w, fy - 10)], fill=GRID)
    _text(d, (M, fy), f"{view}  ·  {a.timing_note}", 13, fill=MUTED)
    _text(d, (M, fy + 20), "Estimates from one phone camera: guides, not verdicts.", 13, fill=FAINT)
    return img


# ------------------------------------------------------------------ frames & video

def compose(frame_bgr: np.ndarray, a: Analysis, t: int, banner: str | None = None) -> Image.Image:
    h, w = frame_bgr.shape[:2]
    scale = VIDEO_H / h
    vw = int(round(w * scale / 2) * 2)
    video = Image.fromarray(frame_bgr[:, :, ::-1]).resize((vw, VIDEO_H), Image.BILINEAR)
    draw_body(video, a, t, scale)
    vd = ImageDraw.Draw(video)
    secs = "" if a.seconds_per_frame is None else f"  ·  {t * a.seconds_per_frame:.2f} s"
    _text(vd, (16, VIDEO_H - 16), f"frame {t}{secs}", 16, "bold", TEXT, anchor="lb")
    if banner:
        _pill(vd, (vw / 2, 50), banner, TEXT, size=30)
    canvas = Image.new("RGB", (vw + PANEL_W, VIDEO_H), BG)
    canvas.paste(video, (0, 0))
    canvas.paste(draw_panel(a, t, VIDEO_H), (vw, 0))
    return canvas


def render_video(video_path: Path, a: Analysis, out_path: Path,
                 speed: float = 0.5, freeze_s: float = 1.0, progress=None) -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is required to write the video")
    fps_out = a.track.fps * speed
    n = a.track.n_frames
    holds = {a.events.top: "TOP", a.events.impact: "IMPACT"}
    n_hold = int(round(freeze_s * fps_out))
    proc = None
    try:
        for t, frame in enumerate(iter_frames(video_path)):
            if t >= n:
                break
            img = compose(frame, a, t)
            if proc is None:
                W, H = img.size
                proc = subprocess.Popen([
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                    "-r", f"{fps_out:.4f}", "-i", "-",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
                    "-movflags", "+faststart", str(out_path),
                ], stdin=subprocess.PIPE)
            proc.stdin.write(img.tobytes())
            if t in holds and n_hold > 0:
                held = compose(frame, a, t, banner=holds[t]).tobytes()
                for _ in range(n_hold):
                    proc.stdin.write(held)
            if progress and t % 5 == 0:
                progress(t, n)
    finally:
        if proc is not None:
            proc.stdin.close()
            if proc.wait() != 0:
                raise RuntimeError("ffmpeg failed while writing the video")


def key_frame_picks(a: Analysis) -> list[tuple[str, int]]:
    ev = a.events
    picks = [("Address", ev.address)]
    if ev.p3 is not None:
        picks.append((f"Lead arm parallel · {ev.p3}", ev.p3))
    picks.append((f"Top · {ev.top}", ev.top))
    if ev.p5 is not None:
        picks.append((f"Arm parallel, down · {ev.p5}", ev.p5))
    picks += [(f"Impact · {ev.impact}", ev.impact), (f"Finish · {ev.finish}", ev.finish)]
    return picks


def _crop_box(a: Analysis, w: int, h: int) -> tuple[int, int]:
    """Horizontal crop around where the golfer is during the swing (wide
    landscape clips would otherwise make very wide key-frame tiles)."""
    ev = a.events
    body = a.img[ev.takeaway:ev.finish + 1, 11:33, 0]
    lo, hi = float(np.nanmin(body)), float(np.nanmax(body))
    width = max(hi - lo + 0.25 * h, 0.6 * h)
    cx = (lo + hi) / 2
    x0 = int(np.clip(cx - width / 2, 0, max(0, w - width)))
    return x0, int(min(w, x0 + width))


def render_key_frames(video_path: Path, a: Analysis, out_path: Path) -> None:
    """One image with the detected moments side by side, to check detection quickly."""
    picks = key_frame_picks(a)
    wanted = {t for _, t in picks}
    grabbed = {}
    for t, frame in enumerate(iter_frames(video_path)):
        if t in wanted:
            grabbed[t] = frame
        if t >= max(wanted):
            break
    tiles = []
    for label, t in picks:
        frame = grabbed[t]
        h, w = frame.shape[:2]
        scale = VIDEO_H / h
        img = Image.fromarray(frame[:, :, ::-1]).resize((int(w * scale), VIDEO_H), Image.BILINEAR)
        draw_body(img, a, t, scale)
        x0, x1 = _crop_box(a, w, h)
        img = img.crop((int(x0 * scale), 0, int(x1 * scale), VIDEO_H))
        img = img.resize((max(1, img.width * 640 // VIDEO_H), 640), Image.BILINEAR)
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, img.width, 40], fill=BG)
        _text(d, (12, 10), label, 18, "bold", TEXT)
        tiles.append(img)
    sheet = Image.new("RGB", (sum(t.width for t in tiles) + 8 * (len(tiles) - 1), 640), BG)
    x = 0
    for tile in tiles:
        sheet.paste(tile, (x, 0))
        x += tile.width + 8
    sheet.save(out_path, quality=90)
