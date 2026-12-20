"""Carrom physics on numpy arrays: friction, collisions, walls, pockets.

Positions live in normalised board space, ``[0, 1] x [0, 1]``, with ``(0, 0)``
at the top-left corner and ``y`` growing downwards. The same constants drive
the JavaScript port in ``web/app.js``.
"""

import math

import numpy as np

WALL = 0.055                 # inner wall inset from the board edge
POCKET_R = 0.052             # pocket capture radius
COIN_R = 0.0225
STRIKER_R = 0.032
COIN_MASS = 1.0
STRIKER_MASS = 1.6
FRICTION = 1.6               # exponential velocity damping (per second)
RESTITUTION = 0.93           # coin <-> coin / striker bounciness
WALL_RESTITUTION = 0.78
STOP_SPEED = 0.02
MAX_POWER = 2.6              # striker speed for a full-power flick
MIN_POWER = 0.35
AIM_PULL = 0.30              # board units of pull-back for full power
ARROW_INSET = 0.185
BASE_OFFSET = 0.15
BASE_CIRCLE_R = 0.034

POCKETS = ((WALL, WALL), (1.0 - WALL, WALL),
           (WALL, 1.0 - WALL), (1.0 - WALL, 1.0 - WALL))
_POCKETS = np.array(POCKETS)


def base_y(color):
    """Y coordinate of the shooting baseline for a player colour."""
    return 1.0 - WALL - BASE_OFFSET if color == 'white' else WALL + BASE_OFFSET


def striker_range():
    """Legal X interval for the striker between the two red base circles."""
    lo = WALL + ARROW_INSET + STRIKER_R + 0.008
    return lo, 1.0 - lo


def _formation():
    """Centres of the standard 19-coin formation."""
    pts = [(0.5, 0.5)]
    for k in range(6):
        a = math.radians(60 * k)
        r = 2 * COIN_R * 1.002
        pts.append((0.5 + r * math.cos(a), 0.5 + r * math.sin(a)))
    for k in range(6):
        a = math.radians(60 * k)
        r = 2 * math.sqrt(3) * COIN_R * 1.004
        pts.append((0.5 + r * math.cos(a), 0.5 + r * math.sin(a)))
    for k in range(6):
        a = math.radians(60 * k + 30)
        r = 4 * COIN_R * 1.002
        pts.append((0.5 + r * math.cos(a), 0.5 + r * math.sin(a)))
    return pts


def _formation_kinds():
    ks = ['queen']
    ks += ['white' if k % 2 == 0 else 'black' for k in range(6)]
    ks += ['black' if k % 2 == 0 else 'white' for k in range(6)]
    ks += ['white' if k % 2 == 0 else 'black' for k in range(6)]
    return ks


