const root = document.querySelector<HTMLElement>(".replay")!;
const scenes = [...root.querySelectorAll<SVGGElement>("[data-scene]")];
const fades = [...root.querySelectorAll<SVGGElement>("[data-fade]")].map(el => {
  const [start,end] = el.dataset.fade!.split(" ").map(Number);
  return { el, start, end, chapter: el.closest<SVGGElement>("[data-scene]")!.dataset.scene };
});
const probes = root.querySelectorAll<SVGGElement>("[data-probe]");
const targets = root.querySelectorAll<SVGGElement>("[data-focus]");
const ramp = (value: number) => Math.max(0, Math.min(1, value));
export function paint(name: string, t: number, frame: number, changed: boolean) {
  if (changed) {
    for (const scene of scenes) {
      scene.style.display = scene.dataset.scene!.split(" ").includes(name) ? "inline" : "none";
    }
    root.querySelectorAll<SVGElement>("[data-cue]").forEach(el => {
      el.classList.toggle("current", Number(el.dataset.cue) === frame);
    });
    root.querySelectorAll<SVGElement>("[data-sample]").forEach(el => {
      el.style.display = Number(el.dataset.sample) === frame ? "" : "none";
    });
  }
  for (const fade of fades) {
    if (fade.chapter === name) fade.el.style.opacity = String(ramp((t-fade.start)/(fade.end-fade.start)));
  }
  if (name === "placement") {
    root.querySelectorAll<SVGElement>("[data-drop]").forEach(el => {
      const p = ramp((t-Number(el.dataset.drop)) / .66);
      el.style.opacity = String(ramp(p*3));
      el.setAttribute("transform", "translate(0 " + (-54 * (1-p)**3) + ")");
    });
  } else if (name === "routing") {
    root.querySelectorAll<SVGElement>("[data-draw]").forEach(el => {
      el.style.strokeDashoffset = String(1-ramp((t-Number(el.dataset.draw))/.8));
    });
    const width = 267*ramp((t-2)/.8);
    const clip = root.querySelector("[data-trunk]")!;
    clip.setAttribute("x", String(798-width));
    clip.setAttribute("width", String(width));
  } else if (name === "pours") {
    root.querySelectorAll("[data-flood]").forEach(el => {
      el.setAttribute("r", String(320*ramp(t/.9)));
    });
  } else if (name === "checks") {
    const rise = 99*ramp((t-1)/.6);
    root.querySelectorAll("[data-branch]").forEach(el => {
      el.setAttribute("d", `M145 462L${419-rise} ${188+rise}V188`);
    });
    root.querySelector<SVGElement>("[data-before]")!.style.opacity = String(1-ramp(rise/10));
  } else if (name === "rf") {
    // Move the probe down the feed. The saved field samples never interpolate.
    const p = ramp((t-frame)/.68);
    const x = 405 - 39*ramp(p*3);
    const y = 280 + 19*ramp(p*6-1) + 96*ramp((p*3-1)/2);
    probes[frame].setAttribute("transform", `translate(${x} ${y})`);
  } else if (name === "thermal") {
    const scale = 1 + 2.5*(1-ramp((t-frame)*3))**2;
    targets[frame].setAttribute("transform", `scale(${scale})`);
  }
}
