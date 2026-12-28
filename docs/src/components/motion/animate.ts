import { links } from "./plot";

const film = document.querySelector<SVGSVGElement>(".film")!;
const zh = film.dataset.zh === "1";
const preview = film.dataset.preview === "true";
const sequence = film.closest('[data-sequence="true"]');
const shortCut = preview && !sequence;
const el = (id: string) => film.querySelector<SVGElement>("#"+id)!;
const attr = (node: Element, key: string, value: number|string) => {
  if (node.getAttribute(key) !== String(value)) node.setAttribute(key, String(value));
};
const nodes = new Map(Array.from(film.querySelectorAll<SVGElement>("[id]"), node => [node.id, node]));
function opacity(id: string, value: number) {
  const node = nodes.get(id)!;
  attr(node, "opacity", value);
  attr(node, "display", value ? "inline" : "none");
}
const clamp = (n: number) => Math.max(0, Math.min(1,n));
const smooth = (n: number) => clamp(n)**2 * (3-2*clamp(n));
const lerp = (a: number, b: number, p: number) => a+(b-a)*p;
const tags = Array.from(film.querySelectorAll<SVGGElement>("[data-tag]"));
const readout = document.querySelector<HTMLElement>(".readout")!;
const camera = el("camera");
const blocks = Array.from(film.querySelectorAll<SVGGElement>("[data-block]"));
const routes = ["feed","pair"].map(id => Array.from(el(id).querySelectorAll("path")));
const lengths = routes.map(paths => paths.map(path => path.getTotalLength()));

// Seconds, center x/y, magnification and rotation. Keep one board coordinate system
// through the entire sequence, including the registered simulation plots.
type Shot = [number,number,number,number,number?];
const wide = (time: number): Shot => [time,267,286,.82];
const shots: Shot[] = [
  [0,270,295,.79,-12], [2.9,267,286,.85,-3], [4.3,267,277,.71], [6,267,277,.71],
  shortCut ? [8.85,268,288,.835,-9] : wide(8.6), [9,267,249,.9], [10.3,214,63,15], [12,214,63,17],
  [12.85,247,293,.82], [13.6,205,385,2.35], [16,200,443,2.1],
  [16.85,321,212,2.3], [19.9,306,231,2.45],
  [21.6,377.4,204,26], [24,377.4,204,29], wide(25.35), wide(28),
  [29.5,293,423,5.1], [32,293,423,5.55], [33.3,231,476,1.75], [36,223,491,1.93],
  [36.9,340,404,1.24], [38.35,403,397.5,12], [40,403,397.5,13],
  [42,403,401.9,14], [46.7,403,401.9,15], wide(48),
  [49.6,205,438,1.62], [52,205,441,1.72], [53.3,199,493,2.1],
  [56,199,493,2.16], [57.4,205,438,1.6], [59.1,205,438,1.6], wide(60),
  [61.3,267,296,.78], [63.1,315,400,1.22], [65.9,315,400,1.22],
  [67.9,279,196,1.22], [70.15,279,196,1.22], [71.9,267,297,.78],
];

function view(time: number) {
  const index = shots.findIndex(s => s[0] > time);
  const a = shots[index < 0 ? shots.length - 1 : index-1];
  const b = shots[index] ?? a;
  const p = smooth((time-a[0])/(b[0]-a[0] || 1));
  const k = a[3]*(b[3]/a[3])**p;
  // Blend in projected space to keep the target visible during large zooms.
  const f = p*b[3]/lerp(a[3],b[3],p);
  const x = lerp(a[1],b[1],f), y = lerp(a[2],b[2],f);
  const angle = lerp(a[4]||0,b[4]||0,p);
  const tilt = 1-.16*(1-smooth(time/3)) - (shortCut && time<9 ? .09*smooth((time-6)/2.85) : 0);
  attr(camera,"transform",`translate(450 271) scale(${k} ${k*tilt}) rotate(${angle}) translate(${-x} ${-y})`);
  const cos = Math.cos(angle*Math.PI/180), sin = Math.sin(angle*Math.PI/180);
  function project(u: number, v: number) {
    return [450+k*((u-x)*cos-(v-y)*sin),271+k*tilt*((u-x)*sin+(v-y)*cos)];
  }
  return { k, project };
}

