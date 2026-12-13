import json

import numpy as np
import pytest

from golf_analyzer.analysis import UP, classify_view, golfer_axes, joint_angle
from golf_analyzer.checks import DEFAULT_GUIDES, CheckResult, evaluate, load_guides
from golf_analyzer.cli import parse_height
from golf_analyzer.landmarks import L_KNEE, L_WRIST, MIRROR, R_KNEE, R_WRIST, Sides
from golf_analyzer.smoothing import fill_gaps, median_filter


def test_joint_angle_right_angle():
    a, b, c = np.array([1.0, 0, 0]), np.zeros(3), np.array([0, 1.0, 0])
    assert joint_angle(a, b, c) == pytest.approx(90)


def test_camera_view():
    assert classify_view(np.array([1.0, 0, 0.1])) == "face_on"
    assert classify_view(np.array([-1.0, 0.2, 0])) == "face_on"
    assert classify_view(np.array([0.1, 0, 0.99])) == "dtl"
    assert classify_view(np.array([0.6, 0, 0.6])) == "angled"


def test_axes_face_on():
    # Right-hander facing the camera: target on the picture's right, ball toward the lens.
    d, f = golfer_axes("face_on", np.zeros(3), 200, 0, np.zeros(3))
    assert d == pytest.approx([1, 0, 0]) and f == pytest.approx([0, 0, -1])
    # For a right-hander the target is on the golfer's left: d = UP x f.
    assert np.cross(UP, f) == pytest.approx(d)
    # Left-hander: lead foot on the picture's left.
    d, f = golfer_axes("face_on", np.zeros(3), -200, 0, np.zeros(3))
    assert d == pytest.approx([-1, 0, 0]) and np.cross(f, UP) == pytest.approx(d)


def test_axes_down_the_line():
    # Right-hander from behind: stands on the left facing right, target away from the lens.
    d, f = golfer_axes("dtl", np.zeros(3), 0, 150, np.zeros(3))
    assert f == pytest.approx([1, 0, 0]) and d == pytest.approx([0, 0, 1])
    # Left-hander from behind: faces left, target still away from the lens.
    d, f = golfer_axes("dtl", np.zeros(3), 0, -150, np.zeros(3))
    assert f == pytest.approx([-1, 0, 0]) and d == pytest.approx([0, 0, 1])


def test_axes_angled_uses_hands_for_ball_side():
    stance = np.array([0.7, 0.0, 0.7])
    d, f = golfer_axes("angled", stance, 0, 0, np.array([-0.3, 0.1, 0.3]))
    assert d @ f == pytest.approx(0) and f @ np.array([-0.3, 0.1, 0.3]) > 0


def test_sides_mirror():
    r, l = Sides("R"), Sides("L")
    assert r.lead_wrist == L_WRIST and l.lead_wrist == R_WRIST
    assert r.trail_knee == R_KNEE and l.trail_knee == L_KNEE
    assert r.is_lead_side(L_KNEE) and r.is_trail_side(R_KNEE) and not r.is_lead_side(0)


def test_mirror_is_a_swap():
    assert MIRROR[MIRROR[15]] == 15 and MIRROR[11] == 12 and MIRROR[0] == 0
    assert sorted(MIRROR) == list(range(33))


def test_fill_gaps_and_median():
    x = np.array([0.0, np.nan, 2.0, 3.0, 100.0, 5.0, 6.0])
    filled = fill_gaps(x)
    assert filled[1] == pytest.approx(1.0)
    assert median_filter(filled, 3)[4] == pytest.approx(5.0)  # spike removed


@pytest.mark.parametrize("s,inches", [
    ("66", 66), ("5ft6", 66), ("5'6", 66), ("5-6", 66), ("5ft", 60), ("167.64cm", 66),
])
def test_parse_height(s, inches):
    assert parse_height(s) == pytest.approx(inches, abs=0.01)


def test_check_status():
    g = next(g for g in DEFAULT_GUIDES if g.key == "top_shoulder_turn")
    assert CheckResult(g, 90).status == "ok"
    assert CheckResult(g, 60).status == "outside"
    info = next(g for g in DEFAULT_GUIDES if g.key == "top_x_factor")
    assert CheckResult(info, 40).status == "info"


def test_low_confidence_for_angle():
    values = {"address": {"addr_spine_forward": 40, "addr_spine_tilt": 8}, "top": {"top_hip_turn": 45}}
    by_key = {r.guide.key: r for r in evaluate(values, camera_view="face_on")}
    assert by_key["addr_spine_forward"].low_confidence      # needs down the line
    assert not by_key["addr_spine_tilt"].low_confidence
    assert not by_key["top_hip_turn"].low_confidence        # any angle
    by_key = {r.guide.key: r for r in evaluate(values, camera_view="dtl")}
    assert not by_key["addr_spine_forward"].low_confidence
    assert by_key["addr_spine_tilt"].low_confidence


def test_guides_override(tmp_path):
    p = tmp_path / "g.json"
    p.write_text(json.dumps({"top_hip_turn": {"low": 30}, "top_trail_elbow": {"show": False}}))
    guides = {g.key: g for g in load_guides(p)}
    assert guides["top_hip_turn"].low == 30
    assert not guides["top_trail_elbow"].show
    p.write_text(json.dumps({"nope": {}}))
    with pytest.raises(ValueError):
        load_guides(p)
