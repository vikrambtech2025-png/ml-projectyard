# AR Carrom - Hand-Gesture Augmented Reality Carrom

Play carrom by **flicking the striker with your hands** in front of your
webcam. Pinch near your baseline to place the striker, pinch again anywhere on
the table, pull back like a slingshot, release to shoot --- exactly like
pulling a real striker back before you flick it.

The game ships as **two interchangeable apps**:

| | Desktop app | Web app |
|---|---|---|
| Stack | Python + OpenCV + MediaPipe | JavaScript + Canvas 2D + MediaPipe (JS) |
| Run | `python main.py` | `python server.py` -> browser |
| Notes | Auto-sizes to your screen, mouse fallback built in | Fully responsive (desktop / tablet / phone), touch works too |

Both use the same board artwork, the same physics constants, the same rules,
and the same synthesized sound effects.

---

## Features

- **Gesture control** --- pinch (thumb + index) to grab, drag sideways to
  place the striker along your baseline, pull back and release to flick
- **Mouse / touch fallback** --- press-drag-release behaves exactly like a
  pinch, so the game is playable even without a working camera
- **Real physics** --- friction, elastic coin collisions (numpy vectorized),
  cushion rebounds and four corner pockets
- **Standard board** --- 19-coin centre formation (9 white + 9 black + queen),
  base lines with red arrow circles, centre decoration
- **Carrom rules** --- pot your colour for an extra turn; opponent coins count
  against you; pocketing the striker is a foul that returns one of your coins;
  the queen must be covered (+3 points) or she returns to the centre
- **Built-in AI opponent** --- samples candidate shots (ghost-ball aiming at
  pockets plus random probes), simulates each one headlessly and plays the best
- **Synthesized sound effects** --- coin clacks, cushion thuds, pocket drops,
  queen chime, foul buzz and win/lose fanfares (no audio files needed)
- **Responsive** --- the desktop window and the web page both adapt to your
  screen size

---

## Getting started

### 1. Desktop app (Python)

Requires Python 3.10+.

```bash
pip install -r requirements.txt
```

The hand-tracking model (~7.8 MB) is downloaded automatically to
`models/hand_landmarker.task` on first run.

```bash
python main.py                 # two players (hotseat)
python main.py --ai black      # play White against the AI
python main.py --ai white      # AI plays White, you take Black
python main.py --cam 1         # pick another camera index
```

No camera? The app still runs on a plain background - use the **mouse**
(press, drag, release) exactly like the pinch gesture.

### 2. Web app (browser)

```bash
python server.py               # serves http://localhost:8000 and opens a browser
python server.py --port 9000 --no-open
```

MediaPipe JS runtime and the hand model load from their CDNs, so the web app
needs internet access on first load.

> **Note:** `getUserMedia` requires a secure context. The web app runs on
> `http://localhost`, but serving it over the LAN (`http://<your-ip>:8000`)
> requires HTTPS.

---

## How to play

1. **Place** - pinch near your baseline (the pair of lines with red circles at
   the bottom for White, top for Black) and drag sideways; the striker follows.
2. **Aim** - release, then pinch *anywhere* and drag away from the direction
   you want to shoot. The dashed guide shows the shot line; the ring around
   the striker fills up as power grows (green = soft, red = full power).
3. **Flick** - release the pinch. The striker launches like a slingshot.
4. Pot all nine of your coins before your opponent does. Cover the queen!

## Controls

| Action | Desktop key | Web button |
|---|---|---|
| Reset game | `R` | Reset |
| Undo shot | `U` | Undo |
| Toggle sound | --- | Sound |
| Toggle AI | `--ai` flag | AI: off / black / white |
| Quit | `Q` / `Esc` | close tab |

---

## Rules implemented

- White breaks first; players sit on opposite baselines.
- Potting one of your own coins scores 1 point and grants an extra stroke.
- Potting an opponent coin gives them the point; your turn ends unless you
  also potted your own colour.
- Striker pocketed = foul: one of your previously potted coins returns to the
  centre (or -1 point if none) and your turn ends.
- Queen: potting her grants one covering stroke; pot your own colour next or
  she returns to the centre. A covered queen is worth +3 points.

---

## How it works

1. **Capture and mirror** --- the webcam feed is captured once and mirrored so
   the board and your hand live in the same space.
2. **Hand tracking** --- MediaPipe Hand Landmarker returns 21 keypoints per
   hand; the thumb-index distance vs. hand size drives a `free` -> `held`
   pinch state machine with hysteresis.
3. **Board projection** --- the board is rendered as a semi-transparent,
   top-down overlay; pinch points are mapped into normalized board space.
4. **Physics** --- every frame advances a numpy-vectorized world: exponential
   friction, pairwise impulse collisions with positional correction, cushion
   restitution and pocket capture. The AI reuses the same engine headlessly to
   simulate candidate shots before choosing one.
5. **Rendering and sound** --- pieces are shaded vector discs drawn with
   Canvas / OpenCV, and every action has a synthesized sound (Web Audio API /
   numpy + sounddevice).

---

## Project structure

```
arcarom/                 desktop app package
  game.py                rules, gesture state machine, AI, main loop
  gesture.py             hand-tracking glue (MediaPipe)
  physics.py             vectorized carrom physics + shot simulator
  renderer.py            AR rendering (OpenCV)
  sound.py               synthesized sound effects
web/                     responsive web app (browser only)
  app.js                 game logic, physics port, AI, gestures
  index.html             page shell
  style.css              styling
main.py                  desktop entry point
server.py                web app server
requirements.txt         Python dependencies
```

## Troubleshooting

- **Hand jumps around** - improve lighting; keep your whole hand visible.
- **mediapipe fails to install** - use Python 3.10-3.12 on Windows/macOS.
- **No sound** - `sounddevice` is optional; the game runs silently without it.
- **Striker feels weak/strong** - tweak `MAX_POWER` / `AIM_PULL` in
  `arcarom/physics.py` (same constants exist in `web/app.js`).
