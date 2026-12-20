import { FilesetResolver, HandLandmarker } from
  'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14';

const WALL = 0.055, POCKET_R = 0.052, COIN_R = 0.0225, STRIKER_R = 0.032;
const COIN_MASS = 1.0, STRIKER_MASS = 1.6;
const FRICTION = 1.6, RESTITUTION = 0.93, WALL_RESTITUTION = 0.78;
const STOP_SPEED = 0.02, MAX_POWER = 2.6, MIN_POWER = 0.35, AIM_PULL = 0.30;
const ARROW_INSET = 0.185, BASE_OFFSET = 0.15, BASE_CIRCLE_R = 0.034;
const POCKETS = [[WALL, WALL], [1 - WALL, WALL], [WALL, 1 - WALL], [1 - WALL, 1 - WALL]];
const PINCH_ENTER = 0.42, PINCH_EXIT = 0.55;
const MODEL_URL = 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task';
const WASM_PATH = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm';

const other = c => (c === 'white' ? 'black' : 'white');
const baseY = c => (c === 'white' ? 1 - WALL - BASE_OFFSET : WALL + BASE_OFFSET);
const strikerRange = () => {
  const lo = WALL + ARROW_INSET + STRIKER_R + 0.008;
  return [lo, 1 - lo];
};
const hypot = Math.hypot;

function formation() {
  const pts = [[0.5, 0.5]];
  for (let k = 0; k < 6; k++) {
    const a = (60 * k) * Math.PI / 180, r = 2 * COIN_R * 1.002;
    pts.push([0.5 + r * Math.cos(a), 0.5 + r * Math.sin(a)]);
  }
  for (let k = 0; k < 6; k++) {
    const a = (60 * k) * Math.PI / 180, r = 2 * Math.sqrt(3) * COIN_R * 1.004;
    pts.push([0.5 + r * Math.cos(a), 0.5 + r * Math.sin(a)]);
  }
  for (let k = 0; k < 6; k++) {
    const a = (60 * k + 30) * Math.PI / 180, r = 4 * COIN_R * 1.002;
    pts.push([0.5 + r * Math.cos(a), 0.5 + r * Math.sin(a)]);
  }
  return pts;
}
function formationKinds() {
  const ks = ['queen'];
  for (let k = 0; k < 6; k++) ks.push(k % 2 === 0 ? 'white' : 'black');
  for (let k = 0; k < 6; k++) ks.push(k % 2 === 0 ? 'black' : 'white');
  for (let k = 0; k < 6; k++) ks.push(k % 2 === 0 ? 'white' : 'black');
  return ks;
}

