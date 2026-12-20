"""Augmented-reality rendering of the carrom board with OpenCV."""

import math

import cv2
import numpy as np

from .physics import (AIM_PULL, ARROW_INSET, BASE_CIRCLE_R, BASE_OFFSET,
                      COIN_R, MAX_POWER, POCKETS, POCKET_R, STRIKER_R, WALL,
                      base_y)

WOOD_LIGHT = (86, 152, 210)
WOOD_GRAIN = (74, 138, 192)
WOOD_DARK = (52, 100, 152)
FRAME_COL = (30, 60, 78)
LINE_COL = (40, 40, 90)
RED = (60, 60, 200)
POCKET_COL = (14, 14, 16)
COLOURS = {'white': (214, 236, 248), 'black': (38, 42, 48),
           'queen': (48, 48, 198), 'striker': (250, 250, 245)}
RIMS = {'white': (150, 170, 190), 'black': (12, 14, 18),
        'queen': (24, 24, 140), 'striker': (200, 150, 60)}
HILITES = {'white': (255, 252, 240), 'black': (95, 100, 110),
           'queen': (120, 120, 235), 'striker': (255, 255, 255)}
FONT = cv2.FONT_HERSHEY_SIMPLEX


class ARRenderer:
    """Draws the semi-transparent board, pieces, aim guides and HUD."""

    def __init__(self, width, height):
        self.W = int(width)
        self.H = int(height)
        size = int(min(self.W, self.H) * 0.94)
        self.size = size - size % 2
        self.ox = (self.W - self.size) // 2
        self.oy = (self.H - self.size) // 2
        self.board = self._static_layer()

    # -- coordinates -----------------------------------------------------
    def _px(self, v):
        return max(1, int(round(v * self.size)))

    def to_board(self, pt):
        return ((pt[0] - self.ox) / self.size,
                (pt[1] - self.oy) / self.size)

    def to_screen(self, bx, by):
        return (int(self.ox + bx * self.size), int(self.oy + by * self.size))

    def blank_frame(self):
        grad = np.linspace(28, 66, self.H, dtype=np.uint8)
        return np.repeat(grad[:, None, None], self.W, axis=1)

    # -- static board ------------------------------------------------------
    def _static_layer(self):
        s = self.size
        img = np.full((s, s, 3), WOOD_LIGHT, np.uint8)
        m = self._px(WALL)
        for yy in range(m, s - m, 9):
            cv2.line(img, (m, yy), (s - m, yy), WOOD_GRAIN, 1)
        cv2.rectangle(img, (m, m), (s - m, s - m), LINE_COL,
                      max(2, self._px(0.006)))
        tb = self._px(0.022)
        cv2.rectangle(img, (0, 0), (s - 1, s - 1), FRAME_COL, tb)
        cv2.rectangle(img, (tb, tb), (s - 1 - tb, s - 1 - tb),
                      WOOD_DARK, max(2, self._px(0.004)))
        for bx, by in POCKETS:
            c = (int(bx * s), int(by * s))
            r = self._px(POCKET_R)
            cv2.circle(img, c, r, POCKET_COL, -1)
            cv2.circle(img, c, r, FRAME_COL, max(2, self._px(0.007)))
        ccx, ccy = s // 2, s // 2
        for rr in (0.115, 0.075):
            cv2.circle(img, (ccx, ccy), self._px(rr), LINE_COL,
                       max(1, self._px(0.003)), cv2.LINE_AA)
        cv2.circle(img, (ccx, ccy), self._px(0.05), RED,
                   max(1, self._px(0.003)), cv2.LINE_AA)
        cv2.circle(img, (ccx, ccy), self._px(0.012), RED, -1, cv2.LINE_AA)
        for colour in ('white', 'black'):
            cy = int(base_y(colour) * s)
            x0 = int((WALL + ARROW_INSET) * s)
            x1 = int((1.0 - WALL - ARROW_INSET) * s)
            for dy in (-1, 1):
                yy = int((base_y(colour) + dy * 0.02) * s)
                cv2.line(img, (x0, yy), (x1, yy), LINE_COL,
                         max(1, self._px(0.003)))
            for xx in (x0, x1):
                cv2.circle(img, (xx, cy), self._px(BASE_CIRCLE_R), RED,
                           max(1, self._px(0.004)), cv2.LINE_AA)
        return img

    def _paste(self, frame):
        s = self.size
        roi = frame[self.oy:self.oy + s, self.ox:self.ox + s]
        cv2.addWeighted(roi, 0.42, self.board, 0.58, 0, dst=roi)

    # -- dynamic drawing ----------------------------------------------------
    def _disc(self, canvas, kind, x, y, rad):
        c = self.to_screen(x, y)
        r = max(5, self._px(rad))
        col = COLOURS[kind]
        cv2.circle(canvas, c, r, col, -1, cv2.LINE_AA)
        cv2.circle(canvas, c, r, RIMS[kind], max(1, r // 7), cv2.LINE_AA)
        h = (c[0] - r // 3, c[1] - r // 3)
        cv2.circle(canvas, h, max(2, r // 4), HILITES[kind], -1, cv2.LINE_AA)

    def _aim_guide(self, canvas, x, y, ang, t):
        ux, uy = math.cos(ang), math.sin(ang)
        sxp = x + ux * (STRIKER_R + 0.01)
        syp = y + uy * (STRIKER_R + 0.01)
        total = 0.14 + 0.46 * min(t, 1.0)
        col = (80, int(220 - 140 * min(t, 1.0)),
               int(80 + 140 * min(t, 1.0)))
        p0 = 0.0
        while p0 < total:
            p1 = min(p0 + 0.022, total)
            a = self.to_screen(sxp + ux * p0, syp + uy * p0)
            b = self.to_screen(sxp + ux * p1, syp + uy * p1)
            cv2.line(canvas, a, b, col, max(2, self._px(0.007)), cv2.LINE_AA)
            p0 += 0.042
        tip = self.to_screen(sxp + ux * total, syp + uy * total)
        back = 0.035
        side = 0.02
        pxv, pyv = -uy, ux
        tri = np.array([tip,
                        self.to_screen(sxp + ux * (total - back)
                                       + pxv * side,
                                       syp + uy * (total - back) + pyv * side),
                        self.to_screen(sxp + ux * (total - back)
                                       - pxv * side,
                                       syp + uy * (total - back) - pyv * side)])
        cv2.fillPoly(canvas, [tri], col)
        c = self.to_screen(x, y)
        cv2.ellipse(canvas, c, (self._px(STRIKER_R * 1.9),) * 2, 0, -90,
                    -90 + 360 * min(t, 1.0), col,
                    max(2, self._px(0.010)), cv2.LINE_AA)

    def _hud(self, canvas, lines):
        if not lines:
            return
        wpan = int(min(430, self.W * 0.62))
        hpan = 26 * len(lines) + 14
        patch = canvas[10:10 + hpan, 10:10 + wpan]
        if patch.size == 0:
            return
        black = np.zeros_like(patch)
        cv2.addWeighted(patch, 0.55, black, 0.45, 0, patch)
        for i, ln in enumerate(lines):
            cv2.putText(canvas, ln, (20, 32 + i * 26), FONT, 0.56,
                        (240, 240, 240), 1, cv2.LINE_AA)

    def _banner(self, canvas, text):
        org = (int(self.W * 0.5), int(self.H * 0.12))
        cv2.putText(canvas, text, org, FONT, 1.1, (30, 30, 30), 6, cv2.LINE_AA)
        cv2.putText(canvas, text, org, FONT, 1.1, (90, 220, 255), 2,
                    cv2.LINE_AA)

    # -- frame entry point -----------------------------------------------
    def draw(self, frame, game, hud=None, pinch=None, held=False,
             anchor=None, pull=(0.0, 0.0)):
        out = frame
        self._paste(out)
        for kind, x, y, rad in game.world.bodies():
            if kind == 'striker' and not getattr(game.world, 'alive')[-1]:
                continue
            self._disc(out, kind, x, y, rad)
        if game.phase in ('place', 'aim') and game.winner is None:
            gx, gy = game.striker_x, base_y(game.turn)
            self._disc(out, 'striker', gx, gy, STRIKER_R)
            if anchor is not None:
                pl = math.hypot(pull[0], pull[1])
                if pl > 0.02:
                    ang = math.atan2(pull[1], pull[0])
                    self._aim_guide(out, gx, gy, ang,
                                    MAX_POWER * pl / AIM_PULL)
        if game.winner is not None and game.banner:
            self._banner(out, game.banner)
        self._hud(out, hud or [])
        if pinch is not None:
            c = (int(pinch[0]), int(pinch[1]))
            col = (70, 220, 250) if held else (90, 200, 90)
            cv2.circle(out, c, 15 if held else 10, col, 2, cv2.LINE_AA)
        return out
