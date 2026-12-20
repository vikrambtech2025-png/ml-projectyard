import math
import random
import time

import cv2
import chess

from .gesture import HandTracker
from .renderer import ARRenderer
from .sound import SoundFX

PINCH_ENTER = 0.42
PINCH_EXIT = 0.55


def _fit_screen(w, h):
    """Scale the working size up/down to fit the primary screen."""
    try:
        import ctypes
        sw = int(ctypes.windll.user32.GetSystemMetrics(0))
        sh = int(ctypes.windll.user32.GetSystemMetrics(1))
    except Exception:
        sw = sh = 0
    if sw > 0 and sh > 0:
        max_w = max(480, sw - 100)
        max_h = max(400, sh - 120)
        s = min(max_w / float(w), max_h / float(h))
        w = int(w * s)
        h = int(h * s)
    return w - w % 2, h - h % 2


def _eval_side(board, side):
    if board.is_checkmate():
        return -100000
    if board.is_game_over():
        return 0
    values = {'P': 1, 'N': 3, 'B': 3.2, 'R': 5, 'Q': 9, 'K': 0}
    score = 0
    for sq in chess.SQUARES:
        p = board.piece_at(sq)
        if p:
            v = values[p.symbol().upper()]
            score += v if p.color == side else -v
    return score


def _negamax(board, depth, alpha, beta):
    if depth == 0 or board.is_game_over():
        return _eval_side(board, board.turn)
    best = -1e9
    for mv in board.legal_moves:
        board.push(mv)
        v = -_negamax(board, depth - 1, -beta, -alpha)
        board.pop()
        if v > best:
            best = v
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break
    return best


def best_move(board, depth=2):
    moves = list(board.legal_moves)
    if not moves:
        return None
    best_moves = []
    best = None
    for mv in moves:
        board.push(mv)
        v = -_negamax(board, depth - 1, -1e9, 1e9)
        board.pop()
        if best is None or v > best:
            best = v
            best_moves = [mv]
        elif v == best:
            best_moves.append(mv)
    return random.choice(best_moves)


class ChessGame:
    """Chess rules wrapper + optional AI."""

    def __init__(self, ai_color=None):
        self.board = chess.Board()
        self.ai_color = ai_color  # chess.WHITE / chess.BLACK / None

    def reset(self):
        self.board.reset()

    def undo(self):
        n = 2 if self.ai_color is not None else 1
        for _ in range(n):
            try:
                self.board.pop()
            except IndexError:
                break

    def try_move(self, from_sq, to_sq):
        mv = None
        pc = self.board.piece_at(from_sq)
        if pc and pc.piece_type == chess.PAWN and (
                chess.square_rank(to_sq) in (0, 7)):
            mv = chess.Move(from_sq, to_sq, promotion=chess.QUEEN)
        else:
            mv = chess.Move(from_sq, to_sq)
        if mv in self.board.legal_moves:
            self.board.push(mv)
            return True
        return False

    @property
    def over(self):
        return self.board.is_game_over()


