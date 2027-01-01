/* The film. Each scene is a pure function of its time. What the house does is what the engine recorded (assets/runs.js). */
"use strict";
const F = '"Barlow Semi Condensed", sans-serif', K = "#15212b", Y = "#ffc20e", R = "#d9341c", G = "#17714f", PAPER = "#fcfdfd", FLOOR = "#e3e8e9", SKY = "#eef2f2", NIGHT = "#14202a", SOFT = "#465761";
const fade = (t, a, d = 0.4) => seg(t, a, a + d);
const big = (s, x, y, size, o = {}) => text(s, x, y, { size, weight: 800, font: F, color: K, spacing: "-1px", ...o });
const say = (s, x, y, size = 30, o = {}) => text(s, x, y, { size, weight: 600, font: F, color: K, ...o });
const mono = (s, x, y, o = {}) => text(s, x, y, { size: 21, font: MONO, color: K, ...o });
const rise = (k) => (1 - outCubic(k)) * 26;
const fillAll = (c) => { ctx.fillStyle = c; ctx.fillRect(0, 0, W, H); };
const mark = (x, y, r, look, o) => House.marker(ctx, x, y, r, look, o);
const hhmm = (h) => `${String(Math.floor(h) % 24).padStart(2, "0")}:${String(Math.floor((h % 1) * 60 + 1e-6)).padStart(2, "0")}`;
/* A big label on a block of colour, like a sign in the hall. */
function sign(s, x, y, size, k, o = {}) {
  if (k <= 0) return; const w = measure(s, size, 800, F) + size * 0.7 - s.length;
  ctx.save(); ctx.beginPath(); ctx.rect(x, y - size, (w + 4) * outCubic(k), size * 1.4); ctx.clip();
  ctx.fillStyle = o.fill || K; ctx.fillRect(x, y - size, w, size * 1.34); big(s, x + size * 0.35, y, size, { color: o.color || "#fff" }); ctx.restore();
}
function tape(y, h = 12) { for (let x = -40; x < W + 40; x += 44) { ctx.fillStyle = K; ctx.fillRect(x, y, 46, h); ctx.fillStyle = Y; ctx.beginPath(); ctx.moveTo(x, y + h); ctx.lineTo(x + h, y); ctx.lineTo(x + h + 22, y); ctx.lineTo(x + 22, y + h); ctx.fill(); } }
/* The house, seen by a camera at (cx, cy) with zoom z. */
function house(s, [cx, cy, z], shake = 0) {
  const n = s.night || 0, sky = House.mix(SKY, NIGHT, n); fillAll(sky);
  ctx.save(); ctx.translate(640 + Math.sin(shake * 60) * 14 * shake, 360 + Math.cos(shake * 47) * 10 * shake); ctx.scale(z, z); ctx.translate(-cx, -cy);
  ctx.fillStyle = House.mix("#c9d3d6", "#1a2731", n); ctx.fillRect(-900, 400, 2900, 900);
  for (let x = -20 - 32 * 28; x < 1900; x += 32) { ctx.fillStyle = K; ctx.fillRect(x, 400, 40, 9); ctx.fillStyle = Y; ctx.beginPath(); ctx.moveTo(x, 409); ctx.lineTo(x + 9, 400); ctx.lineTo(x + 25, 400); ctx.lineTo(x + 16, 409); ctx.fill(); }
  House.draw(ctx, { sky, ...s }); ctx.restore();
}
const cam = (a, b, k) => a.map((v, i) => lerp(v, b[i], inOut(clamp(k))));

/* ---------- 1. three in the morning ---------- */
function sNight(t, d, cues) {
  const w = at(cues, 1, 2.7), v = at(cues, 2, 4.6), q = at(cues, 3, 6.5);
  house({ t, night: 1, water: clamp((t - w + 0.2) / 7) * 0.95, labels: t > v + 0.2 ? ["valve.main_water"] : [],
    dev: { "binary_sensor.cellar_leak": { on: t > w, glow: t > w ? 0.5 + 0.5 * Math.sin(t * 6) : 0, big: t > w }, "valve.main_water": { big: t > v, glow: t > v ? 0.5 + 0.5 * Math.sin(t * 6) : 0, spin: 0 }, "lock.front_door": { on: 1 }, "cover.bedroom_shutter": { closed: 1 }, "cover.living_room_shutter": { closed: 1 } } },
  cam([500, 295, 1.28], [520, 440, 2.5], (t - w + 0.7) / 3));
  big("03:00", 80, 150, 104, { color: "#fff", alpha: fade(t, 0.2) * (1 - fade(t, w, 0.6)) });
  sign("Are you sure?", 80, 176, 92, fade(t, q, 0.35), { fill: Y, color: K });
}