class World:
    """Full board state as flat arrays: 19 coins plus one striker slot."""

    def __init__(self):
        self.kinds = _formation_kinds() + ['striker']
        n = len(self.kinds)
        self.pos = np.array(_formation() + [(0.5, base_y('white'))], float)
        self.vel = np.zeros((n, 2))
        self.rad = np.array([COIN_R] * (n - 1) + [STRIKER_R])
        mass = np.array([COIN_MASS] * (n - 1) + [STRIKER_MASS])
        self.inv_mass = 1.0 / mass
        self.alive = np.ones(n, bool)
        self.alive[-1] = False          # striker enters on launch only
        self.pocketed = []
        self.events = []                # ('clack'|'wall'|'pocket', strength)

    def clone(self):
        w = World.__new__(World)
        w.kinds = list(self.kinds)
        w.pos = self.pos.copy()
        w.vel = self.vel.copy()
        w.rad = self.rad
        w.inv_mass = self.inv_mass
        w.alive = self.alive.copy()
        w.pocketed = list(self.pocketed)
        w.events = []
        return w

    def add_coin(self, kind, x, y):
        self.kinds.append(kind)
        self.pos = np.vstack([self.pos, np.array([(x, y)])])
        self.vel = np.vstack([self.vel, np.array([(0.0, 0.0)])])
        self.rad = np.append(self.rad, COIN_R)
        self.inv_mass = np.append(self.inv_mass, 1.0 / COIN_MASS)
        self.alive = np.append(self.alive, True)

    def launch_striker(self, x, y, angle, power):
        self.alive[-1] = True
        self.pos[-1] = (x, y)
        self.vel[:] = 0.0
        self.vel[-1] = (power * math.cos(angle), power * math.sin(angle))
        self.pocketed = []
        self.events = []

    def striker_on(self):
        return bool(self.alive[-1])

    def retract_striker(self):
        self.alive[-1] = False

    def bodies(self):
        """Yield (kind, x, y, r) for every piece currently on the board."""
        for i in np.nonzero(self.alive)[0]:
            yield self.kinds[i], float(self.pos[i, 0]), \
                float(self.pos[i, 1]), float(self.rad[i])

    def coins_left(self, color):
        idx = np.nonzero(self.alive)[0]
        return int(sum(1 for i in idx if self.kinds[i] == color))

    def moving(self):
        sp = np.hypot(self.vel[:, 0], self.vel[:, 1])
        return bool(np.any((sp > STOP_SPEED) & self.alive))

    def step(self, dt):
        damp = math.exp(-FRICTION * dt)
        self.vel *= damp
        sp = np.hypot(self.vel[:, 0], self.vel[:, 1])
        self.vel[sp <= STOP_SPEED] = 0.0
        self.pos += self.vel * dt
        for _ in range(2):
            self._collide()
        self._walls()
        self._pockets()

    def _collide(self):
        n = len(self.alive)
        dist = np.hypot(self.pos[None, :, 0] - self.pos[:, None, 0],
                        self.pos[None, :, 1] - self.pos[:, None, 1])
        min_d = self.rad[:, None] + self.rad[None, :]
        iu, ju = np.triu_indices(n, k=1)
        d = dist[iu, ju]
        ok = self.alive[iu] & self.alive[ju] & (d < min_d[iu, ju]) & (d > 1e-9)
        if not np.any(ok):
            return
        i, j = iu[ok], ju[ok]
        d = d[ok]
        nx = (self.pos[j, 0] - self.pos[i, 0]) / d
        ny = (self.pos[j, 1] - self.pos[i, 1]) / d
        overlap = min_d[i, j] - d
        im_i, im_j = self.inv_mass[i], self.inv_mass[j]
        tot = im_i + im_j
        self.pos[i, 0] -= nx * overlap * (im_j / tot)
        self.pos[i, 1] -= ny * overlap * (im_j / tot)
        self.pos[j, 0] += nx * overlap * (im_i / tot)
        self.pos[j, 1] += ny * overlap * (im_i / tot)
        rvn = ((self.vel[j, 0] - self.vel[i, 0]) * nx
               + (self.vel[j, 1] - self.vel[i, 1]) * ny)
        hit = rvn < 0.0
        if not np.any(hit):
            return
        imp = np.where(hit, -(1.0 + RESTITUTION) * rvn / tot, 0.0)
        self.vel[i, 0] -= imp * nx * im_i
        self.vel[i, 1] -= imp * ny * im_i
        self.vel[j, 0] += imp * nx * im_j
        self.vel[j, 1] += imp * ny * im_j
        s = float(np.max(-rvn[hit]))
        if s > 0.05 and len(self.events) < 48:
            self.events.append(('clack', min(s / MAX_POWER, 1.0)))

    def _walls(self):
        lo = WALL + self.rad
        hi = 1.0 - WALL - self.rad
        for idx in np.nonzero(self.alive)[0]:
            bump = 0.0
            x, y = self.pos[idx]
            vx, vy = self.vel[idx]
            if x < lo[idx]:
                self.pos[idx, 0] = lo[idx]
                if vx < 0:
                    bump = max(bump, -vx)
                    vx = -vx * WALL_RESTITUTION
            elif x > hi[idx]:
                self.pos[idx, 0] = hi[idx]
                if vx > 0:
                    bump = max(bump, vx)
                    vx = -vx * WALL_RESTITUTION
            if y < lo[idx]:
                self.pos[idx, 1] = lo[idx]
                if vy < 0:
                    bump = max(bump, -vy)
                    vy = -vy * WALL_RESTITUTION
            elif y > hi[idx]:
                self.pos[idx, 1] = hi[idx]
                if vy > 0:
                    bump = max(bump, vy)
                    vy = -vy * WALL_RESTITUTION
            self.vel[idx] = (vx, vy)
            if bump > 0.09 and len(self.events) < 48:
                self.events.append(('wall', min(bump / MAX_POWER, 1.0)))

    def _pockets(self):
        idx = np.nonzero(self.alive)[0]
        if idx.size == 0:
            return
        d = np.hypot(self.pos[idx][:, None, 0] - _POCKETS[None, :, 0],
                     self.pos[idx][:, None, 1] - _POCKETS[None, :, 1])
        for i in idx[np.min(d, axis=1) < POCKET_R * 0.95]:
            self.alive[i] = False
            kind = self.kinds[i]
            self.pocketed.append(kind)
            if len(self.events) < 48:
                self.events.append(('pocket', 1.0))


def simulate(world, x, y, angle, power, max_time=5.0, dt=1 / 120):
    """Run one shot headlessly on a cloned world and return the result."""
    w = world.clone()
    w.launch_striker(x, y, angle, power)
    t = 0.0
    while t < max_time:
        w.step(dt)
        t += dt
        if not w.moving():
            break
    return w

