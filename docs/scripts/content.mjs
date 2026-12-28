import { createHash } from "node:crypto";
import path from "node:path/posix";
import { unified } from "unified";
import remarkParse from "remark-parse";
import remarkGfm from "remark-gfm";
import { visit } from "unist-util-visit";
import { orbitSource } from "./release.mjs";
import GithubSlugger from "github-slugger";
import { assets, pages, repository } from "../content.config.mjs";

const markdown = unified().use(remarkParse).use(remarkGfm);
export const digest = text => createHash("sha256").update(text).digest("hex");

export function blocks(text) {
  return markdown.parse(text).children.map(node => ({
    type: node.type,
    raw: text.slice(node.position.start.offset, node.position.end.offset),
  }));
}

// Keep the original repository links usable on GitHub. Only declared pages become routes.
const aliases = new Map([
  ["docs/README.md", "/docs/"],
  ["README.md", "/"],
  ["README.md#quick-start", "/docs/start/#quick-start"],
  ["docs/GettingStarted.md", "/docs/start/"],
  ["docs/GettingStarted.md#inspect-a-board-without-opening-the-editor", "/docs/project/"],
  ["docs/GettingStarted.md#native-operation-limits", "/docs/inspection/#native-operation-limits"],
  ["docs/GettingStarted.md#managed-installation", "/docs/start/#managed-installation"],
  ["docs/SOLID.md", "/docs/fabrication/#3d-preview"],
  ["docs/Fabrication.md", "/docs/fabrication/"],
]);

export function destination(file, url, locale, base = "/") {
  const prefix = base.slice(0, -1) + locale;
  if (/^(https:\/\/|#)/.test(url)) return url;
  const [relative, fragment] = url.split("#");
  const target = path.join("docs", path.dirname(file), relative);
  const hash = fragment ? "#" + fragment : "";
  if (target.startsWith("docs/images/")) {
    const name = target.slice("docs/images/".length);
    if (!assets.includes(name)) throw Error("Undeclared image " + url);
    return base + "generated/" + name;
  }
  if (target === "examples/orbit.py") return orbitSource + hash;
  const route = pages.get(target.slice(5));
  if (target.startsWith("docs/") && route) return prefix + route + hash;
  if (aliases.has(target + hash)) return prefix + aliases.get(target + hash);
  if (target === ".." || target.startsWith("../")) throw Error("Path outside repository " + url);
  return repository + "/blob/main/" + target + hash;
}

function inspectBlock(value) {
  const tree = markdown.parse(value);
  const tokens = [];
  const links = [];
  visit(tree, node => {
    if (node.type === "link" || node.type === "image") {
      links.push(node);
      tokens.push(node.type + ":" + node.url);
    }
    if (node.type === "inlineCode") tokens.push("code:" + node.value);
    if (node.type === "text" || node.type === "image") {
      const decimals = (node.value ?? node.alt ?? "").match(/[0-9]+\.[0-9]+(?:\.[0-9]+)*/g);
      for (const number of decimals ?? []) tokens.push("value:" + number);
    }
  });
  const structure = tree.children.map(node => [node.type, node.depth]);
  return { links, signature: JSON.stringify([structure, tokens.sort()]) };
}

function rewriteLinks(text, links, file, locale, base) {
  for (const { position, url } of links.reverse()) {
    const end = position.end.offset - 1;
    const start = end - url.length;
    if (text.slice(start - 2, end + 1) !== "](" + url + ")") {
      throw Error(file + " needs an inline Markdown destination for " + url);
    }
    text = text.slice(0, start) + destination(file, url, locale, base) + text.slice(end);
  }
  return text;
}

export function render(file, text, translation, base = "/") {
  const locale = translation ? "/zh-cn" : "";
  const source = blocks(text);
  const prose = source.filter(block => block.type !== "code");
  if (translation && (translation.sha256 !== digest(text) || translation.blocks.length !== prose.length)) {
    throw Error(file + " needs a translation update");
  }
  const slugger = new GithubSlugger();
  let index = 0;
  const result = source.map(({ raw, type }) => {
    if (type === "code") return raw;
    const value = translation ? translation.blocks[index++] : raw;
    if (!value?.trim()) throw Error(file + " empty block " + index);
    const block = inspectBlock(value);
    if (translation && block.signature !== inspectBlock(raw).signature) {
      throw Error(file + " changed links, code, decimal values or structure at block " + index);
    }
    if (type === "heading" && raw.startsWith("##")) {
      return value + " {#" + slugger.slug(raw.replace(/^#+ /, "")) + "}";
    }
    return rewriteLinks(value, block.links, file, locale, base);
  });
  const title = result.shift();
  if (!title.startsWith("# ")) throw Error("Missing title " + file);
  return "---\ntitle: " + JSON.stringify(title.slice(2)) + "\n---\n\n" + result.join("\n\n") + "\n";
}
