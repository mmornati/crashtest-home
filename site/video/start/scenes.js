/* The quick start. Each scene is a pure function of its time. Commands and outputs are those of docs/start.md, played on examples/maple-house. */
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

/* The head of a step: its number on a block, and what to do. */
function step(n, title, t) { const k = fade(t, 0.15, 0.35); ctx.save(); ctx.globalAlpha *= k; ctx.fillStyle = Y; ctx.fillRect(80, 52, 92, 92); big(String(n), 126, 125, 78, { align: "center" }); big(title, 200 + rise(k), 122, 70); ctx.restore(); }
function term(x, y, w, h) { ctx.fillStyle = K; ctx.fillRect(x, y, w, h); }
const prompt = (s, x, y, k, size = 25) => { if (k <= 0) return; mono("$", x, y, { size, color: Y }); mono(typed(s, k), x + size, y, { size, color: "#fff", weight: 600 }); };
function button(s, x, y, o = {}) { const w = measure(s, 26, 700, F) + 36; ctx.fillStyle = o.fill || PAPER; ctx.fillRect(x, y, w, 50); ctx.strokeStyle = o.color || K; ctx.lineWidth = 3; ctx.strokeRect(x, y, w, 50); say(s, x + 18, y + 34, 26, { weight: 700, color: o.color || K }); return w; }

/* ---------- 0. what you need ---------- */
function sReady(t, d, cues) {
  fillAll(Y); const a = at(cues, 1, 3.7);
  big("Your first crash test", 80, 190, 118, { spacing: "-2px", alpha: fade(t, 0.2) });
  sign("in ten minutes", 80, 330, 118, fade(t, 1.5, 0.4));
  [["Docker", 0.55], ["A terminal", 1.45], ["A copy of your config", 2.3]].forEach(([s, dt], i) => { const k = fade(t, a + dt, 0.3), x = [80, 360, 690][i]; mark(x + 30, 482, 28, "on", { alpha: k, spin: (1 - outCubic(k)) * 2 }); say(s, x + 74, 494, 40, { weight: 700, alpha: k }); });
  say("Plus the first download, about 700 MB", 80, 590, 28, { alpha: fade(t, a + 3.2) }); tape(652);
}

/* ---------- 1. get the app ---------- */
function sGet(t, d, cues) {
  fillAll(FLOOR); step(1, "Get the app", t); const v = at(cues, 1, 3), r = at(cues, 2, 6.9), k = fade(t, 1.1, 0.4);
  ctx.save(); ctx.globalAlpha *= k; term(80, 190, 1120, 250); ctx.restore();
  const L = ["crashtest() {", '  docker run --rm -e HA_TOKEN --user "$(id -u):$(id -g)" -v "$PWD:/work" \\', '    ghcr.io/mmornati/crashtest-home:2026.12.4 "$@"', "}"];
  L.forEach((s, i) => mono(typed(s, seg(t, 1.3 + i * 0.3, 1.8 + i * 0.3)), 112, 244 + i * 44, { size: 22, color: "#fff" }));
  const b = fade(t, v + 0.9, 0.35);
  if (b > 0) { ctx.save(); ctx.globalAlpha *= b; const x = 112 + measure("    ghcr.io/mmornati/crashtest-home:", 22, 400, MONO), w = measure("2026.12.4", 22, 400, MONO); ctx.strokeStyle = Y; ctx.lineWidth = 4; ctx.strokeRect(x - 7, 305, w + 14, 38); line([[x + w / 2, 343], [x + w / 2, 372]], Y, 4); say("Your version: Settings, About", x + w / 2, 402, 28, { align: "center", color: Y, weight: 700 }); ctx.restore(); }
  const q = fade(t, r - 0.1, 0.3); if (q > 0) { ctx.save(); ctx.globalAlpha *= q; term(80, 464, 1120, 130); ctx.restore(); prompt("crashtest --version", 112, 518, seg(t, r, r + 0.9)); mono("CrashTest Home 1.0.0", 112, 564, { size: 25, color: "#7fd6ab", alpha: fade(t, r + 1.4, 0.2) }); }
  tape(652);
}

