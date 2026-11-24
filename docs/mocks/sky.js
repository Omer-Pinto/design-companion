// The sky: Milky Way, stars, and the Earth low in the east. Fixed seed, so it looks the same every time.
function paint() {
  const c = document.getElementById("sky"), dpr = devicePixelRatio || 1, w = innerWidth, h = innerHeight;
  c.width = w * dpr; c.height = h * dpr;
  const g = c.getContext("2d"); g.scale(dpr, dpr);
  let seed = 11;
  const R = () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const G = () => { let s = 0; for (let i = 0; i < 6; i++) s += R(); return (s - 3) * 1.4; };
  const blob = (x, y, r, col) => { const q = g.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, col); q.addColorStop(1, "rgba(0,0,0,0)"); g.fillStyle = q; g.fillRect(x - r, y - r, r * 2, r * 2); };

  const bg = g.createLinearGradient(0, 0, 0, h);
  bg.addColorStop(0, "#02030a"); bg.addColorStop(.6, "#060918"); bg.addColorStop(1, "#0a1027");
  g.fillStyle = bg; g.fillRect(0, 0, w, h);

  // Milky Way: a band from the upper left down to the lower right
  const ax = -.08 * w, ay = .02 * h, dx = 1.2 * w, dy = .86 * h, len = Math.hypot(dx, dy), nx = -dy / len, ny = dx / len, sd = h * .1;
  const on = (t, o) => [ax + dx * t + nx * o, ay + dy * t + ny * o];
  g.globalCompositeOperation = "lighter";
  const tints = ["90,120,255", "170,130,255", "255,205,160", "120,190,255", "255,235,215"];
  for (let i = 0; i < 130; i++) {
    const t = R(), core = Math.exp(-Math.pow((t - .55) / .3, 2)), [x, y] = on(t, G() * sd * (.5 + .5 * (1 - core)));
    blob(x, y, h * (.07 + R() * .17), `rgba(${tints[i % 5]},${.035 + .085 * core})`);
  }
  for (let i = 0; i < 14000; i++) {
    const [x, y] = on(R(), G() * sd), s = R(), z = s > .99 ? 1.7 : .35 + R() * .75;
    g.fillStyle = `rgba(${215 + (R() * 40 | 0)},${215 + (R() * 35 | 0)},255,${.12 + .7 * s * s})`;
    g.fillRect(x, y, z, z);
  }
  g.globalCompositeOperation = "source-over";
  for (let i = 0; i < 70; i++) { const t = .08 + R() * .84, [x, y] = on(t, sd * .16 * Math.sin(t * 11) + G() * sd * .16); blob(x, y, h * (.02 + R() * .05), "rgba(2,3,10,.3)"); }

  // the rest of the stars, a few of them bright
  for (let i = 0; i < 1700; i++) {
    const x = R() * w, y = R() * h, s = R(), a = .15 + .85 * s * s * s, z = .5 + s * 1.1;
    g.fillStyle = `rgba(${225 + (R() * 30 | 0)},${228 + (R() * 27 | 0)},255,${a})`; g.fillRect(x, y, z, z);
    if (s > .993) {
      g.globalCompositeOperation = "lighter"; blob(x, y, 16, "rgba(190,210,255,.5)");
      g.strokeStyle = "rgba(210,225,255,.45)"; g.lineWidth = .7; g.beginPath(); g.moveTo(x - 11, y); g.lineTo(x + 11, y); g.moveTo(x, y - 11); g.lineTo(x, y + 11); g.stroke();
      g.globalCompositeOperation = "source-over";
    }
  }

  if (window.NO_EARTH) return;
  // the Earth, lit from the upper left
  const ex = w * .93, ey = h * .98, er = Math.min(w, h) * .27;
  g.globalCompositeOperation = "lighter";
  const halo = g.createRadialGradient(ex, ey, er * .95, ex, ey, er * 1.22);
  halo.addColorStop(0, "rgba(120,190,255,.6)"); halo.addColorStop(.3, "rgba(70,140,255,.2)"); halo.addColorStop(1, "rgba(0,0,0,0)");
  g.fillStyle = halo; g.beginPath(); g.arc(ex, ey, er * 1.22, 0, 7); g.fill();
  g.globalCompositeOperation = "source-over";
  g.save(); g.beginPath(); g.arc(ex, ey, er, 0, 7); g.clip();
  const sea = g.createRadialGradient(ex - er * .4, ey - er * .45, 0, ex - er * .2, ey - er * .2, er * 1.5);
  sea.addColorStop(0, "#4a9be8"); sea.addColorStop(.45, "#1c57a8"); sea.addColorStop(1, "#061a45");
  g.fillStyle = sea; g.fillRect(ex - er, ey - er, er * 2, er * 2);
  g.filter = "blur(" + er * .006 + "px)";   // soft edges; a browser without canvas filters just draws them sharp
  for (let i = 0; i < 9; i++) {           // land: clumps of soft patches
    const cx = ex + (R() - .5) * er * 1.7, cy = ey + (R() - .5) * er * 1.7, big = er * (.12 + R() * .2);
    for (let k = 0; k < 60; k++) {
      const a = R() * 7, d = R() * big, r = er * (.012 + R() * .045);
      g.fillStyle = [`rgba(52,112,62,.6)`, `rgba(78,128,70,.55)`, `rgba(138,124,84,.45)`, `rgba(40,92,56,.6)`, `rgba(60,118,66,.55)`][k % 5];
      g.beginPath(); g.ellipse(cx + Math.cos(a) * d * 1.3, cy + Math.sin(a) * d * .8, r * 1.4, r, R() * 3, 0, 7); g.fill();
    }
  }
  for (let i = 0; i < 26; i++) {          // cloud: long bands of small wisps
    let x = ex + (R() - .5) * er * 2, y = ey + (R() - .5) * er * 2, tilt = (R() - .5) * .7;
    for (let k = 0; k < 16; k++) {
      g.fillStyle = `rgba(255,255,255,${.06 + R() * .2})`;
      g.beginPath(); g.ellipse(x, y, er * (.03 + R() * .08), er * (.008 + R() * .022), tilt + (R() - .5) * .5, 0, 7); g.fill();
      x += Math.cos(tilt) * er * .05 + (R() - .5) * er * .03; y += Math.sin(tilt) * er * .05 + (R() - .5) * er * .03;
    }
  }
  g.filter = "none";
  const night = g.createRadialGradient(ex - er * .5, ey - er * .55, er * .15, ex - er * .12, ey - er * .12, er * 1.3);
  night.addColorStop(0, "rgba(255,255,255,.1)"); night.addColorStop(.3, "rgba(0,0,12,0)"); night.addColorStop(.68, "rgba(0,2,14,.55)"); night.addColorStop(.88, "rgba(0,1,10,.93)"); night.addColorStop(1, "rgba(0,0,8,.98)");
  g.fillStyle = night; g.fillRect(ex - er, ey - er, er * 2, er * 2);
  g.restore();
  g.strokeStyle = "rgba(160,215,255,.55)"; g.lineWidth = 1.6; g.beginPath(); g.arc(ex, ey, er, Math.PI * .85, Math.PI * 1.85); g.stroke();
}
paint(); addEventListener("resize", paint);