class World {
  constructor() {
    this.kinds = formationKinds().concat(['striker']);
    const n = this.kinds.length;
    const pts = formation();
    pts.push([0.5, baseY('white')]);
    this.pos = pts.map(p => p.slice());
    this.vel = Array.from({ length: n }, () => [0, 0]);
    this.rad = this.kinds.map((k, i) => (i === n - 1 ? STRIKER_R : COIN_R));
    this.invMass = this.kinds.map((k, i) =>
      1 / (i === n - 1 ? STRIKER_MASS : COIN_MASS));
    this.alive = this.kinds.map((k, i) => i !== n - 1);
    this.pocketed = [];
    this.events = [];
  }
  clone() {
    const w = new World();
    w.kinds = this.kinds.slice();
    w.pos = this.pos.map(p => p.slice());
    w.vel = this.vel.map(p => p.slice());
    w.rad = this.rad.slice();
    w.invMass = this.invMass.slice();
    w.alive = this.alive.slice();
    w.pocketed = this.pocketed.slice();
    w.events = [];
    return w;
  }
  addCoin(kind, x, y) {
    this.kinds.push(kind);
    this.pos.push([x, y]);
    this.vel.push([0, 0]);
    this.rad.push(COIN_R);
    this.invMass.push(1 / COIN_MASS);
    this.alive.push(true);
  }
  strikerOn() { return this.alive[this.alive.length - 1]; }
  launchStriker(x, y, ang, pow) {
    const i = this.alive.length - 1;
    this.alive[i] = true;
    this.pos[i] = [x, y];
    this.vel.forEach((v, j) => { v[0] = 0; v[1] = 0; });
    this.vel[i] = [pow * Math.cos(ang), pow * Math.sin(ang)];
    this.pocketed = [];
    this.events = [];
  }
  retractStriker() { this.alive[this.alive.length - 1] = false; }
  bodies() {
    const out = [];
    for (let i = 0; i < this.alive.length; i++) {
      if (this.alive[i]) out.push([this.kinds[i], this.pos[i][0], this.pos[i][1], this.rad[i]]);
    }
    return out;
  }
  coinsLeft(color) {
    let n = 0;
    for (let i = 0; i < this.alive.length; i++) {
      if (this.alive[i] && this.kinds[i] === color) n++;
    }
    return n;
  }
  moving() {
    for (let i = 0; i < this.alive.length; i++) {
      if (this.alive[i] && hypot(this.vel[i][0], this.vel[i][1]) > STOP_SPEED) return true;
    }
    return false;
  }
  step(dt) {
    const damp = Math.exp(-FRICTION * dt);
    for (let i = 0; i < this.vel.length; i++) {
      this.vel[i][0] *= damp; this.vel[i][1] *= damp;
      if (hypot(this.vel[i][0], this.vel[i][1]) <= STOP_SPEED) {
        this.vel[i][0] = 0; this.vel[i][1] = 0;
      }
      this.pos[i][0] += this.vel[i][0] * dt;
      this.pos[i][1] += this.vel[i][1] * dt;
    }
    for (let it = 0; it < 2; it++) this.collide();
    this.walls();
    this.pockets();
  }
  collide() {
    const n = this.alive.length;
    for (let i = 0; i < n; i++) {
      if (!this.alive[i]) continue;
      for (let j = i + 1; j < n; j++) {
        if (!this.alive[j]) continue;
        const dx = this.pos[j][0] - this.pos[i][0];
        const dy = this.pos[j][1] - this.pos[i][1];
        const minD = this.rad[i] + this.rad[j];
        const d2 = dx * dx + dy * dy;
        if (d2 >= minD * minD || d2 < 1e-12) continue;
        const d = Math.sqrt(d2);
        const nx = dx / d, ny = dy / d;
        const overlap = minD - d;
        const imI = this.invMass[i], imJ = this.invMass[j];
        const tot = imI + imJ;
        this.pos[i][0] -= nx * overlap * (imJ / tot);
        this.pos[i][1] -= ny * overlap * (imJ / tot);
        this.pos[j][0] += nx * overlap * (imI / tot);
        this.pos[j][1] += ny * overlap * (imI / tot);
        const rvn = (this.vel[j][0] - this.vel[i][0]) * nx +
                    (this.vel[j][1] - this.vel[i][1]) * ny;
        if (rvn < 0) {
          const imp = -(1 + RESTITUTION) * rvn / tot;
          this.vel[i][0] -= imp * nx * imI;
          this.vel[i][1] -= imp * ny * imI;
          this.vel[j][0] += imp * nx * imJ;
          this.vel[j][1] += imp * ny * imJ;
          const s = -rvn;
          if (s > 0.05 && this.events.length < 48) {
            this.events.push(['clack', Math.min(s / MAX_POWER, 1)]);
          }
        }
      }
    }
  }
  walls() {
    for (let i = 0; i < this.alive.length; i++) {
      if (!this.alive[i]) continue;
      const lo = WALL + this.rad[i], hi = 1 - WALL - this.rad[i];
      let bump = 0;
      let [x, y] = this.pos[i];
      let [vx, vy] = this.vel[i];
      if (x < lo) { x = lo; if (vx < 0) { bump = Math.max(bump, -vx); vx = -vx * WALL_RESTITUTION; } }
      else if (x > hi) { x = hi; if (vx > 0) { bump = Math.max(bump, vx); vx = -vx * WALL_RESTITUTION; } }
      if (y < lo) { y = lo; if (vy < 0) { bump = Math.max(bump, -vy); vy = -vy * WALL_RESTITUTION; } }
      else if (y > hi) { y = hi; if (vy > 0) { bump = Math.max(bump, vy); vy = -vy * WALL_RESTITUTION; } }
      this.pos[i] = [x, y];
      this.vel[i] = [vx, vy];
      if (bump > 0.09 && this.events.length < 48) {
        this.events.push(['wall', Math.min(bump / MAX_POWER, 1)]);
      }
    }
  }
  pockets() {
    for (let i = 0; i < this.alive.length; i++) {
      if (!this.alive[i]) continue;
      for (const [px, py] of POCKETS) {
        if (hypot(this.pos[i][0] - px, this.pos[i][1] - py) < POCKET_R * 0.95) {
          this.alive[i] = false;
          this.pocketed.push(this.kinds[i]);
          if (this.events.length < 48) this.events.push(['pocket', 1]);
          break;
        }
      }
    }
  }
}

function simulate(world, x, y, ang, pow, maxT = 5, dt = 1 / 120) {
  const w = world.clone();
  w.launchStriker(x, y, ang, pow);
  let t = 0;
  while (t < maxT) {
    w.step(dt);
    t += dt;
    if (!w.moving()) break;
  }
  return w;
}

