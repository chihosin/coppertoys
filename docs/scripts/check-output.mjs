import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { parse } from "parse5";
import { base, site, versions } from "../site.config.mjs";
import { chapters } from "../src/components/motion/chapters.ts";
import { installers } from "./release.mjs";

const origin = site ?? "https://preview.invalid";
const mount = base.slice(0, -1);
const dist = process.env.DOCS_OUTPUT;
assert.ok(dist && versions.length, "Run npm run build to verify the staged site");
const ids = new Map();
const links = [];
for (const name of new Set(installers.map(item => item.asset))) {
  assert.deepEqual(readFileSync(dist + "/" + name), readFileSync("public/" + name), name);
}

function inspect(node, page, inNotes = false) {
  const attr = Object.fromEntries((node.attrs ?? []).map(({name, value}) => [name, value]));
  const { route } = page;
  if (attr.id) ids.get(route).add(attr.id);
  if (node.tagName === "html") assert.equal(attr.lang, page.zh ? "zh-CN" : "en", route);
  if (attr["data-version"]) page.choices.push([attr["data-version"], attr.href, attr["aria-current"]]);
  if (attr["data-code"]) page.commands.push(attr["data-code"]);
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

function inspectPage(route, zh, other, version, article) {
  const html = readFileSync(dist + route + (route.endsWith("/") ? "index.html" : ""), "utf8");
  const page = { route, zh, stages: [], beats: [], install: [], choices: [], commands: [] };
  ids.set(route, new Set());
  inspect(parse(html), page);
  assert.equal(html.match(/<h1[ >]/g)?.length, 1, route);
  if (route === "/404.html") return;
  if (article) {
    assert.deepEqual(page.choices, versions.map(({ id, path, anchors }) => [
      id, base + path + (zh ? "zh-cn/" : "") + (anchors[article] ? article.slice(1) : "docs/"),
      id === version.id ? "page" : undefined,
    ]), "Version links on " + route);
    for (const anchor of version.anchors[article]) assert.ok(ids.get(route).has(anchor), route + "#" + anchor);
    if (article === "/docs/start/") {
      const [shell, windows, ...examples] = page.commands;
      const main = version.id === "main";
      assert.ok(shell.includes(main ? "--channel main" : "/download/" + version.id + "/install.sh"), route);
      assert.ok(windows.includes(main ? "-Channel main" : "/download/" + version.id + "/install.ps1"), route);
      assert.equal(examples.filter(line => line.includes("/" + version.id + "/examples/orbit.py")).length, 2, route);
    }
  }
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

inspectPage("/404.html", false);
for (const version of versions) {
  const { path, anchors } = version;
  const dir = dist + "/" + path;
  const routes = ["/examples/", "/examples/a7680c/replay/", "/examples/a7680c/motion/", ...Object.keys(anchors)];
  if (!path) routes.push("/");
  const expected = [];
  for (const route of routes) {
    const english = "/" + path + route.slice(1);
    const chinese = "/" + path + "zh-cn" + route;
    const article = anchors[route] && route;
    inspectPage(english, false, chinese, version, article);
    inspectPage(chinese, true, english, version, article);
    expected.push(site + mount + english, site + mount + chinese);
  }

  if (site) {
    const sitemap = readFileSync(dir + "sitemap-0.xml", "utf8");
    const found = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map(m => m[1]);
    assert.deepEqual(found.sort(), expected.sort(), "Published page list for " + version.id);
  }
  const { languages } = JSON.parse(readFileSync(dir + "pagefind/pagefind-entry.json", "utf8"));
  for (const code of ["en", "zh-cn"]) assert.equal(languages[code].page_count, Object.keys(anchors).length, code);

  for (const file of readdirSync(dir + "_astro").filter(name => name.endsWith(".css"))) {
    const css = readFileSync(dir + "_astro/" + file, "utf8");
    for (const [,url] of css.matchAll(/url\(["']?([^"')]+)["']?\)/g)) {
      if (!url.startsWith("#")) links.push([file, new URL(url, origin + base + path + "_astro/" + file)]);
    }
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
    assert.ok(statSync(dist + target).isFile(), from + " has missing asset " + target);
  }
}

assert.ok(readFileSync(dist + "/generated/font-licenses.txt", "utf8").includes(
  readFileSync("src/styles/LICENSE-fusion-pixel.txt", "utf8")));
const licenses = readFileSync(dist + "/generated/licenses.txt", "utf8");
assert.ok(licenses.includes(readFileSync("../LICENSE", "utf8")));
assert.ok(licenses.includes(readFileSync(dist + "/generated/font-licenses.txt", "utf8")));
assert.ok(licenses.includes(readFileSync("node_modules/@lucide/astro/LICENSE", "utf8")));
console.log("Verified %d pages at %s, %d references and bilingual search for %d versions.", ids.size, base, links.length, versions.length);