/* ---------- 2. valid is not working ---------- */
function sProblem(t, d, cues) {
  fillAll(FLOOR);
  const n = at(cues, 1, 3.7), h = at(cues, 3, 7.4), up = inOut(seg(t, h - 1.6, h - 0.8));
  ctx.save(); ctx.translate(0, -120 * up);
  big("Valid.", 80, 330, 190, { alpha: fade(t, 0.3), color: G }); line(partial([[590, 262], [640, 314], [740, 196]], seg(t, 0.8, 1.2)), G, 26);
  const w = fade(t, n, 0.3); big("Working?", 80, 510 + rise(w), 190, { alpha: w, color: R });
  ctx.restore();
  [["A sensor dies", 0], ["A battery runs flat", 1.05], ["Nobody is home", 2.35]].forEach(([s, dt], i) => {
    const a = h + dt, k = fade(t, a - 0.35, 0.3), x = [130, 470, 880][i], b = outCubic(seg(t, a + 0.15, a + 0.5));
    mark(x, 540, 44, b > 0 ? "lost" : "on", { burst: b * 1.3, alpha: k, glow: b * (1 - b) * 2, spin: 0.4 }); say(s, x + 80, 551, 32, { alpha: k, weight: 700, color: b > 0 ? R : K });
  });
  tape(652);
}

/* ---------- 3. real automations, fake devices, our clock ---------- */
function sIdea(t, d, cues) {
  const f = at(cues, 1, 5.3), c = at(cues, 2, 7), r = at(cues, 3, 9), day = inOut(seg(t, r - 0.5, d - 0.5));
  const h = 12 + day * 24, hh = h % 24, night = clamp(Math.max((6.5 - hh) / 1.2, (hh - 20) / 1.2)), dev = {};
  Object.entries(House.SPOTS).forEach(([id, [x]], i) => { const a = f + x / 1400, g = t > a ? Math.max(0, 1 - (t - a) / 0.9) : 0; dev[id] = { on: t > a, glow: g, big: g > 0.2 }; });
  for (const id of ["light.hall", "light.kitchen", "light.living_room", "light.bedroom", "light.garden"]) dev[id].on = t > f && (day === 0 ? t < c : night > 0.5 && hh > 12);
  for (const id of ["cover.bedroom_shutter", "cover.living_room_shutter"]) dev[id].closed = night > 0.6;
  house({ t, night, sun: clamp((hh - 6) / 14.5), dev }, cam([270, 300, 1.16], [262, 296, 1.18], t / d));
  const ink = night > 0.5 ? "#fff" : K;
  big("Real automations.", 80, 130, 62, { alpha: fade(t, 1.4), color: ink }); big("Real Home Assistant.", 80, 196, 62, { alpha: fade(t, 3.1), color: ink });
  sign("Fake devices.", 80, 268, 62, fade(t, f + 0.1, 0.35), { fill: Y, color: K });
  if (t > c) { ctx.globalAlpha *= fade(t, c); ctx.fillStyle = night > 0.5 ? "#0b141b" : K; ctx.fillRect(80, 306, 236, 92); big(hhmm(hh), 198, 377, 84, { align: "center", color: Y }); }
}