class CarromGame {
  constructor(aiColor) {
    this.aiColor = aiColor;
    this.reset();
  }
  reset() {
    this.world = new World();
    this.turn = 'white';
    this.phase = 'place';
    this.strikerX = 0.5;
    this.points = { white: 0, black: 0 };
    this.pendingQueen = null;
    this.winner = null;
    this.banner = '';
    this.message = '';
    this.fx = [];
    this.history = [];
  }
  snapshot() {
    return JSON.stringify([this.world.pos, this.world.vel, this.world.alive,
      this.turn, this.strikerX, this.points, this.pendingQueen]);
  }
  restore(blob) {
    const [pos, vel, alive, turn, sx, points, pending] = JSON.parse(blob);
    const w = new World();
    w.kinds = this.world.kinds.slice();
    w.rad = this.world.rad.slice();
    w.invMass = this.world.invMass.slice();
    w.pos = pos; w.vel = vel; w.alive = alive;
    this.world = w;
    this.turn = turn; this.strikerX = sx;
    this.points = points; this.pendingQueen = pending;
    this.phase = 'place'; this.winner = null;
    this.banner = ''; this.message = ''; this.fx = [];
  }
  undo() {
    if (!this.history.length) return false;
    const n = this.aiColor ? 2 : 1;
    let snap = this.history.pop();
    for (let i = 0; i < n - 1 && this.history.length; i++) snap = this.history.pop();
    this.restore(snap);
    return true;
  }
  coinsLeft(c) { return this.world.coinsLeft(c); }
  shoot(ang, pow) {
    this.history.push(this.snapshot());
    if (this.history.length > 60) this.history.shift();
    this.world.launchStriker(this.strikerX, baseY(this.turn), ang, pow);
    this.phase = 'shooting';
  }
  update(dt) {
    if (this.phase !== 'shooting') return;
    this.world.step(dt);
    if (!this.world.moving()) {
      if (this.world.strikerOn()) this.world.retractStriker();
      this.resolve();
    }
  }
  freeSpot() {
    for (let ring = 1; ring < 14; ring++) {
      const steps = ring * 8;
      for (let k = 0; k < steps; k++) {
        const a = 2 * Math.PI * k / steps;
        const x = 0.5 + 0.028 * ring * Math.cos(a);
        const y = 0.5 + 0.028 * ring * Math.sin(a);
        let ok = true;
        for (const [, bx, by, br] of this.world.bodies()) {
          if (hypot(bx - x, by - y) < br + COIN_R + 0.004) { ok = false; break; }
        }
        if (ok) return [x, y];
      }
    }
    return [0.5, 0.5];
  }
  returnQueen() {
    if (this.world.bodies().some(b => b[0] === 'queen')) return;
    const [x, y] = this.freeSpot();
    this.world.addCoin('queen', x, y);
  }
  spawnCoin(color) {
    const [x, y] = this.freeSpot();
    this.world.addCoin(color, x, y);
  }
  penalty(color) {
    if (this.world.coinsLeft(color) < 9) this.spawnCoin(color);
    this.points[color] = Math.max(0, this.points[color] - 1);
  }
  resolve() {
    const pots = this.world.pocketed.slice();
    const own = this.turn, opp = other(own);
    const mine = pots.filter(p => p === own).length;
    const theirs = pots.filter(p => p === opp).length;
    const queenOut = pots.includes('queen');
    const foul = pots.includes('striker');
    const msg = [];
    this.fx = [];
    let extra = false;

    if (this.pendingQueen === own && !queenOut) {
      if (mine > 0 && !foul) {
        this.points[own] += 3;
        msg.push('Queen covered (+3)');
        this.fx.push('queen');
      } else {
        this.returnQueen();
        msg.push('Queen uncovered - returned to centre');
      }
      this.pendingQueen = null;
    }
    if (mine) {
      this.points[own] += mine;
      extra = true;
      msg.push(mine > 1 ? `+${mine}` : '+1');
    }
    if (theirs) {
      this.points[opp] += theirs;
      msg.push(`${theirs} opponent coin${theirs > 1 ? 's' : ''}`);
    }
    if (queenOut) {
      if (foul) { this.returnQueen(); msg.push('Queen returned'); }
      else if (this.pendingQueen === null) {
        this.pendingQueen = own;
        extra = true;
        msg.push('Queen down - cover it!');
        this.fx.push('queen');
      } else { this.returnQueen(); msg.push('Queen returned'); }
    }
    if (foul) {
      msg.push('FOUL - striker pocketed');
      this.penalty(own);
      this.fx.push('foul');
      if (this.pendingQueen === own) { this.returnQueen(); this.pendingQueen = null; }
      this.turn = opp;
    } else if (this.pendingQueen === own) {
      extra = true;
    }
    if (!foul && !extra) this.turn = opp;

    for (const col of ['white', 'black']) {
      if (this.winner === null && this.world.coinsLeft(col) === 0) this.winner = col;
    }
    if (this.winner !== null) {
      if (this.pendingQueen !== null) { this.returnQueen(); this.pendingQueen = null; }
      this.banner = `${this.winner[0].toUpperCase()}${this.winner.slice(1)} wins the board!`;
      this.fx.push(this.winner === this.aiColor ? 'lose' : 'win');
      this.phase = 'over';
    } else {
      this.phase = 'place';
    }
    if (pots.length) this.fx.unshift('pocket');
    this.message = msg.join('   ');
  }
  bestShot(samples = 30) {
    const color = this.turn, opp = other(color);
    const [lo, hi] = strikerRange();
    const by = baseY(color);
    const sign = color === 'white' ? -1 : 1;
    const targets = this.world.bodies().filter(b => b[0] === color).map(b => [b[1], b[2]]);
    if (this.world.bodies().some(b => b[0] === 'queen')) {
      for (const b of this.world.bodies()) {
        if (b[0] === 'queen') targets.push([b[1], b[2]]);
      }
    }
    const cands = [];
    for (const [tx, ty] of targets) {
      let bestP = POCKETS[0], bd = Infinity;
      for (const p of POCKETS) {
        const d = hypot(p[0] - tx, p[1] - ty);
        if (d < bd) { bd = d; bestP = p; }
      }
      const ux = (bestP[0] - tx) / Math.max(bd, 1e-6);
      const uy = (bestP[1] - ty) / Math.max(bd, 1e-6);
      const gx = tx - ux * (STRIKER_R + COIN_R);
      const gy = ty - uy * (STRIKER_R + COIN_R);
      for (const sx of [this.strikerX, 0.5]) {
        const vx = gx - sx, vy = gy - by;
        if (vy * sign < 0.03 || Math.abs(vx) + Math.abs(vy) < 1e-4) continue;
        const ang = Math.atan2(vy, vx);
        for (const pw of [1.5, 2.2]) cands.push([sx, ang, pw]);
      }
    }
    for (let i = 0; i < samples / 3; i++) {
      cands.push([lo + Math.random() * (hi - lo), Math.random() * 2 * Math.PI,
                  0.7 + Math.random() * 1.7]);
    }
    let best = null;
    for (const [sx, ang, pw] of cands) {
      const w = simulate(this.world, sx, by, ang, pw);
      let score = 12 * w.pocketed.filter(p => p === color).length
        + (w.pocketed.includes('queen') ? 6 : 0)
        - 8 * w.pocketed.filter(p => p === opp).length
        - (w.pocketed.includes('striker') ? 9 : 0)
        + Math.random() * 0.01;
      if (best === null || score > best[0]) best = [score, sx, ang, pw];
    }
    if (best === null) return [this.strikerX, -sign * Math.PI / 2, 1.8];
    return [best[1], best[2], best[3]];
  }
}

