# golfintelligence: Golf Swing Analyzer

Break down one golf swing from a phone video, frame by frame, with numbers. For golfers analyzing their own swings, and for coaches. Built on the same approach as [pitch-analyzer](https://github.com/RNDavid/pitch-analyzer): body tracking on your own computer, key moments found automatically, guide ranges a coach can edit, and a local browser app.

## Using the app

The app runs on your own computer and opens in your web browser. Videos never leave your computer.

**One-time setup**
1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Mac or Windows) and open it. Wait until it says it's running.
2. Download this project: the green **Code** button on GitHub → **Download ZIP**, then unzip it somewhere you'll find it again (e.g. Documents).

**Every time**
1. Make sure Docker Desktop is open.
2. Double-click **`start-mac.command`** (Mac) or **`start-windows.bat`** (Windows) in the project folder. The first start takes about 5 minutes while it builds; after that it's a few seconds. Your browser opens to **http://localhost:8081** (8081, so it can run next to the pitch analyzer on 8080).
   - Mac may say Apple "could not verify" the file is free of malware (it's a short script, not signed by a registered developer). Click **Done**, then open **System Settings → Privacy & Security**, scroll down to the message about the file, click **Open Anyway**, and enter your password. Only needed once per file (start and stop). Or, in Terminal: type `xattr -dr com.apple.quarantine ` (with the space), drag the project folder into the window, and press Enter.
   - If double-clicking opens a text editor or does nothing: open Terminal, type `chmod +x ` (with the space), drag `start-mac.command` and `stop-mac.command` into the window, press Enter, then double-click again.
3. Drop in a video, enter the golfer's height, choose the camera angle (or let it detect), choose whether it was filmed in slow motion (120 or 240 fps), and press **Analyze swing**.
4. When you're done, double-click **`stop-mac.command`** / **`stop-windows.bat`**, or leave it running. It's only reachable from your own computer.

**In the app**
- **Past analyses** are listed on the left. Each golfer's height and hand are remembered.
- **Fix key moments**: if the takeaway, top, impact or finish is off by a few frames, step through the clip, press *Use this frame*, and re-run. It takes about 20 seconds.
- **Change options** re-runs with a different height, camera angle or frame rate.
- **Download** the breakdown video, or the numbers as a spreadsheet (CSV).
- Everything is stored in the `data` folder inside the project folder. Delete an analysis in the app, or delete that folder to remove all of them.

## Sharing it with friends or coaches

Send them the link to this GitHub page. Each person runs the app on their own computer with the steps above, so their videos and results stay on their computer and nobody needs an account. They need Docker Desktop, and the first start takes about 5 minutes while it builds; after that it starts in seconds.

## What you get

Give it a clip of one swing and the golfer's height. You get back:

- **`*_breakdown.mp4`**: the swing with a skeleton (lead side blue, trail side orange), the **hands' path** (orange going back, blue coming down), the **address spine line** and a **circle around the head at address**, next to a live panel showing:
  - the current phase (address, backswing, downswing, follow-through, finish) on a timeline;
  - live hip turn, shoulder turn, X-factor and spine angle;
  - charts of **hip and shoulder turn** and of **hip and head movement**;
  - **checks that fill in at address, at the top and at impact**, each with a guide range where there is one;
  - **tempo**: backswing time, downswing time and their ratio.
  It holds for a moment on the top and on impact.
- **a comparison with tour players** in the browser app (and in the command line and JSON): where your numbers sit against published tour averages, with sources (see [Comparing with tour players](#comparing-with-tour-players)).
- **`*_key_frames.jpg`**: address, lead arm parallel (going back), top, lead arm parallel (coming down), impact and finish side by side, to check that the moments were found correctly.
- **`*_metrics.json`**: every number, including the downswing sequence.
- **`*_frames.csv`**: per-frame angles and movements, for a spreadsheet.

## What it measures, and how

Body tracking: [MediaPipe Pose Landmarker (Heavy)](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker) finds 33 points on the body in every frame. It gives pixel positions and a 3D estimate in meters. The club and ball are not tracked (yet).

**Key moments** (`golf_analyzer/analysis.py`), all from the hands (the midpoint of the wrists) as they move in the picture:

| Moment | How it's found |
|---|---|
| Takeaway | The hands first start moving away from where they rested at address, the way they go back (so a forward press or waggle doesn't count). Down the line, the first inches go toward the lens and barely show, so it can be found up to ~0.1 s late. |
| Top | The highest the hands get before their fastest moment (the downswing). |
| Impact | Coming down, the bottom of the hands' arc: the frame where they're lowest in the picture. On real clips this was within one frame of the club meeting the ball. The clip's sound isn't used. |
| Finish | The hands come to rest after impact (or their highest point, if the clip ends first). |
| Address | The still frames just before the takeaway (about 0.25 s); address numbers are their median. |
| Lead arm parallel | The lead arm (shoulder to wrist) crosses horizontal, going back and coming down. Shown in the key frames. |

Handedness is detected at the top (the hands are over the trail shoulder); the camera angle from the stance line. Both can be set by hand.

**Directions** come from the stance at address: *toward the target* along the stance line, *toward the ball* across it, and *up* (assuming a level camera). **Turn is measured from the golfer's own address position**, so a slightly open or closed setup doesn't count as turn.

**Which camera angle each number needs.** Anything that happens across the picture is measured straight from the picture, the way a coach draws lines on video. Anything toward or away from the lens comes from MediaPipe's 3D estimate and is marked **?** in the app (and left off the video panel).

| Number | Definition | Best angle |
|---|---|---|
| Hip turn / shoulder turn | Rotation of the hip line / shoulder line about vertical, from address. At impact shown as "open". | Either (3D estimate) |
| X-factor | Shoulder turn minus hip turn. | Either (3D estimate) |
| Spine angle | Hip-center to shoulder-center line, bent toward the ball from vertical. "Spine angle change" = impact minus address (negative = stood up, a sign of early extension). | Down the line |
| Spine tilt | The same line, tilted away from the target from vertical. | Face-on |
| Knee flex | 180° minus the hip–knee–ankle angle. Address uses both knees; "lead knee straightened" = address flex minus impact flex. | Down the line (3D) |
| Lead arm / trail elbow | Shoulder–elbow–wrist angle; 180° = straight. Down the line the lead arm is hidden behind the body at the top. | Lead arm: face-on; trail elbow: either (3D) |
| Hips / head moved toward target | Movement of the hip center / nose along the target line since address, measured against the feet. | Face-on |
| Hips moved toward ball | The same, toward the ball (early extension). | Down the line |
| Head drop | Head height at impact compared with address. | Either |
| Stance width | Ankle to ankle at address. | Face-on |
| Tempo ratio (hands) | Backswing frames (takeaway to top) ÷ downswing frames (top to impact), timed by the hands. Works without knowing the slow-motion rate. The club keeps going back for about 0.1 s after the hands stop and changes direction later, so this reads lower than the club-timed 3 : 1 often quoted (on a real test clip: about 1.9 : 1 by the hands, about 3 : 1 by the club judged by eye); compare it with your own clips, not with that figure. No guide range until there are hand-timed numbers to compare with. | Either |
| Downswing sequence | When the hips, shoulders and lead arm hit their top rotation speed coming down. | Either, slow motion only |

Inches come from the golfer's height: the 3D estimate is scaled so the body segments (ankle–knee–hip–shoulder–nose, about 87% of height) match it, and the picture is scaled by comparing the body's spread in the picture with its spread in the 3D estimate.

## Filming tips (these matter more than anything else)

- **Face-on**: camera square to the golfer's chest, at hand height, about 10 feet away. Best for turn, sway, spine tilt and head movement.
- **Down the line**: camera behind the golfer on the line of the hands, pointing at the target, at hand height. Best for posture, spine angle and early extension. Film both if you can.
- **Use slow motion** (240 fps if you have it). The downswing takes about a quarter of a second: at 30 fps that's 7–9 frames, so impact can be off by a frame and the tempo ratio by about ±0.3. Then pick the rate in the app (or pass `--capture-fps`) so times are in real seconds.
- Keep the phone still (a tripod) and level, and don't zoom. Head to feet in frame for the whole swing, including the hands at the top and finish. Portrait or landscape both work.
- One swing per clip. **Start recording a second or two before the takeaway** (address is measured on those frames) and stop after the finish.

## Running from source (developers)

The Docker image is the easy way: `docker compose up -d --build`, then open http://localhost:8081.

Without Docker you need Python 3.10+, FFmpeg, and on Linux the OpenGL/EGL libraries MediaPipe loads (`apt-get install ffmpeg libegl1 libgles2 libgl1`).

```bash
pip install -e ".[ui,dev]"
golf-analyzer-ui                      # the browser app, on http://localhost:8081
golf-analyzer my_swing.mov --height 5ft10 --capture-fps 240   # or the command line
pytest
```

Layout: `golf_analyzer/pose.py` (body tracking), `analysis.py` (key moments and measurements), `checks.py` (guide ranges), `tour.py` (published tour averages), `render.py` (video and panel), `pipeline.py` (one run, shared by the command line and the app), `server.py` and `web/` (the browser app). `tests/synth.py` makes a synthetic golfer with known angles and timing, seen from any angle, which the tests use to check event detection and the sign of every measurement for both hands and both camera angles.

### Command line

The pose model (~30 MB) downloads into `models/` on first run. Results go to `out/`.

| Option | What it does |
|---|---|
| `--height` | Golfer's height: `70`, `5ft10`, `5-10` or `178cm`. Used to scale inches. |
| `--hand R\|L` | Right- or left-handed golfer. Detected automatically by default. |
| `--view face-on\|dtl` | Camera angle. Detected automatically by default. |
| `--capture-fps 240` | For slow-motion clips: the rate it was filmed at. iPhones save slow-motion at 30 fps, so without this tempo is shown in frames. |
| `--takeaway N`, `--top N`, `--impact N`, `--finish N` | Set a moment by hand if detection got it wrong. Frame numbers are shown on the video and key-frames image. Re-runs are quick because body tracking is cached in `out/`. |
| `--speed 0.5` | Playback speed of the output. Default: half speed, or normal speed for clips already in slow motion. |
| `--freeze 1.0` | Seconds to hold on the top and impact (0 turns it off). |
| `--guides my_guides.json` | Change the guide ranges or hide checks (see `golf_analyzer/checks.py`). |
| `--no-video` | Only write the numbers and key frames. |

### Guide ranges

The default ranges are rough starting points from published averages for skilled adult golfers hitting full shots. Most checks have no range yet and are shown for information. They are not verdicts: club, build, flexibility and style all change them, and these are estimates from one camera. Edit them for the golfers you work with:

```json
{
  "top_shoulder_turn": {"low": 75, "high": 100},
  "imp_hips_open": {"low": 25, "high": 45},
  "top_trail_elbow": {"show": false}
}
```

| Key | Default |
|---|---|
| `addr_spine_forward` | 30–45° |
| `addr_knee_flex` | 15–35° |
| `top_hip_turn` | 35–55° |
| `top_shoulder_turn` | 80–105° |
| `top_lead_elbow` | ≥ 160° |
| `imp_hips_open` | 30–50° |

### Comparing with tour players

The browser app has a **Compared with tour players** card: for each number with a published tour figure, a bar shows the tour spread, the tour average and where you are. The command line prints it after the guide (`tour ≈40° (35–55)`), and `*_metrics.json` has it under each check's `tour`. These are separate from the guide ranges and don't change the colored dots. The numbers are in `golf_analyzer/tour.py`, each with its sources:

| Check | Tour | Where it comes from |
|---|---|---|
| Spine angle at address | 30–40° | About 30° of chest bend ([Golf Digest / Sportsbox AI][sportsbox]); about 40° of forward shoulder bend ([GOLF.com / GOLFTEC][golftec-bend]) |
| Hip turn at the top | ≈40° (35–55) | About 40° ([Golf Digest / Sportsbox AI][sportsbox]); typically 35–55° ([Penn State][psu-rotation]) |
| Shoulder turn at the top | ≈98° (85–110) | Chest turn about 98° for men, 102° for women ([Golf Digest / Sportsbox AI][sportsbox]); typically 85–110° ([Penn State][psu-rotation]) |
| X-factor at the top | ≈58° | The two averages above, 98° − 40° |
| Hips moved toward target, at the top | −1.7 to +0.5 in | Men with a driver ([MyGolfSpy / Sportsbox AI tour database][mgs-sway]); about 1 in away from the target ([Penn State][psu-linear]) |
| Hips open at impact | ≈40° (25–45) | About 40° ([Golf Digest / Sportsbox AI][sportsbox]); 36° ([GOLFTEC study][golftec-study]); 30–40° ([GOLF.com / GOLFTEC][golftec-hips]); typically 25–45° ([Penn State][psu-rotation]) |
| Shoulders open at impact | ≈30° (10–35) | Chest about 30° open ([Golf Digest / Sportsbox AI][sportsbox]); typically 10–35° ([Penn State][psu-rotation]) |
| Hips moved toward target, at impact | ≈4 in (2.8–6.2) | Group averages 3.4–4.8 in, men with a driver 2.8–6.2 in ([MyGolfSpy / Sportsbox AI tour database][mgs-sway]); typically 2–6 in ([Penn State][psu-linear]) |
| Tempo | 3–4 : 1, by the club | 3 : 1 is the classic figure; Sportsbox's tour averages are 3.7–3.9 : 1, men with a driver 2.7–5.1 ([MyGolfSpy][mgs-tempo]). Shown for reference only: this app times the hands, which reads lower. |

Read them with care:

- **They are not like-for-like.** The tour figures come from 3D systems (motion capture, body sensors, or Sportsbox AI's 3D model), mostly with a driver; these come from one phone camera. Treat a gap of a few degrees or an inch as noise.
- **Turns are measured from a different starting point.** Tour turns are measured from the target line; this app measures from the golfer's own address. At address the hips are usually close to square but the shoulders sit 3–12° open ([Penn State][psu-rotation]), so shoulder turn at the top reads a few degrees more here and shoulders open at impact a few less. A closed stance (dropping the trail foot back) shifts both the other way.
- **Each source places its body points differently** (chest against shoulders, pelvis against hips), and no published tour figure was found for knee flex, lead arm, head movement, spine angle change or hips moving toward the ball, so those have none.
- **Some sources are summaries.** Most of these figures were collected from articles that report the studies, not from the studies' own tables. Check a source before relying on its number, and prefer a coach's ranges when you have them.

[sportsbox]: https://www.golfdigest.com/story/useful-golf-swingfacts-sportsbox-ai-graph
[golftec-bend]: https://golf.com/instruction/key-relationship-maintain-posture-golftec
[golftec-study]: https://www.pga.com/archive/golftecs-swingtru-motion-study-illustrates-big-swing-differences-between
[golftec-hips]: https://golf.com/instruction/how-much-tour-players-turn-their-hips-impact/
[psu-rotation]: https://golf.psu.edu/interactives/rotation
[psu-linear]: https://golf.psu.edu/biomechanics-of-golf/biomechanical-assessment-of-3d-data/linear-motions
[mgs-sway]: https://mygolfspy.com/news-opinion/dont-sway-off-the-ball-myth-or-fact-heres-what-tour-players-do/
[mgs-tempo]: https://mygolfspy.com/news-opinion/the-ideal-tempo-is-3-to-1-myth-or-fact-heres-what-tour-players-do/

## Known limits

- One phone camera can't see depth well. Treat the numbers as a way to **compare the same golfer across clips filmed the same way**, not as launch-monitor or lab measurements. Turn and the "?" numbers rely on MediaPipe's depth estimate.
- The club and ball aren't tracked, so there's no shaft lean, club path, swing plane or face angle, and impact is found from the hands. Check the key-frames image and fix it by hand when it's off.
- Key-moment detection has been checked on synthetic swings and three real down-the-line clips (30 fps and 120 fps slow motion), where impact was within one frame of the club meeting the ball. Face-on clips still need checking.
- **Resolution matters.** The pose model needs the golfer to be a few hundred pixels tall. On a small clip (a shared or re-compressed video can be shrunk to 160 pixels) it still finds the moments, but turn reads low (on a 160-pixel test clip, shoulder turn came out around 70° and hip turn around 30° on a swing that looked fuller) and joint angles are rough; the app warns when the golfer is under 250 pixels tall. Use the original video from the phone.
- At normal speed (30 fps), impact can be a frame off, and the hips turn about 10° in one frame near impact, so slow motion matters for impact numbers and the downswing sequence.
- iPhone slow-motion clips play the first and last moments at normal speed. Tempo is accurate as long as the swing falls in the slow part.
- Assumes the camera is roughly level, the golfer faces the lens for face-on, and the camera is behind the golfer (looking at the target) for down the line.

## Privacy

Golfer videos stay on your machine: the app only listens on `127.0.0.1` and stores everything in `data/`. `.gitignore` blocks videos, `data/` and outputs from being committed; keep it that way.

## Roadmap

1. ~~Core script, browser app and Docker image (ported from the pitch analyzer)~~
2. Tune key-moment detection on real face-on and down-the-line clips, 120/240 fps and 30 fps
3. Guide ranges from golf teachers, replacing the rough defaults
4. Publish a ready-built image, so a friend's first start doesn't need to build
5. Club tracking: shaft at P2/P6/P8, shaft lean at impact, swing plane down the line
6. Club-specific guide ranges (driver vs irons vs wedges)
7. Face-on and down-the-line clips of the same swing combined; side-by-side comparisons and per-golfer history