class GameApp:
    def __init__(self, width=960, height=720, cam=0, ai=None, complexity=0, view='top'):
        self.W = int(width)
        self.H = int(height)
        self.cam = cam
        self.renderer = ARRenderer(self.W, self.H, view=view)
        self.renderer_view = view
        self.tracker = HandTracker(complexity=complexity)
        self.game = ChessGame(ai_color=ai)
        self.sounds = SoundFX()

        self.pinch = 'free'
        self.grab = None
        self.last_pt = None
        self.smooth_pt = None
        self.ai_timer = None

        self._t0 = time.time()
        self._frames = 0
        self.fps = 0.0

    # ------------------------------------------------------------------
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
                'point': ((t[0] + idx[0]) / 2.0, (t[1] + idx[1]) / 2.0),
                'size': hand}

    def _lift_from_size(self, size):
        ref = 0.16 * min(self.W, self.H)
        return float(np_clip(0.16 * (size / max(ref, 1e-6)), 0.08, 0.5))

    # ------------------------------------------------------------------
    def _maybe_ai(self):
        if self.ai_timer is None:
            self.ai_timer = time.time() + 0.7
            return
        if time.time() < self.ai_timer:
            return
        self.ai_timer = None
        mv = best_move(self.game.board, depth=2)
        if mv:
            self.game.board.push(mv)
            self._after_move()

    def update(self, hands):
        if self.game.ai_color is not None and self.game.board.turn == self.game.ai_color:
            self._maybe_ai()
            return
        if self.game.over:
            return

        acts = []
        for pts in hands:
            a = self._analyze(pts)
            if a['ratio'] < PINCH_ENTER:
                acts.append(a)

        if acts:
            if self.pinch == 'held' and self.last_pt is not None:
                acts.sort(key=lambda a: math.hypot(
                    a['point'][0] - self.last_pt[0],
                    a['point'][1] - self.last_pt[1]))
            a = acts[0]
            self.last_pt = a['point']
            if self.smooth_pt is None:
                self.smooth_pt = a['point']
            else:
                self.smooth_pt = (0.6 * self.smooth_pt[0] + 0.4 * a['point'][0],
                                  0.6 * self.smooth_pt[1] + 0.4 * a['point'][1])
            if self.pinch == 'free':
                self._try_grab(a)
                self.pinch = 'held'
            if self.grab:
                self.grab['lift'] = self._lift_from_size(a['size'])
                gx, gy = self.renderer.grab_point(self.smooth_pt[0], self.smooth_pt[1])
                sq, _ = self.renderer.square_at(gx, gy, pad=0.5)
                self.grab['hover'] = sq
        else:
            self.last_pt = None
            self.smooth_pt = None
            if self.pinch == 'held':
                self._drop()
            self.pinch = 'free'

    def _try_grab(self, a):
        sq, _ = self.renderer.square_at(a['point'][0], a['point'][1])
        if sq is None:
            return
        pc = self.game.board.piece_at(sq)
        if pc is None or pc.color != self.game.board.turn:
            return
        self.grab = {'from': sq,
                     'symbol': pc.symbol(),
                     'hover': sq,
                     'lift': self._lift_from_size(a['size'])}
        self.sounds.grab()

    def _drop(self):
        g = self.grab
        self.grab = None
        if g is None:
            return
        to = g.get('hover')
        if to is None or to == g['from']:
            return
        if self.game.try_move(g['from'], to):
            self._after_move()
        else:
            self.sounds.illegal()

    def _after_move(self):
        b = self.game.board
        if b.move_stack and b.is_capture(b.peek()):
            self.sounds.capture()
        else:
            self.sounds.drop()
        if b.is_checkmate():
            if self.game.ai_color is not None:
                player = chess.WHITE if self.game.ai_color == chess.BLACK else chess.BLACK
                if b.outcome().winner == player:
                    self.sounds.win()
                else:
                    self.sounds.lose()
            else:
                self.sounds.checkmate()
        elif b.is_check():
            self.sounds.check()

    # ------------------------------------------------------------------
    def _status(self):
        b = self.game.board
        turn = 'White' if b.turn else 'Black'
        lines = [f'{turn} to move']
        out = b.outcome()
        if b.is_checkmate():
            winner = 'White' if out.winner else 'Black'
            lines.append('CHECKMATE - ' + winner + ' wins!')
        elif out is not None and out.winner is None:
            lines.append('DRAW - ' + out.termination.name.replace('_', ' '))
        elif b.is_check():
            lines.append('CHECK!')
        if self.grab:
            lines.append('Holding piece - release to move')
        if self.game.ai_color is not None:
            ai = 'White' if self.game.ai_color == chess.WHITE else 'Black'
            lines.append(f'vs AI ({ai})')
        if b.move_stack:
            mv = b.peek()
            lines.append(f'Last: {chess.square_name(mv.from_square)} '
                        f'{chess.square_name(mv.to_square)}')
        lines.append('Pinch thumb+index to grab / open to drop')
        lines.append(f'[R]eset  [U]ndo  [Q]uit   FPS: {self.fps:.0f}')
        return lines

    def build_state(self):
        b = self.game.board
        grabbed = None
        if self.grab and self.smooth_pt is not None:
            scale = 1.30 + self.grab.get('lift', 0.2) * 1.4
            grabbed = {'point': (self.smooth_pt[0], self.smooth_pt[1]),
                       'scale': scale,
                       'symbol': self.grab['symbol'],
                       'hover': self.grab['hover']}

        legal = []
        if self.grab:
            f = self.grab['from']
            for mv in b.legal_moves:
                if mv.from_square == f:
                    legal.append(mv.to_square)

        last = None
        if b.move_stack:
            mv = b.peek()
            last = (mv.from_square, mv.to_square)

        check = b.king(b.turn) if b.is_check() else None

        pieces = []
        occupied = set()
        for sq in chess.SQUARES:
            pc = b.piece_at(sq)
            if pc:
                pieces.append((sq, pc.symbol()))
                occupied.add(sq)

        return {'pieces': pieces,
                'occupied': occupied,
                'last_move': last,
                'selected': self.grab['from'] if self.grab else None,
                'legal_targets': legal,
                'check_sq': check,
                'grabbed': grabbed,
                'status': self._status(),
                'pinch_pt': self.smooth_pt if self.pinch == 'held' else None}

    # ------------------------------------------------------------------
    def _window_size(self):
        try:
            _x, _y, w, h = cv2.getWindowImageRect('AR Chess')
            if 320 <= w <= 3200 and 240 <= h <= 2400:
                return w - w % 2, h - h % 2
        except Exception:
            pass
        return self.W, self.H

    def run(self):
        self.W, self.H = _fit_screen(self.W, self.H)
        cv2.namedWindow('AR Chess', cv2.WINDOW_NORMAL)
        cv2.resizeWindow('AR Chess', self.W, self.H)

        cap = cv2.VideoCapture(self.cam)
        if not cap.isOpened():
            print(f'ERROR: could not open camera #{self.cam}.')
            return
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.W)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.H)

        print('AR Chess - pinch thumb+index to grab a piece, open hand to drop.')
        print('Controls: [R] reset   [U] undo   [Q] quit')

        while True:
            nw, nh = self._window_size()
            if abs(nw - self.W) > 4 or abs(nh - self.H) > 4:
                self.W, self.H = nw, nh
                self.renderer = ARRenderer(self.W, self.H, view=self.renderer_view)
                cv2.resizeWindow('AR Chess', self.W, self.H)

            ok, frame = cap.read()
            if not ok:
                print('ERROR: failed to read frame.')
                break
            frame = cv2.resize(frame, (self.W, self.H))
            frame = cv2.flip(frame, 1)

            hands = self.tracker.detect(frame)
            self.update(hands)
            state = self.build_state()
            out = self.renderer.draw(frame, state)
            cv2.imshow('AR Chess', out)

            self._frames += 1
            now = time.time()
            if now - self._t0 >= 0.5:
                self.fps = self._frames / (now - self._t0)
                self._frames = 0
                self._t0 = now

            key = cv2.waitKey(1) & 0xFF
            if key in (ord('q'), 27):
                self.sounds.quit()
                break
            if key == ord('r'):
                self.sounds.reset()
                self.game.reset()
                self.grab = None
                self.pinch = 'free'
                self.ai_timer = None
            if key == ord('u'):
                if self.grab is None:
                    self.sounds.undo()
                    self.game.undo()

        cap.release()
        cv2.destroyAllWindows()
        self.tracker.close()


def np_clip(v, lo, hi):
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v
