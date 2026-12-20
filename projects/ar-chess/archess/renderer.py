import math

import cv2
import numpy as np

from .pieces import PIECES

VIEWS = {
    'top': ((-0.4414, -0.3226, 1.1), (0.4414, -0.3226, 1.1),
            (-0.4414, 0.5602, 1.1), (0.4414, 0.5602, 1.1)),
    'table': ((-0.62, 0.06, 1.00), (0.62, 0.06, 1.00),
              (-0.62, 0.42, 1.55), (0.62, 0.42, 1.55)),
}


class ARRenderer:
    """Renders a perpendicular top-down AR chess board onto a camera frame.

    Pieces are drawn as exact Staunton-style silhouette sprites (see pieces.py)
    with anti-aliasing via supersampling.
    """

    LIGHT_SQUARE = (205, 220, 235)
    DARK_SQUARE = (70, 105, 150)
    BORDER = (40, 50, 70)
    SHADOW = (12, 16, 26)
    GOLD = (0, 190, 255)
    RED = (0, 40, 200)
    GREEN = (70, 215, 95)
    YELLOW = (30, 210, 230)
    W_FILL = (244, 245, 247)
    W_EDGE = (85, 88, 95)
    B_FILL = (58, 58, 63)
    B_EDGE = (165, 166, 172)

    def __init__(self, W, H, corners=None, view='top'):
        self.W = int(W)
        self.H = int(H)
        self.f = 0.9 * self.H
        self.cx = self.W / 2.0
        self.cy = self.H / 2.0

        if corners is None:
            corners = VIEWS.get(view, VIEWS['top'])
        self.tl = np.array(corners[0], float)
        self.tr = np.array(corners[1], float)
        self.bl = np.array(corners[2], float)
        self.br = np.array(corners[3], float)

        self.u = self._norm(self.tr - self.tl)
        self.depth = self._norm(self.bl - self.tl)
        self.n = np.cross(self.u, self.depth)
        self.up = np.array([0.0, -1.0, 0.0])

        self.grid3 = np.zeros((9, 9, 3), np.float64)
        for i in range(9):
            for j in range(9):
                t = i / 8.0
                s = j / 8.0
                self.grid3[i, j] = self.tl + t * (self.tr - self.tl) + s * (self.bl - self.tl)
        self.grid2 = self._project(self.grid3.reshape(-1, 3)).reshape(9, 9, 2)

        self.center3 = np.zeros((64, 3), np.float64)
        for sq in range(64):
            f = sq % 8
            r = sq // 8
            self.center3[sq] = (self.grid3[f, r] + self.grid3[f + 1, r] +
                                self.grid3[f, r + 1] + self.grid3[f + 1, r + 1]) / 4.0

        src = np.array([self.grid2[0, 0], self.grid2[8, 0],
                        self.grid2[0, 8], self.grid2[8, 8]], np.float32)
        dst = np.array([[0.0, 0.0], [8.0, 0.0], [0.0, 8.0], [8.0, 8.0]], np.float32)
        self.H_board = cv2.getPerspectiveTransform(src, dst)
        self.H_img = np.linalg.inv(self.H_board)

        self._sprite_cache = {}

    @staticmethod
    def _norm(v):
        n = np.linalg.norm(v)
        return v / n if n > 1e-12 else v

    def _project(self, pts):
        pts = np.asarray(pts, np.float64)
        single = pts.ndim == 1
        if single:
            pts = pts[None, :]
        z = pts[:, 2]
        x = self.cx + self.f * pts[:, 0] / z
        y = self.cy + self.f * pts[:, 1] / z
        out = np.stack([x, y], axis=1)
        return out[0] if single else out

    def _i32(self, pts):
        return np.asarray(pts, np.int32)

    def point_to_board(self, px, py):
        p = np.array([[[float(px), float(py)]]], np.float32)
        out = cv2.perspectiveTransform(p, self.H_board)
        gx, gy = out[0, 0]
        return float(gx), float(gy)

    def board_to_image(self, gx, gy):
        p = np.array([[[float(gx), float(gy)]]], np.float32)
        out = cv2.perspectiveTransform(p, self.H_img)
        return float(out[0, 0, 0]), float(out[0, 0, 1])

    def square_at(self, px, py, pad=0.0):
        gx, gy = self.point_to_board(px, py)
        if -pad <= gx < 8.0 + pad and -pad <= gy < 8.0 + pad:
            fi = int(np.clip(gx, 0, 7.999))
            ri = int(np.clip(gy, 0, 7.999))
            return ri * 8 + fi, (gx, gy)
        return None, (gx, gy)

    def grab_point(self, px, py):
        gx, gy = self.point_to_board(px, py)
        if -2.0 <= gx <= 10.0 and -2.0 <= gy <= 10.0:
            gx = float(np.clip(gx, 0.0, 8.0))
            gy = float(np.clip(gy, 0.0, 8.0))
            return self.board_to_image(gx, gy)
        return float(px), float(py)

    def _cell_size(self, sq):
        f, r = sq % 8, sq // 8
        h1 = abs(self.grid2[f, r][1] - self.grid2[f, r + 1][1])
        h2 = abs(self.grid2[f + 1, r][1] - self.grid2[f + 1, r + 1][1])
        return max(1.0, (h1 + h2) / 2.0)

    # ------------------------------------------------------------------
    # piece sprites (exact silhouettes, supersampled for anti-aliasing)
    # ------------------------------------------------------------------
    def _make_sprite(self, symbol, cell):
        key = (symbol, int(round(cell)))
        hit = self._sprite_cache.get(key)
        if hit is not None:
            return hit
        prof = PIECES[symbol.upper()]
        scale = cell / prof['height']
        SS = 4
        W = max(8, int(math.ceil(prof['width'] * scale)) + 2 * SS)
        H = max(8, int(math.ceil(prof['height'] * scale)) + 2 * SS)
        buf = np.zeros((H * SS, W * SS, 4), np.uint8)
        cx0 = W * SS / 2.0

        def to_px(x, y):
            return (int(round(cx0 + x * scale * SS)),
                    int(round((prof['height'] - y) * scale * SS) + SS))

        pts = np.array([to_px(x, y) for (x, y) in prof['contour']], np.int32)
        if symbol.isupper():
            fill, edge = self.W_FILL + (255,), self.W_EDGE + (255,)
        else:
            fill, edge = self.B_FILL + (255,), self.B_EDGE + (255,)

        cv2.fillPoly(buf, [pts], fill)
        cv2.polylines(buf, [pts], True, edge, max(2, SS), cv2.LINE_AA)

        for shape in prof.get('shapes', []):
            if shape[0] == 'circle':
                _, (sx, sy), rad = shape
                c = to_px(sx, sy)
                rr = max(1, int(round(rad * scale * SS)))
                cv2.circle(buf, c, rr, fill, -1, cv2.LINE_AA)
                cv2.circle(buf, c, rr, edge, max(2, SS), cv2.LINE_AA)
            elif shape[0] == 'rect':
                _, (x0, y0), (x1, y1) = shape
                p0 = to_px(x0, y0)
                p1 = to_px(x1, y1)
                cv2.rectangle(buf, (min(p0[0], p1[0]), min(p0[1], p1[1])),
                              (max(p0[0], p1[0]), max(p0[1], p1[1])),
                              fill, -1)
                cv2.rectangle(buf, (min(p0[0], p1[0]), min(p0[1], p1[1])),
                              (max(p0[0], p1[0]), max(p0[1], p1[1])),
                              edge, max(2, SS))

        sprite = cv2.resize(buf, (W, H), interpolation=cv2.INTER_AREA)
        self._sprite_cache[key] = sprite
        return sprite

    def _blit(self, img, sprite, bx, by):
        """Blit sprite with its bottom-center anchored at (bx, by)."""
        h, w = sprite.shape[:2]
        x0 = int(round(bx - w / 2.0))
        y0 = int(round(by - h))
        x1 = x0 + w
        y1 = y0 + h
        xa, ya = max(0, x0), max(0, y0)
        xb, yb = min(img.shape[1], x1), min(img.shape[0], y1)
        if xa >= xb or ya >= yb:
            return
        sl = sprite[ya - y0:yb - y0, xa - x0:xb - x0]
        a = sl[:, :, 3:4].astype(np.float32) / 255.0
        fg = sl[:, :, :3].astype(np.float32)
        bg = img[ya:yb, xa:xb].astype(np.float32)
        img[ya:yb, xa:xb] = (bg * (1.0 - a) + fg * a).astype(np.uint8)

    # ------------------------------------------------------------------
    # frame drawing
    # ------------------------------------------------------------------
    def draw(self, frame, state):
        img = frame.copy()
        ov = img.copy()
        self._draw_board(ov)
        img = cv2.addWeighted(ov, 0.86, img, 0.14, 0)
        ov = img.copy()
        self._draw_effects(ov, state)
        img = cv2.addWeighted(ov, 0.62, img, 0.38, 0)
        self._draw_pieces(img, state)
        self._draw_labels(img)
        self._draw_ui(img, state)
        return img

    def _draw_board(self, img):
        for f in range(8):
            for r in range(8):
                poly = self._i32([self.grid2[f, r], self.grid2[f + 1, r],
                                  self.grid2[f + 1, r + 1], self.grid2[f, r + 1]])
                color = self.LIGHT_SQUARE if (f + r) % 2 else self.DARK_SQUARE
                cv2.fillPoly(img, [poly], color)
        outer = self._i32([self.grid2[0, 0], self.grid2[8, 0],
                           self.grid2[8, 8], self.grid2[0, 8]])
        cv2.polylines(img, [outer], True, self.BORDER, 6, cv2.LINE_AA)

    def _fill_square(self, img, sq, color):
        f, r = sq % 8, sq // 8
        poly = self._i32([self.grid2[f, r], self.grid2[f + 1, r],
                          self.grid2[f + 1, r + 1], self.grid2[f, r + 1]])
        cv2.fillPoly(img, [poly], color)

    def _outline_square(self, img, sq, color, thick=3):
        f, r = sq % 8, sq // 8
        poly = self._i32([self.grid2[f, r], self.grid2[f + 1, r],
                          self.grid2[f + 1, r + 1], self.grid2[f, r + 1]])
        cv2.polylines(img, [poly], True, color, thick, cv2.LINE_AA)

    def _draw_effects(self, ov, state):
        if state.get('last_move'):
            fs, ts = state['last_move']
            self._fill_square(ov, fs, self.YELLOW)
            self._fill_square(ov, ts, self.YELLOW)

        check = state.get('check_sq')
        if check is not None:
            self._fill_square(ov, check, self.RED)

        grabbed = state.get('grabbed')
        if grabbed and grabbed.get('hover') is not None:
            self._outline_square(ov, grabbed['hover'], self.GREEN, 3)

        sel = state.get('selected')
        if sel is not None:
            self._outline_square(ov, sel, self.GOLD, 3)

        for sq in state.get('legal_targets', []):
            base = self.center3[sq]
            x, y = self._project(base)
            z = float(base[2])
            rad = max(3, int(self.f * 0.020 / z))
            occupied = state.get('occupied', set())
            if sq in occupied:
                cv2.circle(ov, (int(x), int(y)), rad, self.GREEN, 3, cv2.LINE_AA)
            else:
                cv2.circle(ov, (int(x), int(y)), rad, self.GREEN, -1, cv2.LINE_AA)

    def _draw_pieces(self, img, state):
        items = []
        for sq, symbol in state.get('pieces', []):
            c2 = self._project(self.center3[sq])
            cell = self._cell_size(sq)
            bx = float(c2[0])
            by = float(c2[1]) + cell * 0.5
            items.append((float(self.center3[sq][2]), bx, by, symbol, cell))
        items.sort(key=lambda t: t[0])
        for _z, bx, by, symbol, cell in items:
            sprite = self._make_sprite(symbol, cell)
            self._blit(img, sprite, bx, by)

        g = state.get('grabbed')
        if g:
            hover = g.get('hover')
            cell = self._cell_size(hover if hover is not None else 36)
            sprite = self._make_sprite(g['symbol'], cell * g.get('scale', 1.5))
            self._blit(img, sprite, g['point'][0], g['point'][1] - cell * 0.1)

    def _draw_labels(self, img):
        font = cv2.FONT_HERSHEY_SIMPLEX
        for f in range(8):
            p = (self.grid2[f, 7] + self.grid2[f + 1, 7]) / 2.0
            cv2.putText(img, chr(ord('a') + f), (int(p[0]) - 4, int(p[1]) - 16),
                        font, 0.45, (40, 48, 62), 1, cv2.LINE_AA)
        for r in range(8):
            p = (self.grid2[0, r] + self.grid2[0, r + 1]) / 2.0
            cv2.putText(img, str(r + 1), (int(p[0]) - 26, int(p[1]) + 4),
                        font, 0.45, (40, 48, 62), 1, cv2.LINE_AA)

    def _draw_ui(self, img, state):
        lines = state.get('status', [])
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = 0.5
        th = 20
        maxw = max((cv2.getTextSize(l, font, scale, 1)[0][0] for l in lines), default=200)
        x0, y0 = 12, 12
        x1, y1 = x0 + maxw + 14, y0 + th * len(lines) + 10
        roi = img[y0:y1, x0:x1].copy()
        cv2.rectangle(roi, (0, 0), (x1 - x0, y1 - y0), (25, 27, 38), -1)
        img[y0:y1, x0:x1] = cv2.addWeighted(roi, 0.78, img[y0:y1, x0:x1], 0.22, 0)
        y = y0 + 18
        for line in lines:
            color = (70, 220, 120) if line.startswith('CHECK') else (230, 230, 230)
            cv2.putText(img, line, (x0 + 8, y), font, scale, color, 1, cv2.LINE_AA)
            y += th

        pt = state.get('pinch_pt')
        if pt is not None:
            cv2.circle(img, (int(pt[0]), int(pt[1])), 10, self.GOLD, 2, cv2.LINE_AA)
            cv2.circle(img, (int(pt[0]), int(pt[1])), 4, self.GOLD, -1, cv2.LINE_AA)