class SFX {
  constructor() { this.on = true; this.ctx = null; }
  ensure() {
    if (!this.ctx) {
      try { this.ctx = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) {}
    }
    if (this.ctx && this.ctx.state === 'suspended') this.ctx.resume();
    return this.ctx;
  }
  tone(freq, dur, vol, delay = 0) {
    const c = this.ensure();
    if (!c || !this.on) return;
    const t0 = c.currentTime + delay;
    const o = c.createOscillator();
    o.type = 'sine';
    o.frequency.value = freq;
    const g = c.createGain();
    g.gain.setValueAtTime(Math.max(0.001, vol), t0);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(g); g.connect(c.destination);
    o.start(t0); o.stop(t0 + dur + 0.02);
  }
  place() { this.tone(520, 0.06, 0.22); }
  move() { this.tone(340, 0.06, 0.18); }
  shoot(s) { const v = 0.15 + 0.25 * s; this.tone(240, 0.04, v); this.tone(120, 0.09, v, 0.03); }
  clack(s) { this.tone(850 + 450 * Math.min(s, 1), 0.035, 0.1 + 0.3 * Math.min(s, 1)); }
  wall(s) { this.tone(150, 0.06, 0.08 + 0.25 * Math.min(s, 1)); }
  pocket() { this.tone(420, 0.05, 0.25); this.tone(180, 0.12, 0.3, 0.05); }
  queen() { this.tone(880, 0.09, 0.22); this.tone(1174.66, 0.16, 0.25, 0.09); }
  foul() { this.tone(95, 0.22, 0.28); this.tone(190, 0.22, 0.14); }
  win() { [523.25, 659.25, 783.99, 1046.5, 1318.5].forEach((f, i) => this.tone(f, 0.18, 0.22, i * 0.12)); }
  lose() { [392, 329.63, 261.63].forEach((f, i) => this.tone(f, 0.22, 0.22, i * 0.14)); }
  reset() { [440, 660, 880].forEach((f, i) => this.tone(f, 0.1, 0.2, i * 0.1)); }
  undo() { this.tone(520, 0.07, 0.2); this.tone(340, 0.12, 0.22, 0.11); }
}

