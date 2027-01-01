/* Maple House, cut in half like a car after a crash test. Drawn on any canvas, 1000 x 600 units.
 * Shared by the home page and by the video. House.draw(ctx, state) is a pure function of its state. */
"use strict";
(function () {
const INK = "#15212b", YELLOW = "#ffc20e", RED = "#d9341c", FONT = '"Barlow Semi Condensed", sans-serif';
const GROUND = 400;
/* Where each device sits. `side`: where its name is written. */
const SPOTS = {
  "sensor.solar_power": [352, 116, "Solar power"], "sensor.grid_power": [222, 352, "Grid power"],
  "switch.dehumidifier": [318, 484, "Dehumidifier"], "binary_sensor.cellar_leak": [452, 512, "Leak sensor"],
  "valve.main_water": [560, 432, "Main valve"], "switch.water_heater": [694, 478, "Water heater"],
  "sensor.freezer_temperature": [282, 352, "Freezer"], "light.kitchen": [352, 306, "Kitchen light"],
  "binary_sensor.hall_motion": [432, 330, "Motion"], "light.hall": [482, 306, "Hall light"],
  "lock.front_door": [522, 362, "Front door"], "climate.living_room": [574, 344, "Thermostat"],
  "light.living_room": [642, 306, "Living room light"], "cover.living_room_shutter": [736, 342, "Shutter"],
  "light.bedroom": [378, 196, "Bedroom light"], "cover.bedroom_shutter": [284, 226, "Shutter"],
  "climate.bathroom": [716, 232, "Thermostat"], "binary_sensor.garage_door_contact": [84, 322, "Garage door"],
  "switch.car_charger": [196, 376, "Car charger"], "light.garden": [896, 318, "Garden light"],
  "binary_sensor.living_room_window": [736, 378, "Window"], "sensor.cellar_humidity": [392, 452, "Humidity"],
};
const clamp = (v) => Math.max(0, Math.min(1, v));
const mix = (a, b, k) => {
  const p = (s) => [1, 3, 5].map((i) => parseInt(s.slice(i, i + 2), 16)), x = p(a), y = p(b);
  return `rgb(${x.map((v, i) => Math.round(v + (y[i] - v) * clamp(k))).join()})`;
};

/* The target of crash test dummies: yellow when the device works, grey at rest, red and in pieces when it is lost. */
function marker(ctx, x, y, r, look, { burst = look === "lost" ? 1 : 0, spin = 0, alpha = 1, glow = 0 } = {}) {
  ctx.save(); ctx.translate(x, y); ctx.globalAlpha *= alpha;
  if (glow) { ctx.fillStyle = look === "lost" ? "rgba(217,52,28,.25)" : "rgba(255,194,14,.4)"; ctx.beginPath(); ctx.arc(0, 0, r * (1.1 + glow * 1.2), 0, 7); ctx.fill(); }
  const dark = look === "lost" ? RED : look === "rest" ? "#9fb0b7" : INK, light = look === "lost" ? "#ffd9d0" : look === "rest" ? "#f4f7f7" : YELLOW;
  for (let q = 0; q < 4; q++) {
    const a = q * Math.PI / 2 + spin, m = a + Math.PI / 4, d = burst * r * 0.34;
    ctx.save(); ctx.translate(Math.cos(m) * d, Math.sin(m) * d); ctx.rotate(burst * (q % 2 ? 0.25 : -0.2));
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.arc(0, 0, r, a, a + Math.PI / 2); ctx.closePath();
    ctx.fillStyle = q % 2 ? light : dark; ctx.fill(); ctx.lineWidth = Math.max(1, r * 0.11); ctx.strokeStyle = look === "lost" ? RED : look === "rest" ? "#7d9098" : INK; ctx.stroke();
    ctx.restore();
  }
  ctx.restore();
}

/* s: { t, night 0-1, dev: {id: {on, lost, glow, closed}}, water 0-1, labels: [ids], wires: [{from, to, k, bad}], sun 0-1, xray } */
function draw(ctx, s) {
  const n = clamp(s.night || 0), t = s.t || 0, dev = (id) => s.dev?.[id] || {}, c = (day, night) => mix(day, night, n);
  const line = (pts, color, w = 3, close = false) => { ctx.beginPath(); pts.forEach((p, i) => (i ? ctx.lineTo(...p) : ctx.moveTo(...p))); if (close) ctx.closePath(); ctx.strokeStyle = color; ctx.lineWidth = w; ctx.lineJoin = ctx.lineCap = "round"; ctx.stroke(); };
  const box = (x, y, w, h, fill, stroke, lw = 2, r = 0) => { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); if (fill) { ctx.fillStyle = fill; ctx.fill(); } if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); } };
  const ink = c(INK, "#0b141b"), edge = c(INK, "#8fa6b3"), part = c("#b9c6ca", "#4d626f"), soft = c("#dfe6e8", "#2c3d49");

  // sun or moon
  const a = s.sun ?? 0.35;
  if (n < 0.95) { ctx.globalAlpha = 1 - n; ctx.fillStyle = YELLOW; const sx = 120 + a * 760, sy = 120 - Math.sin(a * Math.PI) * 78; ctx.beginPath(); ctx.arc(sx, sy, 24, 0, 7); ctx.fill(); ctx.strokeStyle = YELLOW; ctx.lineWidth = 3; for (let i = 0; i < 12; i++) { const u = i * Math.PI / 6 + t * 0.15; ctx.beginPath(); ctx.moveTo(sx + Math.cos(u) * 31, sy + Math.sin(u) * 31); ctx.lineTo(sx + Math.cos(u) * 40, sy + Math.sin(u) * 40); ctx.stroke(); } ctx.globalAlpha = 1; }
  if (n > 0.05) { ctx.globalAlpha = n; ctx.fillStyle = "#dfe8ee"; ctx.beginPath(); ctx.arc(860, 70, 22, 0, 7); ctx.fill(); ctx.fillStyle = s.sky || "#14202a"; ctx.beginPath(); ctx.arc(869, 63, 19, 0, 7); ctx.fill(); ctx.globalAlpha = 1; }

  // the ground, and the yellow and black tape of the test hall
  box(0, GROUND, 1000, 176, c("#c9d3d6", "#1a2731"));
  ctx.save(); ctx.beginPath(); ctx.rect(0, GROUND, 1000, 9); ctx.clip();
  for (let x = -20; x < 1010; x += 32) { ctx.fillStyle = INK; ctx.fillRect(x, GROUND, 40, 9); ctx.fillStyle = YELLOW; ctx.beginPath(); ctx.moveTo(x, GROUND + 9); ctx.lineTo(x + 9, GROUND); ctx.lineTo(x + 25, GROUND); ctx.lineTo(x + 16, GROUND + 9); ctx.fill(); }
  ctx.restore();

  // rooms: [id of the light, x, y, w, h]
  const room = (light, x, y, w, h) => {
    const on = light && dev(light).on ? 1 : 0;
    box(x, y, w, h, on ? c("#fff3c9", "#ffdf86") : c("#fcfdfd", "#22313c"));
  };
  // garage
  box(56, 296, 196, 104, c("#eef2f3", "#1e2c36"));
  room("light.bedroom", 252, 172, 256, 114); room(null, 508, 172, 252, 114);
  room("light.kitchen", 252, 286, 152, 114); room("light.hall", 404, 286, 142, 114); room("light.living_room", 546, 286, 214, 114);
  box(252, 409, 508, 131, c("#eef2f3", "#1b2933"));

  // furniture, in the grey of things that are not tested
  box(290, 262, 104, 24, part, 0, 0, 4); box(284, 246, 12, 40, part, 0, 0, 3); box(294, 250, 30, 14, soft, 0, 0, 5);          // bed
  box(540, 256, 92, 30, part, 0, 0, [4, 4, 14, 14]); line([[548, 256], [548, 232], [562, 232]], part, 4);                      // bath
  box(264, 334, 36, 66, part, 0, 0, 3); line([[264, 356], [300, 356]], soft, 2); box(312, 366, 82, 34, part, 0, 0, 2);          // freezer, kitchen
  box(590, 372, 96, 28, part, 0, 0, 6); box(590, 352, 96, 26, soft, 0, 0, 8);                                                  // sofa
  box(508, 330, 29, 70, part, 0, 0, 2);                                                                                       // front door
  for (let i = 0; i < 6; i++) box(410 + i * 11, 389 - i * 11, 11, 11 + i * 11, soft);                                           // stairs
  box(668, 440, 52, 96, part, 0, 0, 16);                                                                                      // water heater
  // the dehumidifier and its fan
  const dry = dev("switch.dehumidifier");
  box(292, 452, 52, 82, part, 0, 0, 6);
  for (let i = 0; i < 4; i++) line([[300, 508 + i * 6], [336, 508 + i * 6]], soft, 2);
  if (dry.on && !dry.lost) for (let i = 0; i < 5; i++) { const k = (t * 0.7 + i / 5) % 1; ctx.globalAlpha = Math.sin(k * Math.PI) * 0.8; line([[352 + k * 54, 470 + i * 9], [366 + k * 54, 470 + i * 9 + Math.sin(k * 9) * 3]], "#3f93c4", 3); ctx.globalAlpha = 1; }
  // car
  const car = c("#8ea2ad", "#566c79");
  ctx.fillStyle = car; ctx.beginPath(); ctx.moveTo(74, 388); ctx.lineTo(74, 366); ctx.quadraticCurveTo(80, 356, 98, 354); ctx.lineTo(114, 336); ctx.lineTo(152, 336); ctx.lineTo(168, 354); ctx.quadraticCurveTo(182, 356, 182, 370); ctx.lineTo(182, 388); ctx.fill();
  for (const x of [100, 156]) { ctx.fillStyle = ink; ctx.beginPath(); ctx.arc(x, 388, 11, 0, 7); ctx.fill(); ctx.fillStyle = soft; ctx.beginPath(); ctx.arc(x, 388, 4, 0, 7); ctx.fill(); }
  // pipe of the main water, along the ceiling of the cellar
  const closed = dev("valve.main_water").closed;
  line([[760, 432], [470, 432], [470, 448]], part, 8);
  if (!closed) { ctx.setLineDash([10, 14]); ctx.lineDashOffset = t * 40; line([[758, 432], [470, 432], [470, 446]], "#3f93c4", 3.5); ctx.setLineDash([]); } else line([[758, 432], [574, 432]], "#3f93c4", 3.5);
  // the leak
  const w = clamp(s.water || 0);
  if (w > 0) {
    if (!closed) for (let i = 0; i < 7; i++) { const k = (t * 1.5 + i / 7) % 1; ctx.fillStyle = "#3f93c4"; ctx.beginPath(); ctx.arc(470 + Math.sin(i * 7) * 5 * k, 448 + k * (88 - w * 24), 3.2, 0, 7); ctx.fill(); }
    ctx.save(); ctx.beginPath(); ctx.rect(253, 409, 506, 130); ctx.clip(); ctx.fillStyle = "rgba(63,147,196,.55)"; ctx.beginPath(); ctx.moveTo(252, 540);
    for (let x = 252; x <= 762; x += 10) ctx.lineTo(x, 540 - w * 26 - Math.sin(x / 26 + t * 3) * 2.4 * w); ctx.lineTo(760, 540); ctx.fill(); ctx.restore();
  }

  // walls
  line([[252, 172], [760, 172], [760, 540], [252, 540]], edge, 5, true);
  line([[252, 286], [760, 286]], edge, 4); line([[252, 409], [760, 409]], edge, 4); line([[508, 172], [508, 286]], edge, 3); line([[404, 286], [404, 400]], edge, 3); line([[546, 286], [546, 400]], edge, 3);
  line([[252, 296], [56, 296], [56, 304]], edge, 5);
  const open = s.garage ?? 0; line([[56, 304], [56, 304 + 96 * (1 - open)]], edge, 5); if (open) line([[58, 302], [58 + 84 * open, 302]], part, 5);
  // roof and its panels
  ctx.beginPath(); ctx.moveTo(226, 176); ctx.lineTo(506, 58); ctx.lineTo(786, 176); ctx.closePath(); ctx.fillStyle = c("#fcfdfd", "#1e2c36"); ctx.fill(); line([[226, 176], [506, 58], [786, 176]], edge, 6);
  for (let i = 0; i < 4; i++) { const x = 262 + i * 52, y = 160.5 - i * 21.9; ctx.save(); ctx.translate(x, y - 9); ctx.rotate(-0.3986); box(0, -7, 50, 9, c("#1f5c86", "#173f5c"), edge, 1.5); ctx.restore(); }
  // shutters
  for (const [id, x, y, h] of [["cover.bedroom_shutter", 249, 200, 56], ["cover.living_room_shutter", 757, 312, 72]]) {
    box(x, y, 7, h, c("#a9d3ea", "#36566b")); const k = dev(id).closed ? 1 : 0.12; box(x - 2, y, 11, h * k, ink, edge, 1.5);
  }
  // garden: awning, lamp, tree
  line([[762, 300], [846, 322]], RED, 7); line([[842, 322], [842, 400]], part, 3);
  line([[896, 400], [896, 318]], edge, 4);
  ctx.fillStyle = c("#9fb3a8", "#2b4038"); for (const [x, y, r] of [[954, 330, 30], [934, 350, 22], [974, 352, 22]]) { ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill(); } line([[954, 400], [954, 346]], edge, 4);

  // light that leaves the lamps
  for (const id of ["light.garden", "light.hall", "light.kitchen", "light.living_room", "light.bedroom"]) if (dev(id).on) {
    const [x, y] = SPOTS[id], R = id === "light.garden" ? 90 : 62, g = ctx.createRadialGradient(x, y, 2, x, y, R); g.addColorStop(0, `rgba(255,214,90,${0.35 + 0.4 * n})`); g.addColorStop(1, "rgba(255,214,90,0)"); const room = { "light.hall": [405, 288, 140, 111], "light.kitchen": [254, 288, 149, 111], "light.living_room": [548, 288, 210, 111], "light.bedroom": [254, 174, 253, 111] }[id];
    ctx.save(); if (room) { ctx.beginPath(); ctx.rect(...room); ctx.clip(); } ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, R, 0, 7); ctx.fill(); ctx.restore();
  }

  // who made what move
  for (const w of s.wires || []) {
    const [x1, y1] = SPOTS[w.from], [x2, y2] = SPOTS[w.to], k = clamp(w.k), mx = (x1 + x2) / 2, my = Math.min(y1, y2) - 46, N = 40, pts = [];
    for (let i = 0; i <= N * k; i++) { const u = i / N; pts.push([(1 - u) ** 2 * x1 + 2 * u * (1 - u) * mx + u * u * x2, (1 - u) ** 2 * y1 + 2 * u * (1 - u) * my + u * u * y2]); }
    if (pts.length < 2) continue;
    line(pts, n > 0.5 ? "#0b141b" : "#fcfdfd", 9); line(pts, w.bad ? RED : "#e0a500", 4.5);
    const [hx, hy] = pts[pts.length - 1]; ctx.fillStyle = w.bad ? RED : "#e0a500"; ctx.beginPath(); ctx.arc(hx, hy, 6, 0, 7); ctx.fill();
  }

  // the targets
  for (const [id, [x, y]] of Object.entries(SPOTS)) {
    const d = dev(id); marker(ctx, x, y, d.big ? 17 : 12, d.lost ? "lost" : d.on ? "on" : "rest", { burst: d.lost || 0, glow: d.glow || 0, spin: d.spin ?? (d.on ? t * 0.5 : 0) });
  }
  for (const id of s.labels || []) {
    const [x, y, name] = SPOTS[id]; ctx.font = `700 17px ${FONT}`; const W = ctx.measureText(name).width + 16, left = Math.max(4, Math.min(996 - W, x - W / 2)), top = y + 20;
    box(left, top, W, 25, dev(id).lost ? RED : n > 0.5 ? "#fcfdfd" : INK, 0, 0, 3); ctx.fillStyle = n > 0.5 && !dev(id).lost ? INK : "#fff"; ctx.textBaseline = "middle"; ctx.textAlign = "left"; ctx.fillText(name, left + 8, top + 13.5);
  }
}
window.House = { draw, marker, mix, SPOTS, W: 1000, H: 576, INK, YELLOW, RED, FONT };
})();
