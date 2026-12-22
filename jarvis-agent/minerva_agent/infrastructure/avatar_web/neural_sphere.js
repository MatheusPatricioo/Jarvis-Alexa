// A light 3D web of glowing filaments on a plain 2D canvas: the avatar while a game runs.
//
// Copied from Open Ultron (frontend/src/lib/neuralSphere.ts),
// Copyright 2026 Nitish, Apache License 2.0; see third_party/open-ultron.
// Changed: TypeScript types removed; the warm highlight colours follow the
// accent instead of Ultron's fixed peach; synapse firing (fire()) and the
// neuron flashes were left out, since game mode only shows a calm sphere.

export function makeMesh(shell = 700, inner = 220, links = 3, sparks = 90) {
  const n = shell + inner;
  const pts = new Float32Array(n * 3);
  const seed = new Float32Array(n);
  let s = 7;
  const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647); // fixed seed: same shape every load
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < n; i++) {
    let x, y, z, r;
    if (i < shell) {
      y = 1 - (i / (shell - 1)) * 2;
      const ring = Math.sqrt(1 - y * y);
      x = Math.cos(golden * i) * ring;
      z = Math.sin(golden * i) * ring;
      r = 0.72 + rnd() * 0.32; // lumpy, organic surface
    } else {
      const u = rnd() * 2 - 1, a = rnd() * Math.PI * 2, ring = Math.sqrt(1 - u * u);
      x = Math.cos(a) * ring; y = u; z = Math.sin(a) * ring;
      r = 0.08 + Math.pow(rnd(), 0.7) * 0.6; // tendrils toward the core
    }
    pts.set([x * r, y * r, z * r], i * 3);
    seed[i] = rnd() * Math.PI * 2;
  }
  const edges = [];
  const seen = new Set();
  for (let i = 0; i < n; i++) {
    const near = [];
    for (let j = 0; j < n; j++) {
      if (j === i) continue;
      const dx = pts[i * 3] - pts[j * 3], dy = pts[i * 3 + 1] - pts[j * 3 + 1], dz = pts[i * 3 + 2] - pts[j * 3 + 2];
      near.push([dx * dx + dy * dy + dz * dz, j]);
    }
    near.sort((a, b) => a[0] - b[0]);
    for (const [, j] of near.slice(0, i < shell ? links : links + 1)) {
      const key = Math.min(i, j) * n + Math.max(i, j);
      if (!seen.has(key)) { seen.add(key); edges.push(i, j); }
    }
  }
  const sp = new Float32Array(sparks * 2);
  for (let k = 0; k < sparks; k++) { sp[k * 2] = Math.floor(rnd() * (edges.length / 2)); sp[k * 2 + 1] = rnd(); }
  return { pts, seed, edges: Uint16Array.from(edges), sparks: sp };
}

let proj = new Float32Array(0);

