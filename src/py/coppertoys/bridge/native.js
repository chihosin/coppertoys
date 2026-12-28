// One locally owned session, one board. Never use the current tab as a target.
const {project, board, pcb, pages, repour, layers} = __CLI__.args;
const editor = eda.dmt_EditorControl;
function check(value, message) {
    if (!value) throw Error('NATIVE_CHECK: ' + message);
}
check(eda.sys_Environment.isHalfOfflineMode(), 'HALF_OFFLINE required');
check(await eda.dmt_Project.waitForReady(project, 15000), 'Project not ready');
async function checkProject() {
    check((await eda.dmt_Project.getCurrentProjectInfo())?.uuid === project, 'Project changed');
}
await checkProject();
const boards = await eda.dmt_Board.getAllBoardsInfo();
function matchesBoard(item) {
    return item?.parentProjectUuid === project && item.name === board && item.pcb?.uuid === pcb;
}
check(boards.length === 1 && matchesBoard(boards[0]), 'Unexpected board');
const boardId = boards[0].uuid;
async function focus(id, tab) {
    await checkProject();
    if (id === pcb) {
        const current = await eda.dmt_Board.getCurrentBoardInfo();
        check(matchesBoard(current) && current.uuid === boardId, 'Active board changed');
    }
    const active = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    check(eda.sys_Environment.isHalfOfflineMode(), 'HALF_OFFLINE required');
    check(active?.uuid === id && active.tabId === tab && active.parentProjectUuid === project &&
        (id !== pcb || active.documentType === 3), 'Active document changed');
}
async function select(id) {
    const tab = await editor.openDocument(id);
    check(tab && await editor.waitForDocumentReady(tab, 15000) && await editor.activateDocument(tab), 'Cannot load ' + id);
    await focus(id, tab);
    return tab;
}
function encode(result) {
    // The CLI may split a UTF-8 sequence at a result-channel chunk boundary.
    return {json: JSON.stringify(result).replace(/[^\x00-\x7f]/g,
        ch => '\\u' + ch.charCodeAt(0).toString(16).padStart(4, '0'))};
}
async function waitForConsistency() {
    const timeoutMs = __CLI__.args.consistencyTimeoutMs;
    if (typeof eda.sch_Document?.waitForAllDocsConsistent !== 'function') {
        return {timeoutMs, error:'missing'};
    }
    let response;
    try {
        response = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs});
    } catch {
        return {timeoutMs, error:'rejected'};
    }
    const {ok, timeout, startTime, endTime, details} = response ?? {};
    const elapsedMs = Number.isFinite(startTime) && Number.isFinite(endTime)
        ? endTime - startTime : null;
    return {timeoutMs, ok, timeout, startTime, endTime, elapsedMs, details};
}
const consistency = {};
const sheets = {};
if (pages.length) {
    const linked = boards[0].schematic?.page?.map(p => p.uuid).sort();
    check(new Set(pages).size === pages.length && JSON.stringify(linked) === JSON.stringify(pages),
        'Board schematic pages missing');
    const actual = (await eda.dmt_Schematic.getAllSchematicsInfo()).flatMap(s => s.page.map(p => p.uuid)).sort();
    check(JSON.stringify(actual) === JSON.stringify(pages), 'Page coverage mismatch');
    for (const id of pages) {
        const tab = await select(id);
        const wait = await waitForConsistency();
        await focus(id, tab);
        consistency[id] = wait;
        if (wait.ok !== true || wait.timeout !== false || wait.elapsedMs == null || wait.elapsedMs < 0) {
            return encode({project, board, pcb, consistency, failedPage:id});
        }
        const netlist = JSON.parse(await eda.sch_Netlist.getNetlist('JLCEDA'));
        const erc = await eda.sch_Drc.check(true, false, true);
        check(netlist.projectId === project && netlist.components && Array.isArray(erc), 'Incomplete schematic');
        await focus(id, tab);
        sheets[id] = {netlist, erc};
    }
}
const tab = await select(pcb);
const rebuilt = {};
if (repour) {
    const stack = await eda.pcb_Layer.getStackup();
    const targets = stack.layers.filter(item => item.kind === 'copper' &&
        layers.includes(item.layerId)).map(item => item.layerId);
    check(targets.length === layers.length && new Set(targets).size === layers.length,
        'Disabled or ambiguous pour layer');
    for (const layer of targets) {
        await focus(pcb, tab);
        const fills = await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer(layer);
        check(Array.isArray(fills) && fills.length, 'No pours on layer ' + layer);
        rebuilt[layer] = fills.length;
    }
    await focus(pcb, tab);
    check(await eda.pcb_Document.save(), 'Save failed');
    await focus(pcb, tab);
}
const drc = await eda.pcb_Drc.checkDetailed({includeGroups:true});
check(Array.isArray(drc?.violations) && drc.totalCount === drc.violations.length, 'Incomplete native DRC');
const components = [];
const fields = (o, keys) => Object.fromEntries(keys.split(' ').map(k => [k, o['getState_'+k]()]));
for (const item of await eda.pcb_PrimitiveComponent.getAll()) {
    const part = fields(item, 'PrimitiveId Designator X Y Rotation Layer Footprint UniqueId');
    const pads = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(part.PrimitiveId);
    components.push({...part, pads:pads.map(p => fields(p,'PrimitiveId PadNumber Net X Y Layer'))});
}
const source = await eda.sys_FileManager.getDocumentSource();
const stackup = await eda.pcb_Layer.getStackup();
const ruleSet = await readRules();
const rules = ruleSet.configuration;
const pcbNetlist = JSON.parse(await eda.pcb_Net.getNetlist("JLCEDA"));
check(pcbNetlist.projectId === project && pcbNetlist.components && rules?.config, "Incomplete PCB evidence");
const copper = (await eda.pcb_PrimitivePoured.getAll()).map(p => ({
    ...fields(p, 'PourPrimitiveId Layer'),
    fills:p.getState_PourFills().map(f => ({fill:f.fill, width:f.lineWidth,
        path:f.path.getSourceStrictComplex?.() ?? f.path.getSource()}))
}));
await focus(pcb, tab);
const result = {project, board, pcb, pcbTitle:boards[0].pcb.name, pcbDescription:boards[0].pcb.description, consistency, sheets, rules, ruleSet, pcbNetlist, components, source, copper, stackup, drc, rebuilt,
    version:eda.sys_Environment.getEditorCurrentVersion()};
