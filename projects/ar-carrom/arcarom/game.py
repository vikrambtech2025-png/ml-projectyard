"""Carrom rules, the gesture state machine and the built-in AI opponent."""

import copy
import math
import random
import time

import cv2

from .gesture import HandTracker
from .physics import (POCKETS, AIM_PULL, COIN_R, MAX_POWER, MIN_POWER,
                      STRIKER_R, World, base_y, simulate, striker_range)
from .renderer import ARRenderer
from .sound import SoundFX

PINCH_ENTER = 0.42
PINCH_EXIT = 0.55
AI_THINK_DELAY = 0.7
AI_AIM_DELAY = 0.9


def _other(color):
    return 'black' if color == 'white' else 'white'


class CarromGame:
    """Carrom rules wrapper + optional AI opponent."""

    def __init__(self, ai_color=None):
        self.ai_color = ai_color
        self.reset()

    def reset(self):
        self.world = World()
        self.turn = 'white'
        self.phase = 'place'            # place -> aim -> shooting -> over
        self.striker_x = 0.5
        self.points = {'white': 0, 'black': 0}
        self.pending_queen = None       # colour that owes a cover shot
        self.winner = None
        self.banner = ''
        self.message = ''
        self.fx = []
        self.history = []

    # -- snapshots (undo) ----------------------------------------------
    def _snapshot(self):
        return copy.deepcopy((self.world, self.turn, self.striker_x,
                              self.points, self.pending_queen))

    def _restore(self, snap):
        world, turn, striker_x, points, pending = copy.deepcopy(snap)
        self.world = world
        self.turn = turn
        self.striker_x = striker_x
        self.points = points
        self.pending_queen = pending
        self.phase = 'place'
        self.winner = None
        self.banner = ''
        self.message = ''
        self.fx = []

    def undo(self):
        if not self.history:
            return False
        n = 2 if self.ai_color is not None else 1
        snap = self.history.pop()
        for _ in range(n - 1):
            if self.history:
                snap = self.history.pop()
        self._restore(snap)
        return True

    def coins_left(self, color):
        return self.world.coins_left(color)

    # -- shooting --------------------------------------------------------
    def shoot(self, angle, power):
        self.history.append(self._snapshot())
        if len(self.history) > 60:
            self.history.pop(0)
        self.world.launch_striker(self.striker_x, base_y(self.turn),
                                  angle, power)
        self.phase = 'shooting'

    def update(self, dt):
        """Advance the physics; resolve the stroke once everything stops."""
        if self.phase != 'shooting':
            return
        self.world.step(dt)
        if not self.world.moving():
            self.world.retract_striker() if self.world.striker_on() else None
            self._resolve()

    # -- rules -----------------------------------------------------------
    def _free_spot(self):
        for ring in range(1, 14):
            steps = ring * 8
            for k in range(steps):
                ang = 2 * math.pi * k / steps
                x = 0.5 + 0.028 * ring * math.cos(ang)
                y = 0.5 + 0.028 * ring * math.sin(ang)
                ok = all(math.hypot(bx - x, by - y) > brad + COIN_R + 0.004
                         for _, bx, by, brad in self.world.bodies())
                if ok:
                    return x, y
        return 0.5, 0.5

    def _return_queen(self):
        if any(kind == 'queen' for kind, *_ in self.world.bodies()):
            return
        x, y = self._free_spot()
        self.world.add_coin('queen', x, y)

    def _spawn_coin(self, color):
        x, y = self._free_spot()
        self.world.add_coin(color, x, y)

    def _penalty(self, color):
        if self.world.coins_left(color) < 9:
            self._spawn_coin(color)
        self.points[color] = max(0, self.points[color] - 1)

    def _resolve(self):
        pots = list(self.world.pocketed)
        own = self.turn
        opp = _other(own)
        mine = pots.count(own)
        theirs = pots.count(opp)
        queen_out = 'queen' in pots
        foul = 'striker' in pots
        msg = []
        self.fx = []
        extra = False

        # cover a queen potted on an earlier stroke of this visit?
        if self.pending_queen == own and not queen_out:
            if mine > 0 and not foul:
                self.points[own] += 3
                msg.append('Queen covered (+3)')
                self.fx.append('queen')
            else:
                self._return_queen()
                msg.append('Queen uncovered - returned to centre')
            self.pending_queen = None

        if mine:
            self.points[own] += mine
            extra = True
            msg.append(f'+{mine}' if mine > 1 else '+1')
        if theirs:
            self.points[opp] += theirs
            msg.append(f'{theirs} opponent coin{"s" if theirs > 1 else ""}')

        if queen_out:
            if foul:
                self._return_queen()
                msg.append('Queen returned')
            elif self.pending_queen is None:
                self.pending_queen = own
                extra = True
                msg.append('Queen down - cover it!')
                self.fx.append('queen')
            else:
                self._return_queen()
                msg.append('Queen returned')

        if foul:
            msg.append('FOUL - striker pocketed')
            self._penalty(own)
            self.fx.append('foul')
            if self.pending_queen == own:
                self._return_queen()
                self.pending_queen = None
            self.turn = opp
        elif self.pending_queen == own:
            extra = True

        if not foul and not extra:
            self.turn = opp

        for col in ('white', 'black'):
            if self.winner is None and self.world.coins_left(col) == 0:
                self.winner = col
        if self.winner is not None:
            if self.pending_queen is not None:
                self._return_queen()
                self.pending_queen = None
            self.banner = f'{self.winner.capitalize()} wins the board!'
            self.fx.append('lose' if self.winner == self.ai_color else 'win')
            self.phase = 'over'
        else:
            self.phase = 'place'
        if pots:
            self.fx.insert(0, 'pocket')
        self.message = '   '.join(msg)

    # -- AI ----------------------------------------------------------------
    def best_shot(self, samples=36):
        color = self.turn
        opp = _other(color)
        lo, hi = striker_range()
        by = base_y(color)
        sign = -1.0 if color == 'white' else 1.0
        targets = [(c_x, c_y) for kind, c_x, c_y, _r in self.world.bodies()
                   if kind == color]
        queen_due = any(kind == 'queen' for kind, *_ in self.world.bodies())
        if queen_due:
            targets += [(q_x, q_y) for kind, q_x, q_y, _r in self.world.bodies()
                        if kind == 'queen']

        cands = []
        for tx, ty in targets:
            px, py = min(POCKETS,
                         key=lambda p: math.hypot(p[0] - tx, p[1] - ty))
            d = max(1e-6, math.hypot(px - tx, py - ty))
            gx = tx - (px - tx) / d * (STRIKER_R + COIN_R)
            gy = ty - (py - ty) / d * (STRIKER_R + COIN_R)
            for sx in (self.striker_x, 0.5):
                vx, vy = gx - sx, gy - by
                if vy * sign < 0.03 or abs(vx) + abs(vy) < 1e-4:
                    continue
                ang = math.atan2(vy, vx)
                for pw in (1.5, 2.2):
                    cands.append((sx, ang, pw))
        for _ in range(samples // 3):
            cands.append((random.uniform(lo, hi), random.uniform(0, 2 * math.pi),
                          random.uniform(0.7, 2.4)))
        random.shuffle(cands)

        best = None
        for sx, ang, pw in cands:
            w = simulate(self.world, sx, by, ang, pw)
            score = (12 * w.pocketed.count(color)
                     + (6 if 'queen' in w.pocketed else 0)
                     - 8 * w.pocketed.count(opp)
                     - (9 if 'striker' in w.pocketed else 0)
                     + random.random() * 0.01)
            if best is None or score > best[0]:
                best = (score, sx, ang, pw)
        if best is None:
            return self.striker_x, -sign * math.pi / 2, 1.8
        return best[1], best[2], best[3]


class GameApp:
    """Webcam window: hand gestures drive place -> aim -> flick."""

    def __init__(self, width=960, height=720, cam=0, ai=None, complexity=0):
        self.W = int(width)
        self.H = int(height)
        self.cam = cam
        self.renderer = ARRenderer(self.W, self.H)
        self.tracker = HandTracker(complexity=complexity)
        self.game = CarromGame(ai_color=ai)
        self.sounds = SoundFX()

        self.pinch = 'free'
        self.point = None             # smoothed pinch point (frame pixels)
        self.raw_point = None
        self.anchor = None            # aim anchor in board space
        self.pull = (0.0, 0.0)        # slingshot vector in board space
        self.dragging = False
        self.mouse_down = False
        self.mouse_at = None
        self.ai_timer = None
        self.ai_shot = None
        self._gate = 0.0
        self._last = time.time()
        self._t0 = time.time()
        self._frames = 0
        self.fps = 0.0

    # -- input -----------------------------------------------------------
    def _analyze(self, pts):
        W, H = self.W, self.H

        def p(i):
            return (pts[i][0] * W, pts[i][1] * H)

        t = p(4)
        idx = p(8)
        w0 = p(0)
        w9 = p(9)
        pinch = math.hypot(t[0] - idx[0], t[1] - idx[1])
        hand = math.hypot(w0[0] - w9[0], w0[1] - w9[1])
        ratio = pinch / max(hand, 1e-6)
        return {'ratio': ratio,
                'point': ((t[0] + idx[0]) / 2.0, (t[1] + idx[1]) / 2.0)}

    def _gather(self, hands):
        pts = []
        for h in hands:
            a = self._analyze(h)
            if a['ratio'] < PINCH_ENTER:
                pts.append(a['point'])
        if self.mouse_down and self.mouse_at is not None:
            pts.append(self.mouse_at)
        return pts

    def update(self, hands, dt):
        g = self.game
        if g.phase == 'shooting':
            g.update(dt)
            self._drain_events(dt)
            return
        if g.winner is not None:
            return
        if g.ai_color == g.turn:
            self._maybe_ai(dt)
            return

        acts = self._gather(hands)
        if acts:
            if self.raw_point is not None:
                acts.sort(key=lambda p: math.hypot(
                    p[0] - self.raw_point[0], p[1] - self.raw_point[1]))
            self.raw_point = acts[0]
            if self.point is None:
                self.point = tuple(self.raw_point)
            else:
                self.point = (0.6 * self.point[0] + 0.4 * self.raw_point[0],
                              0.6 * self.point[1] + 0.4 * self.raw_point[1])
            if self.pinch == 'free':
                self.pinch = 'held'
                self._press(self.point)
            else:
                self._drag(self.point)
        else:
            self.raw_point = None
            self.point = None
            if self.pinch == 'held':
                self.pinch = 'free'
                self._release()

    def _press(self, pt):
        g = self.game
        bx, by = self.renderer.to_board(pt)
        if g.phase == 'place':
            sy = base_y(g.turn)
            if 0.0 <= bx <= 1.0 and abs(by - sy) < 0.12:
                self.dragging = True
                self.sounds.place()
        elif g.phase == 'aim':
            self.anchor = (bx, by)
            self.pull = (0.0, 0.0)

    def _drag(self, pt):
        g = self.game
        bx, by = self.renderer.to_board(pt)
        if g.phase == 'place' and self.dragging:
            lo, hi = striker_range()
            g.striker_x = min(max(bx, lo), hi)
        elif g.phase == 'aim' and self.anchor is not None:
            ax, ay = self.anchor
            self.pull = (ax - bx, ay - by)

    def _release(self):
        g = self.game
        if g.phase == 'place' and self.dragging:
            self.dragging = False
            g.phase = 'aim'
            self.sounds.move()
            return
        if g.phase == 'aim' and self.anchor is not None:
            pl = math.hypot(*self.pull)
            if pl > 0.05:
                power = min(MAX_POWER,
                            max(MIN_POWER, MAX_POWER * pl / AIM_PULL))
                ang = math.atan2(self.pull[1], self.pull[0])
                self.sounds.shoot(power / MAX_POWER)
                g.shoot(ang, power)
            else:
                self.sounds.move()
        self.anchor = None
        self.pull = (0.0, 0.0)

    # -- AI driving --------------------------------------------------------
    def _maybe_ai(self, dt):
        g = self.game
        if self.ai_timer is None:
            self.ai_timer = time.time() + AI_THINK_DELAY
            g.message = 'AI is thinking...'
            return
        if self.ai_shot is None:
            if time.time() < self.ai_timer:
                return
            sx, ang, pw = g.best_shot()
            self.ai_shot = (ang, pw)
            g.striker_x = sx
            self.ai_timer = time.time() + AI_AIM_DELAY
            g.message = 'AI aims...'
            return
        if time.time() < self.ai_timer:
            return
        ang, pw = self.ai_shot
        self.ai_shot = None
        self.ai_timer = None
        self.sounds.shoot(pw / MAX_POWER)
        g.shoot(ang, pw)

    # -- audio cues ----------------------------------------------------------
    def _drain_events(self, dt):
        self._gate -= dt
        g = self.game
        for kind, s in g.world.events:
            if self._gate > 0:
                break
            if kind == 'clack':
                self.sounds.clack(s)
                self._gate = 0.045
            elif kind == 'wall':
                self.sounds.wall(s)
                self._gate = 0.06
        g.world.events = []
        for cue in list(g.fx):
            g.fx.remove(cue)
            if cue == 'pocket':
                self.sounds.pocket()
            elif cue == 'queen':
                self.sounds.queen()
            elif cue == 'foul':
                self.sounds.foul()
            elif cue == 'win':
                self.sounds.win()
            elif cue == 'lose':
                self.sounds.lose()

    # -- HUD -----------------------------------------------------------------
    def _status(self):
        g = self.game
        if g.winner is not None:
            return [g.banner,
                    f'Final   White {g.points["white"]} : '
                    f'{g.points["black"]} Black',
                    'Press R for a new rack']
        lines = [f'{g.turn.capitalize()} to strike']
        lines.append(f'Score  White {g.points["white"]} : '
                     f'Black {g.points["black"]}    Left  '
                     f'W {g.coins_left("white")}  B {g.coins_left("black")}  '
                     f'Q {g.coins_left("queen")}')
        if g.phase == 'place':
            lines.append('Pinch near your baseline + drag sideways to place')
        elif g.phase == 'aim':
            lines.append('Pinch anywhere + pull back + release to flick')
        else:
            lines.append('Coins in motion...')
        if g.pending_queen is not None:
            lines.append(f'{g.pending_queen.capitalize()} must cover the queen!')
        if g.message:
            lines.append(g.message)
        if g.ai_color is not None:
            lines.append(f'vs AI ({g.ai_color.capitalize()})')
        lines.append(f'[R]eset  [U]ndo  [Q]uit    FPS {self.fps:.0f}')
        return lines

    def _on_mouse(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            self.mouse_down = True
            self.mouse_at = (x, y)
        elif event == cv2.EVENT_MOUSEMOVE:
            if self.mouse_down:
                self.mouse_at = (x, y)
        elif event == cv2.EVENT_LBUTTONUP:
            self.mouse_down = False

    # -- main loop -------------------------------------------------------------
    def run(self):
        cap = cv2.VideoCapture(self.cam)
        try:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.W)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.H)
        except Exception:
            pass
        cv2.namedWindow('AR Carrom', cv2.WINDOW_NORMAL)
        cv2.setMouseCallback('AR Carrom', self._on_mouse)
        try:
            while True:
                now = time.time()
                dt = min(0.05, now - self._last)
                self._last = now
                ok, frame = cap.read()
                if not ok or frame is None:
                    frame = self.renderer.blank_frame()
                frame = cv2.flip(frame, 1)
                if frame.shape[1] != self.W or frame.shape[0] != self.H:
                    frame = cv2.resize(frame, (self.W, self.H))
                try:
                    hands = self.tracker.detect(frame)
                except Exception:
                    hands = []
                self.update(hands, dt)
                shown = self.renderer.draw(frame, self.game,
                                           hud=self._status(),
                                           pinch=self.point,
                                           held=self.pinch == 'held',
                                           anchor=self.anchor,
                                           pull=self.pull)
                cv2.imshow('AR Carrom', shown)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord('q'), 27):
                    self.sounds.quit()
                    break
                if key == ord('r'):
                    self.game.reset()
                    self.sounds.reset()
                if key == ord('u'):
                    if self.game.undo():
                        self.sounds.undo()
                    else:
                        self.sounds.foul()
                self._frames += 1
                if now - self._t0 >= 1.0:
                    self.fps = self._frames / (now - self._t0)
                    self._frames = 0
                    self._t0 = now
        finally:
            cap.release()
            cv2.destroyAllWindows()
            self.tracker.close()
