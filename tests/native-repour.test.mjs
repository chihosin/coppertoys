// Node simulation only. No EasyEDA desktop, user project or file is opened.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import test from "node:test";

const bridge = name => readFile(new URL("../src/py/coppertoys/bridge/" + name, import.meta.url), "utf8");
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const run = new AsyncFunction("eda", "__CLI__", await bridge("rules.js") + "\n" + await bridge("native.js"));
const target = {project:"local", board:"Demo", pcb:"layout", pages:["a","b"], consistencyTimeoutMs:60000, repour:true, layers:[1,2]};
const warnings = {a:[{type:"warn", message:"Existing warning"}], b:[{type:"error", message:"unconnected"}]};
const stack = {layers:[{kind:"copper", layerId:1}, {kind:"dielectric"}, {kind:"copper", layerId:2}]};

function simulate(change = () => {}) {
    const page = [{uuid:"b"}, {uuid:"a"}];
    const state = {
        project:"local", offline:true, active:null, calls:[],
        board:{uuid:"board-id", name:"Demo", parentProjectUuid:"local", pcb:{uuid:"layout"}, schematic:{page}},
    };
    const netlist = {getNetlist: () => JSON.stringify({projectId:"local", components:{}})};
    const eda = {
        sys_Environment:{isHalfOfflineMode:() => state.offline, getEditorCurrentVersion:() => "simulation"},
        sys_FileManager:{getDocumentSource:() => "source"},
        dmt_Project:{waitForReady:() => true, getCurrentProjectInfo:() => ({uuid:state.project})},
        dmt_Board:{getAllBoardsInfo:() => [state.board], getCurrentBoardInfo:() => state.board},
        dmt_Schematic:{getAllSchematicsInfo:() => [{page}]},
        dmt_EditorControl:{
            openDocument:id => id + "-tab",
            waitForDocumentReady:() => true,
            activateDocument(tabId) {
                const uuid = tabId.split("-")[0];
                state.active = {uuid, tabId, parentProjectUuid:"local", documentType:uuid === "layout" ? 3 : 1};
                return true;
            },
        },
        dmt_SelectControl:{getCurrentDocumentInfo:() => state.active},
        sch_Document:{waitForAllDocsConsistent:() => ({ok:true,timeout:false,startTime:10,endTime:15})},
        sch_Netlist:netlist,
        sch_Drc:{check:() => warnings[state.active.uuid]},
        pcb_Layer:{getStackup() { change("stack",state); return stack; }},
        pcb_PrimitivePour:{rebuildCopperRegionsByLayer(layer) {
            state.calls.push(layer);
            change(layer,state);
            return [{}];
        }},
        pcb_Document:{save() {
            state.calls.push("save");
            change("save",state);
            return true;
        }},
        pcb_Drc:{
            checkDetailed() {
                state.calls.push("DRC");
                return {violations:[], totalCount:0};
            },
            getCurrentRuleConfiguration:() => ({name:"default",config:{}}),
            getNetRules:() => [], getRegionRules:() => [], getNetByNetRules:() => ({}),
        },
        pcb_PrimitiveComponent:{getAll:() => []},
        pcb_PrimitivePoured:{getAll:() => []},
        pcb_Net:netlist,
    };
    return {eda,state,call:(args = {}) => run(eda,{args:{...target,...args}})};
}

test("simulation: independently retain every page's ERC and save exactly once", async () => {
    const {state,call} = simulate();
    const result = JSON.parse((await call()).json);
    assert.deepEqual(state.calls,[1,2,"save","DRC"]);
    assert.deepEqual(result.rebuilt,{"1":1,"2":1});
    assert.deepEqual(Object.keys(result.sheets),["a","b"]);
    for (const id of target.pages) assert.deepEqual(result.sheets[id].erc,warnings[id]);
});

test("simulation: a slow first page must settle before reading each netlist", async () => {
    const {eda,state,call} = simulate();
    const calls = [];
    eda.sch_Document.waitForAllDocsConsistent = ({timeoutMs}) => {
        const id = state.active.uuid;
        calls.push("wait " + id);
        const delay = id === "a" ? 35000 : 80;
        return {ok:delay <= timeoutMs, timeout:delay > timeoutMs, startTime:10, endTime:10 + delay};
    };
    const get = eda.sch_Netlist.getNetlist;
    eda.sch_Netlist = {getNetlist() { calls.push("read " + state.active.uuid); return get(); }};
    const result = JSON.parse((await call()).json);
    assert.deepEqual(calls, ["wait a","read a","wait b","read b"]);
    assert.equal(result.consistency.a.elapsedMs, 35000);
    assert.equal(result.consistency.b.elapsedMs, 80);
    assert.equal(result.consistency.a.timeoutMs, 60000);
    assert.deepEqual(result.sheets.b.erc, warnings.b);
    assert.equal(result.sheets.a.consistency, undefined);
});

