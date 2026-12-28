const {project, board, boardId, pcb, timeoutMs = 8000} = __CLI__.args;
const version = eda.sys_Environment.getEditorCurrentVersion(false);
function requireTarget(ok) {
    if (!ok) throw Error("TARGET_MISMATCH: profile capture target changed");
}
async function checkProject() {
    requireTarget(eda.sys_Environment.isHalfOfflineMode() &&
        (await eda.dmt_Project.getCurrentProjectInfo())?.uuid === project);
}
const matches = b => b?.parentProjectUuid === project && b.name === board &&
    b.uuid === boardId && b.pcb?.uuid === pcb;
await checkProject();
requireTarget(await eda.dmt_Project.waitForReady(project, 15000));
const boards = await eda.dmt_Board.getAllBoardsInfo();
requireTarget(boards.length === 1 && matches(boards[0]));
const editor = eda.dmt_EditorControl;
const tab = await editor.openDocument(pcb);
requireTarget(tab && await editor.waitForDocumentReady(tab, 15000) && await editor.activateDocument(tab));
async function focus() {
    await checkProject();
    const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    requireTarget(doc?.uuid === pcb && doc.parentProjectUuid === project &&
        doc.tabId === tab && doc.documentType === 3 && matches(await eda.dmt_Board.getCurrentBoardInfo()));
}
const record = x => x !== null && typeof x === "object" && !Array.isArray(x);
const rows = x => Array.isArray(x) && x.every(record);
const methods = [
    ["configuration","pcb_Drc","CurrentRuleConfiguration",x => record(x.config) && typeof x.name === "string"],
    ["net","pcb_Drc","NetRules",rows],
    ["region","pcb_Drc","RegionRules",rows],
    ["net_by_net","pcb_Drc","NetByNetRules",x => record(x) && Object.values(x).every(rows)],
    ["stackup","pcb_Layer","Stackup",x => rows(x.layers) && x.layers.length && x.unit === "mil"],
    ["physical","pcb_Layer","CurrentPhysicalStackingConfiguration",x =>
        rows(x.list) && x.list.length && Number.isInteger(x.layerCount) && x.layerCount >= 2 && typeof x.name === "string"]
];
async function read(api, getter, valid, ...args) {
    if (typeof api?.[getter] !== "function") return {status:"unsupported"};
    let timer;
    const expired = Symbol();
    try {
        const timeout = new Promise(resolve => {
            if (typeof setTimeout === "function") timer = setTimeout(() => resolve(expired), timeoutMs);
            else eda.sys_Timer.setTimeoutTimer("profile-" + Math.random(), timeoutMs, () => resolve(expired));
        });
        const value = await Promise.race([api[getter](...args), timeout]);
        if (value === expired) return {status:"timeout"};
        if (value == null) return {status:"empty"};
        if (!valid(value)) return {status:"malformed"};
        const json = JSON.stringify(value, (k,v) => {
            if (typeof v === "number" && !Number.isFinite(v)) throw Error("Non-finite response");
            return v;
        });
        if (json.length > 8 * 1024 * 1024) return {status:"oversized"};
        return {status:"ok", value:JSON.parse(json)};
    } catch (error) {
        if (error?.name === "AbortError") throw error;
        return {status:"error", reason:String(error)};
    } finally {
        if (timer !== undefined) clearTimeout(timer);
    }
}
async function capture(entries) {
    const scopes = {};
    for (const [key, namespace, suffix, valid] of entries) {
        await focus();
        const api = eda[namespace], getter = "get" + suffix;
        const setter = key === "stackup" ? null : "overwrite" + suffix;
        const response = await read(api, getter, valid);
        await focus();
        scopes[key] = {method:namespace+"."+getter, setter, setterAvailable:!!setter &&
            typeof api?.[setter] === "function", ...response};
    }
    if (methods.slice(0,4).every(([key]) => scopes[key].status === "ok")) {
        validateRules(Object.fromEntries(Object.entries(scopes).map(([key,row])=>[key,row.value])));
    }
    return scopes;
}

function same(a,b) {
    if (a === b) return true;
    if (!a || !b || typeof a !== "object" || typeof b !== "object" ||
        Array.isArray(a) !== Array.isArray(b)) return false;
    return Object.keys(a).length === Object.keys(b).length &&
        Object.keys(a).every(k => Object.prototype.hasOwnProperty.call(b,k) && same(a[k],b[k]));
}

function dimension(value,min,max) {
    if (![value,min,max].every(Number.isFinite) || value <= 0 || value < min || value > max)
        throw Error("Default dimension out of range");
    return value;
}

function checkDefaults(before,after) {
    const copy = JSON.parse(JSON.stringify(before));
    for (const kind of ["Track","Via Size"]) {
        const group = copy.config.Physics[kind];
        if (!group) continue;
        const defaults = Object.keys(group).filter(k => group[k].isSetDefault === true);
        if (defaults.length !== 1) throw Error("Ambiguous default");
        const name = defaults[0], original = group[name].form;
        const target = after.config.Physics[kind][name].form;
        if (same(original,target)) continue;
        if (kind === "Track") {
            if (!same(Object.keys(original.data),["1"])) throw Error("Layer-specific track");
            const layer = original.data["1"];
            layer.defaultValue = dimension(target.data["1"].defaultValue,layer.minValue,layer.maxValue);
        } else {
            for (const key of ["viaOuterdiameter","viaInnerdiameter"]) {
                original[key+"Default"] = dimension(target[key+"Default"], original[key+"Min"], original[key+"Max"]);
            }
            if (!(original.viaOuterdiameterDefault > original.viaInnerdiameterDefault)) throw Error("Invalid via");
        }
    }
    if (!same(copy,after) || same(before,after)) throw Error("Unexpected default delta");
}

function verify(scopes,expected) {
    for (const [key] of methods.slice(0,5)) {
        if (scopes[key].status !== "ok" || !same(scopes[key].value,expected[key]))
            throw Error("Rule transfer mismatch: " + key);
    }
}

async function checked(api,method,valid,...args) {
    await focus();
    const result = await read(api,method,valid,...args);
    await focus();
    if (result.status !== "ok") throw Error(method + ": " + result.status);
    return result.value;
}

const scopes = await capture(methods);
const result = {project, board, boardId, pcb, version, scopes};
if (__CLI__.args.write !== undefined) {
    const {expected, configuration} = __CLI__.args.write;
    verify(scopes,expected);
    checkDefaults(expected.configuration,configuration);
    if (!scopes.configuration.setterAvailable || typeof eda.pcb_Document?.save !== "function")
        throw Error("Missing rule overwrite or save");
    result.drc = await checked(eda.pcb_Drc,"checkDetailed",d =>
        d.state === "passed" && d.failedItems === 0 && d.totalCount === 0 &&
        Array.isArray(d.violations) && !d.violations.length &&
        rows(d.groups) && d.groups.length && d.groups.every(g => g.count === 0),{includeGroups:true});
    verify(await capture(methods.slice(0,5)),expected);
    await checked(eda.pcb_Drc,"overwriteCurrentRuleConfiguration",v => v === true,
        JSON.parse(JSON.stringify(configuration.config)));
    const proposed = {...expected,configuration};
    verify(await capture(methods.slice(0,5)),proposed);
    result.saved = await checked(eda.pcb_Document,"save",v => v === true);
    result.scopes = await capture(methods);
    verify(result.scopes,proposed);
}
return {json:JSON.stringify(result)
    .replace(/[^\x00-\x7f]/g, ch => "\\u"+ch.charCodeAt(0).toString(16).padStart(4,"0"))};