/* ---------- 4. the crash ---------- */
function sCrash(t, d, cues) {
  const s = at(cues, 1, 1.35), x = at(cues, 2, 5.2) + 1.1, back = at(cues, 4, 9.8) + 0.3, no = at(cues, 5, 11.5), why = at(cues, 6, 14.3) - 0.4;
  const on = s + 1.3, lost = t >= x && t < back, runs = t >= on && t < x + 0.7;
  const clock = t < on ? "12:00" : t < x ? "12:05" : t < back ? "12:20" : t < no + 0.6 ? "12:21" : "13:21";
  const pulse = (a) => (t >= a ? Math.max(0, 1 - (t - a) / 1.2) : 0), g = "sensor.grid_power", h = "switch.dehumidifier";
  const wires = t >= on - 0.2 && t < on + 2 ? [{ from: g, to: h, k: outCubic(seg(t, on - 0.2, on + 0.3)) }] : t >= x + 0.3 && t < x + 2.2 ? [{ from: g, to: h, k: outCubic(seg(t, x + 0.3, x + 0.8)), bad: true }] : [];
  house({ t, night: 0, sun: 0.5, wires, labels: [g, h], dev: { "sensor.solar_power": { on: 1, glow: pulse(s), big: t > s && t < s + 1.5 }, [g]: { on: !lost, lost: lost ? outCubic(seg(t, x, x + 0.3)) || 0.01 : 0, glow: lost ? 0.5 + pulse(x) * 0.8 : pulse(back), big: 1 }, [h]: { on: runs, glow: runs ? pulse(on) : t > no ? 0.35 + 0.35 * Math.sin(t * 5) : 0, big: 1 } } },
  cam(cam([500, 295, 1.28], [300, 395, 2.0], (t - on + 1.2) / 1.8), [240, 395, 2.0], (t - why + 0.3) / 0.7), t >= x && t < x + 0.5 ? 1 - (t - x) / 0.5 : 0);
  ctx.fillStyle = K; ctx.fillRect(80, 56, 214, 84); big(clock, 187, 121, 76, { align: "center", color: lost ? "#ff7a63" : Y });
  if (t > x && t < back) sign("Meter lost", 310, 117, 58, fade(t, x, 0.25), { fill: R });
  if (t >= back && t < no) sign("Meter is back", 310, 117, 58, fade(t, back, 0.25), { fill: G });
  if (t >= no) sign("Dehumidifier: still off", 310, 117, 58, fade(t, no + 0.3, 0.3), { fill: R });
  const k = fade(t, why, 0.4);
  if (k > 0) {
    ctx.save(); ctx.translate(rise(k) * 3, 0); panel(700, 190, 500, 400, { r: 0, fill: PAPER, stroke: K, lw: 3, alpha: k }); ctx.globalAlpha *= k;
    say("The automation waits for", 732, 246, 28); mono('from: "off"', 732, 296, { size: 27, weight: 700 }); mono('to: "on"', 980, 296, { size: 27, weight: 700 });
    say("What happened", 732, 372, 28); mono("unavailable", 732, 422, { size: 27, weight: 700, color: R }); arrow(930, 413, 968, 413, 1, K); mono("on", 984, 422, { size: 27, weight: 700 });
    ctx.fillStyle = R; ctx.fillRect(702, 478, 496, 110); big("It never matches.", 732, 548, 48, { color: "#fff" }); ctx.restore();
  }
}

/* ---------- 5. one command ---------- */
function sCheck(t, d, cues) {
  fillAll(FLOOR);
  const a = at(cues, 1, 3.2), b = at(cues, 2, 6.2);
  ctx.fillStyle = K; ctx.fillRect(80, 64, 1120, 104); mono("$", 112, 131, { size: 40, color: Y }); mono(typed("crashtest check .", seg(t, 0.4, 1.4)), 156, 131, { size: 40, color: "#fff", weight: 600 });
  const bar = inOut(seg(t, 1.5, a + 0.2)); ctx.fillStyle = Y; ctx.fillRect(80, 168, 1120 * bar, 10);
  [[a, "binary_sensor.garage_door does not exist", "The alarm for an open garage has been deaf since the rename", 0],
   [a + 1.45, "The dehumidifier does not come back", "Expected on. Got off.", 0],
   [b + 0.5, "House consumption breaks without the solar sensor", "The template adds up a value that is gone", 1]].forEach(([at0, title, more, risk], i) => {
    const k = fade(t, at0, 0.35), y = 214 + i * 134 + rise(k); if (k <= 0) return;
    ctx.save(); ctx.globalAlpha *= k; ctx.fillStyle = PAPER; ctx.fillRect(80, y, 1120, 116); ctx.fillStyle = risk ? Y : R; ctx.fillRect(80, y, 14, 116);
    mark(154, y + 58, 28, "lost", { burst: outBack(seg(t, at0 + 0.1, at0 + 0.5)) }); big(title, 212, y + 52, 38, { spacing: "0px" }); say(more, 212, y + 92, 27, { color: SOFT });
    say(risk ? "At risk" : "Broken", 1168, y + 52, 28, { align: "right", weight: 700, color: risk ? "#7d5c00" : R }); ctx.restore();
  });
  tape(652);
}