/* ---------- 2. bring your devices ---------- */
function sDevices(t, d, cues) {
  fillAll(FLOOR); step(2, "Bring your devices", t); const tok = at(cues, 1, 3.4), imp = at(cues, 2, 7), q = at(cues, 3, 9.5), del = at(cues, 4, 13.9);
  const k = fade(t, tok - 0.1, 0.35), gone = t > del + 1;
  if (k > 0) {
    ctx.save(); ctx.globalAlpha *= k; ctx.fillStyle = PAPER; ctx.fillRect(80, 184, 1120, 104); ctx.fillStyle = gone ? G : Y; ctx.fillRect(80, 184, 14, 104);
    say("Home Assistant:  your profile,  Security,  Long-lived access tokens", 124, 226, 28, { color: SOFT });
    mono("eyJhbGciOi••••••••••••••••", 124, 266, { size: 25, color: gone ? "#9fb0b7" : K }); if (t > del + 0.7) line(partial([[118, 258], [520, 258]], seg(t, del + 0.7, del + 1.1)), R, 5);
    say(gone ? "Deleted" : "An administrator's token", 1170, 266, 28, { align: "right", weight: 700, color: gone ? G : K }); ctx.restore();
  }
  const m = fade(t, imp - 0.2, 0.3);
  if (m > 0) {
    ctx.save(); ctx.globalAlpha *= m; term(80, 308, 1120, 142); ctx.restore();
    prompt("crashtest import http://192.168.1.10:8123 \\", 112, 354, seg(t, imp, imp + 0.9), 22); mono(typed("    --config config -o config/crashtest", seg(t, imp + 0.9, imp + 1.6)), 112, 388, { size: 22, color: "#fff", weight: 600 });
    mono("config/crashtest/devices.json: 39 entities, without addresses or keys.", 112, 428, { size: 21, color: "#7fd6ab", alpha: fade(t, q + 0.9, 0.2) });
  }
  const h = fade(t, q - 0.2, 0.35);
  if (h > 0) {
    ctx.save(); ctx.globalAlpha *= h; mark(150, 548, 46, "on", { spin: t * 0.5 }); say("CrashTest", 212, 560, 34, { weight: 800 });
    say("Home Assistant", 1130, 560, 34, { weight: 800, align: "right" }); mark(1166, 548, 30, "on");
    for (let i = 0; i < 5; i++) { const u = ((t - q) * 0.55 + i / 5) % 1; dot(370 + u * 510, 530, 8, Y, { alpha: 1 }); dot(880 - u * 510, 566, 8, G, { alpha: 1 }); }
    say("questions", 625, 510, 26, { align: "center", color: SOFT }); say("answers", 625, 604, 26, { align: "center", color: SOFT }); ctx.restore();
  }
  tape(652);
}

