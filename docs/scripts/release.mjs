import { readFileSync } from "node:fs";
import { repository } from "../content.config.mjs";
import { site, base } from "../site.config.mjs";

const log = readFileSync("../CHANGELOG.md", "utf8");
const release = log.match(/^## \[(v\d+\.\d+\.\d+)\]\(([^)]+)\)/m);
if (!release || release[2] !== repository + "/releases/tag/" + release[1]) {
  throw Error("Missing stable release entry in CHANGELOG.md");
}
export const [, releaseTag, releaseURL] = release;

export const orbitSource = repository + "/blob/" + releaseTag + "/examples/orbit.py";

const guide = readFileSync("guides/start.md", "utf8");
const installOrigin = "https://coppertoys.chihosin.ink";
const download = repository + "/releases/latest/download/";
// Preview the custom domain locally. Keep direct GitHub links on other deployments.
const shortLinks = !site || (site === installOrigin && base === "/");
export const installers = [
  { platform: "macOS", asset: "install.sh" },
  { platform: "Linux", asset: "install.sh" },
  { platform: "Windows", asset: "install.ps1" },
].map(({ platform, asset }) => {
  const lines = guide.split("\n").filter(line => line.includes(installOrigin + "/" + asset));
  if (lines.length !== 1) throw Error("Expected one installer command for " + asset);
  const short = lines[0];
  const direct = short.replace(installOrigin + "/", download);
  const command = shortLinks ? short : direct;
  return { platform, asset, command, direct };
});