const COL = {
  white: '#f8ecd6', black: '#302a26', queen: '#c63030', striker: '#f5fafa',
};
const RIM = {
  white: '#beaa96', black: '#120e0c', queen: '#8c1818', striker: '#3c96c8',
};
const HILITE = {
  white: '#fffaf0', black: '#5f6468', queen: '#e07878', striker: '#ffffff',
};
const WOOD = '#d29856', GRAIN = '#c08a4a', FRAMEC = '#4e3c1e',
  LINEC = '#5a2828', REDC = '#c83c3c', POCKETC = '#100e0e';

const canvas = document.getElementById('stage');
const ctx = canvas.getContext('2d');
const statusEl = document.getElementById('status');
let VW = 1, VH = 1, DPR = 1;
let boardCv = null, boardRect = { ox: 0, oy: 0, size: 1 };

function fitCanvas() {
  VW = window.innerWidth; VH = window.innerHeight;
  DPR = window.devicePixelRatio || 1;
  canvas.width = Math.round(VW * DPR);
  canvas.height = Math.round(VH * DPR);
  const size = Math.floor(Math.min(VW, VH) * 0.94);
  boardRect.size = size;
  boardRect.ox = Math.round((VW - size) / 2);
  boardRect.oy = Math.round((VH - size) / 2);
  buildBoard(size);
}
window.addEventListener('resize', fitCanvas);

function buildBoard(size) {
  boardCv = document.createElement('canvas');
  boardCv.width = Math.max(1, Math.round(size * DPR));
  boardCv.height = boardCv.width;
  const g = boardCv.getContext('2d');
  const s = size;
  const px = v => Math.max(1, Math.round(v * s));
  g.scale(DPR, DPR);
  g.fillStyle = WOOD;
  g.fillRect(0, 0, s, s);
  g.strokeStyle = GRAIN;
  g.lineWidth = 1;
  const m = px(WALL);
  for (let y = m; y < s - m; y += 9) {
    g.beginPath(); g.moveTo(m, y); g.lineTo(s - m, y); g.stroke();
  }
  g.strokeStyle = LINEC;
  g.lineWidth = px(0.006);
  g.strokeRect(m, m, s - 2 * m, s - 2 * m);
  const tb = px(0.022);
  g.strokeStyle = FRAMEC;
  g.lineWidth = tb;
  g.strokeRect(tb / 2, tb / 2, s - tb, s - tb);
  g.lineWidth = px(0.004);
  g.strokeRect(px(WALL * 0.55), px(WALL * 0.55),
               s - 2 * px(WALL * 0.55), s - 2 * px(WALL * 0.55));
  for (const [bx, by] of POCKETS) {
    const cx = bx * s, cy = by * s, r = px(POCKET_R);
    g.fillStyle = POCKETC;
    g.beginPath(); g.arc(cx, cy, r, 0, Math.PI * 2); g.fill();
    g.strokeStyle = FRAMEC; g.lineWidth = px(0.007);
    g.beginPath(); g.arc(cx, cy, r, 0, Math.PI * 2); g.stroke();
  }
  const cc = s / 2;
  g.strokeStyle = LINEC; g.lineWidth = px(0.003);
  for (const rr of [0.115, 0.075]) {
    g.beginPath(); g.arc(cc, cc, px(rr), 0, Math.PI * 2); g.stroke();
  }
  g.strokeStyle = REDC;
  g.beginPath(); g.arc(cc, cc, px(0.05), 0, Math.PI * 2); g.stroke();
  g.fillStyle = REDC;
  g.beginPath(); g.arc(cc, cc, px(0.012), 0, Math.PI * 2); g.fill();
  for (const colour of ['white', 'black']) {
    const cy = baseY(colour) * s;
    const x0 = (WALL + ARROW_INSET) * s, x1 = (1 - WALL - ARROW_INSET) * s;
    g.strokeStyle = LINEC; g.lineWidth = px(0.003);
    for (const dy of [-0.02, 0.02]) {
      g.beginPath(); g.moveTo(x0, cy + dy * s); g.lineTo(x1, cy + dy * s); g.stroke();
    }
    g.strokeStyle = REDC; g.lineWidth = px(0.004);
    for (const xx of [x0, x1]) {
      g.beginPath(); g.arc(xx, cy, px(BASE_CIRCLE_R), 0, Math.PI * 2); g.stroke();
    }
  }
}

