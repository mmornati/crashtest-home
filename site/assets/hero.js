/* Plays what the engine recorded (runs.js) in the house (house.js). */
"use strict";
(function () {
const STORY = [
  { name: "Lose the meter for a minute", what: "It is noon and sunny. The dehumidifier runs on free power. Then the power meter drops out, and comes back a minute later.",
    bad: "The dehumidifier never comes back.", why: "Its automation waits for the surplus to go from off to on. After a glitch, it goes from unavailable to on. Nobody notices, until the cellar smells." },
  { name: "Unplug the Zigbee stick", what: "Somebody walks through the hall, the light comes on. Then the stick dies, and eleven devices with it.",
    bad: "The hall light stays on.", why: "The automation waits for “no motion”. A dead sensor never says it. Three hours later, it is still waiting." },
  { name: "Flood the cellar at 3 a.m.", what: "Everybody sleeps. The leak sensor gets wet.",
    good: "Valve closed, phone rings.", why: "This one works, and it stays that way: the scenario is played again on every change." },
  { name: "Leave the garage open", what: "It is bedtime. The house locks itself, and should tell you about the garage.",
    bad: "Nobody is told.", why: "The sensor was renamed months ago. The automation still asks for the old name, and gets no answer." },
];
const ALIAS = { "binary_sensor.solar_surplus": "sensor.grid_power" }, QUIET = matchMedia("(prefers-reduced-motion: reduce)").matches;
const $ = (id) => document.getElementById(id), canvas = $("house"), ctx = canvas.getContext("2d"), log = $("log"), clock = $("clock"), verdict = $("verdict");
const clamp = (v) => Math.max(0, Math.min(1, v)), ease = (k) => 1 - (1 - k) ** 3;

/* When to show each event: time races from one moment to the next, then slows down so that people can read. */
function plan(run) {
  let real = 0.9, last = 0; const frames = [{ real: 0, at: 0 }, { real, at: 0 }], shown = [];
  const move = (at) => { if (at > last) { real += 0.5 + Math.min(1.1, (at - last) / 900); frames.push({ real, at }); last = at; } };
  const byN = new Map(run.events.map((e) => [e.n, e])), root = (e) => { while (e.cause != null && byN.has(e.cause)) e = byN.get(e.cause); return e; };
  const mass = run.events.filter((e) => e.new === "unavailable" && e.cause == null).length > 4;
  for (const e of run.events) {
    move(e.at);
    const first = e.kind === "state" && e.cause == null, lost = e.new === "unavailable", many = mass && lost;
    const visible = e.kind !== "state" || (first && !(shown.length && shown.at(-1).kind === "call" && shown.at(-1).ids.includes(e.ids[0])));
    shown.push({ ...e, real, visible, many, root: root(e) });
    if (visible) real += many ? 0.13 : 0.75;
    frames.push({ real, at: e.at });
  }
  real += 0.5; move(run.end); real += 0.4;
  const checks = run.checks.map((c) => { const k = { ...c, real }; real += 0.7; return k; });
  frames.push({ real, at: run.end });
  return { shown, checks, frames, end: real, mass };
}
const plans = RUNS.map(plan);

function light(date) { // how dark it is, and where the sun stands: rough, for a house at 48° north
  const h = date.getHours() + date.getMinutes() / 60, summer = Math.cos(((date.getMonth() + date.getDate() / 30 - 5.7) / 12) * 2 * Math.PI), rise = 7.2 - summer * 1.4, set = 19 + summer * 2.6;
  return { night: clamp(Math.max((rise + 0.4 - h) / 0.8, (h - set + 0.4) / 0.8)), sun: clamp((h - rise) / (set - rise)) };
}

let current = 0, began = 0, done = false, lines = 0, frame = 0;
function state(run, p, r) {
  const dev = {}, now = {}, labels = [], wires = [];
  for (const id in House.SPOTS) now[id] = run.before[id];
  const touched = {};
  for (const e of p.shown) {
    if (e.real > r) break;
    if (e.kind === "state") for (const id of e.ids) { now[id] = e.new; touched[id] = e.real; }
    if (e.kind === "call") {
      const from = ALIAS[e.root.ids?.[0]] || e.root.ids?.[0];
      for (const to of e.ids) if (House.SPOTS[to]) { touched[to] = e.real; if (House.SPOTS[from] && from !== to && r < e.real + 4) wires.push({ from, to, k: ease(clamp((r - e.real) / 0.6)), bad: now[from] === "unavailable" }); }
    }
  }
  for (const id in House.SPOTS) {
    const v = now[id], age = r - (touched[id] ?? -99), d = id.split(".")[0];
    dev[id] = { on: v === "on" || v === "locked" || (d === "cover" && v === "closed") || (d === "valve" && v === "closed") || (d === "sensor" && touched[id] != null && v !== "unavailable"),
      closed: v === "closed", lost: v === "unavailable" ? ease(clamp(age / 0.35)) || 0.01 : 0, glow: age >= 0 ? Math.max(0, 1 - age / 1.4) : 0, big: age >= 0 && !(p.mass && v === "unavailable") };
    if (touched[id] != null && (!p.mass || ["light.hall", "binary_sensor.hall_motion"].includes(id))) labels.push(id);
  }
  return { dev, wires, labels: labels.slice(0, 6), now };
}

function show(r) {
  const run = RUNS[current], p = plans[current]; r = Math.min(r, p.end);
  let i = p.frames.findIndex((f) => f.real >= r); if (i < 1) i = 1;
  const a = p.frames[i - 1], b = p.frames[i], at = a.at + (b.at - a.at) * (b.real > a.real ? clamp((r - a.real) / (b.real - a.real)) : 1);
  const date = new Date(new Date(run.start).getTime() + at * 1000), s = state(run, p, r), sky = light(date);
  clock.textContent = date.toTimeString().slice(0, 8);
  const box = canvas.getBoundingClientRect(), dpr = Math.min(2, devicePixelRatio || 1), w = Math.round(box.width * dpr), h = Math.round(box.width * 0.576 * dpr);
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  const skyColor = House.mix("#eef2f2", "#14202a", sky.night); ctx.fillStyle = skyColor; ctx.fillRect(0, 0, w, h);
  ctx.save(); ctx.scale(w / 1000, w / 1000);
  const hit = p.shown.findLast?.((e) => e.new === "unavailable" && e.cause == null && e.real <= r); // the impact shakes the camera
  if (hit && r - hit.real < 0.4) { const k = 1 - (r - hit.real) / 0.4; ctx.translate(Math.sin(r * 90) * 5 * k, Math.cos(r * 70) * 4 * k); }
  const leak = s.now["binary_sensor.cellar_leak"] === "on";
  House.draw(ctx, { t: performance.now() / 1000, ...s, ...sky, sky: skyColor, water: leak ? 0.25 + 0.5 * clamp((r - 1) / 3) : 0, garage: s.now["binary_sensor.garage_door_contact"] === "on" ? 1 : 0 });
  ctx.restore();
  $("stage").classList.toggle("night", sky.night > 0.5);
  const want = [...p.shown.filter((e) => e.visible && !(e.many && e !== p.shown.find((x) => x.many))), ...p.checks].filter((e) => e.real <= r);
  for (; lines < want.length; lines++) {
    const e = want[lines], li = document.createElement("li"), time = document.createElement("time");
    time.textContent = new Date(new Date(run.start).getTime() + e.at * 1000).toTimeString().slice(0, 5);
    li.className = "got" in e ? (e.ok ? "pass" : "fail") : e.new === "unavailable" ? "lost" : e.kind;
    li.append(time, "got" in e ? (e.ok ? `As expected: ${e.text}` : `Expected ${e.text}. Got ${e.got}.`) : e.many ? "Zigbee is lost: 11 devices" : e.text); log.append(li); log.scrollTop = log.scrollHeight;
  }
  if (r >= p.end && !done) finish();
}
function finish() {
  done = true; const s = STORY[current];
  verdict.className = s.bad ? "fail" : "pass"; verdict.querySelector("strong").textContent = s.bad || s.good; verdict.querySelector("p").textContent = s.why; verdict.hidden = false; $("what").hidden = true;
  document.querySelectorAll("#tests button")[current].dataset.seen = s.bad ? "fail" : "pass";
}
function start(i) {
  current = i; began = performance.now(); done = false; lines = 0; log.replaceChildren(); verdict.hidden = true; $("what").hidden = false; $("what").textContent = STORY[i].what;
  document.querySelectorAll("#tests button").forEach((b, k) => b.setAttribute("aria-pressed", k === i));
  if (QUIET) show(1e9);
}
let visible = true, seen = false; // the first test waits for a reader
new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) { if (!seen) began = performance.now(); seen = true; loop(); } }, { threshold: 0.3 }).observe(canvas);
function loop() { cancelAnimationFrame(frame); if (!visible) return; show(QUIET ? 1e9 : (performance.now() - began) / 1000); if (!QUIET) frame = requestAnimationFrame(loop); }
STORY.forEach((s, i) => {
  const b = document.createElement("button"); b.type = "button"; b.textContent = s.name; b.onclick = () => { start(i); loop(); }; $("tests").append(b);
});
addEventListener("resize", () => visible && loop());
const asked = Number(new URLSearchParams(location.search).get("test"));
document.fonts.load('700 17px "Barlow Semi Condensed"').then(() => { start(asked >= 1 && asked <= 4 ? asked - 1 : 0); loop(); });
window.showTest = (i, r) => { start(i); began = performance.now() - r * 1000; show(r); };
})();
