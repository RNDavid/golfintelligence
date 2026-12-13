"""A synthetic golfer: a stick figure that swings with known timing and known
angles, seen from a chosen camera angle, in the same format MediaPipe gives.

Used by the tests to check event detection and the sign of every measurement
for both hands and both camera angles, without needing real footage.
"""

from __future__ import annotations

import numpy as np

from golf_analyzer import landmarks as L
from golf_analyzer.pose import PoseTrack

UP_CAM = np.array([0.0, -1.0, 0.0])
# Way the hands go from address, in golfer axes (target, ball, up).
SWING_PLANE = np.array([-1.0, -0.15, 0.5]) / np.linalg.norm([-1.0, -0.15, 0.5])

# Timeline in seconds.
T_ADDRESS, T_BACK, T_DOWN, T_FOLLOW, T_HOLD = 0.6, 0.84, 0.28, 0.6, 0.5
TRUTH = {
    "top_hip_turn": 45.0, "top_shoulder_turn": 90.0,
    "imp_hips_open": 40.0, "imp_shoulders_open": 25.0,
    "addr_spine_forward": 40.0, "addr_spine_tilt": 8.0, "imp_spine_tilt": 25.0,
    "top_hip_sway_m": -0.02, "imp_hip_sway_m": 0.08, "imp_hip_thrust_m": 0.03,
    "tempo_ratio": T_BACK / T_DOWN,
}


def _ease(u):
    u = np.clip(u, 0, 1)
    return 0.5 - 0.5 * np.cos(np.pi * u)


def _curve(t, a0, top, imp, fin):
    """Value over time: a0 at address, `top` at the top, `imp` at impact, `fin` at the finish."""
    t1 = T_ADDRESS
    t2 = t1 + T_BACK
    t3 = t2 + T_DOWN
    t4 = t3 + T_FOLLOW
    if t < t1:
        return a0
    if t < t2:
        return a0 + (top - a0) * _ease((t - t1) / T_BACK)
    if t < t3:
        return top + (imp - top) * _ease((t - t2) / T_DOWN)
    if t < t4:
        return imp + (fin - imp) * _ease((t - t3) / T_FOLLOW)
    return fin


def camera_axes(hand: str, view: str):
    """Target (d) and ball (f) directions in camera axes."""
    s = 1.0 if hand == "R" else -1.0
    if view == "face_on":
        f = np.array([0.0, 0.0, -1.0])            # golfer faces the camera
        d = s * np.cross(UP_CAM, f)
    elif view == "dtl":
        f = np.array([s, 0.0, 0.0])               # camera behind, looking at the target
        d = s * np.cross(UP_CAM, f)
    elif view == "angled":
        c, si = np.cos(np.radians(45)), np.sin(np.radians(45))
        f = np.array([-si, 0.0, -c])
        d = s * np.cross(UP_CAM, f)
    else:
        raise ValueError(view)
    return d, f