function toBoard(pt) {
  return [(pt[0] - boardRect.ox) / boardRect.size,
          (pt[1] - boardRect.oy) / boardRect.size];
}
function toScreen(bx, by) {
  return [boardRect.ox + bx * boardRect.size,
          boardRect.oy + by * boardRect.size];
}

function disc(c, kind, x, y, rad) {
  const [sx, sy] = toScreen(x, y);
  const r = Math.max(5, rad * boardRect.size);
  c.beginPath(); c.arc(sx, sy, r, 0, Math.PI * 2);
  c.fillStyle = COL[kind]; c.fill();
  c.lineWidth = Math.max(1, r / 7);
  c.strokeStyle = RIM[kind]; c.stroke();
  c.beginPath(); c.arc(sx - r / 3, sy - r / 3, Math.max(2, r / 4), 0, Math.PI * 2);
  c.fillStyle = HILITE[kind]; c.fill();
}

function aimGuide(c, x, y, ang, t) {
  t = Math.min(t, 1);
  const ux = Math.cos(ang), uy = Math.sin(ang);
  const sx = x + ux * (STRIKER_R + 0.01), sy = y + uy * (STRIKER_R + 0.01);
  const total = 0.14 + 0.46 * t;
  const col = `rgb(80,${Math.round(220 - 140 * t)},${Math.round(80 + 140 * t)})`;
  c.strokeStyle = col;
  c.lineWidth = Math.max(2, 0.007 * boardRect.size);
  c.setLineDash([10, 9]);
  c.beginPath();
  c.moveTo(...toScreen(sx, sy));
  c.lineTo(...toScreen(sx + ux * total, sy + uy * total));
  c.stroke();
  c.setLineDash([]);
  const tip = toScreen(sx + ux * total, sy + uy * total);
  const b1 = toScreen(sx + ux * (total - 0.035) - uy * 0.02,
                      sy + uy * (total - 0.035) + ux * 0.02);
  const b2 = toScreen(sx + ux * (total - 0.035) + uy * 0.02,
                      sy + uy * (total - 0.035) - ux * 0.02);
  c.beginPath();
  c.moveTo(...tip); c.lineTo(...b1); c.lineTo(...b2); c.closePath();
  c.fillStyle = col; c.fill();
  const ccen = toScreen(x, y);
  c.beginPath();
  c.arc(ccen[0], ccen[1], STRIKER_R * 1.9 * boardRect.size, -Math.PI / 2,
        -Math.PI / 2 + Math.PI * 2 * t);
  c.lineWidth = Math.max(2, 0.01 * boardRect.size);
  c.stroke();
}

function render(game, ui) {
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  ctx.clearRect(0, 0, VW, VH);
  if (video.readyState >= 2) {
    ctx.save();
    ctx.translate(VW, 0);
    ctx.scale(-1, 1);
    ctx.drawImage(video, 0, 0, VW, VH);
    ctx.restore();
  } else {
    ctx.fillStyle = '#101418';
    ctx.fillRect(0, 0, VW, VH);
  }
  if (boardCv) {
    ctx.globalAlpha = 0.58;
    ctx.drawImage(boardCv, boardRect.ox, boardRect.oy,
                  boardRect.size, boardRect.size);
    ctx.globalAlpha = 1;
  }
  for (const [kind, x, y, rad] of game.world.bodies()) disc(ctx, kind, x, y, rad);
  if ((game.phase === 'place' || game.phase === 'aim') && game.winner === null) {
    const gx = game.strikerX, gy = baseY(game.turn);
    disc(ctx, 'striker', gx, gy, STRIKER_R);
    if (ui.anchor && hypot(ui.pull[0], ui.pull[1]) > 0.02) {
      const ang = Math.atan2(ui.pull[1], ui.pull[0]);
      aimGuide(ctx, gx, gy, ang, MAX_POWER * hypot(ui.pull[0], ui.pull[1]) / AIM_PULL);
    }
  }
  if (ui.point) {
    ctx.beginPath();
    ctx.arc(ui.point[0], ui.point[1], ui.held ? 15 : 10, 0, Math.PI * 2);
    ctx.lineWidth = 2;
    ctx.strokeStyle = ui.held ? '#fadc46' : '#5ac85a';
    ctx.stroke();
  }
}

const sfx = new SFX();
let game = new CarromGame('black');

