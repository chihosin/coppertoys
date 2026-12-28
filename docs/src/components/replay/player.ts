export {};
// Every frame can be evaluated independently, including when scrubbing backwards.
const root = document.querySelector<HTMLElement>(".replay")!;
const { paint } = root.classList.contains("motion")
  ? await import("../motion/animate")
  : await import("./classic");
const chapters = [...root.querySelectorAll<HTMLButtonElement>("[data-chapter]")];
const notes = [...root.querySelectorAll<HTMLElement>(".notes")];
const cues = notes.map(panel => [...panel.querySelectorAll("button")]);
const slider = root.querySelector<HTMLInputElement>("input[type=range]")!;
const toggle = root.querySelector<HTMLButtonElement>(".toggle")!;
const clock = root.querySelector("time")!;
const rate = root.querySelector<HTMLSelectElement>(".transport select");
const duration = Number(slider.max);
const span = duration / chapters.length;
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
let position = 0;
let chapter = -1;
let beat = -1;
let playing = false;
let last = 0;
let request = 0;

const stamp = (seconds: number) => [Math.floor(seconds/60), Math.floor(seconds%60)]
  .map(n => String(n).padStart(2,"0")).join(":");
const select = (buttons: HTMLButtonElement[], index: number) =>
  buttons.forEach((button,i) => button.setAttribute("aria-pressed", String(i === index)));

function render(seconds: number) {
  position = Math.max(0, Math.min(duration, seconds));
  const index = Math.min(Math.floor(position / span), chapters.length - 1);
  const name = chapters[index].dataset.chapter!;
  const count = cues[index].length;
  const t = (position / span - index) * count;
  const frame = Math.min(Math.floor(t), count - 1);
  const changed = chapter !== index || beat !== frame;
  if (changed) {
    if (chapter !== index) {
      select(chapters,index);
      notes.forEach((panel,i) => panel.hidden = i !== index);
    }
    chapter = index;
    beat = frame;
    select(cues[index],frame);
    slider.setAttribute("aria-valuetext", chapters[index].innerText + " " + cues[index][frame].innerText);
  }
  slider.value = String(position);
  const label = stamp(position) + " / " + stamp(duration);
  if (clock.textContent !== label) clock.textContent = label;

  paint(name, t, frame, changed, position);
}

function tick(now: number) {
  render(position + Math.max(0,now-last)*Number(rate?.value ?? 1)/1000);
  last = now;
  if (position === duration) play(false);
  else request = requestAnimationFrame(tick);
}

function play(on: boolean) {
  cancelAnimationFrame(request);
  playing = on;
  toggle.classList.toggle("playing",on);
  toggle.setAttribute("aria-label", (on ? toggle.dataset.pause : toggle.dataset.play)!);
  if (on && position === duration) render(0);
  if (on && !document.hidden) {
    last = performance.now();
    request = requestAnimationFrame(tick);
  }
}

function jump(index: number, frame?: number) {
  const offset = frame === undefined ? (reduced.matches ? .90 : 0) : (frame+.90)/cues[index].length;
  render(span * (index+offset));
  play(frame === undefined && !reduced.matches);
}

function openChapter() {
  const index = chapters.findIndex(button => button.dataset.chapter === location.hash.slice(1));
  if (index >= 0 || chapter === -1 || !location.hash) jump(Math.max(0,index));
}

chapters.forEach((button,i) => button.addEventListener("click", () => {
  if (location.hash === "#" + button.dataset.chapter) jump(i);
  else location.hash = button.dataset.chapter!;
}));
cues.forEach((rows,i) => rows.forEach((button,j) => button.addEventListener("click", () => jump(i,j))));
slider.addEventListener("input", () => { play(false); render(slider.valueAsNumber); });
toggle.addEventListener("click", () => play(!playing));
root.querySelector(".restart")!.addEventListener("click", () => { render(0); play(true); });
document.addEventListener("visibilitychange", () => play(playing));
reduced.addEventListener("change", () => play(false));
window.addEventListener("hashchange", openChapter);
openChapter();