const stalled = {ok:false, timeout:true, startTime:100, endTime:60600, details:[
    {doc:"a", state:"initialized", pendingTasks:0, lastStatus:null},
    {doc:"b", state:"initializing", pendingTasks:2, lastStatus:"failure"},
]};
for (const [name,wait] of Object.entries({
    timeout:() => stalled,
    unavailable:() => ({ok:false,timeout:false,startTime:0,endTime:0}),
    missing:undefined,
    rejected:async () => { throw Error("host error"); },
    empty:() => null,
    contradictory:() => ({...stalled,ok:true}),
})) {
    test("simulation: consistency " + name + " stops before reading the failed page or editing", async () => {
        const {eda,state,call} = simulate();
        const ready = eda.sch_Document.waitForAllDocsConsistent;
        const reads = [];
        eda.sch_Drc.check = () => { reads.push(state.active.uuid); return []; };
        const get = eda.sch_Netlist.getNetlist;
        eda.sch_Netlist = {getNetlist() { reads.push(state.active.uuid); return get(); }};
        eda.sch_Document.waitForAllDocsConsistent = () => {
            eda.sch_Document.waitForAllDocsConsistent = wait;
            return ready();
        };
        const result = JSON.parse((await call()).json);
        assert.equal(result.failedPage, "b");
        assert.equal(result.consistency.a.ok, true);
        const failed = result.consistency.b;
        if (name === "timeout") {
            assert.deepEqual(failed, {...stalled,timeoutMs:60000,elapsedMs:60500});
        } else if (name === "unavailable") {
            assert.equal(failed.timeout, false);
            assert.equal(failed.elapsedMs, 0);
        } else if (name === "missing" || name === "rejected") {
            assert.equal(failed.error, name);
        }
        assert.deepEqual(reads, ["a","a"]);
        assert.deepEqual(state.calls, []);
        assert.equal(result.sheets, undefined);
    });
}

test("simulation: a tab change during the wait invalidates even a timeout report", async () => {
    const {eda,state,call} = simulate();
    eda.sch_Document.waitForAllDocsConsistent = () => { state.active.tabId = "other"; return stalled; };
    await assert.rejects(call(), /Active document changed/);
    assert.deepEqual(state.calls, []);
});

test("simulation: explicit PCB-only inspection makes no edits", async () => {
    const {state,call} = simulate();
    const result = JSON.parse((await call({pages:[],repour:false,layers:[]})).json);
    assert.deepEqual(result.sheets,{});
    assert.deepEqual(state.calls,["DRC"]);
});

for (const [when,expected] of [["stack",[]],[1,[1]],[2,[1,2]],["save",[1,2,"save"]]]) {
    for (const [name,mutate] of Object.entries({
        mode:s => { s.offline = false; },
        project:s => { s.project = "foreign"; },
        board:s => { s.board = {...s.board, name:"different"}; },
        pcb:s => { s.board = {...s.board, pcb:{uuid:"other"}}; },
        type:s => { s.active.documentType = 1; },
        tab:s => { s.active.tabId = "other-tab"; },
        document:s => { s.active.uuid = "other"; },
    })) {
        test(`simulation: ${name} changed during ${when} stops the next operation`,async () => {
            const {state,call} = simulate((step,s) => { if (step === when) mutate(s); });
            await assert.rejects(call(), /NATIVE_CHECK/);
            assert.deepEqual(state.calls,expected);
        });
    }
}

for (const [name,mutate] of Object.entries({
    "missing sheet":eda => { eda.dmt_Schematic.getAllSchematicsInfo = () => [{page:[{uuid:"a"}]}]; },
    "wrong sheet on board":(_,s) => { s.board.schematic.page = [{uuid:"a"},{uuid:"x"}]; },
    "missing ERC result":eda => { eda.sch_Drc.check = () => undefined; },
    "duplicate layer":eda => { eda.pcb_Layer.getStackup = () => ({layers:[stack.layers[0],stack.layers[0]]}); },
    "missing layer":eda => { eda.pcb_Layer.getStackup = () => ({layers:[stack.layers[0]]}); },
})) {
    test("simulation: " + name + " refuses all edits",async () => {
        const {eda,state,call} = simulate();
        mutate(eda,state);
        await assert.rejects(call(), /NATIVE_CHECK/);
        assert.deepEqual(state.calls,[]);
    });
}