let pinch = 'free', point = null, rawPoint = null, anchor = null;
let pull = [0, 0], dragging = false;
let aiTimer = null, aiShot = null, gate = 0;
let ptrDown = false, ptrAt = null;

const video = document.getElementById('cam');
let landmarker = null, lastVideoTime = -1, lastResult = null;

function analyze(lm) {
  const pt = i => [(1 - lm[i].x) * VW, lm[i].y * VH];
  const t = pt(4), idx = pt(8), w0 = pt(0), w9 = pt(9);
  const pinchDist = hypot(t[0] - idx[0], t[1] - idx[1]);
  const handSize = hypot(w0[0] - w9[0], w0[1] - w9[1]);
  return { ratio: pinchDist / Math.max(handSize, 1e-6),
           point: [(t[0] + idx[0]) / 2, (t[1] + idx[1]) / 2] };
}

function gatherActs() {
  const acts = [];
  if (lastResult) {
    for (const lm of lastResult.landmarks) {
      const a = analyze(lm);
      if (a.ratio < PINCH_ENTER) acts.push(a.point);
    }
  }
  if (ptrDown && ptrAt) acts.push(ptrAt);
  return acts;
}

function press(pt) {
  const [bx, by] = toBoard(pt);
  if (game.phase === 'place') {
    const sy = baseY(game.turn);
    if (bx >= 0 && bx <= 1 && Math.abs(by - sy) < 0.12) {
      dragging = true;
      sfx.place();
    }
  } else if (game.phase === 'aim') {
    anchor = [bx, by];
    pull = [0, 0];
  }
}

function dragMove(pt) {
  const [bx, by] = toBoard(pt);
  if (game.phase === 'place' && dragging) {
    const [lo, hi] = strikerRange();
    game.strikerX = Math.min(Math.max(bx, lo), hi);
  } else if (game.phase === 'aim' && anchor) {
    pull = [anchor[0] - bx, anchor[1] - by];
  }
}

function release() {
  if (game.phase === 'place' && dragging) {
    dragging = false;
    game.phase = 'aim';
    sfx.move();
  } else if (game.phase === 'aim' && anchor) {
    const pl = hypot(pull[0], pull[1]);
    if (pl > 0.05) {
      const power = Math.min(MAX_POWER, Math.max(MIN_POWER, MAX_POWER * pl / AIM_PULL));
      const ang = Math.atan2(pull[1], pull[0]);
      sfx.shoot(power / MAX_POWER);
      game.shoot(ang, power);
    } else {
      sfx.move();
    }
  }
  anchor = null;
  pull = [0, 0];
}

function maybeAi(now, dt) {
  if (aiTimer === null) {
    aiTimer = now + 700;
    game.message = 'AI is thinking...';
    return;
  }
  if (aiShot === null) {
    if (now < aiTimer) return;
    const [sx, ang, pw] = game.bestShot();
    aiShot = [ang, pw];
    game.strikerX = sx;
    aiTimer = now + 900;
    game.message = 'AI aims...';
    return;
  }
  if (now < aiTimer) return;
  const [ang, pw] = aiShot;
  aiShot = null;
  aiTimer = null;
  sfx.shoot(pw / MAX_POWER);
  game.shoot(ang, pw);
}

function drainEvents(dt) {
  gate -= dt;
  for (const [kind, s] of game.world.events.splice(0)) {
    if (gate > 0) break;
    if (kind === 'clack') { sfx.clack(s); gate = 0.045; }
    else if (kind === 'wall') { sfx.wall(s); gate = 0.06; }
  }
  for (const cue of game.fx.splice(0)) {
    if (cue === 'pocket') sfx.pocket();
    else if (cue === 'queen') sfx.queen();
    else if (cue === 'foul') sfx.foul();
    else if (cue === 'win') sfx.win();
    else if (cue === 'lose') sfx.lose();
  }
}

function statusLines(fps) {
  const g = game;
  if (g.winner !== null) {
    return [g.banner,
      `Final   White ${g.points.white} : ${g.points.black} Black`,
      'Press Reset for a new rack'];
  }
  const lines = [`${g.turn[0].toUpperCase()}${g.turn.slice(1)} to strike`];
  lines.push(`Score  White ${g.points.white} : Black ${g.points.black}   Left  ` +
    `W ${g.coinsLeft('white')}  B ${g.coinsLeft('black')}  Q ${g.coinsLeft('queen')}`);
  if (g.phase === 'place') lines.push('Pinch near your baseline + drag sideways to place');
  else if (g.phase === 'aim') lines.push('Pinch anywhere + pull back + release to flick');
  else lines.push('Coins in motion...');
  if (g.pendingQueen !== null) lines.push(`${g.pendingQueen} must cover the queen!`);
  if (g.message) lines.push(g.message);
  if (g.aiColor) lines.push(`vs AI (${g.aiColor})   FPS ${fps.toFixed(0)}`);
  else lines.push(`FPS ${fps.toFixed(0)}`);
  return lines;
}

