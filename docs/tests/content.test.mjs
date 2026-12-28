import { releaseTag, releaseURL, orbitSource, installers } from "../scripts/release.mjs";
import { deployment, site, base } from "../site.config.mjs";
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { groups, pages, repository } from "../content.config.mjs";
import { destination, digest, render } from "../scripts/content.mjs";

test("every article has one public route and a matching translation", () => {
  assert.equal(groups.flatMap(group => group.pages).length, pages.size);
  assert.equal(new Set(pages.values()).size, pages.size);
  for (const [file, route] of pages) {
    assert.match(route, /^\/(?:docs|examples)\/(?:[a-z0-9-]+\/)*$/);
    const source = readFileSync(file, "utf8");
    const name = file.split("/").at(-1).replace(".md", ".json");
    const zh = JSON.parse(readFileSync("i18n/zh-cn/" + name, "utf8"));
    assert.match(render(file, source, zh), /^---\ntitle: "/);
  }
});

test("localized pages preserve heading IDs, code and link targets", () => {
  const source = "# Test\n\n## Read\n\n[Orbit](Orbit.md)\n\n```sh\nctc --version\n```";
  const zh = { sha256: digest(source), blocks: ["# 测试", "## 阅读", "[示例](Orbit.md)"] };
  const page = render("README.md", source, zh);
  assert.ok(page.includes("## 阅读 {#read}"));
  assert.ok(page.includes("[示例](/zh-cn/examples/orbit/)"));
  assert.ok(page.includes("ctc --version"));
  assert.throws(() => render("README.md", source + "\n", zh), /translation update/);
  zh.blocks[2] = "[示例](unknown.md)";
  assert.throws(() => render("README.md", source, zh), /changed links/);
});

test("assets are opt-in and source links outside the site stay on GitHub", () => {
  assert.throws(() => destination("Orbit.md", "images/project.png", ""), /Undeclared image/);
  assert.throws(() => destination("Orbit.md", "../../unrelated", ""), /outside repository/);
  assert.match(destination("Orbit.md", "PCB.md", ""), /\/blob\/main\/docs\/PCB.md$/);
});

test("both READMEs use the official installers and the guide’s pinned Orbit example", () => {
  const guide = readFileSync("guides/start.md", "utf8");
  assert.ok(guide.includes("/" + releaseTag + "/examples/orbit.py"));
  assert.equal(destination("Orbit.md", "../examples/orbit.py", ""), orbitSource);
  assert.ok(orbitSource.endsWith("/" + releaseTag + "/examples/orbit.py"));
  const commands = Array.from(guide.matchAll(/```(?:sh|powershell)\n[^]*?\n```/g), match => match[0]);
  assert.equal(commands.length, 4);
  const origin = "https://coppertoys.chihosin.ink/";
  assert.ok(commands[0].includes(`curl -fsSL ${origin}install.sh | sh`));
  assert.ok(commands[1].includes(`irm ${origin}install.ps1 | iex`));
  for (const [file, prefix] of [["README.md", ""], ["README.zh-CN.md", "zh-cn/"]]) {
    const readme = readFileSync("../" + file, "utf8");
    assert.ok(readme.includes(releaseURL));
    assert.ok(readme.includes("](" + origin + prefix + "docs/)"));
    for (const code of commands) {
      assert.ok(readme.includes(code), file + " missing " + code);
    }
  }
});

test("the three install buttons point to the correct stable release scripts", () => {
  const domain = "https://coppertoys.chihosin.ink";
  const short = !site || (site === domain && base === "/");
  const prefix = short ? domain : "https://github.com/chihosin/coppertoys/releases/latest/download";
  const shell = `curl -fsSL ${prefix}/install.sh | sh`;
  assert.deepEqual(installers.map(({platform, command}) => [platform, command]), [
    ["macOS", shell], ["Linux", shell], ["Windows", `irm ${prefix}/install.ps1 | iex`],
  ]);
  for (const {asset, direct} of installers) {
    const target = direct.match(/https:\/\/\S+/)[0];
    assert.ok(readFileSync("public/" + asset, "utf8").includes(target));
  }
});

test("project hosting scopes translated links and shared assets without rewriting code", () => {
  const base = "/coppertoys/";
  assert.equal(destination("guides/start.md", "../Orbit.md#inspect-the-copper", "/zh-cn", base),
    base + "zh-cn/examples/orbit/#inspect-the-copper");
  assert.equal(destination("Orbit.md", "../README.md#quick-start", "", base), base + "docs/start/#quick-start");
  assert.equal(destination("Orbit.md", "images/orbit.png", "/zh-cn", base), base + "generated/orbit.png");
  assert.equal(destination("Orbit.md", "#inspect-the-copper", "", base), "#inspect-the-copper");
  assert.equal(destination("Orbit.md", "https://example.org/", "", base), "https://example.org/");
});

test("one site URL defines the canonical origin and the project path", () => {
  assert.deepEqual(deployment(), {site: undefined, base: "/"});
  assert.deepEqual(deployment("https://docs.example.org/"), {site: "https://docs.example.org", base: "/"});
  for (const path of ["/board", "/board/"]) {
    assert.deepEqual(deployment("https://team.github.io"+path), {site: "https://team.github.io", base: "/board/"});
  }
  assert.throws(() => deployment("https://team.github.io/board/?preview=1"));
});

test("a translated measurement and heading depth stay aligned with the case study", () => {
  const text = "# Board\n\n## Gap\n\nUSB pair at 0.22 mm.";
  const translated = { sha256: digest(text), blocks: ["# 板", "## 间距", "差分对间距为 0.28 mm。"] };
  assert.throws(() => render("guide.md", text, translated), /decimal values/);
  translated.blocks[2] = "差分对间距为 0.22 mm。";
  translated.blocks[1] = "### 间距";
  assert.throws(() => render("guide.md", text, translated), /structure/);
});

test("link-like text in code stays literal when the site is mounted below root", () => {
  const text = "# Board\n\n`[example](Orbit.md)` and [Orbit](Orbit.md)";
  assert.ok(render("README.md", text, undefined, "/project/").includes(
    "`[example](Orbit.md)` and [Orbit](/project/examples/orbit/)"
  ));
});
