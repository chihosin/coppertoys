import { execFileSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { prepare } from "./prepare.mjs";
import { editions } from "./versions.mjs";
import { releaseTag } from "./release.mjs";

const git = (...args) => execFileSync("git", args, { encoding: "utf8" });
const tags = process.env.STABLE_TAGS ?? git("tag", "--list", "v*");
const versions = editions(tags.split(/\s+/), process.env.STABLE_TAG);
const stage = mkdtempSync(resolve(".versions-"));

function stageSite(version) {
  const dir = stage + "/" + version.id;
  const skip = new Set(["src/content/docs", "public/generated"]);
  if (version.path) {
    for (const file of ["src/pages/index.astro", "src/pages/zh-cn/index.astro", "src/pages/404.astro",
      "public/install.sh", "public/install.ps1"]) skip.add(file);
  }
  for (const file of ["astro.config.mjs", "content.config.mjs", "site.config.mjs", "package.json", "tsconfig.json",
    "src", "public", "scripts/release.mjs", "scripts/versions.mjs", "guides/start.md"]) {
    cpSync(file, dir + "/" + file, { recursive: true, filter: name => !skip.has(name) });
  }
  if (version.id === "main") return prepare(dir, version);

  // Read only registered content, translations and images. Never execute a tag's build scripts.
  const tree = "refs/tags/" + version.id + ":docs";
  const files = new Set(git("ls-tree", "--full-tree", "-r", "--name-only", tree).split("\n"));
  const read = (file, encoding) => execFileSync("git", ["show", tree + "/" + file],
    { encoding, maxBuffer: 16 * 1024 * 1024 });
  return prepare(dir, version, read, files);
}

try {
  const manifest = versions.map(version => ({ ...version, anchors: stageSite(version) }));
  const env = { ...process.env, DOCS_MANIFEST: stage + "/versions.json",
    STABLE_TAG: versions[0].id === "main" ? releaseTag : versions[0].id };
  writeFileSync(env.DOCS_MANIFEST, JSON.stringify(manifest));
  for (const { id } of versions) {
    console.log("Building CopperToys documentation for", id);
    execFileSync(resolve("node_modules/.bin/astro"), ["build"], {
      cwd: stage + "/" + id, env: { ...env, DOCS_ID: id }, stdio: "inherit",
    });
  }
  const output = stage + "/" + versions[0].id + "/dist";
  for (const { id, path } of versions.slice(1)) {
    mkdirSync(output + "/versions", { recursive: true });
    renameSync(stage + "/" + id + "/dist", output + "/" + path);
  }
  execFileSync(process.execPath, ["scripts/check-output.mjs"], {
    env: { ...env, DOCS_OUTPUT: output }, stdio: "inherit",
  });
  rmSync("dist", { recursive: true, force: true });
  renameSync(output, "dist");
} finally {
  rmSync(stage, { recursive: true, force: true });
}