let lastTs = performance.now(), fpsT = lastTs, frames = 0, fps = 0;

function loop(ts) {
  const dt = Math.min(0.05, (ts - lastTs) / 1000);
  lastTs = ts;
  frames++;
  if (ts - fpsT >= 1000) { fps = frames * 1000 / (ts - fpsT); frames = 0; fpsT = ts; }

  if (landmarker && video.readyState >= 2 && video.currentTime !== lastVideoTime) {
    lastVideoTime = video.currentTime;
    try { lastResult = landmarker.detectForVideo(video, ts); } catch (e) { lastResult = null; }
  }

  const g = game;
  if (g.phase === 'shooting') {
    g.update(dt);
    drainEvents(dt);
  } else if (g.winner === null) {
    // nothing
  }

  if (g.phase !== 'shooting' && g.winner === null) {
    if (g.aiColor === g.turn) {
      maybeAi(ts, dt);
    } else {
      const acts = gatherActs();
      if (acts.length) {
        if (rawPoint) {
          acts.sort((a, b) => hypot(a[0] - rawPoint[0], a[1] - rawPoint[1])
                           - hypot(b[0] - rawPoint[0], b[1] - rawPoint[1]));
        }
        rawPoint = acts[0];
        point = point ? [0.6 * point[0] + 0.4 * rawPoint[0],
                         0.6 * point[1] + 0.4 * rawPoint[1]] : rawPoint.slice();
        if (pinch === 'free') { pinch = 'held'; press(point); }
        else dragMove(point);
      } else {
        rawPoint = null;
        point = null;
        if (pinch === 'held') { pinch = 'free'; release(); }
      }
    }
  }

  render(g, { point, held: pinch === 'held', anchor, pull });
  statusEl.textContent = statusLines(fps).join('\n');
  requestAnimationFrame(loop);
}

canvas.addEventListener('pointerdown', e => {
  sfx.ensure();
  ptrDown = true;
  ptrAt = [e.clientX, e.clientY];
});
canvas.addEventListener('pointermove', e => { if (ptrDown) ptrAt = [e.clientX, e.clientY]; });
window.addEventListener('pointerup', () => { ptrDown = false; });
window.addEventListener('pointercancel', () => { ptrDown = false; });

document.getElementById('btn-reset').addEventListener('click', () => {
  game.reset(); sfx.reset(); aiTimer = null; aiShot = null;
});
document.getElementById('btn-undo').addEventListener('click', () => {
  if (game.undo()) sfx.undo(); else sfx.foul();
  aiTimer = null; aiShot = null;
});
const sndBtn = document.getElementById('btn-sound');
sndBtn.addEventListener('click', () => {
  sfx.on = !sfx.on;
  sndBtn.textContent = `Sound: ${sfx.on ? 'on' : 'off'}`;
  if (sfx.on) sfx.move();
});
const aiBtn = document.getElementById('btn-ai');
aiBtn.addEventListener('click', () => {
  const order = ['black', 'off', 'white'];
  const cur = order.indexOf(game.aiColor || 'off');
  const nxt = order[(cur + 1) % order.length];
  game.aiColor = nxt === 'off' ? null : nxt;
  aiBtn.textContent = `AI: ${nxt}`;
  aiTimer = null; aiShot = null;
});

async function init() {
  fitCanvas();
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false });
    video.srcObject = stream;
    await video.play();
  } catch (e) {
    statusEl.textContent = 'Camera unavailable - you can still play with mouse/touch.';
  }
  try {
    const files = await FilesetResolver.forVisionTasks(WASM_PATH);
    try {
      landmarker = await HandLandmarker.createFromOptions(files, {
        baseOptions: { modelAssetPath: MODEL_URL, delegate: 'GPU' },
        runningMode: 'VIDEO', numHands: 2,
        minHandDetectionConfidence: 0.5,
        minTrackingConfidence: 0.5,
        minHandPresenceConfidence: 0.5 });
    } catch (e) {
      landmarker = await HandLandmarker.createFromOptions(files, {
        baseOptions: { modelAssetPath: MODEL_URL, delegate: 'CPU' },
        runningMode: 'VIDEO', numHands: 2 });
    }
  } catch (e) {
    statusEl.textContent = 'Could not load hand tracking - playing without gestures.';
  }
  requestAnimationFrame(loop);
}

init();

