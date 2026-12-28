import { readFileSync, writeFileSync, copyFileSync, mkdirSync, rmSync } from "node:fs";
import { dirname, basename, join } from "node:path";
import { assets, pages } from "../content.config.mjs";
import { base } from "../site.config.mjs";
import { render } from "./content.mjs";

const output = "src/content/docs";
const files = new Map();
for (const [file, route] of pages) {
  const source = readFileSync(file, "utf8");
  const translation = JSON.parse(readFileSync("i18n/zh-cn/" + basename(file, ".md") + ".json", "utf8"));
  for (const prefix of ["", "zh-cn"]) {
    const name = join(output, prefix, route, "index.md");
    if (files.has(name)) throw Error("Duplicate route " + name);
    files.set(name, render(file, source, prefix ? translation : undefined, base));
  }
}
for (const directory of [output, "public/generated"]) rmSync(directory, { recursive: true, force: true });
for (const [file, content] of files) {
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, content);
}
mkdirSync("public/generated", { recursive: true });
for (const asset of assets) copyFileSync("images/" + asset, "public/generated/" + asset);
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
writeFileSync("public/generated/font-licenses.txt", notices.join("\n\n"));
writeFileSync("public/generated/licenses.txt", [
  "CopperToys\n" + readFileSync("../LICENSE", "utf8"),
  ...notices,
  "@lucide/astro\n" + readFileSync("node_modules/@lucide/astro/LICENSE", "utf8"),
].join("\n\n"));
console.log("Prepared %d articles and %d assets.", files.size, assets.length);
