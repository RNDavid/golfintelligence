"""MediaPipe Pose landmark indices, and the golfer's lead/trail sides."""

from __future__ import annotations

from dataclasses import dataclass

NOSE = 0
L_SHOULDER, R_SHOULDER = 11, 12
L_ELBOW, R_ELBOW = 13, 14
L_WRIST, R_WRIST = 15, 16
L_HIP, R_HIP = 23, 24
L_KNEE, R_KNEE = 25, 26
L_ANKLE, R_ANKLE = 27, 28
L_HEEL, R_HEEL = 29, 30
L_TOE, R_TOE = 31, 32

LEFT = (L_SHOULDER, L_ELBOW, L_WRIST, L_HIP, L_KNEE, L_ANKLE, L_HEEL, L_TOE)
RIGHT = (R_SHOULDER, R_ELBOW, R_WRIST, R_HIP, R_KNEE, R_ANKLE, R_HEEL, R_TOE)

# MediaPipe's 33 points in left/right pairs (face, hands and body), used to
# swap the labels when the tracker has the golfer's left and right mixed up.
MIRROR = list(range(33))
for _a, _b in [(1, 4), (2, 5), (3, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 16),
               (17, 18), (19, 20), (21, 22), (23, 24), (25, 26), (27, 28), (29, 30), (31, 32)]:
    MIRROR[_a], MIRROR[_b] = _b, _a

# Lines drawn for the skeleton overlay.
BONES = [
    (L_SHOULDER, R_SHOULDER), (L_HIP, R_HIP),
    (L_SHOULDER, L_HIP), (R_SHOULDER, R_HIP),
    (L_SHOULDER, L_ELBOW), (L_ELBOW, L_WRIST),
    (R_SHOULDER, R_ELBOW), (R_ELBOW, R_WRIST),
    (L_HIP, L_KNEE), (L_KNEE, L_ANKLE), (L_ANKLE, L_HEEL), (L_HEEL, L_TOE), (L_ANKLE, L_TOE),
    (R_HIP, R_KNEE), (R_KNEE, R_ANKLE), (R_ANKLE, R_HEEL), (R_HEEL, R_TOE), (R_ANKLE, R_TOE),
]


@dataclass(frozen=True)
class Sides:
    """Landmark indices by role. A right-handed golfer's lead side (toward the
    target) is the left side, and the trail side is the right; a left-handed
    golfer is the mirror image."""

    hand: str  # "R" or "L"

    def _pick(self, left: int, right: int, lead: bool) -> int:
        # Right-hander: lead = left. Left-hander: lead = right.
        return left if (self.hand == "R") == lead else right

    # Lead side
    @property
    def lead_shoulder(self): return self._pick(L_SHOULDER, R_SHOULDER, True)
    @property
    def lead_elbow(self): return self._pick(L_ELBOW, R_ELBOW, True)
    @property
    def lead_wrist(self): return self._pick(L_WRIST, R_WRIST, True)
    @property
    def lead_hip(self): return self._pick(L_HIP, R_HIP, True)
    @property
    def lead_knee(self): return self._pick(L_KNEE, R_KNEE, True)
    @property
    def lead_ankle(self): return self._pick(L_ANKLE, R_ANKLE, True)

    # Trail side
    @property
    def trail_shoulder(self): return self._pick(L_SHOULDER, R_SHOULDER, False)
    @property
    def trail_elbow(self): return self._pick(L_ELBOW, R_ELBOW, False)
    @property
    def trail_wrist(self): return self._pick(L_WRIST, R_WRIST, False)
    @property
    def trail_hip(self): return self._pick(L_HIP, R_HIP, False)
    @property
    def trail_knee(self): return self._pick(L_KNEE, R_KNEE, False)
    @property
    def trail_ankle(self): return self._pick(L_ANKLE, R_ANKLE, False)

    def is_lead_side(self, idx: int) -> bool:
        return (idx in LEFT and self.hand == "R") or (idx in RIGHT and self.hand == "L")

    def is_trail_side(self, idx: int) -> bool:
        return (idx in RIGHT and self.hand == "R") or (idx in LEFT and self.hand == "L")
