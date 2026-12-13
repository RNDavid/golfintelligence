"""Checkpoints shown at address, at the top, at impact, and for tempo.

The guide ranges are rough starting points, not verdicts: they come from
published averages for skilled adult golfers with full swings, they vary with
club, build, flexibility and style, and these measurements come from a single
phone camera. Most checks have no range yet and are shown for information.
A coach should edit them; pass a JSON file with --guides to override any, e.g.

    {"top_shoulder_turn": {"low": 75, "high": 100}, "top_trail_elbow": {"show": false}}
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

MOMENTS = ("address", "top", "impact", "tempo")


@dataclass(frozen=True)
class Guide:
    key: str
    moment: str          # "address", "top", "impact" or "tempo"
    label: str
    unit: str
    low: float | None = None
    high: float | None = None
    show: bool = True
    decimals: int = 0
    # Camera angle this measurement needs: "face_on" (it happens across the
    # picture when the camera faces the golfer's chest), "dtl" (across the
    # picture when filmed down the target line), or "any". From the other
    # angle the movement is mostly toward or away from the lens, which a
    # single camera estimates poorly.
    best_view: str = "any"


DEFAULT_GUIDES: list[Guide] = [
    # Address (median over the still frames before the takeaway)
    Guide("addr_spine_forward", "address", "Spine angle (bend toward ball)", "°", 30, 45, best_view="dtl"),
    Guide("addr_knee_flex", "address", "Knee flex", "°", 15, 35, best_view="dtl"),
    Guide("addr_spine_tilt", "address", "Spine tilt away from target", "°", best_view="face_on"),
    Guide("addr_stance_width", "address", "Stance width (ankle to ankle)", "in", decimals=1, best_view="face_on"),
    # Top of the backswing
    Guide("top_hip_turn", "top", "Hip turn", "°", 35, 55),
    Guide("top_shoulder_turn", "top", "Shoulder turn", "°", 80, 105),
    Guide("top_x_factor", "top", "X-factor (shoulders minus hips)", "°"),
    Guide("top_lead_elbow", "top", "Lead arm (180° = straight)", "°", 160, None, best_view="face_on"),
    Guide("top_trail_elbow", "top", "Trail elbow", "°"),
    Guide("top_trail_knee", "top", "Trail knee flex", "°", best_view="dtl"),
    Guide("top_hip_sway", "top", "Hips moved toward target", "in", decimals=1, best_view="face_on"),
    Guide("top_head_sway", "top", "Head moved toward target", "in", decimals=1, best_view="face_on"),
    # Impact
    Guide("imp_hips_open", "impact", "Hips open", "°", 30, 50),
    Guide("imp_shoulders_open", "impact", "Shoulders open", "°"),
    Guide("imp_spine_change", "impact", "Spine angle change (− = stood up)", "°", best_view="dtl"),
    Guide("imp_hip_thrust", "impact", "Hips moved toward ball", "in", decimals=1, best_view="dtl"),
    Guide("imp_lead_knee", "impact", "Lead knee straightened", "°", best_view="dtl"),
    Guide("imp_hip_sway", "impact", "Hips moved toward target", "in", decimals=1, best_view="face_on"),
    Guide("imp_head_sway", "impact", "Head moved toward target", "in", decimals=1, best_view="face_on"),
    Guide("imp_spine_tilt", "impact", "Spine tilt away from target", "°", best_view="face_on"),
    Guide("imp_head_drop", "impact", "Head drop since address", "in", decimals=1),
    # Tempo (frame counts, so it works without knowing the slow-motion rate).
    # Timed by the hands, which stop at the top about 0.1 s before the club
    # does, so it reads lower than the club-timed 3 : 1 often quoted; no
    # guide until there are hand-timed numbers to compare with.
    Guide("tempo_ratio", "tempo", "Backswing : downswing (hands)", ": 1", decimals=1),
]


@dataclass(frozen=True)
class CheckResult:
    guide: Guide
    value: float | None
    low_confidence: bool = False  # filmed from an angle this measurement handles poorly

    @property
    def status(self) -> str:
        """'ok', 'outside', or 'info' (no range)."""
        g = self.guide
        if self.value is None or (g.low is None and g.high is None):
            return "info"
        if g.low is not None and self.value < g.low:
            return "outside"
        if g.high is not None and self.value > g.high:
            return "outside"
        return "ok"

    def value_text(self) -> str:
        if self.value is None:
            return "–"
        unit = self.guide.unit
        sep = "" if unit in ("°",) else " "
        v = round(self.value, self.guide.decimals) + 0.0  # + 0.0 turns -0.0 into 0.0
        return f"{v:.{self.guide.decimals}f}{sep}{unit}"

    def range_text(self) -> str:
        g = self.guide
        if g.low is None and g.high is None:
            return ""
        if g.high is None:
            return f"≥ {g.low:g}"
        if g.low is None:
            return f"≤ {g.high:g}"
        return f"{g.low:g}–{g.high:g}"


def load_guides(path: Path | None) -> list[Guide]:
    if path is None:
        return list(DEFAULT_GUIDES)
    overrides = json.loads(Path(path).read_text())
    guides = []
    for g in DEFAULT_GUIDES:
        o = overrides.get(g.key, {})
        unknown = set(o) - {"low", "high", "show", "label", "best_view"}
        if unknown:
            raise ValueError(f"Unknown setting(s) for {g.key}: {sorted(unknown)}")
        guides.append(replace(g, **o))
    extra = set(overrides) - {g.key for g in DEFAULT_GUIDES}
    if extra:
        raise ValueError(f"Unknown check(s) in {path}: {sorted(extra)}")
    return guides


def poor_angle(best_view: str, camera_view: str) -> bool:
    return best_view != "any" and camera_view != best_view


def evaluate(values: dict[str, dict], guides: list[Guide] | None = None,
             camera_view: str = "angled") -> list[CheckResult]:
    """`values` maps a moment ("address", "top", ...) to {key: value}."""
    guides = guides if guides is not None else DEFAULT_GUIDES
    out = []
    for g in guides:
        if not g.show:
            continue
        v = values.get(g.moment, {}).get(g.key)
        out.append(CheckResult(g, None if v is None else float(v), poor_angle(g.best_view, camera_view)))
    return out