test("simulation: failed layer stops before saving partial fills",async () => {
    const {eda,state,call} = simulate();
    eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer = layer => {
        state.calls.push(layer);
        return layer === 1 ? [{}] : [];
    };
    await assert.rejects(call(),/No pours on layer 2/);
    assert.deepEqual(state.calls,[1,2]);
});

test("simulation: failed save cannot produce a check result",async () => {
    const {eda,state,call} = simulate();
    eda.pcb_Document.save = () => { state.calls.push("save"); return false; };
    await assert.rejects(call(),/Save failed/);
    assert.deepEqual(state.calls,[1,2,"save"]);
});

const films = new AsyncFunction("eda", "__CLI__", await bridge("native_films.js"));
for (const phase of ["unavailable", "open", "ready", "DRC"]) {
    test("simulation: manufacturing rejects an unverified mode at " + phase, async () => {
        const {eda,state} = simulate();
        if (phase === "unavailable") delete eda.sys_Environment.isHalfOfflineMode;
        if (phase === "open") state.offline = false;
        if (phase === "ready") eda.dmt_Project.waitForReady = () => {
            state.offline = false;
            return true;
        };
        eda.sys_FileManager.getDocumentSource = () => '{"type":"DOCHEAD"}||{"uuid":"layout","docType":"PCB"}|\n';
        eda.pcb_Drc.checkDetailed = () => {
            state.calls.push("DRC");
            state.offline = false;
            return {state:"passed",totalCount:0,failedItems:0,violations:[]};
        };
        eda.pcb_ManufactureData = {getGerberFile:() => state.calls.push("export")};
        await assert.rejects(films(eda,{args:{...target,operation:"manufacture"}}), /INVALID_MODE/);
        assert.deepEqual(state.calls, phase === "DRC" ? ["DRC"] : []);
        if (phase !== "DRC") assert.equal(state.active,null);
    });
}

function simulateText() {
    const {eda,state,call} = simulate();
    eda.sys_FileManager.getDocumentSource = () =>
        '{"type":"DOCHEAD"}||{"docType":"PCB","uuid":"layout","version":"1"}|\n{"type":"STRING"}';
    eda.pcb_PrimitiveString = {getAll:() => [1,3].map(layer => ({
        getState_Layer:() => layer, getState_PrimitiveId:() => "id" + layer,
    }))};
    const ids = [];
    eda.pcb_Primitive = {getPrimitivesBBox:([id]) => { ids.push(id); return {}; }};
    eda.pcb_ManufactureData = {getGerberFile:(...args) => {
        state.calls.push(args.at(-1));
        throw Error("Text export unavailable");
    }};
    return {eda,state,call,ids};
}

test("simulation: a failed text-only export retains native diagnostics and checks focus", async () => {
    const {eda,state,call,ids} = simulateText();
    const result = JSON.parse((await call({repour:false})).json);
    assert.deepEqual(ids,["id1"]);
    assert.deepEqual(state.calls.at(-1),["Text"]);
    assert.match(result.copperText.error,/Text export unavailable/);
    assert.equal(result.drc.totalCount,0);
    eda.pcb_ManufactureData.getGerberFile = () => { state.project = "foreign"; };
    await assert.rejects(call({repour:false}),/Project changed/);
});

test("simulation: a transient project mismatch before text export is fatal", async () => {
    const {eda,call,state} = simulateText();
    eda.pcb_Primitive.getPrimitivesBBox = () => {
        const current = eda.dmt_Project.getCurrentProjectInfo;
        eda.dmt_Project.getCurrentProjectInfo = () => {
            eda.dmt_Project.getCurrentProjectInfo = current;
            return {uuid:"foreign"};
        };
        return {};
    };
    await assert.rejects(call({repour:false}), /Project changed/);
    assert.deepEqual(state.calls,["DRC"]);
});

test("simulation: text export requires the same PCB even when the records match", async () => {
    const {eda,call} = simulateText();
    const source = eda.sys_FileManager.getDocumentSource();
    eda.pcb_ManufactureData.getGerberFile = () => {
        eda.sys_FileManager.getDocumentSource = () => source.replace("layout","foreign");
        return null;
    };
    await assert.rejects(call({repour:false}), /PCB source/);
});
