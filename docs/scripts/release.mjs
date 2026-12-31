import { readFileSync } from "node:fs";
import { repository } from "../content.config.mjs";

function changelogTag() {
  const log = readFileSync("../CHANGELOG.md", "utf8");
  const release = log.match(/^## \[(v\d+\.\d+\.\d+)\]\(([^)]+)\)/m);
  if (!release || release[2] !== repository + "/releases/tag/" + release[1]) {
    throw Error("Missing stable release entry in CHANGELOG.md");
  }
  return release[1];
}

export const releaseTag = process.env.STABLE_TAG ?? changelogTag();
export const releaseURL = repository + "/releases/tag/" + releaseTag;

export const orbitSource = repository + "/blob/" + (process.env.DOCS_ID ?? releaseTag) + "/examples/orbit.py";

const guide = readFileSync("guides/start.md", "utf8");
const installOrigin = "https://coppertoys.chihosin.ink";
const download = repository + "/releases/latest/download/";
export const installers = [
  { platform: "macOS", asset: "install.sh" },
  { platform: "Linux", asset: "install.sh" },
  { platform: "Windows", asset: "install.ps1" },
].map(({ platform, asset }) => {
  const lines = guide.split("\n").filter(line => line.includes(installOrigin + "/" + asset));
  if (lines.length !== 1) throw Error("Expected one installer command for " + asset);
  const command = lines[0];
  const direct = command.replace(installOrigin + "/", download);
  return { platform, asset, command, direct };
});
