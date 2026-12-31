import { repository } from "../content.config.mjs";
import { installers } from "./release.mjs";

export function editions(tags, latest) {
  const stable = [...new Set(tags)].filter(tag => /^v\d+\.\d+\.\d+$/.test(tag))
    .sort((a, b) => b.localeCompare(a, "en", { numeric: true }));
  if (latest !== undefined && !stable.includes(latest)) {
    throw Error("GitHub Latest must be a published stable tag");
  }
  const current = latest ?? stable[0] ?? "main";
  return [...new Set([current, "main", ...stable])].map(id => ({
    id, path: id === current ? "" : "versions/" + id + "/",
  }));
}

export function versionLink(version, route, zh, base) {
  const anchors = version.anchors[route];
  const page = anchors ? route : "/docs/";
  return { href: base + version.path + (zh ? "zh-cn/" : "") + page.slice(1), anchors };
}

// Adapt the rendered guide only after the original translation digest and links pass.
export function versionSource(text, { id, path }, base) {
  const main = id === "main";
  const release = repository + "/releases/";
  const download = release + (main ? "latest/download/" : "download/" + id + "/");
  text = text.replaceAll(repository + "/blob/main/", repository + "/blob/" + id + "/")
    .replace(/\/(?:v\d+\.\d+\.\d+|main)\/examples\/orbit\.py/g, "/" + id + "/examples/orbit.py")
    .replaceAll("](" + release + "latest)", "](" + release + "tag/" + (main ? "main-builds" : id) + ")");
  for (const locale of ["", "zh-cn/"]) {
    text = text.replaceAll("](" + base + path + locale + ")", "](" + base + locale + ")");
  }
  if (main) {
    text = text.replace("[stable release](", "[Main build](").replace("[稳定版](", "[Main 开发版](")
      .replace("New installations use Stable.", "The commands above select Main.")
      .replace("新安装默认使用 Stable。", "上面的安装命令选择 Main 通道。");
  }
  // The first release uses GitHub directly. Later guides use the short site URLs.
  for (const { command, direct } of installers) text = text.replaceAll(command, direct);
  if (!main) return text.replaceAll(release + "latest/download/", download);
  return text.replaceAll("curl -fsSL " + download + "install.sh | sh",
    "curl -fsSL " + download + "install.sh | sh -s -- --channel main")
    .replaceAll("irm " + download + "install.ps1 | iex",
      "& ([scriptblock]::Create((irm " + download + "install.ps1))) -Channel main");
}