/* ---------- 3. write a test ---------- */
function sTest(t, d, cues) {
  const o = at(cues, 1, 3.6), lo = at(cues, 2, 6.6), ba = at(cues, 3, 8.9), wh = at(cues, 4, 11.7), ex = at(cues, 5, 13), ck = at(cues, 6, 15.8);
  const lost = t > lo + 0.9 && t < ba + 1.1, g = "sensor.grid_power", h = "switch.dehumidifier", on = t > 1.6 && t < lo + 1.5;
  ctx.save(); ctx.beginPath(); ctx.rect(0, 164, W, H); ctx.clip();
  house({ t, night: 0, sun: 0.5, labels: [g, h], dev: { "sensor.solar_power": { on: 1 }, [g]: { on: !lost, lost: lost ? outCubic(seg(t, lo + 0.9, lo + 1.2)) || 0.01 : 0, big: 1, glow: lost ? 0.6 + 0.3 * Math.sin(t * 6) : 0 }, [h]: { on, big: 1, glow: t > wh && t < ck ? 0.4 + 0.4 * Math.sin(t * 5) : 0 } } },
    cam([390, 320, 1.5], [392, 385, 1.9], (t - o) / 2), t > lo + 0.9 && t < lo + 1.4 ? 1 - (t - lo - 0.9) / 0.5 : 0); ctx.restore();
  ctx.fillStyle = FLOOR; ctx.fillRect(0, 0, W, 164); tape(164, 8); step(3, "Write your first test", t);
  const k = fade(t, o + 0.2, 0.4); if (k <= 0) return;
  const clock = t < o + 0.9 ? "12:00" : t < ba + 1.1 ? "12:06" : t < wh ? "12:07" : "13:07";
  ctx.save(); ctx.translate(rise(k) * 3, 0); ctx.globalAlpha *= k; ctx.fillStyle = PAPER; ctx.fillRect(700, 190, 500, 412); ctx.strokeStyle = K; ctx.lineWidth = 3; ctx.strokeRect(700, 190, 500, 412);
  ctx.fillStyle = K; ctx.fillRect(1050, 190, 150, 62); big(clock, 1125, 238, 48, { align: "center", color: lost ? "#ff7a63" : Y });
  const second = t > ex - 0.3; big(second ? "Dehumidifier" : "Grid power", 724, 238, 40, { spacing: "0px" });
  if (!second) { const p = t > lo + 0.5 && t < lo + 0.9, b = t > ba + 0.7 && t < ba + 1.1; lost ? button("Bring it back", 724, 268, { fill: b ? Y : PAPER }) : button("Lose it", 724, 268, { color: R, fill: p ? "#fbe3de" : PAPER }); }
  else { const pr = t > ck + 0.2 && t < ck + 0.6; say("At this moment I expect", 724, 302, 26); say("on", 974, 302, 28, { weight: 800 }); button("Check", 1040, 268, { fill: pr ? Y : PAPER }); }
  ctx.fillStyle = FLOOR; ctx.fillRect(702, 336, 496, 3); say("Your scenario so far", 724, 374, 28, { weight: 800 });
  [["Grid power becomes -1500 W", o + 0.4], ["Wait 6 min", o + 0.9], ["Lose Grid power", lo + 0.9], ["Wait 1 min, bring it back", ba + 1.1], ["Wait 1 h", wh], ["Expect Dehumidifier to be on", ck + 0.6]].forEach(([s, a], i) => { const q = fade(t, a, 0.25); say(s, 724 + rise(q), 408 + i * 27, 23, { alpha: q, color: i === 2 ? R : K, weight: i === 5 ? 800 : 600 }); });
  const v = outCubic(fade(t, ck + 1.1, 0.35)); if (v > 0) { ctx.fillStyle = G; ctx.fillRect(702, 556, 496 * v, 44); say("Saved. That is your test.", 724, 588, 28, { color: "#fff", weight: 800, alpha: v }); }
  ctx.restore();
}

