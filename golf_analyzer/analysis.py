"""Turn a pose track into swing events, per-frame measurements and checks.

Coordinates used:
  * image landmarks (pixels) for timing (the hands' path, which the eye can
    verify) and for anything that happens across the picture: lines and
    movements the camera sees side-on, exactly as a coach would draw them on
    the video (spine angle down the line, sway and spine tilt face-on);
  * MediaPipe's 3D "world" landmarks (meters, hip-centred) for rotation
    (hip and shoulder turn), joint angles, and movement toward or away from
    the lens. Those are estimates from a single camera.

Directions, from the golfer's stance at address:
  * "target"  (d): along the stance line toward the target;
  * "ball"    (f): horizontal, from the golfer toward the ball;
  * "up":          assumes the camera is roughly level.
Face-on assumes the golfer faces the lens; down the line assumes the camera
is behind the golfer looking toward the target.

Turns are measured from the golfer's own address position, so a slightly open
or closed setup doesn't count as turn. Positive turn = rotated away from the
target (backswing); "open" at impact = rotated toward the target.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import landmarks as L
from .checks import Guide, evaluate
from .pose import PoseTrack
from .smoothing import clean, gaussian_smooth

UP = np.array([0.0, -1.0, 0.0])
# Ankle -> knee -> hip -> shoulder -> nose, along the body, is about 87% of
# standing height. Measured along the segments, so a bent address posture
# doesn't shrink it.
STATURE_FRACTION = 0.87
IN_PER_M = 39.3701

PHASES = ["Address", "Backswing", "Downswing", "Follow-through", "Finish"]
EVENT_KEYS = ("takeaway", "top", "impact", "finish")
VIEW_NAMES = {"face_on": "face-on", "dtl": "down the line", "angled": "angled view"}


@dataclass
class Events:
    takeaway: int
    top: int
    impact: int
    finish: int
    auto: dict = field(default_factory=dict)  # which events were auto-detected
    address: int = 0                           # frame shown for address (inside the address window)
    p3: int | None = None                      # lead arm parallel to the ground, backswing
    p5: int | None = None                      # lead arm parallel to the ground, downswing

    def as_dict(self):
        return {k: getattr(self, k) for k in EVENT_KEYS}

    def phase(self, t: int) -> str:
        if t <= self.takeaway:
            return PHASES[0]
        if t <= self.top:
            return PHASES[1]
        if t <= self.impact:
            return PHASES[2]
        if t < self.finish:
            return PHASES[3]
        return PHASES[4]


@dataclass
class Analysis:
    track: PoseTrack
    sides: L.Sides
    events: Events
    img: np.ndarray            # (T,33,2) smoothed pixels
    world: np.ndarray          # (T,33,3) smoothed meters
    series: dict               # name -> (T,) per-frame values
    values: dict               # moment -> {key: value} at address / top / impact / tempo
    tempo: dict                # name -> {"frames": n, "seconds": s or None}
    sequence: dict             # downswing order of peak speeds
    checks: list               # list[CheckResult]
    camera_view: str           # "face_on", "dtl" or "angled"
    view_detected: bool
    target_dir: np.ndarray     # d, camera axes
    ball_dir: np.ndarray       # f, camera axes
    address_window: tuple      # (first, last) frame used for address values
    px_per_in: float
    height_in: float
    seconds_per_frame: float | None
    timing_note: str
    hand_detected: bool
    warnings: list

    @property
    def hands(self) -> np.ndarray:
        """(T,2) midpoint of the wrists in pixels: the hands on the grip."""
        return (self.img[:, L.L_WRIST] + self.img[:, L.R_WRIST]) / 2


# ---------------------------------------------------------------- geometry

def _unit(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n == 0, 1, n)


def joint_angle(a, b, c):
    """Angle at b (degrees) between b->a and b->c. Works on (...,D) arrays."""
    u, v = a - b, c - b
    cos = (u * v).sum(-1) / (np.linalg.norm(u, axis=-1) * np.linalg.norm(v, axis=-1) + 1e-9)
    return np.degrees(np.arccos(np.clip(cos, -1, 1)))


def horizontal(v):
    return v - (v @ UP)[..., None] * UP


def classify_view(stance_dir: np.ndarray) -> str:
    """Where the camera stood, from the stance line (lead minus trail side,
    horizontal) in camera axes (x = across the picture, z = away from the lens)."""
    h = _unit(horizontal(np.asarray(stance_dir, dtype=float)))
    if abs(h[0]) >= 0.75:
        return "face_on"
    if abs(h[2]) >= 0.85:
        return "dtl"
    return "angled"


def golfer_axes(view: str, stance_dir: np.ndarray, lead_minus_trail_x: float,
                hands_minus_hips_x: float, hands_minus_hips_w: np.ndarray):
    """Unit target (d) and ball (f) directions in camera axes.

    Face-on and down-the-line views snap to the camera axes, using the
    standard filming positions and what the camera sees directly rather than
    the 3D depth estimate:
      * face-on: the golfer faces the lens (ball toward the camera), and the
        target is on whichever side the lead foot is;
      * down the line: the camera is behind the golfer looking at the target
        (target away from the lens), and the ball is on whichever side the
        hands are.
    Handedness isn't used, so a clip where the tracker swapped the golfer's
    left and right still gets the right directions.
    """
    if view == "face_on":
        d = np.array([np.sign(lead_minus_trail_x) or 1.0, 0.0, 0.0])
        f = np.array([0.0, 0.0, -1.0])
    elif view == "dtl":
        f = np.array([np.sign(hands_minus_hips_x) or 1.0, 0.0, 0.0])
        d = np.array([0.0, 0.0, 1.0])
    else:
        d = _unit(horizontal(np.asarray(stance_dir, dtype=float)))
        f = np.cross(d, UP)
        if f @ np.asarray(hands_minus_hips_w) < 0:  # the hands are toward the ball
            f = -f
    return d, f


def in_plane(axis: np.ndarray) -> bool:
    """True if a horizontal direction runs across the picture."""
    return abs(axis[0]) >= 0.85


# ---------------------------------------------------------------- events

# Below this many pixels from ankle to head the pose model's angles get rough.
LOW_RES_PX = 250


def smoothing_params(fps_eff: float) -> dict:
    """Smoothing in roughly constant real time, so slow-motion clips keep
    their detail and normal-speed clips don't lose the fast downswing."""
    return {
        "img_sigma": max(0.6, 0.008 * fps_eff),
        "world_sigma": max(1.0, 0.015 * fps_eff),
        "median": 3 if fps_eff < 90 else 5,
    }


