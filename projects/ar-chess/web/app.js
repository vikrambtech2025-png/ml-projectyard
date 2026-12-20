import { FilesetResolver, HandLandmarker } from "./vendor/vision_bundle.mjs";

const PINCH_ENTER = 0.42;
const VISION_URL = "./vendor/wasm";
const MODEL_URL = "models/hand_landmarker.task";

const canvas = document.getElementById("view");
const ctx = canvas.getContext("2d");
const panel = document.getElementById("panel");
const overlay = document.getElementById("start-overlay");

const C = {
  light: "rgb(205,220,235)",
  dark: "rgb(70,105,150)",
  border: "rgb(40,50,70)",
  wFill: "rgb(244,245,247)",
  wEdge: "rgb(85,88,95)",
  bFill: "rgb(58,58,63)",
  bEdge: "rgb(165,166,172)",
  gold: "rgb(255,190,0)",
  red: "rgb(210,45,0)",
  green: "rgb(95,215,70)",
  yellow: "rgb(230,210,30)",
  label: "rgb(40,48,62)"
};

class SoundFX {
  constructor() {
    this.ctx = null;
    this.enabled = true;
  }
  ensure() {
    if (!this.ctx) this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (this.ctx.state === "suspended") this.ctx.resume();
    return this.ctx;
  }
  note(f, d, v, t) {
    const ctx = this.ctx;
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.frequency.value = f;
    osc.type = "sine";
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(Math.max(v, 0.0001), t + 0.012);
    g.gain.exponentialRampToValueAtTime(0.0001, t + d);
    osc.connect(g).connect(ctx.destination);
    osc.start(t);
    osc.stop(t + d + 0.05);
  }
  play(seq) {
    if (!this.enabled) return;
    const ctx = this.ensure();
    let t = ctx.currentTime + 0.01;
    for (const s of seq) {
      if (s.f > 0) this.note(s.f, s.d, s.v, t);
      t += s.d;
    }
  }
  grab()    { this.play([{f:560,d:0.05,v:0.45},{f:190,d:0.09,v:0.6}]); }
  drop()    { this.play([{f:150,d:0.10,v:0.6}]); }
  capture() { this.play([{f:820,d:0.04,v:0.4},{f:240,d:0.07,v:0.55},{f:140,d:0.12,v:0.6}]); }
  check()   { this.play([{f:740,d:0.09,v:0.45},{f:0,d:0.06,v:0},{f:988,d:0.14,v:0.5}]); }
  checkmate(){this.play([{f:523.25,d:0.15,v:0.5},{f:659.25,d:0.15,v:0.5},{f:783.99,d:0.15,v:0.5},{f:1046.5,d:0.4,v:0.5}]); }
  win()     { this.play([{f:523.25,d:0.12,v:0.5},{f:659.25,d:0.12,v:0.5},{f:783.99,d:0.12,v:0.5},{f:1046.5,d:0.18,v:0.5},{f:1318.5,d:0.45,v:0.5}]); }
  lose()    { this.play([{f:392,d:0.14,v:0.5},{f:329.63,d:0.14,v:0.5},{f:261.63,d:0.3,v:0.5}]); }
  reset()   { this.play([{f:440,d:0.06,v:0.4},{f:0,d:0.04,v:0},{f:660,d:0.07,v:0.4},{f:0,d:0.04,v:0},{f:880,d:0.10,v:0.45}]); }
  undo()    { this.play([{f:520,d:0.07,v:0.4},{f:0,d:0.04,v:0},{f:340,d:0.12,v:0.45}]); }
  quit()    { this.play([{f:392,d:0.12,v:0.4},{f:311,d:0.12,v:0.4},{f:233,d:0.28,v:0.45}]); }
  illegal() {
    if (!this.enabled) return;
    const ctx = this.ensure();
    const t0 = ctx.currentTime + 0.01, dur = 0.22;
    const parts = [[95, 1.0], [190, 0.5], [285, 0.3]];
    for (const [f, amp] of parts) {
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.frequency.value = f;
      g.gain.setValueAtTime(0.0001, t0);
      g.gain.exponentialRampToValueAtTime(0.5 * amp, t0 + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      osc.connect(g).connect(ctx.destination);
      osc.start(t0);
      osc.stop(t0 + dur + 0.05);
    }
  }
}

const sounds = new SoundFX();
let chess = new Chess();
let aiColor = null;
let pinch = "free";
let grab = null;
let lastPt = null;
let smoothPt = null;
let aiTimer = null;
let fps = 0, frames = 0, fpsT = performance.now();
let running = false;
let video = null;
let handLandmarker = null;
let cssW = 0, cssH = 0;
const board = { x: 0, y: 0, size: 0, cell: 0 };
const FILES = "abcdefgh";

// ---------------------------------------------------------------------
// chess AI (port of archess/game.py negamax)
// ---------------------------------------------------------------------
const VAL = { p: 1, n: 3, b: 3.2, r: 5, q: 9, k: 0 };

function evalSide(chess, side) {
  if (chess.in_checkmate()) return -100000;
  if (chess.game_over()) return 0;
  let score = 0;
  const b = chess.board();
  for (let r = 0; r < 8; r++) {
    for (let f = 0; f < 8; f++) {
      const c = b[r][f];
      if (c) score += (c.color === side ? 1 : -1) * VAL[c.type];
    }
  }
  return score;
}

function negamax(chess, depth, alpha, beta) {
  if (depth === 0 || chess.game_over()) return evalSide(chess, chess.turn());
  let best = -1e9;
  const moves = chess.moves({ verbose: true });
  for (const m of moves) {
    chess.move({ from: m.from, to: m.to, promotion: m.promotion });
    const v = -negamax(chess, depth - 1, -beta, -alpha);
    chess.undo();
    if (v > best) best = v;
    if (best > alpha) alpha = best;
    if (alpha >= beta) break;
  }
  return best;
}

function bestMove(chess, depth) {
  const moves = chess.moves({ verbose: true });
  if (!moves.length) return null;
  let best = null, bestList = [];
  for (const m of moves) {
    chess.move({ from: m.from, to: m.to, promotion: m.promotion });
    const v = -negamax(chess, depth - 1, -1e9, 1e9);
    chess.undo();
    if (best === null || v > best) { best = v; bestList = [m]; }
    else if (v === best) bestList.push(m);
  }
  return bestList[Math.floor(Math.random() * bestList.length)];
}

// ---------------------------------------------------------------------
// move helpers
// ---------------------------------------------------------------------
function tryMove(from, to) {
  const pc = chess.get(from);
  const rank = to.charCodeAt(1) - 48;
  if (pc && pc.type === "p" && (rank === 8 || rank === 1)) {
    if (chess.move({ from: from, to: to, promotion: "q" })) return true;
  }
  return !!chess.move({ from: from, to: to });
}

function afterMove() {
  if (chess.in_checkmate()) {
    if (aiColor !== null) {
      const player = aiColor === "b" ? "w" : "b";
      if (chess.turn() !== player) sounds.win(); else sounds.lose();
    } else {
      sounds.checkmate();
    }
  } else if (chess.in_check()) {
    sounds.check();
  }
}

function maybeAi() {
  if (aiColor === null || chess.turn() !== aiColor || chess.game_over()) return;
  if (aiTimer === null) {
    aiTimer = performance.now() + 700;
    return;
  }
  if (performance.now() < aiTimer) return;
  aiTimer = null;
  const mv = bestMove(chess, 2);
  if (mv) {
    chess.move({ from: mv.from, to: mv.to, promotion: mv.promotion });
    if (mv.captured) sounds.capture(); else sounds.drop();
    afterMove();
  }
}

// ---------------------------------------------------------------------
// gesture state machine (port of archess/game.py)
// ---------------------------------------------------------------------
function analyze(pts) {
  const p = i => [pts[i].x * cssW, pts[i].y * cssH];
  const t = p(4), idx = p(8), w0 = p(0), w9 = p(9);
  const pinch = Math.hypot(t[0] - idx[0], t[1] - idx[1]);
  const hand = Math.hypot(w0[0] - w9[0], w0[1] - w9[1]) || 1e-6;
  return { ratio: pinch / hand, point: [(t[0] + idx[0]) / 2, (t[1] + idx[1]) / 2], size: hand };
}

function liftFromSize(size) {
  const ref = 0.16 * Math.min(cssW, cssH);
  return Math.min(0.5, Math.max(0.08, 0.16 * (size / Math.max(ref, 1e-6))));
}

function nameAt(px, py) {
  const f = Math.floor((px - board.x) / board.cell);
  const r = Math.floor((py - board.y) / board.cell);
  if (f < 0 || f > 7 || r < 0 || r > 7) return null;
  return FILES[f] + (8 - r);
}

function update(hands) {
  if (aiColor !== null && chess.turn() === aiColor) {
    maybeAi();
    return;
  }
  if (chess.game_over()) return;

  const acts = [];
  for (const pts of hands) {
    const a = analyze(pts);
    if (a.ratio < PINCH_ENTER) acts.push(a);
  }

  if (acts.length) {
    if (pinch === "held" && lastPt !== null) {
      acts.sort((a, b) =>
        Math.hypot(a.point[0] - lastPt[0], a.point[1] - lastPt[1]) -
        Math.hypot(b.point[0] - lastPt[0], b.point[1] - lastPt[1]));
    }
    const a = acts[0];
    lastPt = a.point;
    if (smoothPt === null) smoothPt = a.point.slice();
    else {
      smoothPt[0] = 0.6 * smoothPt[0] + 0.4 * a.point[0];
      smoothPt[1] = 0.6 * smoothPt[1] + 0.4 * a.point[1];
    }
    if (pinch === "free") {
      tryGrab(a);
      pinch = "held";
    }
    if (grab) {
      grab.lift = liftFromSize(a.size);
      grab.hover = nameAt(smoothPt[0], smoothPt[1]);
    }
  } else {
    lastPt = null;
    smoothPt = null;
    if (pinch === "held") dropPiece();
    pinch = "free";
  }
}

function tryGrab(a) {
  const name = nameAt(a.point[0], a.point[1]);
  if (!name) return;
  const pc = chess.get(name);
  if (!pc || pc.color !== chess.turn()) return;
  grab = { from: name, symbol: pc.type, hover: name, lift: liftFromSize(a.size) };
  sounds.grab();
}

function dropPiece() {
  const g = grab;
  grab = null;
  if (!g) return;
  const to = g.hover;
  if (!to || to === g.from) return;
  if (tryMove(g.from, to)) {
    const mv = chess.history({ verbose: true });
    const last = mv.length ? mv[mv.length - 1] : null;
    if (last && last.captured) sounds.capture(); else sounds.drop();
    afterMove();
  } else {
    sounds.illegal();
  }
}

// ---------------------------------------------------------------------
// rendering
// ---------------------------------------------------------------------
const piecePaths = {};
function buildPaths() {
  for (const sym in window.PIECES) {
    const c = window.PIECES[sym].contour;
    const p = new Path2D();
    p.moveTo(c[0][0], c[0][1]);
    for (let i = 1; i < c.length; i++) p.lineTo(c[i][0], c[i][1]);
    p.closePath();
    piecePaths[sym] = p;
  }
}
buildPaths();

function drawPiece(sym, color, baseX, baseY, pxHeight) {
  const prof = window.PIECES[sym];
  const s = pxHeight / prof.height;
  ctx.save();
  ctx.translate(baseX, baseY);
  ctx.scale(s, -s);
  ctx.fillStyle = color === "w" ? C.wFill : C.bFill;
  ctx.strokeStyle = color === "w" ? C.wEdge : C.bEdge;
  ctx.lineWidth = 2.2 / s;
  ctx.lineJoin = "round";
  ctx.fill(piecePaths[sym]);
  ctx.stroke(piecePaths[sym]);
  for (const sh of prof.shapes) {
    if (sh.kind === "circle") {
      ctx.beginPath();
      ctx.arc(sh.c[0], sh.c[1], sh.r, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    } else {
      const x = Math.min(sh.a[0], sh.b[0]), y = Math.min(sh.a[1], sh.b[1]);
      const w = Math.abs(sh.b[0] - sh.a[0]), h = Math.abs(sh.b[1] - sh.a[1]);
      ctx.fillRect(x, y, w, h);
      ctx.strokeRect(x, y, w, h);
    }
  }
  ctx.restore();
}

function nameToCell(name) {
  const f = name.charCodeAt(0) - 97;
  const rank = Number(name[1]);
  const r = 8 - rank;
  if (f < 0 || f > 7 || r < 0 || r > 7) return null;
  return [f, r];
}

function fillCell(f, r, color, alpha) {
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.fillStyle = color;
  ctx.fillRect(board.x + f * board.cell, board.y + r * board.cell, board.cell, board.cell);
  ctx.restore();
}

function findKing(color) {
  const b = chess.board();
  for (let r = 0; r < 8; r++) for (let f = 0; f < 8; f++) {
    const c = b[r][f];
    if (c && c.type === "k" && c.color === color) return FILES[f] + (8 - r);
  }
  return null;
}

function drawVideo() {
  if (!video || !video.readyState || !video.videoWidth) return;
  const vw = video.videoWidth, vh = video.videoHeight;
  const s = Math.max(cssW / vw, cssH / vh);
  const dw = vw * s, dh = vh * s;
  ctx.save();
  ctx.translate(cssW, 0);
  ctx.scale(-1, 1);
  ctx.drawImage(video, (cssW - dw) / 2, (cssH - dh) / 2, dw, dh);
  ctx.restore();
}

function drawBoard() {
  const { x, y, cell } = board;
  ctx.save();
  ctx.globalAlpha = 0.86;
  for (let r = 0; r < 8; r++) {
    for (let f = 0; f < 8; f++) {
      ctx.fillStyle = (f + r) % 2 ? C.light : C.dark;
      ctx.fillRect(x + f * cell, y + r * cell, cell, cell);
    }
  }
  ctx.globalAlpha = 1;
  ctx.strokeStyle = C.border;
  ctx.lineWidth = 5;
  ctx.strokeRect(x, y, board.size, board.size);

  const hist = chess.history({ verbose: true });
  if (hist.length) {
    const lm = hist[hist.length - 1];
    const fs = nameToCell(lm.from), ts = nameToCell(lm.to);
    if (fs) fillCell(fs[0], fs[1], C.yellow, 0.45);
    if (ts) fillCell(ts[0], ts[1], C.yellow, 0.45);
  }
  if (chess.in_check()) {
    const k = findKing(chess.turn());
    if (k) {
      const c = nameToCell(k);
      if (c) fillCell(c[0], c[1], C.red, 0.6);
    }
  }
  ctx.restore();

  if (grab) {
    const targets = chess.moves({ square: grab.from, verbose: true });
    for (const m of targets) {
      const c = nameToCell(m.to);
      if (!c) continue;
      const cx = x + c[0] * cell + cell / 2, cy = y + c[1] * cell + cell / 2;
      if (chess.get(m.to)) {
        ctx.strokeStyle = C.green;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(cx, cy, cell * 0.22, 0, Math.PI * 2);
        ctx.stroke();
      } else {
        ctx.fillStyle = C.green;
        ctx.beginPath();
        ctx.arc(cx, cy, cell * 0.14, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    const sc = nameToCell(grab.from);
    if (sc) {
      ctx.strokeStyle = C.gold;
      ctx.lineWidth = 3;
      ctx.strokeRect(x + sc[0] * cell, y + sc[1] * cell, cell, cell);
    }
    if (grab.hover && grab.hover !== grab.from) {
      const hc = nameToCell(grab.hover);
      if (hc) {
        ctx.strokeStyle = C.green;
        ctx.lineWidth = 3;
        ctx.strokeRect(x + hc[0] * cell, y + hc[1] * cell, cell, cell);
      }
    }
  }

  const b = chess.board();
  for (let r = 0; r < 8; r++) {
    for (let f = 0; f < 8; f++) {
      const c = b[r][f];
      if (!c) continue;
      const name = FILES[f] + (8 - r);
      if (grab && name === grab.from) continue;
      drawPiece(c.type, c.color, x + f * cell + cell / 2, y + (r + 1) * cell, cell * 0.98);
    }
  }

  if (grab && smoothPt) {
    const h = board.cell * (1.30 + (grab.lift || 0.2) * 1.4);
    drawPiece(grab.symbol, chess.turn(), smoothPt[0], smoothPt[1] + board.cell * 0.05, h);
  }

  ctx.fillStyle = C.label;
  ctx.font = Math.max(11, Math.round(cell * 0.42)) + 'px "Segoe UI", Arial, sans-serif';
  ctx.textAlign = "center";
  for (let f = 0; f < 8; f++) ctx.fillText(FILES[f], x + f * cell + cell / 2, y - 8);
  ctx.textAlign = "right";
  for (let r = 0; r < 8; r++) ctx.fillText(String(8 - r), x - 8, y + r * cell + cell * 0.65);
  ctx.textAlign = "left";
}

// ---------------------------------------------------------------------
// layout, loop, init, controls
// ---------------------------------------------------------------------
function computeBoard() {
  const size = Math.max(200, Math.min(cssW - 20, cssH - 170));
  board.cell = Math.max(24, Math.floor(size / 8));
  board.size = board.cell * 8;
  board.x = Math.round((cssW - board.size) / 2);
  board.y = Math.round((cssH - board.size) / 2);
}

let lastPanel = 0;
function updatePanel(now) {
  if (now - lastPanel < 160) return;
  lastPanel = now;
  const turn = chess.turn() === "w" ? "White" : "Black";
  let status = turn + " to move";
  let cls = "status";
  if (chess.in_checkmate()) {
    const winner = chess.turn() === "w" ? "Black" : "White";
    status = "CHECKMATE - " + winner + " wins!";
    cls = "status end";
  } else if (chess.game_over()) {
    status = "DRAW";
    cls = "status end";
  } else if (chess.in_check()) {
    status = turn + " is in CHECK";
    cls = "status check";
  }
  let html = '<h2>AR Chess</h2><div class="' + cls + '">' + status + "</div>";
  if (grab) html += '<div class="small">Holding piece - open hand to move</div>';
  if (aiColor !== null) html += '<div class="small">You play ' + (aiColor === "b" ? "White" : "Black") + " vs AI</div>";
  const hist = chess.history();
  if (hist.length) html += '<div class="small">Last: ' + hist[hist.length - 1] + "</div>";
  html += '<div class="small">Pinch thumb+index to grab &middot; open hand to drop</div>';
  html += '<div class="small">FPS: ' + Math.round(fps) + "</div>";
  panel.innerHTML = html;
}

function render(now) {
  ctx.clearRect(0, 0, cssW, cssH);
  drawVideo();
  drawBoard();
  updatePanel(now);
}

function loop(now) {
  if (!running) return;
  requestAnimationFrame(loop);
  if (video && video.readyState >= 2 && handLandmarker) {
    const res = handLandmarker.detectForVideo(video, now);
    const hands = res.landmarks || [];
    const mhands = hands.map(lm => lm.map(p => ({ x: 1 - p.x, y: p.y, z: p.z })));
    update(mhands);
  }
  frames++;
  if (now - fpsT >= 500) {
    fps = (frames * 1000) / (now - fpsT);
    frames = 0;
    fpsT = now;
  }
  render(now);
}

function resize() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  cssW = window.innerWidth;
  cssH = window.innerHeight;
  canvas.width = Math.round(cssW * dpr);
  canvas.height = Math.round(cssH * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  computeBoard();
}
window.addEventListener("resize", resize);

async function initCamera() {
  const v = document.createElement("video");
  v.autoplay = true;
  v.muted = true;
  v.playsInline = true;
  const stream = await navigator.mediaDevices.getUserMedia({
    video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } }
  });
  v.srcObject = stream;
  await v.play();
  return v;
}

async function initHandLandmarker() {
  const vision = await FilesetResolver.forVisionTasks(VISION_URL);
  handLandmarker = await HandLandmarker.createFromOptions(vision, {
    baseOptions: { modelAssetPath: MODEL_URL, delegate: "GPU" },
    runningMode: "VIDEO",
    numHands: 2,
    minHandDetectionConfidence: 0.5,
    minHandPresenceConfidence: 0.5,
    minTrackingConfidence: 0.5
  });
}

document.getElementById("start-btn").addEventListener("click", async () => {
  const btn = document.getElementById("start-btn");
  const errEl = document.getElementById("boot-error");
  btn.textContent = "Starting camera...";
  btn.disabled = true;
  try {
    video = await initCamera();
    await initHandLandmarker();
    overlay.classList.add("hidden");
    resize();
    sounds.ensure();
    running = true;
    requestAnimationFrame(loop);
  } catch (e) {
    console.error(e);
    btn.textContent = "Start Camera";
    btn.disabled = false;
    if (errEl) {
      errEl.textContent = "Could not start: " + e.message;
      errEl.style.display = "block";
    }
  }
});

const btnAI = document.getElementById("btn-ai");
btnAI.addEventListener("click", () => {
  if (aiColor === null) aiColor = "b";
  else if (aiColor === "b") aiColor = "w";
  else aiColor = null;
  btnAI.textContent = "AI: " + (aiColor === null ? "Off" : aiColor === "b" ? "Black" : "White");
  aiTimer = null;
});

document.getElementById("btn-reset").addEventListener("click", () => {
  sounds.reset();
  chess.reset();
  grab = null;
  pinch = "free";
  aiTimer = null;
});

document.getElementById("btn-undo").addEventListener("click", () => {
  if (grab) return;
  sounds.undo();
  const n = aiColor !== null ? 2 : 1;
  for (let i = 0; i < n; i++) chess.undo();
});

const btnSound = document.getElementById("btn-sound");
btnSound.addEventListener("click", () => {
  sounds.enabled = !sounds.enabled;
  btnSound.textContent = "Sound: " + (sounds.enabled ? "On" : "Off");
});

document.getElementById("btn-quit").addEventListener("click", quit);

function quit() {
  sounds.quit();
  running = false;
  if (video && video.srcObject) video.srcObject.getTracks().forEach(t => t.stop());
  overlay.classList.remove("hidden");
  overlay.querySelector("h1").textContent = "Game ended";
  overlay.querySelector("p").innerHTML = "Thanks for playing!<br>Reload the page or click Start to play again.";
  document.getElementById("start-btn").textContent = "Play Again";
}

window.addEventListener("keydown", e => {
  const k = e.key.toLowerCase();
  if (k === "r") document.getElementById("btn-reset").click();
  else if (k === "u") document.getElementById("btn-undo").click();
  else if (k === "m") document.getElementById("btn-sound").click();
  else if (k === "q") quit();
});

resize();