/* ---------- 6. every pull request ---------- */
function sCi(t, d, cues) {
  fillAll(Y);
  const a = at(cues, 1, 2.3), b = at(cues, 2, 5.4), turn = seg(t, a + 0.2, a + 2), ok = t > a + 2, k0 = fade(t, 0.2, 0.5);
  ctx.save(); ctx.translate(0, rise(k0)); ctx.globalAlpha *= k0; ctx.fillStyle = PAPER; ctx.fillRect(80, 66, 1120, 536); ctx.strokeStyle = K; ctx.lineWidth = 3; ctx.strokeRect(80, 66, 1120, 536);
  big("Dehumidifier: survive a glitch of the meter", 120, 132, 42, { spacing: "0px" }); say("wants to merge 1 commit into main", 120, 170, 26, { color: SOFT });
  ctx.fillStyle = "#fbe3de"; ctx.fillRect(120, 200, 1040, 42); ctx.fillStyle = "#d9f2e4"; ctx.fillRect(120, 242, 1040, 42);
  mono('- from: "off"   to: "on"', 138, 229, { size: 23 }); mono('+ to: "on"', 138, 271, { size: 23 });
  const k = fade(t, a, 0.3);
  if (k > 0) { ctx.globalAlpha = k0 * k; mark(150, 346, 27, "on", { spin: inOut(turn) * 14 }); if (ok) { dot(150, 346, 29, G); check(150, 346, 27, "#fff", seg(t, a + 2, a + 2.3)); } big("CrashTest", 200, 360, 42, { spacing: "0px" }); say(ok ? "8 of 8 scenarios passed" : `plays ${1 + Math.floor(turn * 7.99)} of 8 scenarios`, 388, 359, 32, { weight: 700, color: ok ? G : SOFT }); ctx.globalAlpha = k0; }
  const q = fade(t, b, 0.4);
  if (q > 0) { ctx.save(); ctx.globalAlpha *= q; ctx.translate(0, rise(q)); say("What changes in the house", 120, 440, 30, { weight: 700 }); ctx.fillStyle = "#d9f2e4"; ctx.fillRect(120, 462, 1040, 50); mono("+ 12:07  switch.turn_on  switch.dehumidifier", 138, 496, { size: 26, weight: 600 }); mono("1 of 8 stories change", 138, 556, { size: 23, color: SOFT }); ctx.restore(); }
  ctx.restore();
}

/* ---------- 7. when to use it ---------- */
function sUses(t, d, cues) {
  fillAll(FLOOR);
  [["Before a big cleanup", at(cues, 0, 0.5)], ["Before an upgrade", at(cues, 1, 2.3)], ["After every bad surprise", at(cues, 2, 3.7)]].forEach(([s, a], i) => {
    const k = fade(t, a, 0.35), y = 200 + i * 170; mark(140, y - 30, 54, i === 2 ? (t > a + 1.9 ? "on" : "lost") : "on", { burst: i === 2 ? 1 - outCubic(seg(t, a + 1.4, a + 1.9)) : 0, spin: t * 0.6, alpha: k }); big(s, 236 + rise(k) * 2, y, 104, { alpha: k, spacing: "-2px" });
  });
  tape(652);
}

/* ---------- 8. the end ---------- */
function sEnd(t, d, cues) {
  const b = at(cues, 1, 3.2), up = inOut(seg(t, b - 0.5, b + 0.3)), dev = { "light.living_room": { on: 1 }, "light.kitchen": { on: 1 }, "light.hall": { on: 1 }, "light.garden": { on: 1 }, "sensor.grid_power": { on: 1 }, "lock.front_door": { on: 1 }, "valve.main_water": { on: 1 }, "switch.dehumidifier": { on: 1 } };
  house({ t, night: 1, dev }, cam([500, 295, 1.28], [500, 330, 1.5], t / d));
  if (up <= 0) return;
  ctx.save(); ctx.globalAlpha *= up; ctx.fillStyle = Y; ctx.fillRect(0, H * (1 - up), W, H); ctx.translate(0, (1 - up) * 200);
  mark(136, 128, 44, "on", { spin: t * 0.5 }); big("CrashTest Home", 204, 146, 52);
  big("Break your smart home", 80, 290, 108, { spacing: "-2px" }); big("before it breaks on you.", 80, 396, 108, { spacing: "-2px", alpha: fade(t, b + 1.1) });
  ctx.globalAlpha *= fade(t, b + 2, 0.5); ctx.fillStyle = K; ctx.fillRect(80, 470, 1120, 84); mono("github.com/mmornati/crashtest-home", 112, 523, { size: 32, color: "#fff", weight: 600 });
  say("Free and open source. Voice: elevenlabs.io", 80, 614, 28); ctx.restore();
}

VIDEO.create({
  title: { en: "Break your smart home before it breaks on you (voice: elevenlabs.io)" }, kicker: { en: "CrashTest Home in 90 seconds" }, langs: ["en"],
  theme: { bg: K, bg2: K, panel: "#1e2c36", panel2: "#2a3b48", line: "#8b9aa2", ink: "#ffffff", soft: "#d5dfe4", faint: "#9fb0b7", accent: R, good: G, bad: R, warn: Y },
  fonts: ['500 20px "Barlow Semi Condensed"', '600 20px "Barlow Semi Condensed"', '700 20px "Barlow Semi Condensed"', '800 20px "Barlow Semi Condensed"'],
  background: () => fillAll(K), poster: "crash",
  scenes: { night: sNight, problem: sProblem, idea: sIdea, crash: sCrash, check: sCheck, ci: sCi, uses: sUses, end: sEnd },
});