/** Draw one frame. c = centre, R = radius in px, t = ms, level = 0..1 voice loudness, col = '#rrggbb'. */
export function drawSphere(g, mesh, c, R, t, level, col) {
  const { pts, seed, edges, sparks } = mesh;
  const n = seed.length;
  if (proj.length !== n * 3) proj = new Float32Array(n * 3);
  // a slow push-in / pull-back and a gentle drift
  R *= 1 + 0.13 * Math.sin(t * 0.00033) + 0.05 * Math.sin(t * 0.00011 + 1);
  const cxp = c + R * 0.05 * Math.sin(t * 0.00021), cyp = c + R * 0.04 * Math.sin(t * 0.00017 + 2);
  const ay = t * 0.00016 + level * 0.4, ax = 0.35 + Math.sin(t * 0.00007) * 0.25;
  const cx = Math.cos(ax), sx = Math.sin(ax);
  const f = 3.2;
  for (let i = 0; i < n; i++) {
    const px = pts[i * 3], py = pts[i * 3 + 1], pz = pts[i * 3 + 2];
    // liquid, uneven surface: slow flowing waves over the shape, swelling with the voice
    const k = 1 + 0.2 * Math.sin(px * 5.2 + t * 0.0007) * Math.cos(py * 4.1 - t * 0.00055)
      + 0.13 * Math.sin(pz * 6.3 + py * 2 + t * 0.0009) + 0.04 * Math.sin(t * 0.0013 + seed[i])
      + level * (0.1 + 0.16 * Math.sin(t * 0.011 + seed[i] * 3));
    // swirl: each height band turns at its own pace, so the mass churns like fluid
    const sw = ay + 0.7 * Math.sin(t * 0.00031 + py * 2.4);
    const cy = Math.cos(sw), sy = Math.sin(sw);
    const x0 = px * k, y0 = py * k, z0 = pz * k;
    const x1 = x0 * cy + z0 * sy, z1 = -x0 * sy + z0 * cy;
    const y2 = y0 * cx - z1 * sx, z2 = y0 * sx + z1 * cx;
    const p = f / (f - z2);
    proj[i * 3] = cxp + x1 * R * p;
    proj[i * 3 + 1] = cyp + y2 * R * p;
    proj[i * 3 + 2] = z2; // -1 (far) .. 1 (near)
  }

  g.save();
  g.globalCompositeOperation = "lighter";
  // back glow
  const halo = g.createRadialGradient(c, c, 0, c, c, R * 1.25);
  halo.addColorStop(0, `${col}55`);
  halo.addColorStop(0.5, `${col}18`);
  halo.addColorStop(1, `${col}00`);
  g.fillStyle = halo;
  g.fillRect(c - R * 1.3, c - R * 1.3, R * 2.6, R * 2.6);
  // churning smoke inside the mass
  for (let i = 0; i < 7; i++) {
    const a = t * 0.00022 * (i % 2 ? 1 : -1) + i * 0.9;
    const d = R * 0.42 * (0.55 + 0.45 * Math.sin(t * 0.0004 + i * 1.7));
    const bx = cxp + Math.cos(a) * d, by = cyp + Math.sin(a) * d * 0.8;
    const br = R * (0.42 + 0.18 * Math.sin(t * 0.0005 + i * 2) + level * 0.15);
    const blob = g.createRadialGradient(bx, by, 0, bx, by, br);
    blob.addColorStop(0, `${col}55`);
    blob.addColorStop(0.55, `${col}14`);
    blob.addColorStop(1, `${col}00`);
    g.fillStyle = blob;
    g.fillRect(bx - br, by - br, br * 2, br * 2);
  }

  // strands in three depth layers: far ones dim and thin, near ones bright
  const lw = Math.max(0.6, R / 260);
  for (let layer = 0; layer < 3; layer++) {
    g.beginPath();
    for (let e = 0; e < edges.length; e += 2) {
      const a = edges[e], b = edges[e + 1];
      const z = (proj[a * 3 + 2] + proj[b * 3 + 2]) / 2;
      if ((z < -0.33 ? 0 : z < 0.33 ? 1 : 2) !== layer) continue;
      // curved like a nerve fibre: bend each strand sideways by a slowly drifting amount
      const x0 = proj[a * 3], y0 = proj[a * 3 + 1], x1 = proj[b * 3], y1 = proj[b * 3 + 1];
      const bend = 0.32 * Math.sin(seed[a] * 5 + seed[b] + t * 0.0006);
      g.moveTo(x0, y0);
      g.quadraticCurveTo((x0 + x1) / 2 - (y1 - y0) * bend, (y0 + y1) / 2 + (x1 - x0) * bend, x1, y1);
    }
    g.strokeStyle = col;
    g.globalAlpha = (0.10 + layer * 0.12) * (0.8 + level * 0.6);
    g.lineWidth = lw * (2.2 + layer * 0.8); // soft bloom pass
    g.stroke();
    g.globalAlpha = (0.25 + layer * 0.25) * (0.85 + level * 0.5);
    g.strokeStyle = layer === 2 ? "#ffffff" : col;
    g.lineWidth = lw * (0.45 + layer * 0.3);
    g.stroke();
  }

  // sparks racing along strands
  const speed = 0.0004 + level * 0.0025;
  g.fillStyle = "#ffffff";
  for (let k = 0; k < sparks.length; k += 2) {
    const e = sparks[k] * 2;
    const u = (sparks[k + 1] + t * speed) % 1;
    const a = edges[e], b = edges[e + 1];
    const x = proj[a * 3] + (proj[b * 3] - proj[a * 3]) * u;
    const y = proj[a * 3 + 1] + (proj[b * 3 + 1] - proj[a * 3 + 1]) * u;
    const z = proj[a * 3 + 2];
    g.globalAlpha = 0.35 + 0.5 * (z + 1) / 2;
    g.beginPath();
    g.arc(x, y, Math.max(0, lw * (1.2 + z)), 0, Math.PI * 2); // far-side z can dip below -1.2
    g.fill();
  }

  // white-hot core
  const r = R * (0.22 + level * 0.25 + 0.02 * Math.sin(t / 500));
  const core = g.createRadialGradient(cxp, cyp, 0, cxp, cyp, r);
  core.addColorStop(0, "#ffffff");
  core.addColorStop(0.25, "#ffffffaa");
  core.addColorStop(0.6, `${col}55`);
  core.addColorStop(1, `${col}00`);
  g.globalAlpha = 0.9;
  g.fillStyle = core;
  g.beginPath();
  g.arc(cxp, cyp, r, 0, Math.PI * 2);
  g.fill();
  g.restore();
}