/* ---------- 4. run it ---------- */
function sRun(t, d, cues) {
  const r = at(cues, 1, 3.9), why = at(cues, 2, 5.3), fix = at(cues, 3, 8.8), ok = at(cues, 4, 12.8), again = fix + 1.6, green = t > ok;
  fillAll(FLOOR); step(4, "Run it", t); ctx.save(); ctx.globalAlpha *= fade(t, 0.9, 0.3); term(80, 176, 1120, 230); ctx.restore();
  prompt("crashtest run config config/crashtest/scenarios", 112, 226, t < again ? seg(t, 1.1, 2.3) : seg(t, again, again + 0.9), 27);
  const out = (bad, a) => { const c = bad ? "#ff7a63" : "#7fd6ab", k = fade(t, a, 0.15), title = "The meter drops out for a minute, the dehumidifier comes back"; if (k <= 0) return;
    mono(`${bad ? "FAIL" : "PASS"}  ${title}`, 112, 284, { size: 23, color: c, weight: 700, alpha: k }); mono(bad ? "13:07:00  FAIL  switch.dehumidifier is on  <- off" : "13:07:00  PASS  switch.dehumidifier is on", 148, 328, { size: 23, color: "#fff", alpha: k }); mono(`${bad ? 0 : 1}/1 scenarios passed (HA 2026.12.4)`, 112, 376, { size: 23, color: "#d5dfe4", alpha: k }); };
  if (t < again) out(true, r - 0.1); else out(false, ok - 0.1);
  if (t >= r && t < fix) { big("Red.", 80, 590, 190, { color: R, alpha: fade(t, r, 0.15) }); const k = fade(t, why, 0.3); say("The meter came back.", 480, 520, 42, { weight: 700, alpha: k }); say("The dehumidifier never did.", 480, 576, 42, { weight: 700, alpha: k, color: R }); }
  if (t >= fix && !green) { const k = fade(t, fix, 0.3); ctx.save(); ctx.globalAlpha *= k; say("Dehumidifier on with free solar power", 80, 458, 30, { weight: 700 }); ctx.fillStyle = "#fbe3de"; ctx.fillRect(80, 478, 1120, 50); mono('- entity_id: binary_sensor.solar_surplus, from: "off", to: "on"', 104, 511, { size: 24 }); const q = fade(t, fix + 0.7, 0.3); ctx.globalAlpha *= q; ctx.fillStyle = "#d9f2e4"; ctx.fillRect(80, 528, 1120, 50); mono('+ entity_id: binary_sensor.solar_surplus, to: "on"', 104, 561, { size: 24 }); ctx.restore(); }
  if (green) { big("Green.", 80, 590, 190, { color: G, alpha: fade(t, ok, 0.15) }); line(partial([[650, 530], [700, 582], [800, 464]], seg(t, ok + 0.15, ok + 0.5)), G, 26); }
  tape(652);
}

/* ---------- 5. the end ---------- */
function sEnd(t, d, cues) {
  const b = at(cues, 1, 4), c = at(cues, 2, 5.5), up = inOut(seg(t, b - 0.5, b + 0.2)), dev = {}; for (const id of Object.keys(House.SPOTS)) dev[id] = { on: !/motion|leak/.test(id) };
  house({ t, night: 1, dev }, cam([500, 295, 1.28], [500, 330, 1.5], t / d)); sign("Before every change", 80, 190, 92, fade(t, 1.2, 0.4) * (1 - up), { fill: Y, color: K });
  if (up <= 0) return;
  ctx.save(); ctx.globalAlpha *= up; ctx.fillStyle = Y; ctx.fillRect(0, H * (1 - up), W, H); ctx.translate(0, (1 - up) * 200);
  mark(136, 128, 44, "on", { spin: t * 0.5 }); big("CrashTest Home", 204, 146, 52);
  big("Ten minutes today.", 80, 290, 108, { spacing: "-2px" }); big("Quiet nights after that.", 80, 396, 108, { spacing: "-2px", alpha: fade(t, c) });
  ctx.globalAlpha *= fade(t, c + 0.9, 0.5); ctx.fillStyle = K; ctx.fillRect(80, 470, 1120, 84); mono("mmornati.github.io/crashtest-home", 112, 523, { size: 32, color: "#fff", weight: 600 });
  say("The guide, step by step: docs/start.md. Voice: elevenlabs.io", 80, 614, 28); ctx.restore();
}

VIDEO.create({
  title: { en: "Your first crash test in ten minutes (voice: elevenlabs.io)" }, kicker: { en: "CrashTest Home, quick start" }, langs: ["en"],
  theme: { bg: K, bg2: K, panel: "#1e2c36", panel2: "#2a3b48", line: "#8b9aa2", ink: "#ffffff", soft: "#d5dfe4", faint: "#9fb0b7", accent: R, good: G, bad: R, warn: Y },
  fonts: ['500 20px "Barlow Semi Condensed"', '600 20px "Barlow Semi Condensed"', '700 20px "Barlow Semi Condensed"', '800 20px "Barlow Semi Condensed"'],
  background: () => fillAll(K), poster: "ready",
  scenes: { ready: sReady, get: sGet, devices: sDevices, test: sTest, run: sRun, end: sEnd },
});