const offsets: Record<string,number[]> = {
  fixed: [0,0,0], sim: [-232,-50,0], usb: [226,-32,.27], lte: [300,0,1.27],
  rf: [-270,-46,.65], power: [216,88,.94],
};
// Compare only the illustrated links with their length in the fitted position.
const fittedLength = links.reduce((sum,[,x,y,,u,v]) => sum + Math.hypot(x-u, y-v), 0);
function placement(time: number) {
  const shift: Record<string,number[]> = {};
  for (const node of blocks) {
    const name = node.dataset.block!;
    const [x,y,delay] = offsets[name];
    const p = smooth((time-3-delay*.24)/1.1) * (1-smooth((time-6-delay)/1.16));
    shift[name] = [x*p,y*p];
    attr(node,"transform",`translate(${x*p} ${y*p})`);
  }
  if (time>2.7 && time<9) {
    let length = 0;
    const d = links.map(([a,x,y,b,u,v]) => {
      const x1=x+shift[a][0], y1=y+shift[a][1], x2=u+shift[b][0], y2=v+shift[b][1];
      length += Math.hypot(x2-x1,y2-y1);
      return `M${x1} ${y1}L${x2} ${y2}`;
    }).join("");
    el("ratio").textContent = (length/fittedLength).toFixed(2)+"×";
    attr(el("air"),"d",d);
  }
  return shift;
}

const amber = "#ffce59", ice = "#8bf4fa", mint = "#a1ffce";
const readouts: Record<string, string[][]> = {
  placement: [
    ["pcb.footprints","54 FITTED"], ["pcb.pads('U2')","LTE / SIM / USB"], ["pcb.pad('U2', '32').net.name","RF_MAIN"], ["pcb.pad('J1', '11').board_bounds","ΔY +0.10 mm"]
  ],
  routing: [["pcb.pad('U2', '32').net.name","RF_MAIN"],["pcb.pad('U2', '25').net.name","USB_DP"],["pcb.pad('U2', '26').net.name","USB_DM"]],
  pours: [["pcb.copper_layers","4 LAYERS"],["pcb.pad('C4', '1').net.name","VBAT"],["pcb.zones","ANT1 / KEEP CLEAR"]],
  checks: [["pcb.pad('U2', '42').net.name","STATUS"],["pcb.segments","ΔY 0.88 mm"],["pcb.segments","90° / 135° / 135°"]],
  rf: [["openEMS  /  |E|  +0.4 mm","900 MHz"],["openEMS  /  |E|  +0.4 mm","1.8 GHz"],["openEMS  /  |E|  +0.4 mm","2.6 GHz"]],
  thermal: [["KiTherm  /  3 W  ·  25 °C","5 V  /  U1"],["KiTherm  /  3 W  ·  25 °C","USB-C  /  D10"]],
};

function loadMap(map: "field" | "thermal") {
  for (const image of film.querySelectorAll(`[data-map="${map}"]:not([href])`)) {
    attr(image, "href", image.getAttribute("data-src")!);
  }
}

