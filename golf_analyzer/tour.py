"""Published tour averages, shown next to the golfer's numbers for comparison.

These are not the guide ranges: the colored dots still come from the guides in
checks.py. Tour numbers are only listed where a published source gives one for
roughly the same thing this app measures, and they are not like-for-like:

- They come from 3D systems (motion capture, sensors, or Sportsbox AI's 3D
  model from phone video), mostly with a driver.
- Turns there are measured from the target line; here they are measured from
  the golfer's own address position. At address the hips are usually close to
  square but the shoulders sit a few degrees open (3-12 degrees, Penn State),
  so shoulder turn at the top reads a few degrees more here and shoulders open
  at impact a few less. A closed stance shifts both the other way.
- Each source places its body points a little differently.

Every entry names its sources; README.md lists them with links.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    name: str
    url: str


SOURCES: dict[str, Source] = {
    "sportsbox": Source(
        "Golf Digest: tour averages from Sportsbox AI's 3D data (male and female tour players)",
        "https://www.golfdigest.com/story/useful-golf-swingfacts-sportsbox-ai-graph"),
    "psu_rotation": Source(
        "Penn State Golf: typical rotation ranges from 3D motion capture",
        "https://golf.psu.edu/interactives/rotation"),
    "psu_linear": Source(
        "Penn State Golf: typical side-to-side movement from 3D motion capture",
        "https://golf.psu.edu/biomechanics-of-golf/biomechanical-assessment-of-3d-data/linear-motions"),
    "golftec_study": Source(
        "PGA.com: GOLFTEC SwingTRU motion study, tour players against amateurs",
        "https://www.pga.com/archive/golftecs-swingtru-motion-study-illustrates-big-swing-differences-between"),
    "golftec_hips": Source(
        "GOLF.com: how much tour players turn their hips at impact (GOLFTEC)",
        "https://golf.com/instruction/how-much-tour-players-turn-their-hips-impact/"),
    "golftec_bend": Source(
        "GOLF.com: forward bend and shoulder tilt of tour players (GOLFTEC)",
        "https://golf.com/instruction/key-relationship-maintain-posture-golftec"),
    "mgs_sway": Source(
        "MyGolfSpy: hip sway of tour players, Sportsbox AI 3D tour database (100 players per group)",
        "https://mygolfspy.com/news-opinion/dont-sway-off-the-ball-myth-or-fact-heres-what-tour-players-do/"),
    "mgs_tempo": Source(
        "MyGolfSpy: tempo of tour players, Sportsbox AI 3D tour database",
        "https://mygolfspy.com/news-opinion/the-ideal-tempo-is-3-to-1-myth-or-fact-heres-what-tour-players-do/"),
}


@dataclass(frozen=True)
class TourRef:
    text: str                      # shown in the Tour column, in the check's unit
    note: str                      # where the number comes from and how it differs from this app
    sources: tuple[str, ...]       # keys of SOURCES
    typical: float | None = None   # a single tour average to compare with, if there is one
    low: float | None = None       # spread of tour players (or of typical values)
    high: float | None = None
    comparable: bool = True        # False: measured differently enough that no difference is shown


TOUR: dict[str, TourRef] = {
    "addr_spine_forward": TourRef(
        "30–40°",
        "About 30° of chest bend (Sportsbox) and about 40° of forward shoulder bend (GOLFTEC); "
        "both measure the upper back, this app the line from hips to shoulders.",
        ("sportsbox", "golftec_bend"), low=30, high=40),
    "top_hip_turn": TourRef(
        "≈40° (35–55)",
        "Pelvis turn at the top: about 40° on average (Sportsbox); typically 35–55° (Penn State).",
        ("sportsbox", "psu_rotation"), typical=40, low=35, high=55),
    "top_shoulder_turn": TourRef(
        "≈98° (85–110)",
        "Chest turn at the top: about 98° for male and 102° for female tour players (Sportsbox); "
        "typically 85–110° (Penn State). Measured from the target line, where the shoulders "
        "start a few degrees open, so tour turn measured from address would read a little more.",
        ("sportsbox", "psu_rotation"), typical=98, low=85, high=110),
    "top_x_factor": TourRef(
        "≈58°",
        "The two tour averages above, shoulders minus hips (98° − 40°).",
        ("sportsbox",), typical=58),
    "top_hip_sway": TourRef(
        "−1.7 to +0.5 in",
        "Men with a driver (Sportsbox): most move 1–2 in away from the target early in the "
        "backswing and are already coming back by the top. Penn State: about 1 in away.",
        ("mgs_sway", "psu_linear"), low=-1.7, high=0.5),
    "imp_hips_open": TourRef(
        "≈40° (25–45)",
        "About 40° open (Sportsbox), 36° (GOLFTEC study), 30–40° from where they started "
        "(GOLFTEC); typically 25–45° (Penn State).",
        ("sportsbox", "golftec_study", "golftec_hips", "psu_rotation"), typical=40, low=25, high=45),
    "imp_shoulders_open": TourRef(
        "≈30° (10–35)",
        "Chest about 30° open (Sportsbox); typically 10–35° (Penn State). Measured from the "
        "target line; from address it would read a few degrees less.",
        ("sportsbox", "psu_rotation"), typical=30, low=10, high=35),
    "imp_hip_sway": TourRef(
        "≈4 in (2.8–6.2)",
        "Group averages 3.4–4.8 in toward the target; men with a driver range 2.8–6.2 in "
        "(Sportsbox). Penn State: typically 2–6 in.",
        ("mgs_sway", "psu_linear"), typical=4.0, low=2.8, high=6.2),
    "tempo_ratio": TourRef(
        "3–4 : 1 (club)",
        "Timed by the club: 3 : 1 is the classic figure (Tour Tempo); Sportsbox's tour averages "
        "are 3.7–3.9 : 1, men with a driver 2.7–5.1. This app times the hands, which stop at the "
        "top before the club does, so it reads lower (about 1.9 against 3 on one test clip).",
        ("mgs_tempo",), comparable=False),
}


def compare(key: str, value: float | None) -> dict | None:
    """The tour entry for a check, with where the golfer's value sits."""
    ref = TOUR.get(key)
    if ref is None:
        return None
    out = {
        "text": ref.text,
        "note": ref.note,
        "typical": ref.typical,
        "low": ref.low,
        "high": ref.high,
        "comparable": ref.comparable,
        "sources": [{"name": SOURCES[s].name, "url": SOURCES[s].url} for s in ref.sources],
        "difference": None,
        "within": None,
    }
    if value is not None and ref.comparable:
        if ref.typical is not None:
            out["difference"] = round(value - ref.typical, 1)
        if ref.low is not None or ref.high is not None:
            out["within"] = ((ref.low is None or value >= ref.low)
                             and (ref.high is None or value <= ref.high))
    return out
