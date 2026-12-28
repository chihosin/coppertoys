import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const read = (file) => readFileSync(file, "utf8");
const staging = mkdtempSync(join(tmpdir(), "coppertoys-index-"));
let schema;
try {
  execFileSync("tsp", ["compile", ".", "--warn-as-error", "--output-dir", staging], { stdio: "inherit" });
  schema = JSON.parse(read(join(staging, "@typespec/json-schema/index-v1.json")));
} finally {
  rmSync(staging, { recursive: true, force: true });
}

const defs = schema.$defs;
for (const [name, model] of Object.entries(defs)) {
  delete model.$id;
  delete model.$schema;
  defs[name] = JSON.parse(JSON.stringify(model), (key, value) => {
    if (key !== "$ref") return value;
    if (value.startsWith("#/")) return "#/$defs/" + name + value.slice(1);
    if (!value.endsWith(".json")) throw Error(value);
    return "#/$defs/" + value.slice(0, -5);
  });
}
schema.oneOf = ["Summary", "Network", "Failure"].map(name => ({ $ref: "#/$defs/" + name }));

const outputs = {
  [schema.$id]: JSON.stringify(schema, null, 2) + "\n",
  "index_v1.py": read("validator.py.in").replace("__MAJOR__", "1").replace("__SCHEMA__", schema.$id),
};
mkdirSync("../../contracts/generated", { recursive: true });
for (const [file, data] of Object.entries(outputs)) {
  const path = join("../../contracts/generated", file);
  if (!process.argv.includes("--check")) writeFileSync(path, data);
  else if (read(path) !== data) throw Error("Stale " + path);
}
for (const file of readdirSync("../../contracts/generated"))
  if (!(file in outputs) && file !== "__pycache__") throw Error("Unexpected output " + file);
