"""Event detection and measurement signs on synthetic swings with known answers,
for both hands and both camera angles."""

import numpy as np
import pytest

from golf_analyzer.analysis import analyze
from synth import TRUTH, make_swing

IN = 39.3701
CASES = [(h, v) for h in "RL" for v in ("face_on", "dtl")]


@pytest.fixture(scope="module", params=[30.0, 240.0], ids=["30fps", "240fps"])
def fps(request):
    return request.param


def run(hand, view, fps, **kw):
    track, truth = make_swing(hand, view, fps=fps, noise_px=1.0, noise_m=0.004, **kw)
    return analyze(track, height_in=1.8 * IN, capture_fps=fps if fps > 60 else None), truth


@pytest.mark.parametrize("hand,view", CASES)
def test_detects_hand_view_and_events(hand, view, fps):
    a, truth = run(hand, view, fps)
    assert a.sides.hand == hand and a.hand_detected
    assert a.camera_view == view and a.view_detected
    tol = 2 if fps < 60 else int(0.03 * fps)   # 2 frames at 30 fps, ~30 ms in slow motion
    ev = a.events
    assert abs(ev.top - truth["top"]) <= tol
    assert abs(ev.impact - truth["impact"]) <= tol
    # Filmed down the line, the first inches of the takeaway go toward the
    # lens and barely move in the picture, so it's found up to ~0.1 s late.
    late = 0.04 if view == "face_on" else 0.13
    assert -tol <= ev.takeaway - truth["takeaway"] <= max(tol, int(late * fps))
    assert ev.p3 is not None and ev.takeaway < ev.p3 < ev.top
    assert ev.p5 is not None and ev.top < ev.p5 < ev.impact
    assert ev.impact < ev.finish


@pytest.mark.parametrize("hand,view", CASES)
def test_turn_signs_and_sizes(hand, view, fps):
    a, _ = run(hand, view, fps)
    top, imp = a.values["top"], a.values["impact"]
    assert top["top_hip_turn"] == pytest.approx(TRUTH["top_hip_turn"], abs=5)
    assert top["top_shoulder_turn"] == pytest.approx(TRUTH["top_shoulder_turn"], abs=5)
    assert top["top_x_factor"] == pytest.approx(45, abs=7)
    # Open at impact. At 30 fps a one-frame miss is ~10° of hip turn.
    tol = 12 if fps < 60 else 6
    assert imp["imp_hips_open"] == pytest.approx(TRUTH["imp_hips_open"], abs=tol)
    assert imp["imp_shoulders_open"] > 0


@pytest.mark.parametrize("hand,view", CASES)
def test_posture_and_movement(hand, view, fps):
    a, _ = run(hand, view, fps)
    addr, top, imp = a.values["address"], a.values["top"], a.values["impact"]
    assert addr["addr_spine_forward"] == pytest.approx(TRUTH["addr_spine_forward"], abs=3)
    assert addr["addr_spine_tilt"] == pytest.approx(TRUTH["addr_spine_tilt"], abs=3)
    assert imp["imp_spine_tilt"] == pytest.approx(TRUTH["imp_spine_tilt"], abs=5)
    assert addr["addr_stance_width"] == pytest.approx(0.42 * IN, abs=1.5)
    # Hips slide toward the target by impact, slightly away at the top.
    assert imp["imp_hip_sway"] == pytest.approx(TRUTH["imp_hip_sway_m"] * IN, abs=1.0)
    assert top["top_hip_sway"] == pytest.approx(TRUTH["top_hip_sway_m"] * IN, abs=1.0)
    assert imp["imp_hip_thrust"] == pytest.approx(TRUTH["imp_hip_thrust_m"] * IN, abs=1.0)


def test_scale(fps):
    a, truth = run("R", "face_on", fps)
    assert a.px_per_in == pytest.approx(truth["px_per_m"] / IN, rel=0.05)


def test_tempo_ratio_in_slow_motion():
    a, _ = run("R", "face_on", 240.0)
    assert a.values["tempo"]["tempo_ratio"] == pytest.approx(TRUTH["tempo_ratio"], abs=0.25)
    assert a.tempo["downswing"]["seconds"] == pytest.approx(0.28, abs=0.04)


@pytest.mark.parametrize("view", ["face_on", "dtl"])
def test_swapped_labels_are_corrected_when_hand_is_given(view):
    track, _ = make_swing("R", view, fps=30.0, mirror_labels=True)
    auto = analyze(track, height_in=70)
    assert auto.sides.hand == "L"          # labels swapped: looks left-handed...
    fixed = analyze(track, height_in=70, hand="R")
    assert fixed.sides.hand == "R"
    assert any("swapped" in w for w in fixed.warnings)
    # ...and either way the measurements match the unswapped clip.
    ref = analyze(make_swing("R", view, fps=30.0)[0], height_in=70)
    for a in (auto, fixed):
        assert a.values["top"]["top_hip_turn"] == pytest.approx(ref.values["top"]["top_hip_turn"], abs=1)
        assert a.values["impact"]["imp_hip_sway"] == pytest.approx(ref.values["impact"]["imp_hip_sway"], abs=0.3)


def test_overrides_are_used():
    track, truth = make_swing("R", "face_on", fps=30.0)
    a = analyze(track, height_in=70, overrides={"top": 40, "impact": 53})
    assert a.events.top == 40 and a.events.impact == 53
    assert not a.events.auto["top"] and a.events.auto["takeaway"]


def test_sequence_order():
    from golf_analyzer import analysis
    from golf_analyzer.landmarks import Sides

    # Hips peak first, then shoulders, then the arm: rotation curves offset in time.
    T, fps = 200, 240.0
    t = np.arange(T)

    def drop(center):  # turn falling from +90 to -90 fastest at `center`
        return -90 * np.tanh((t - center) / 12)

    series = {"hip_turn": drop(110), "shoulder_turn": drop(120)}
    world = np.zeros((T, 33, 3))
    ang = np.radians(90 * np.tanh((t - 130) / 12))
    world[:, 11] = [0, 0, 0]
    world[:, 15] = np.stack([np.cos(ang), np.sin(ang), np.zeros(T)], 1)
    ev = analysis.Events(takeaway=10, top=80, impact=140, finish=190)
    seq = analysis.downswing_sequence(series, world, Sides("R"), ev, fps, 1 / fps)
    assert seq["order"] == ["hips", "shoulders", "lead arm"] and seq["in_order"] and seq["reliable"]
    assert seq["peaks"]["hips"]["ms_before_impact"] == pytest.approx(30 / fps * 1000, abs=6)


def test_warns_when_golfer_is_small_in_the_picture():
    track, _ = make_swing("R", "dtl", fps=30.0)
    assert not any("pixels tall" in w for w in analyze(track, height_in=1.8 * IN).warnings)
    track.image[:, :, :2] *= 0.12          # ~150 px tall, like a shrunken phone clip
    assert any("pixels tall" in w for w in analyze(track, height_in=1.8 * IN).warnings)
