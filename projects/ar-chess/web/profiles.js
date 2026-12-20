// Exact Staunton piece silhouettes - direct port of archess/pieces.py
// Unit coordinates: 1.0 == one board square, y grows upward.

function bez(p0, p1, p2, n) {
  n = n || 28;
  const pts = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n, u = 1 - t;
    pts.push([u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
              u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]]);
  }
  return pts;
}

function mirror(up) {
  const out = [];
  for (let i = up.length - 1; i >= 0; i--) out.push([-up[i][0], up[i][1]]);
  return out;
}

function pawn() {
  let up = [[-0.16, 0.00]];
  up = up.concat(bez([-0.16, 0.00], [-0.32, 0.05], [-0.17, 0.12]));
  up = up.concat(bez([-0.17, 0.12], [-0.08, 0.16], [-0.10, 0.28]));
  up.push([-0.10, 0.40]);
  up = up.concat(bez([-0.10, 0.40], [-0.26, 0.47], [-0.14, 0.55]));
  up.push([-0.14, 0.57]);
  up = up.concat(bez([-0.14, 0.57], [-0.25, 0.65], [-0.22, 0.75]));
  up = up.concat(bez([-0.22, 0.75], [-0.12, 0.95], [0.00, 0.95]));
  up = up.concat(bez([0.00, 0.95], [0.05, 1.00], [0.00, 1.05]));
  return { contour: up.concat(mirror(up)), shapes: [], height: 1.05, width: 0.44 };
}

function rook() {
  let up = [[-0.20, 0.00]];
  up = up.concat(bez([-0.20, 0.00], [-0.36, 0.05], [-0.21, 0.12]));
  up = up.concat(bez([-0.21, 0.12], [-0.11, 0.15], [-0.13, 0.25]));
  up = up.concat(bez([-0.13, 0.25], [-0.18, 0.30], [-0.16, 0.42]));
  up.push([-0.17, 0.62]);
  up = up.concat(bez([-0.17, 0.62], [-0.23, 0.67], [-0.21, 0.74]));
  up = up.concat(bez([-0.21, 0.74], [-0.32, 0.80], [-0.21, 0.86]));
  up.push([-0.21, 0.92]);
  const top = [[-0.21, 0.98], [-0.14, 0.98], [-0.14, 0.90], [-0.06, 0.90],
               [-0.06, 0.98], [0.06, 0.98], [0.06, 0.90], [0.14, 0.90],
               [0.14, 0.98], [0.21, 0.98]];
  return { contour: up.concat(top, mirror(up)), shapes: [], height: 0.98, width: 0.42 };
}
function knight() {
  let pts = [[-0.20, 0.00]];
  pts = pts.concat(bez([-0.20, 0.00], [-0.36, 0.05], [-0.21, 0.12]));
  pts = pts.concat(bez([-0.21, 0.12], [-0.11, 0.16], [-0.13, 0.28]));
  pts = pts.concat(bez([-0.13, 0.28], [-0.17, 0.40], [-0.21, 0.50]));
  pts = pts.concat(bez([-0.21, 0.50], [-0.35, 0.55], [-0.33, 0.66]));
  pts = pts.concat(bez([-0.33, 0.66], [-0.28, 0.76], [-0.21, 0.74]));
  pts.push([-0.24, 0.88], [-0.13, 0.72]);
  pts.push([-0.10, 0.79]);
  pts.push([-0.05, 0.94], [0.02, 0.79]);
  pts = pts.concat(bez([0.02, 0.79], [0.17, 0.74], [0.26, 0.66]));
  pts = pts.concat(bez([0.26, 0.66], [0.35, 0.61], [0.35, 0.54]));
  pts = pts.concat(bez([0.35, 0.54], [0.30, 0.49], [0.23, 0.47]));
  pts = pts.concat(bez([0.23, 0.47], [0.17, 0.45], [0.13, 0.40]));
  pts = pts.concat(bez([0.13, 0.40], [0.20, 0.33], [0.10, 0.26]));
  pts = pts.concat(bez([0.10, 0.26], [0.06, 0.20], [0.04, 0.14]));
  pts = pts.concat(bez([0.04, 0.14], [0.10, 0.06], [0.20, 0.00]));
  const sx = 0.82;
  return {
    contour: pts.map(p => [p[0] * sx, p[1]]),
    shapes: [], height: 0.94, width: 0.70 * sx
  };
}