def detect_events(img: np.ndarray, size_px: float, fps_eff: float,
                  overrides: dict | None = None) -> tuple[Events, np.ndarray]:
    """Find takeaway, top, impact and finish from the hands' path in the
    picture. Returns the events and the hands' address position (pixels).

    Works for either hand and either camera angle: it only uses the
    midpoint of the wrists, which hold the grip together. Only the picture
    is used, not the 3D estimate: the estimated distance from the lens is
    too noisy at the start and end of the swing, where the timing matters.
    """
    overrides = {k: v for k, v in (overrides or {}).items() if v is not None}
    T = img.shape[0]
    hands = (img[:, L.L_WRIST] + img[:, L.R_WRIST]) / 2
    height = -hands[:, 1]
    speed = gaussian_smooth(np.r_[0.0, np.linalg.norm(np.diff(hands, axis=0), axis=1)], 1.0)

    # Top: the highest the hands get before their fastest moment (the
    # downswing). The finish can be higher; it comes after.
    t_fast = overrides.get("impact", int(np.argmax(speed)))
    top = overrides.get("top", int(np.argmax(height[: t_fast + 1])))

    # Address: where the hands rested before the swing, i.e. the last stretch
    # before the top in which they were near their farthest from the top.
    pre = hands[: top + 1]
    far_from_top = np.linalg.norm(pre - hands[top], axis=1)
    far = far_from_top >= 0.85 * far_from_top.max()
    end = int(np.flatnonzero(far)[-1]) if far.any() else 0
    start = end
    while start > 0 and far[start - 1]:
        start -= 1
    addr_pos = np.median(pre[start:end + 1], axis=0)

    # Takeaway: going back from the top, find where the hands are within a few
    # percent of the backswing's length from where they rested, then keep
    # going back while they're still moving the way the takeaway goes. That
    # finds the first movement, but not a forward press or a waggle, which
    # go another way.
    disp = np.linalg.norm(hands - addr_pos, axis=1)
    thresh = max(0.04 * disp[top], 0.01 * size_px)
    takeaway = 0
    for t in range(top, -1, -1):
        if disp[t] < thresh:
            takeaway = t
            break
    early = takeaway
    while early < top and disp[early] < 0.2 * disp[top]:
        early += 1
    way = hands[early] - hands[takeaway]
    way = way / (np.linalg.norm(way) + 1e-9)
    # "Moving" = more than 0.2% of body height per 1/30 s.
    step = max(1, int(round(fps_eff / 30)))
    eps = 0.002 * size_px
    while takeaway - step >= 0 and float((hands[takeaway] - hands[takeaway - step]) @ way) > eps:
        takeaway -= step
    takeaway = overrides.get("takeaway", takeaway)

    # Impact: the bottom of the hands' arc. Take the first stretch after the
    # top in which they're in the lower third, and the frame in it where they
    # are lowest in the picture. (On real clips this matched the frame where
    # the club meets the ball better than "closest to the address position":
    # golfers' hands come back higher than at address, and pass the address
    # spot a moment before or after impact depending on the camera angle.)
    low_line = -addr_pos[1] + 0.35 * (height[top] + addr_pos[1])
    t = top + 1
    while t < T and height[t] >= low_line:
        t += 1
    if t < T:
        a = t
        while t < T and height[t] < low_line:
            t += 1
        impact = a + int(np.argmin(height[a:t]))
    else:  # the hands never came back down in the clip
        impact = max(top + 1, min(T - 1, t_fast))
    impact = overrides.get("impact", impact)

    # Finish: the hands come to rest after impact (or, if they never do in
    # the clip, the highest they get).
    k = max(2, int(round(0.15 * fps_eff)))
    peak = float(speed[top:].max()) if top < T else 0.0
    finish = None
    for t in range(impact + 1, T - k + 1):
        if (speed[t:t + k] < 0.08 * peak).all():
            finish = t
            break
    if finish is None:
        finish = impact + int(np.argmax(height[impact:])) if impact < T - 1 else T - 1
    finish = overrides.get("finish", max(finish, min(T - 1, impact + 1)))

    auto = {k: k not in overrides for k in EVENT_KEYS}
    return Events(takeaway, top, impact, finish, auto), addr_pos


