import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { parse } from "parse5";
import { pages } from "../content.config.mjs";
import { base, site } from "../site.config.mjs";
import { chapters } from "../src/components/motion/chapters.ts";
import { installers } from "./release.mjs";

const origin = site ?? "https://preview.invalid";
const mount = base.slice(0, -1);
const routes = ["/", "/examples/", "/examples/a7680c/replay/", "/examples/a7680c/motion/", ...pages.values()];
const ids = new Map();
const links = [];
for (const name of new Set(installers.map(item => item.asset))) {
  assert.deepEqual(readFileSync("dist/" + name), readFileSync("public/" + name), name);
}

function inspect(node, page, inNotes = false) {
  const attr = Object.fromEntries((node.attrs ?? []).map(({name, value}) => [name, value]));
  const { route } = page;
  if (attr.id) ids.get(route).add(attr.id);
  if (node.tagName === "html") assert.equal(attr.lang, page.zh ? "zh-CN" : "en", route);
  if (attr.id === "switch-lang") page.other = attr.href;
  if (attr.rel === "canonical") page.canonical = attr.href;
  if (route === "/" || route === "/zh-cn/") {
    if (attr["data-command"]) page.install.push([attr["aria-label"], attr["data-command"]]);
    for (const url of [attr.src, attr.href]) {
      if ((node.tagName === "img" || node.tagName === "image") && url) {
        assert.ok(!url.includes("a7680c-shield-"), route + " eagerly loads " + url);
      }
    }
  }
  if (attr["data-chapter"]) page.stages.push(attr["data-chapter"]);
  if (attr.class === "notes") {
    inNotes = true;
    page.beats.push(0);
  }
  if (inNotes && node.tagName === "button") page.beats[page.beats.length-1]++;
  for (const url of [attr.href, attr.src, attr["data-src"]]) {
    if (url !== undefined) links.push([route, new URL(url, origin + mount + route)]);
  }
  // parse5 stores the search shortcuts in the template's document fragment.
  for (const child of node.content?.childNodes ?? node.childNodes ?? []) inspect(child, page, inNotes);
}

function inspectPage(route, zh, file, other) {
  const html = readFileSync("dist" + file, "utf8");
  const page = { route, zh, stages: [], beats: [], install: [] };
  ids.set(route, new Set());
  inspect(parse(html), page);
  assert.equal(html.match(/<h1[ >]/g)?.length, 1, route);
  if (route === "/404.html") return;
  if (route === "/" || route === "/zh-cn/") {
    assert.deepEqual(page.install, installers.map(({platform, command}) => [platform, command]), route);
  }
  assert.ok(!html.includes("starlight-theme-select"), route + " restores the system theme");
  assert.equal(page.other, mount + other, "Language switch on " + route);
  if (site) assert.equal(page.canonical, site + mount + route, "Canonical URL on " + route);
  if (zh) assert.ok(html.includes("站内搜索"), route);
  if (route.endsWith("/a7680c/motion/")) {
    assert.deepEqual(page.stages, chapters.map(c => c.id), route);
    assert.deepEqual(page.beats, chapters.map(c => c.beats), route);
  }
}

for (const route of routes) {
  const chinese = "/zh-cn" + route;
  inspectPage(route, false, route + "index.html", chinese);
  inspectPage(chinese, true, chinese + "index.html", route);
}
inspectPage("/404.html", false, "/404.html");

for (const file of readdirSync("dist/_astro").filter(name => name.endsWith(".css"))) {
  const css = readFileSync("dist/_astro/" + file, "utf8");
  for (const [,url] of css.matchAll(/url\(["']?([^"')]+)["']?\)/g)) {
    if (!url.startsWith("#")) links.push([file, new URL(url, origin + base + "_astro/" + file)]);
  }
}

for (const [from, { origin: host, pathname, hash }] of links) {
  if (host !== origin) continue;
  assert.ok(pathname.startsWith(base), from + " escapes " + base + " via " + pathname);
  const target = decodeURIComponent(pathname.slice(mount.length));
  if (target.endsWith("/")) {
    assert.ok(ids.has(target), from + " links to missing " + target);
    if (hash) assert.ok(ids.get(target).has(decodeURIComponent(hash.slice(1))), from + " links to missing " + target + hash);
  } else {
    assert.ok(statSync("dist" + target).isFile(), from + " has missing asset " + target);
  }
}

if (site) {
  const sitemap = readFileSync("dist/sitemap-0.xml", "utf8");
  const found = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map(m => m[1]);
  const expected = [...ids.keys()].filter(route => route !== "/404.html").map(route => site + mount + route);
  assert.deepEqual(found.sort(), expected.sort(), "Published page list");
}
const { languages } = JSON.parse(readFileSync("dist/pagefind/pagefind-entry.json", "utf8"));
for (const code of ["en", "zh-cn"]) assert.equal(languages[code].page_count, pages.size, code);
assert.ok(readFileSync("dist/generated/font-licenses.txt", "utf8").includes(
  readFileSync("src/styles/LICENSE-fusion-pixel.txt", "utf8")));
const licenses = readFileSync("dist/generated/licenses.txt", "utf8");
assert.ok(licenses.includes(readFileSync("../LICENSE", "utf8")));
assert.ok(licenses.includes(readFileSync("dist/generated/font-licenses.txt", "utf8")));
assert.ok(licenses.includes(readFileSync("node_modules/@lucide/astro/LICENSE", "utf8")));
console.log("Verified %d pages at %s, %d references and both search indexes.", ids.size, base, links.length);
