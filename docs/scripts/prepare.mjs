import { readFileSync, writeFileSync, mkdirSync, rmSync } from "node:fs";
import { dirname, basename, join } from "node:path";
import { assets, pages } from "../content.config.mjs";
import { base } from "../site.config.mjs";
import { versionSource } from "./versions.mjs";
import { render } from "./content.mjs";

export function prepare(dir, version, read = readFileSync, available) {
  const output = join(dir, "src/content/docs");
  const generated = join(dir, "public/generated");
  const anchors = {};
  const files = new Map();
  for (const [file, route] of pages) {
    if (available && !available.has(file)) continue;
    const source = read(file, "utf8");
    const translation = JSON.parse(read("i18n/zh-cn/" + basename(file, ".md") + ".json", "utf8"));
    for (const prefix of ["", "zh-cn"]) {
      const name = join(output, prefix, route, "index.md");
      if (files.has(name)) throw Error("Duplicate route " + name);
      const article = render(file, source, prefix ? translation : undefined, base + (version?.path ?? ""));
      const content = version ? versionSource(article, version, base) : article;
      files.set(name, content);
      if (!prefix) anchors[route] = [...content.matchAll(/^#+ .* \{#([^}]+)\}$/gm)].map(match => match[1]);
    }
  }
  if (!anchors["/docs/"]) throw Error("Missing documentation overview");
  for (const directory of [output, generated]) rmSync(directory, { recursive: true, force: true });
  for (const [file, content] of files) {
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, content);
  }
  mkdirSync(generated, { recursive: true });
  const images = assets.filter(asset => !available || available.has("images/" + asset));
  for (const asset of images) {
    writeFileSync(join(generated, asset), read("images/" + asset));
  }
  const fontPackages = [
    "@fontsource-variable/space-grotesk",
    "@fontsource/fusion-pixel-12px-proportional-sc",
    "@fontsource/ibm-plex-mono",
  ];
  const fusionLicense = readFileSync("node_modules/@fontsource/fusion-pixel-12px-proportional-sc/LICENSE");
  if (!fusionLicense.equals(readFileSync("src/styles/LICENSE-fusion-pixel.txt"))) {
    throw Error("Update the checked-in Fusion Pixel notice when changing the font dependency.");
  }
  const notices = fontPackages.map(name => name + "\n" + readFileSync("node_modules/" + name + "/LICENSE", "utf8"));
  writeFileSync(join(generated, "font-licenses.txt"), notices.join("\n\n"));
  writeFileSync(join(generated, "licenses.txt"), [
    "CopperToys\n" + readFileSync("../LICENSE", "utf8"),
    ...notices,
    "@lucide/astro\n" + readFileSync("node_modules/@lucide/astro/LICENSE", "utf8"),
  ].join("\n\n"));
  console.log("Prepared %d articles and %d assets.", files.size, images.length);
  return anchors;
}

if (import.meta.main) prepare(".");