function stablePcbSource(text) {
    const split = text.indexOf('\n');
    const [key, raw] = text.slice(0, split).trimEnd().split('||');
    check(split >= 0 && JSON.parse(key).type === 'DOCHEAD' && raw?.endsWith('|'), 'Invalid PCB source');
    const header = JSON.parse(raw.slice(0, -1));
    check(header.uuid === pcb && header.docType === 'PCB', 'Wrong PCB source');
    // Pro regenerates these fields each time the same document is read.
    delete header.client;
    delete header.updateTime;
    delete header.version;
    return key + '||' + JSON.stringify(header) + text.slice(split);
}
// Use the editor's glyph outlines. Installed fonts and the offline stroke
// renderer cannot establish positive copper for a native STRING.
if (typeof source === 'string' && source.includes('"STRING"') && stackup?.layers) {
    const boxes = Object.create(null);
    try {
        const layers = new Set(stackup.layers.filter(l => l.kind === 'copper').map(l => l.layerId));
        for (const text of await eda.pcb_PrimitiveString.getAll()) {
            if (!layers.has(text.getState_Layer())) continue;
            const id = text.getState_PrimitiveId();
            check(id && !(id in boxes), 'Ambiguous text ID');
            boxes[id] = await eda.pcb_Primitive.getPrimitivesBBox([id]);
        }
    } catch (error) {
        result.copperText = {error:String(error)};
    }
    // Target checks must never be downgraded to an optional artwork error.
    await focus(pcb, tab);
    if (!result.copperText && Object.keys(boxes).length) {
        const before = stablePcbSource(source);
        try {
            const file = await eda.pcb_ManufactureData.getGerberFile('Text', false, 'mm',
                {integerNumber:4, decimalNumber:5}, undefined, undefined, ['Text']);
            check(file?.size && file.size <= 16 * 1024 * 1024, 'Missing or oversized text artwork');
            const data = await new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () => resolve(reader.result);
                reader.onerror = () => reject(Error('Cannot read text artwork'));
                reader.readAsDataURL(file);
            });
            result.copperText = {boxes, zip_base64:data.slice(data.indexOf(',') + 1)};
        } catch (error) {
            result.copperText = {error:String(error)};
        }
        await focus(pcb, tab);
        const after = await eda.sys_FileManager.getDocumentSource();
        check(before === stablePcbSource(after), 'PCB changed during text export');
        await focus(pcb, tab);
    }
}
if (__CLI__.args.footprint) {
    const uid = __CLI__.args.footprint;
    check(components.some(c => c.Footprint?.uuid === uid), "Unexpected footprint");
    result.footprintSource = await eda.lib_Footprint.getDocumentSource(uid, "project");
    await focus(pcb, tab);
}
return encode(result);
