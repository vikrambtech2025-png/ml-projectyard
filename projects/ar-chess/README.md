# AR Chess - Hand-Gesture Augmented Reality Chess

Play chess by moving pieces **with your hands** in front of your webcam. Grab a
piece by pinching your thumb and index finger, then open your hand to drop it on
a target square --- exactly like picking up a real piece.

The game ships as **two interchangeable apps**:

| | Desktop app | Web app |
|---|---|---|
| Stack | Python + OpenCV + MediaPipe | JavaScript + Canvas 2D + MediaPipe (JS) |
| Run | `python main.py` | `python server.py` -> browser |
| Notes | Auto-sizes to your screen | Fully responsive (desktop / tablet / phone) |

Both use the same Staunton-style piece shapes, the same synthesized sound
effects, and the same built-in minimax AI opponent.

---

## Features

- **Gesture control** --- pinch (thumb + index) to grab, open hand to drop
- **Exact Staunton silhouettes** --- pawn, rook, knight, bishop, queen, king
  drawn as smooth anti-aliased vector shapes
- **Full chess rules** --- legal moves, check, castling, en passant, auto-queen
  promotion (`python-chess` / `chess.js`)
- **Game aids** --- legal-move hints, last-move highlight, check warning,
  board coordinates (a-h / 1-8)
- **Synthesized sound effects** --- pickup, place, capture clack, illegal-move
  buzz, check alert, win/lose fanfares, and sounds for reset/undo/quit
- **Built-in AI opponent** --- minimax search with alpha-beta pruning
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
python main.py --ai white      # play Black against the AI
python main.py --view table    # low tabletop camera angle (default: top-down)
```

### 2. Web app (browser, no Python runtime needed)

```bash
python server.py               # serves http://localhost:8000 and opens a browser
python server.py --port 9000 --no-open
```

All dependencies (MediaPipe JS runtime, wasm, chess.js, the hand model) are
vendored in `web/vendor/` and `models/`, so the app works fully offline.

> **Note:** `getUserMedia` requires a secure context. The web app runs on
> `http://localhost`, but serving it over the LAN (`http://<your-ip>:8000`)
> requires HTTPS.

---

## Controls

| Action | Desktop key | Web button |
|---|---|---|
| Reset game | `R` | Reset |
| Undo move | `U` | Undo |
| Toggle sound | --- | Sound |
| Toggle AI | `--ai` flag | AI: Off / Black / White |
| Quit | `Q` / `Esc` | Quit |

---

## How it works

1. **Capture and mirror** --- the camera feed is captured once and mirrored so
   the board and text are drawn in the same space as your hand.
2. **Hand tracking** --- MediaPipe Hand Landmarker returns 21 keypoints per
   hand. The pinch ratio (thumb-index distance vs. hand size) drives a
   `free` -> `held` state machine.
3. **Board projection** --- the board is rendered as a semi-transparent,
   top-down overlay; the pinch point is mapped to a board square.
4. **Rules and AI** --- every move is validated (castling, en passant,
   promotion), then a minimax search with alpha-beta pruning chooses the
   AI's reply.
5. **Rendering and sound** --- pieces are vector silhouettes drawn with Canvas /
   OpenCV, and every action has a synthesized sound (Web Audio API / numpy +
   sounddevice).

---

## Project structure

```
archess/                 desktop app package
  game.py                main game loop, gesture state machine, AI
  gesture.py             hand-tracking glue (MediaPipe)
  pieces.py              Staunton piece silhouette profiles
  renderer.py            AR rendering (OpenCV)
  sound.py               synthesized sound effects
web/                     responsive web app (no Python required)
  app.js                 game logic, AI, rendering, sounds (JS)
  index.html             entry page
  profiles.js            piece silhouettes for Canvas
  vendor/                local MediaPipe JS + wasm + chess.js
main.py                  desktop entry point
server.py                web server for the web app
requirements.txt
```

---

## Tech stack

- **Python**: OpenCV, MediaPipe Tasks (Python), python-chess, numpy, sounddevice
- **JavaScript**: MediaPipe Tasks (JS), chess.js, Canvas 2D, Web Audio API

---

## License

[MIT](LICENSE) (c) 2026 Vikram