def detect_hand(world: np.ndarray, top: int) -> tuple[str, float]:
    """At the top of the backswing the hands are over the trail shoulder, and
    the lead arm is stretched across the chest. Returns ("R" or "L", margin
    in model meters): a right-hander's hands are nearer the right shoulder."""
    w = slice(max(0, top - 2), top + 3)
    hands = (world[w, L.L_WRIST] + world[w, L.R_WRIST]) / 2
    d_left = float(np.median(np.linalg.norm(hands - world[w, L.L_SHOULDER], axis=-1)))
    d_right = float(np.median(np.linalg.norm(hands - world[w, L.R_SHOULDER], axis=-1)))
    return ("R" if d_right < d_left else "L"), abs(d_left - d_right)


# ---------------------------------------------------------------- analysis

def analyze(track: PoseTrack, height_in: float, hand: str = "auto", view: str = "auto",
            capture_fps: float | None = None, slow_motion: bool = False,
            overrides: dict | None = None, guides: list[Guide] | None = None) -> Analysis:
    warnings = []
    T = track.n_frames
    if T < 10:
        raise RuntimeError("The clip is too short to contain a swing.")

    # Real frames per second of the action (for smoothing and stillness).
    if capture_fps:
        fps_eff = float(capture_fps)
    elif slow_motion:
        fps_eff = 120.0  # unknown slow-motion rate; a middling guess
    else:
        fps_eff = float(track.fps)
    sm = smoothing_params(fps_eff)

    raw_img, raw_world = track.image[:, :, :2], track.world
    img = clean(raw_img, sigma=sm["img_sigma"], median_window=sm["median"])
    world = clean(raw_world, sigma=sm["world_sigma"], median_window=sm["median"])

    # Size: pixels per model meter (ratio of the body's spread in the picture
    # to its spread in the 3D estimate, both seen from the camera), and the
    # golfer's height in model meters along the body segments.
    pts = [L.L_SHOULDER, L.R_SHOULDER, L.L_HIP, L.R_HIP, L.L_KNEE, L.R_KNEE, L.L_ANKLE, L.R_ANKLE]
    a = img[:, pts] - img[:, pts].mean(axis=1, keepdims=True)
    b = world[:, pts, :2] - world[:, pts, :2].mean(axis=1, keepdims=True)
    px_per_m = float(np.median(np.sqrt((a ** 2).sum((1, 2)) / ((b ** 2).sum((1, 2)) + 1e-12))))

    def seg(i, j):
        return np.linalg.norm(world[:, i] - world[:, j], axis=-1)

    hip_mid_w = (world[:, L.L_HIP] + world[:, L.R_HIP]) / 2
    sh_mid_w = (world[:, L.L_SHOULDER] + world[:, L.R_SHOULDER]) / 2
    path = ((seg(L.L_ANKLE, L.L_KNEE) + seg(L.R_ANKLE, L.R_KNEE)) / 2
            + (seg(L.L_KNEE, L.L_HIP) + seg(L.R_KNEE, L.R_HIP)) / 2
            + np.linalg.norm(sh_mid_w - hip_mid_w, axis=-1)
            + np.linalg.norm(world[:, L.NOSE] - sh_mid_w, axis=-1))
    stature_w = float(np.median(path)) / STATURE_FRACTION
    to_in = height_in / stature_w            # model meters -> real inches
    px_per_in = px_per_m / to_in
    size_px = px_per_m * stature_w

    ev, addr_pos = detect_events(img, size_px, fps_eff, overrides)
    if size_px < LOW_RES_PX:
        warnings.append(f"The golfer is only about {size_px:.0f} pixels tall in this clip, so turn and "
                        "joint angles are rough (turns tend to read low). Use the original, "
                        "full-resolution video, with the golfer filling most of the picture's height.")

    # Handedness. If the user chose it and the body tracking clearly says the
    # opposite, the tracker has the golfer's left and right swapped (it can,
    # especially from behind): swap the labels back.
    det_hand, margin = detect_hand(world, ev.top)
    hand_detected = hand not in ("R", "L")
    if hand_detected:
        hand = det_hand
        if margin < 0.05:
            warnings.append("Couldn't tell for sure which way the golfer swings. "
                            "If the colors look wrong, set right- or left-handed and re-run.")
    elif det_hand != hand and margin >= 0.08:
        img, world = img[:, L.MIRROR], world[:, L.MIRROR]
        hip_mid_w = (world[:, L.L_HIP] + world[:, L.R_HIP]) / 2
        sh_mid_w = (world[:, L.L_SHOULDER] + world[:, L.R_SHOULDER]) / 2
        warnings.append("The body tracking had the golfer's left and right swapped; "
                        "corrected using the handedness you chose.")
    s = L.Sides(hand)

    # Address window: the still frames just before the takeaway.
    n_addr = max(3, int(round(0.25 * fps_eff)))
    a1 = ev.takeaway
    a0 = max(0, a1 - n_addr + 1)
    win = slice(a0, a1 + 1)
    ev.address = (a0 + a1) // 2
    if ev.takeaway < 2:
        warnings.append("The clip starts as the swing begins, so address is measured on its "
                        "first frames. Start recording a second or two before the takeaway.")

    def med(x):
        return float(np.median(x[win], axis=0)) if np.ndim(x) == 1 else np.median(x[win], axis=0)

    # Camera angle and the golfer's directions.
    stance = sum(med(world[:, lead] - world[:, trail]) for lead, trail in (
        (s.lead_shoulder, s.trail_shoulder), (s.lead_hip, s.trail_hip), (s.lead_ankle, s.trail_ankle)))
    view_detected = view not in VIEW_NAMES
    if view_detected:
        view = classify_view(stance)
    lead_minus_trail_x = sum(med(img[:, lead, 0] - img[:, trail, 0]) for lead, trail in (
        (s.lead_shoulder, s.trail_shoulder), (s.lead_hip, s.trail_hip), (s.lead_ankle, s.trail_ankle)))
    hands_img = (img[:, L.L_WRIST] + img[:, L.R_WRIST]) / 2
    hip_mid_i = (img[:, L.L_HIP] + img[:, L.R_HIP]) / 2
    sh_mid_i = (img[:, L.L_SHOULDER] + img[:, L.R_SHOULDER]) / 2
    hands_minus_hips_x = med(hands_img[:, 0] - hip_mid_i[:, 0])
    hands_minus_hips_w = med((world[:, L.L_WRIST] + world[:, L.R_WRIST]) / 2 - hip_mid_w)
    d, f = golfer_axes(view, stance, lead_minus_trail_x, hands_minus_hips_x, hands_minus_hips_w)
    if view == "angled":
        warnings.append("Filmed at an angle: numbers are less reliable. Film face-on (camera facing "
                        "the chest) or down the line (camera behind the hands, looking at the target).")
    elif view == "face_on":
        warnings.append("Face-on view: spine angle, knee flex and movement toward the ball "
                        "need a down-the-line clip (marked ?).")
    else:
        warnings.append("Down-the-line view: sway toward the target and spine tilt need a "
                        "face-on clip (marked ?).")

    # ----------------------------------------------------------- per frame
    series = {}

    def turn(lead_idx, trail_idx):
        h = horizontal(world[:, trail_idx] - world[:, lead_idx])
        ang = np.degrees(np.unwrap(np.arctan2(h @ (-f), h @ (-d))))
        return ang - med(ang)

    series["hip_turn"] = turn(s.lead_hip, s.trail_hip)
    series["shoulder_turn"] = turn(s.lead_shoulder, s.trail_shoulder)
    series["x_factor"] = series["shoulder_turn"] - series["hip_turn"]

    def lean(axis):
        """Trunk angle from vertical, leaning toward +axis: from the picture
        if the axis runs across it, else from the 3D estimate."""
        if in_plane(axis):
            v = sh_mid_i - hip_mid_i
            return np.degrees(np.arctan2(v[:, 0] * np.sign(axis[0]), -v[:, 1]))
        v = sh_mid_w - hip_mid_w
        return np.degrees(np.arctan2(v @ axis, v @ UP))

    series["spine_forward"] = lean(f)      # bend toward the ball
    series["spine_tilt"] = lean(-d)        # tilt away from the target
    series["lead_knee_flex"] = 180 - joint_angle(world[:, s.lead_hip], world[:, s.lead_knee], world[:, s.lead_ankle])
    series["trail_knee_flex"] = 180 - joint_angle(world[:, s.trail_hip], world[:, s.trail_knee], world[:, s.trail_ankle])
    series["lead_elbow"] = joint_angle(world[:, s.lead_shoulder], world[:, s.lead_elbow], world[:, s.lead_wrist])
    series["trail_elbow"] = joint_angle(world[:, s.trail_shoulder], world[:, s.trail_elbow], world[:, s.trail_wrist])
    lead_arm = _unit(world[:, s.lead_wrist] - world[:, s.lead_shoulder])
    series["lead_arm_elevation"] = np.degrees(np.arcsin(np.clip(lead_arm @ UP, -1, 1)))

    # Movement, measured against the feet: both ankles until impact, then the
    # lead ankle (the trail heel comes up in the follow-through), joined smoothly.
    frames = np.arange(T)
    imp = min(ev.impact, T - 1)

    def anchor(x):
        both = (x[:, s.lead_ankle] + x[:, s.trail_ankle]) / 2
        lead = x[:, s.lead_ankle] + (both[imp] - x[imp, s.lead_ankle])
        return np.where((frames < imp)[:, None], both, lead)

    anchor_i, anchor_w = anchor(img), anchor(world)

    def moved(p_img, p_world, axis):
        """Inches moved along a direction since address."""
        if axis is UP:
            x = -(p_img - anchor_i)[:, 1] / px_per_in
        elif in_plane(axis):
            x = (p_img - anchor_i)[:, 0] * np.sign(axis[0]) / px_per_in
        else:
            x = ((p_world - anchor_w) @ axis) * to_in
        return x - med(x)

    head_i, head_w = img[:, L.NOSE], world[:, L.NOSE]
    series["hip_sway"] = moved(hip_mid_i, hip_mid_w, d)
    series["hip_thrust"] = moved(hip_mid_i, hip_mid_w, f)
    series["head_sway"] = moved(head_i, head_w, d)
    series["head_height"] = moved(head_i, head_w, UP)

    # Checkpoints: lead arm parallel to the ground, going back and coming down.
    elev = series["lead_arm_elevation"]
    back = [t for t in range(ev.takeaway, ev.top + 1) if elev[t] >= 0]
    down = [t for t in range(ev.top, min(ev.impact, T - 1) + 1) if elev[t] <= 0]
    ev.p3 = back[0] if back else None
    ev.p5 = down[0] if down else None

    if not (ev.takeaway < ev.top < ev.impact <= ev.finish):
        warnings.append(
            f"Key moments out of order (takeaway {ev.takeaway}, top {ev.top}, impact {ev.impact}, "
            f"finish {ev.finish}); check the key frames and fix them by hand."
        )

    # ----------------------------------------------------------- moments
    top, imp = min(ev.top, T - 1), min(ev.impact, T - 1)
    if in_plane(d):
        stance_in = abs(med(img[:, s.lead_ankle, 0] - img[:, s.trail_ankle, 0])) / px_per_in
    else:
        stance_in = float(np.linalg.norm(horizontal(med(world[:, s.lead_ankle] - world[:, s.trail_ankle])))) * to_in
    addr_spine = med(series["spine_forward"])
    values = {
        "address": {
            "addr_spine_forward": addr_spine,
            "addr_knee_flex": med((series["lead_knee_flex"] + series["trail_knee_flex"]) / 2),
            "addr_spine_tilt": med(series["spine_tilt"]),
            "addr_stance_width": stance_in,
        },
        "top": {
            "top_hip_turn": series["hip_turn"][top],
            "top_shoulder_turn": series["shoulder_turn"][top],
            "top_x_factor": series["x_factor"][top],
            "top_lead_elbow": series["lead_elbow"][top],
            "top_trail_elbow": series["trail_elbow"][top],
            "top_trail_knee": series["trail_knee_flex"][top],
            "top_hip_sway": series["hip_sway"][top],
            "top_head_sway": series["head_sway"][top],
        },
        "impact": {
            "imp_hips_open": -series["hip_turn"][imp],
            "imp_shoulders_open": -series["shoulder_turn"][imp],
            "imp_spine_change": series["spine_forward"][imp] - addr_spine,
            "imp_hip_thrust": series["hip_thrust"][imp],
            "imp_lead_knee": med(series["lead_knee_flex"]) - series["lead_knee_flex"][imp],
            "imp_hip_sway": series["hip_sway"][imp],
            "imp_head_sway": series["head_sway"][imp],
            "imp_spine_tilt": series["spine_tilt"][imp],
            "imp_head_drop": -series["head_height"][imp],
        },
        "tempo": {
            "tempo_ratio": (ev.top - ev.takeaway) / (ev.impact - ev.top) if ev.impact > ev.top else None,
        },
    }
    values = {m: {k: (None if v is None else float(v)) for k, v in vals.items()} for m, vals in values.items()}

    # ----------------------------------------------------------- timing
    # Slow-motion phone clips are saved at 30 fps but captured faster.
    if capture_fps:
        spf = 1.0 / capture_fps
        timing_note = f"Times assume {capture_fps:g} fps capture"
    elif slow_motion:
        spf = None
        timing_note = "Slow-motion clip: set the capture rate for times in seconds"
        warnings.append(timing_note)
    else:
        spf = 1.0 / track.fps
        timing_note = f"Times at {track.fps:.0f} fps"

    def span(a_, b_):
        n = b_ - a_
        return {"frames": int(n), "seconds": None if spf is None else round(n * spf, 3)}

    tempo = {
        "backswing": span(ev.takeaway, ev.top),
        "downswing": span(ev.top, ev.impact),
        "takeaway_to_impact": span(ev.takeaway, ev.impact),
    }

    sequence = downswing_sequence(series, world, s, ev, fps_eff, spf)
    checks = evaluate(values, guides, view)

    return Analysis(track, s, ev, img, world, series, values, tempo, sequence, checks,
                    view, view_detected, d, f, (a0, a1), px_per_in, height_in, spf, timing_note,
                    hand_detected, warnings)