function bishop() {
  let up = [[-0.17, 0.00]];
  up = up.concat(bez([-0.17, 0.00], [-0.31, 0.05], [-0.18, 0.12]));
  up = up.concat(bez([-0.18, 0.12], [-0.10, 0.15], [-0.11, 0.26]));
  up = up.concat(bez([-0.11, 0.26], [-0.14, 0.34], [-0.13, 0.44]));
  up = up.concat(bez([-0.13, 0.44], [-0.26, 0.51], [-0.15, 0.57]));
  up.push([-0.15, 0.59]);
  up = up.concat(bez([-0.15, 0.59], [-0.30, 0.64], [-0.25, 0.76]));
  up = up.concat(bez([-0.25, 0.76], [-0.17, 0.88], [0.00, 1.00]));
  up = up.concat(bez([0.00, 1.00], [0.03, 1.06], [0.00, 1.09]));
  return { contour: up.concat(mirror(up)), shapes: [], height: 1.09, width: 0.50 };
}

function queen() {
  let up = [[-0.20, 0.00]];
  up = up.concat(bez([-0.20, 0.00], [-0.36, 0.05], [-0.21, 0.12]));
  up = up.concat(bez([-0.21, 0.12], [-0.11, 0.15], [-0.13, 0.26]));
  up = up.concat(bez([-0.13, 0.26], [-0.17, 0.35], [-0.16, 0.46]));
  up = up.concat(bez([-0.16, 0.46], [-0.29, 0.53], [-0.17, 0.59]));
  up.push([-0.17, 0.62]);
  up = up.concat(bez([-0.17, 0.62], [-0.26, 0.66], [-0.24, 0.76]));
  up.push([-0.24, 0.82]);
  const top = [[-0.24, 0.82], [-0.12, 0.98], [0.00, 0.88],
               [0.12, 0.98], [0.24, 0.82]];
  return {
    contour: up.concat(top, mirror(up)),
    shapes: [{ kind: 'circle', c: [0.0, 1.05], r: 0.065 }],
    height: 1.12, width: 0.48
  };
}

function king() {
  let up = [[-0.20, 0.00]];
  up = up.concat(bez([-0.20, 0.00], [-0.36, 0.05], [-0.21, 0.12]));
  up = up.concat(bez([-0.21, 0.12], [-0.11, 0.15], [-0.13, 0.26]));
  up = up.concat(bez([-0.13, 0.26], [-0.17, 0.35], [-0.16, 0.46]));
  up = up.concat(bez([-0.16, 0.46], [-0.29, 0.53], [-0.17, 0.59]));
  up.push([-0.17, 0.62]);
  up = up.concat(bez([-0.17, 0.62], [-0.26, 0.66], [-0.24, 0.76]));
  up.push([-0.24, 0.82]);
  const top = [[-0.24, 0.82], [-0.12, 0.98], [0.00, 0.86],
               [0.12, 0.98], [0.24, 0.82]];
  return {
    contour: up.concat(top, mirror(up)),
    shapes: [
      { kind: 'rect', a: [-0.032, 0.88], b: [0.032, 1.18] },
      { kind: 'rect', a: [-0.085, 1.05], b: [0.085, 1.12] }
    ],
    height: 1.18, width: 0.48
  };
}

window.PIECES = { p: pawn(), r: rook(), n: knight(), b: bishop(), q: queen(), k: king() };
