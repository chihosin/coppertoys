import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { render } from "../scripts/content.mjs";
import { editions, versionLink, versionSource } from "../scripts/versions.mjs";

test("Latest keeps the existing routes and only stable tags enter the archive", () => {
  const tags = ["nightly-builds", "main-builds", "v0.7.0rc1", "v0.6.0", "v0.10.0", "v0.6.0", "v0.9.0"];
  assert.deepEqual(editions(tags, "v0.6.0"), [
    { id: "v0.6.0", path: "" },
    { id: "main", path: "versions/main/" },
    { id: "v0.10.0", path: "versions/v0.10.0/" },
    { id: "v0.9.0", path: "versions/v0.9.0/" },
  ]);
  assert.equal(editions(tags)[0].id, "v0.10.0");
  assert.deepEqual(editions([]), [{ id: "main", path: "" }]);
  for (const invalid of ["main", "nightly-builds", "v0.7.0", ""]) {
    assert.throws(() => editions(tags, invalid), /published stable/);
  }
});

test("switches preserve the language and use the target edition's pages and headings", () => {
  const previous = { path: "versions/v0.6.0/", anchors: { "/docs/agent/": ["install-the-skill"] } };
  assert.deepEqual(versionLink(previous, "/docs/agent/", true, "/project/"), {
    href: "/project/versions/v0.6.0/zh-cn/docs/agent/", anchors: ["install-the-skill"],
  });
  for (const zh of [true, false]) {
    assert.deepEqual(versionLink(previous, "/docs/new/", zh, "/"), {
      href: "/versions/v0.6.0/" + (zh ? "zh-cn/" : "") + "docs/", anchors: undefined,
    });
  }
});

test("a new release moves the previous installation guide and source links together", () => {
  const [latest, main, old] = editions(["v1.0.0", "v0.6.0"]);
  const source = readFileSync("guides/start.md", "utf8");
  const chinese = JSON.parse(readFileSync("i18n/zh-cn/start.json", "utf8"));
  for (const locale of [undefined, chinese]) {
    for (const version of [latest, main, old]) {
      const page = versionSource(render("guides/start.md", source, locale, "/" + version.path), version, "/");
      assert.ok(page.includes("/blob/" + version.id + "/docs/GettingStarted.md"));
      assert.equal(page.split("/" + version.id + "/examples/orbit.py").length, 3);
      if (version === main) {
        assert.ok(page.includes("install.sh | sh -s -- --channel main\n"));
        assert.ok(page.includes("install.ps1))) -Channel main"));
        assert.ok(page.includes(locale ? "[Main 开发版]" : "[Main build]"));
      } else {
        assert.ok(page.includes("/download/" + version.id + "/install.sh | sh"));
        assert.ok(page.includes("/download/" + version.id + "/install.ps1 | iex"));
        assert.ok(!page.includes("/releases/latest"));
      }
    }
  }
});

test("versioned examples keep their home link on the shared language root", () => {
  const version = { id: "main", path: "versions/main/" };
  const article = "[Home](/site/versions/main/zh-cn/) [Guide](/site/versions/main/zh-cn/docs/)";
  assert.equal(versionSource(article, version, "/site/"), "[Home](/site/zh-cn/) [Guide](/site/versions/main/zh-cn/docs/)");
});