def make_swing(hand="R", view="face_on", fps=30.0, height_m=1.8, mirror_labels=False,
               noise_px=0.0, noise_m=0.0, model_scale=0.95, seed=0):
    """Returns (PoseTrack, truth) where truth holds the event frames."""
    rng = np.random.default_rng(seed)
    H = height_m
    dur = T_ADDRESS + T_BACK + T_DOWN + T_FOLLOW + T_HOLD
    n = int(round(dur * fps))
    d_cam, f_cam = camera_axes(hand, view)

    def to_cam(p):  # golfer frame (target, ball, up) -> camera axes
        return p[..., 0:1] * d_cam + p[..., 1:2] * f_cam + p[..., 2:3] * UP_CAM

    def rot_turn(v, deg):
        """Rotate a golfer-frame vector about vertical; positive turns away from the target."""
        th = np.radians(deg)
        # basis: -d -> cos(-d) + sin(-f)
        md, mf = -v[0], -v[1]
        nd = np.cos(th) * md - np.sin(th) * mf
        nf = np.sin(th) * md + np.cos(th) * mf
        return np.array([-nd, -nf, v[2]])

    stance = 0.42
    shank, thigh, trunk, neck = 0.246 * H, 0.245 * H, 0.288 * H, 0.10 * H
    frames_img, frames_world = [], []
    for i in range(n):
        t = i / fps
        hip_turn = _curve(t, 0, 45, -40, -80)
        sh_turn = _curve(t, 0, 90, -25, -100)
        alpha = _curve(t, 0, 115, 0, -115)        # arms swing up and back, down, up and through
        sway = _curve(t, 0, -0.02, 0.08, 0.12)
        thrust = _curve(t, 0, 0.0, 0.03, 0.05)
        bend = _curve(t, 40, 40, 40, 10)
        tilt = _curve(t, 8, 4, 25, 15)

        P = {}
        for idx, side in ((L.L_ANKLE, -1), (L.R_ANKLE, 1)):
            lead = (idx == L.L_ANKLE) == (hand == "R")
            P[idx] = np.array([stance / 2 * (1 if lead else -1), 0.0, 0.04 * H])
        hip_mid = np.array([sway, -0.06 + thrust, 0.47 * H])
        hip_line = rot_turn(np.array([-1.0, 0.0, 0.0]), hip_turn)  # lead -> trail, horizontal
        lead_hip = hip_mid - 0.09 * hip_line
        trail_hip = hip_mid + 0.09 * hip_line

        tv = np.array([-np.tan(np.radians(tilt)), np.tan(np.radians(bend)), 1.0])
        tv /= np.linalg.norm(tv)
        sh_mid = hip_mid + trunk * tv
        sh_line = rot_turn(np.array([-1.0, 0.0, 0.0]), sh_turn) + np.array([0, 0, -0.15 * np.sin(np.radians(tilt))])
        sh_line /= np.linalg.norm(sh_line)
        lead_sh = sh_mid - 0.19 * sh_line
        trail_sh = sh_mid + 0.19 * sh_line
        nose = sh_mid + neck * (tv + np.array([0, 0.35, 0])) / np.linalg.norm(tv + np.array([0, 0.35, 0]))

        # The arms swing on a tilted plane: up and away from the target going
        # back, up and toward it going through, so the hands rise from the
        # takeaway on, as in a real swing.
        a0 = np.array([0.0, np.sin(np.radians(25)), -np.cos(np.radians(25))])
        al = np.radians(alpha)
        plane = SWING_PLANE * np.array([np.sign(alpha) or 1.0, 1.0, 1.0])
        arm = np.cos(al) * a0 + abs(np.sin(al)) * plane
        arm /= np.linalg.norm(arm)
        arm = rot_turn(arm, sh_turn / 2)
        # Hands a little higher at impact than at address (as with a real
        # golfer, who straightens up some as the arms extend).
        hands = sh_mid + 0.62 * arm + np.array([0.0, 0.0, _curve(t, 0, 0, 0.03, 0.03)])
        lead_wr = hands - 0.03 * sh_line
        trail_wr = hands + 0.03 * sh_line
        lead_el = (lead_sh + lead_wr) / 2
        trail_el = (trail_sh + trail_wr) / 2 + 0.08 * np.array([0, 0, 1.0])

        def knee(hip, ankle):
            v = hip - ankle
            dist = np.linalg.norm(v)
            along = (shank ** 2 - thigh ** 2 + dist ** 2) / (2 * dist)
            h = np.sqrt(max(shank ** 2 - along ** 2, 1e-6))
            perp = np.array([0.0, 1.0, 0.0]) - (np.array([0.0, 1.0, 0.0]) @ v) / dist ** 2 * v
            perp /= np.linalg.norm(perp)
            return ankle + along * v / dist + h * perp  # knees bend toward the ball

        lead_is_left = hand == "R"
        LA, RA = P[L.L_ANKLE], P[L.R_ANKLE]
        Lhip, Rhip = (lead_hip, trail_hip) if lead_is_left else (trail_hip, lead_hip)
        Lsh, Rsh = (lead_sh, trail_sh) if lead_is_left else (trail_sh, lead_sh)
        Lel, Rel = (lead_el, trail_el) if lead_is_left else (trail_el, lead_el)
        Lwr, Rwr = (lead_wr, trail_wr) if lead_is_left else (trail_wr, lead_wr)

        pts = np.zeros((33, 3))
        pts[0] = nose
        for k in range(1, 11):
            pts[k] = nose + 0.01 * np.array([0, 0, 1.0])
        pts[L.L_SHOULDER], pts[L.R_SHOULDER] = Lsh, Rsh
        pts[L.L_ELBOW], pts[L.R_ELBOW] = Lel, Rel
        pts[L.L_WRIST], pts[L.R_WRIST] = Lwr, Rwr
        for k in (17, 19, 21):
            pts[k] = Lwr
        for k in (18, 20, 22):
            pts[k] = Rwr
        pts[L.L_HIP], pts[L.R_HIP] = Lhip, Rhip
        pts[L.L_KNEE], pts[L.R_KNEE] = knee(Lhip, LA), knee(Rhip, RA)
        pts[L.L_ANKLE], pts[L.R_ANKLE] = LA, RA
        for a, heel, toe in ((LA, L.L_HEEL, L.L_TOE), (RA, L.R_HEEL, L.R_TOE)):
            pts[heel] = a + np.array([0, -0.06, -0.03])
            pts[toe] = a + np.array([0, 0.16, -0.035])

        cam = to_cam(pts)
        hipc = (cam[L.L_HIP] + cam[L.R_HIP]) / 2
        world = (cam - hipc) * model_scale + rng.normal(0, noise_m, cam.shape)
        scale = 700.0
        img = np.empty((33, 3))
        img[:, 0] = 540 + scale * cam[:, 0] + rng.normal(0, noise_px, 33)
        img[:, 1] = 1750 + scale * cam[:, 1] + rng.normal(0, noise_px, 33)
        img[:, 2] = 1.0
        frames_img.append(img)
        frames_world.append(world)

    image, world = np.stack(frames_img), np.stack(frames_world)
    if mirror_labels:
        image, world = image[:, L.MIRROR], world[:, L.MIRROR]
    truth = {
        "takeaway": int(round(T_ADDRESS * fps)),
        "top": int(round((T_ADDRESS + T_BACK) * fps)),
        "impact": int(round((T_ADDRESS + T_BACK + T_DOWN) * fps)),
        "finish": int(round((T_ADDRESS + T_BACK + T_DOWN + T_FOLLOW) * fps)),
        "px_per_m": 700.0,
    }
    return PoseTrack(image, world, fps, 1080, 1920), truth