def downswing_sequence(series, world, s: L.Sides, ev: Events, fps_eff: float,
                       spf: float | None) -> dict:
    """When the hips, shoulders and lead arm reach their top rotation speed
    on the way down. Efficient swings usually go hips, then shoulders, then
    arms. Needs slow motion: at 30 fps the peaks are only a frame or two apart."""
    T = len(series["hip_turn"])
    dt = 1.0 / fps_eff
    a, b = ev.top, min(T - 1, ev.impact + max(2, (ev.impact - ev.top) // 3))
    if b - a < 3:
        return {"order": [], "reliable": False}
    hips = -np.gradient(series["hip_turn"]) / dt            # toward the target = positive
    shoulders = -np.gradient(series["shoulder_turn"]) / dt
    arm = _unit(world[:, s.lead_wrist] - world[:, s.lead_shoulder])
    cosang = np.clip((arm[1:] * arm[:-1]).sum(-1), -1, 1)
    arm_speed = np.r_[0.0, np.degrees(np.arccos(cosang))] / dt
    peaks = {}
    for name, x in (("hips", hips), ("shoulders", shoulders), ("lead arm", arm_speed)):
        t = a + int(np.argmax(x[a:b + 1]))
        peaks[name] = {
            "frame": t,
            "deg_per_s": round(float(x[t]), 0),
            "ms_before_impact": None if spf is None else round((ev.impact - t) * spf * 1000, 0),
        }
    order = sorted(peaks, key=lambda k: peaks[k]["frame"])
    return {
        "order": order,
        "in_order": order == ["hips", "shoulders", "lead arm"],
        "peaks": peaks,
        "reliable": fps_eff >= 100,
    }
