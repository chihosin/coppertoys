import { paint } from "./animate";
import { chapters, chapterSeconds, sequencePosition, sequenceRate } from "./chapters";

const panel = document.querySelector<HTMLElement>(".showcase")!;
const toggle = panel.querySelector<HTMLButtonElement>(".run")!;
const tabs = [...panel.querySelectorAll<HTMLButtonElement>(".scene")];
const notes = panel.parentElement!.querySelectorAll<HTMLElement>("[data-note]");
const expand = panel.querySelector<HTMLAnchorElement>(".monitor a")!;
const label = expand.querySelector("span")!;
const fullLabel = label.textContent;
const stamp = expand.querySelector("time")!;
const duration = stamp.textContent;
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const sequence = panel.dataset.sequence === "true";
const cuts = sequence ? chapters.map((cut, i) => ({
  ...cut, start: i * chapterSeconds, end: (i+1) * chapterSeconds,
})) : chapters;
let selected = 0;
let time: number = chapters[0].still;
let running = panel.dataset.autoplay === "true" && !reduced.matches;
let onscreen = false;
let last = 0;
let request = 0;
let previous = "";

function draw() {
  const { id, start, end, beats } = cuts[selected];
  const t = (time/chapterSeconds-selected)*beats;
  const frame = Math.min(beats-1, Math.floor(t));
  const key = id+frame;
  paint(id, t, frame, key !== previous, time);
  previous = key;
  tabs[selected].style.setProperty("--progress", String((time-start)/(end-start)));
}

function tick(now: number) {
  const elapsed = Math.max(0, now-last)/1000;
  last = now;
  if (sequence) {
    const next = sequencePosition(time + elapsed * sequenceRate);
    if (next.index !== selected) select(next.index);
    time = next.time;
  } else {
    time = Math.min(time + elapsed, cuts[selected].end);
    if (time === cuts[selected].end) running = false;
  }
  draw();
  if (running) request = requestAnimationFrame(tick);
  else sync();
}

function sync() {
  cancelAnimationFrame(request);
  toggle.classList.toggle("running",running);
  toggle.setAttribute("aria-label", (running ? toggle.dataset.pause : toggle.dataset.play)!);
  if (running && onscreen && !document.hidden) {
    last = performance.now();
    request = requestAnimationFrame(tick);
  }
}

toggle.addEventListener("click", () => {
  running = !running;
  if (!sequence && time === cuts[selected].end) {
    time = cuts[selected].start;
    draw();
  }
  sync();
});
function select(index: number) {
  selected = index;
  tabs.forEach(btn => btn.setAttribute("aria-pressed",String(btn === tabs[index])));
  const cut = cuts[index];
  for (const note of notes) note.hidden = note.dataset.note !== cut.id;
  expand.hash = index ? cut.id : "";
  label.textContent = index ? expand.dataset.jump! : fullLabel;
  const seconds = index * chapterSeconds;
  stamp.textContent = index ? [Math.floor(seconds/60),seconds%60].map(n => String(n).padStart(2,"0")).join(":") : duration;
}

tabs.forEach((tab,index) => tab.addEventListener("click", () => {
  select(index);
  const cut = cuts[index];
  running = !reduced.matches;
  time = running ? cut.start : cut.still;
  draw();
  sync();
}));
reduced.addEventListener("change", () => { running=false; sync(); });
document.addEventListener("visibilitychange", sync);
new IntersectionObserver(([entry]) => {
  onscreen = entry.isIntersecting;
  sync();
}).observe(panel);

if (running) time = 0;
draw();
sync();