export function paint(name: string, t: number, frame: number, changed: boolean, time: number) {
  const {k,project} = view(time);
  const ease = (start:number,end:number) => smooth((time-start)/(end-start));
  const window = (start:number,end:number,fade=.4) => ease(start,start+fade)*(1-ease(end-fade,end));
  const [code,value] = readouts[name][frame];
  const snippet = code.slice(0,Math.max(1,Math.ceil(code.length*clamp((t-frame)*4))));
  if (readout.children[1].textContent !== snippet) readout.children[1].textContent = snippet;
  if (changed) {
    // Fetch one stage ahead during autoplay. Direct jumps still load the current map.
    if (preview) {
      if (name === "rf" || (sequence && name === "checks")) loadMap("field");
      if (name === "thermal" || (sequence && name === "rf")) loadMap("thermal");
    }
    readout.children[0].textContent = time>=48 ? "SIM" : "PY";
    readout.children[2].textContent = value;
    el("layer-name").textContent = {
      placement: "L1  /  TOP", routing: frame ? "L4  /  X-RAY" : "L1  /  RF",
      pours: "L1  /  Cu", checks: "L4  /  X-RAY", rf: "E  /  "+value, thermal: "T  /  "+(frame ? "USB-C" : "5 V"),
    }[name]!;
  }
  el("zoom").textContent = (zh ? "缩放 " : "ZOOM ") + (k/.82).toFixed(1)+"×";
  let used = 0;
  function tag(label: string,x: number,y: number,tx: number,ty: number,alpha: number,color=ice) {
    if (alpha<=0) return;
    const g = tags[used++];
    const [a,b] = project(x,y);
    const w = 27+Array.from(label).reduce((sum,c) => sum+(c.charCodeAt(0)>255 ? 18 : 11),0);
    const tip = tx+Math.sign(a-tx)*w/2;
    attr(g,"opacity",alpha); attr(g,"color",color);
    attr(g.children[0],"d",`M${a} ${b}L${lerp(a,tip,.32)} ${ty}H${tip}`);
    attr(g.children[1],"cx",a); attr(g.children[1],"cy",b);
    attr(g.children[2],"x",tx-w/2); attr(g.children[2],"width",w);
    attr(g.children[2],"y",ty-17);
    attr(g.children[3],"transform",`translate(${tx} ${ty})`);
    g.children[3].textContent=label;
  }
  function gauge(x:number,y:number,gap:number,label:string,alpha:number) {
    const [a,b] = project(x,y);
    const h = gap*k;
    attr(el("measure"),"transform",`translate(${a} ${b})`);
    attr(el("measure").children[0],"d",`M0 0H104M0 ${h}H104M87 0V${h}M80 7L87 0L94 7M80 ${h-7}L87 ${h}L94 ${h-7}`);
    attr(el("measure").children[1],"transform",`translate(177 ${h/2+7})`);
    el("measure").children[1].textContent=label;
    opacity("measure",alpha);
  }
  opacity("measure",0);
  opacity("cursor",0);
  const parts = 1-ease(8.9,9.65);
  opacity("components",parts);
  opacity("laminate",1-ease(8.9,9.8));
  opacity("air",window(2.8,8.75,.65)*.78);
  opacity("wire-length",window(2.8,8.75));
  attr(el("face"),"stroke-width",1.6/k);
  if (parts) {
    const pos = placement(time);
    const assembled = window(-1,3.1) + (shortCut ? ease(8.1,8.8) : 0);
    tag("U2 · LTE",384,261,759,149,assembled,amber);
    tag("SIM",90,150,104,224,assembled);
    tag("CA-L01",146,542,122,473,assembled);
    tag("J1 · SIM",147+pos.sim[0],138+pos.sim[1],99,81,window(4,6.25),mint);
    tag("U8 · USB",377+pos.usb[0],95+pos.usb[1],785,102,window(4.3,6.57));
    tag("U2 · LTE",315+pos.lte[0],309,790,344,window(4.6,7.55),amber);
    tag("ANT1",168,545,119,484,window(5.1,8.1));
  }
  const edge = window(9.25,12.65);
  opacity("sim-edge",edge);
  if (edge) {
    const gap = 2.22+ease(10.5,11.45);
    attr(el("sim-land"),"y",58.42+gap);
    gauge(216.7,58.42,gap,(gap/10).toFixed(3)+" mm",window(10,12.22,.22));
    tag("J1.11",211.7,67,175,403,window(10,12.25));
    tag(zh ? "板边" : "EDGE",213,58.42,189,115,window(10,12.25));
  }
  const maps = ease(48,48.55);
  opacity("support",(.45+.55*window(24,36))*(1-maps));
  opacity("silk",1-ease(9,9.6));
  opacity("rims",window(0,8.9));
  opacity("dim-board",Math.max(window(12.4,24.8,.7)*.76,window(36,48)*.9));
  const rf = ease(13.1,15.6), pair = ease(16.9,19.8);
  for (const [i,paths] of routes.entries()) {
    const p = i ? pair : rf;
    const alpha = i ? window(16.8,24.85) : window(13,36.5);
    opacity(i ? "pair" : "feed",alpha);
    if (!alpha) continue;
    for (const path of paths) attr(path,"stroke-dashoffset",1-p);
    if (p>0 && p<1) {
      const tip = paths[0].getPointAtLength(lengths[i][0]*p);
      const [x,y]=project(tip.x,tip.y);
      attr(el("cursor"),"transform",`translate(${x} ${y}) scale(.65)`);
      opacity("cursor",1);
    }
  }
  opacity("usb-vias",window(17,24.85));
  tag("U2.32",236.5,359,741,120,window(13.2,15.9),amber);
  tag("R10",189.8,442,149,315,window(14,15.9));
  tag("CA-L01",189.8,544,714,458,window(15,16.22),amber);
  tag("USB-C",371,155.8,746,106,window(16.7,20.25));
  tag("U2.25 / 26",236.5,289,137,428,window(18.8,20.35));
  if (time>=21 && time<24.5) {
    const [x,y]=project(376.3,204);
    const w=2.2*k;
    attr(el("measure"),"transform",`translate(${x} ${y})`);
    attr(el("measure").children[0],"d",`M0-30V30M${w}-30V30M-62 0H${w+62}M-9-7L0 0L-9 7M${w+9}-7L${w} 0L${w+9} 7`);
    attr(el("measure").children[1],"transform",`translate(${w/2} -55)`);
    el("measure").children[1].textContent = "0.22 mm";
    opacity("measure",window(21,24.45));
    tag("D+ · 0.28 mm",374.9,202,169,151,window(21,24.4));
    tag("D− · 0.28 mm",379.9,206,735,394,window(21,24.4));
  }

  attr(el("radius"),"r",400*ease(25,27.65));
  attr(el("island-width"),"width",108*ease(29,30.5));
  opacity("test-area",window(30.25,32.25));
  opacity("clear",window(33.1,36.1));
  tag("GND",105,338,114,386,window(26.2,28.4),mint);
  tag("VBAT",292,425,193,132,window(29.85,32.4),amber);
  tag("5.20 × 2.23 mm",317,437.8,680,436,window(30.4,32.36));
  tag("ANT1",217.8,545.9,711,391,window(33.4,36.3),amber);
  tag(zh ? "地铜边界" : "GND EDGE",128,466,132,136,window(33.4,36.3),mint);
  opacity("status",window(36,48));
  if (time>=36 && time<48) {
    const p = ease(40.35,42.2), x = 394.2+8.8*p;
    attr(el("branch"),"d",`M${x} 397.5v${8.8*p}L455.8 459.1V479.3`);
    attr(el("angle"),"d",p<.5 ? "M401.2 397.5A7 7 0 0 1 399.15 402.45" : "M396 397.5A7 7 0 0 0 403 404.5");
    attr(el("angle"),"stroke",p<.5 ? "#ff8e62" : "#ffcf51");
    opacity("angle",p<.5 ? 1-clamp(5*p) : clamp(5*p-4));
    tag("45°",400.7,400,702,385,window(38,40.4),"#ff965e");
    if (p>.7) gauge(403,397.5,8.8*p,"0.88 mm",window(41.8,47.1));
    tag("90°",398.1,402.4,217,382,window(44,47.2),amber);
  }
  opacity("scale-strip",maps);
  for (const [map,count] of [["field",3],["thermal",2]] as const) {
    const active = map==="field" ? name==="rf" : name==="thermal";
    opacity(map+"-scale",Number(active));
    for (let i=0;i<count;i++) opacity(map+i,active && i===frame ? maps : 0);
  }
  if (time>=48) {
    const heat = time>=60, p = ease(48.9,50.96);
    const [u,v] = heat ? (frame ? [273.6,141] : [348.5,440.5]) : [236.5-46.7*clamp(p*4),359+184*p];
    const [cx,cy]=project(u,v);
    attr(el("cursor"),"transform",`translate(${cx} ${cy}) scale(${1+.085*Math.sin(time*5)})`);
    opacity("cursor",maps);
    if (!heat) {
      tag("U2.32",236.5,359,731,134,window(49,52.6));
      tag("CA-L01",189.8,544,143,405,window(50.7,59.75),amber);
    } else {
      tag(frame ? "D10 · 98.9 °C" : "U1 · 124.3 °C",u,v,747,frame ? 132 : 387,1,amber);
    }
  }
  while (used<tags.length) attr(tags[used++],"opacity",0);
}
