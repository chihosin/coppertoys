import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const parts = await Promise.all(['rules','profile'].map(name =>
    readFile(new URL('../src/py/coppertoys/bridge/'+name+'.js',import.meta.url),'utf8')));
const run = new (Object.getPrototypeOf(async()=>{}).constructor)('eda','__CLI__',parts.join('\n'));
const args = {project:'p', board:'B', boardId:'b', pcb:'c', timeoutMs:10};
function setup() {
    const board = {name:'B',uuid:'b',parentProjectUuid:'p',pcb:{uuid:'c'}};
    const active = {uuid:'c',documentType:3,tabId:'t',parentProjectUuid:'p'};
    const calls = [];
    const eda = {
        sys_Environment:{isHalfOfflineMode:()=>true,getEditorCurrentVersion:()=>'4.1'},
        dmt_Project:{getCurrentProjectInfo:()=>({uuid:'p'}),waitForReady:()=>true},
        dmt_Board:{getCurrentBoardInfo:()=>board,getAllBoardsInfo:()=>[board]},
        dmt_EditorControl:{openDocument:()=>'t',activateDocument:()=>true,waitForDocumentReady:()=>true},
        dmt_SelectControl:{getCurrentDocumentInfo:()=>active},
        pcb_Drc:{getCurrentRuleConfiguration:()=>({config:{future:1},name:'X'}),
            getNetRules:()=>[],getRegionRules:()=>[],getNetByNetRules:()=>({}),
            overwriteNetRules:()=>assert.fail('write')},
        pcb_Layer:{getStackup:()=>({unit:'mil',layers:[{}]})}
    };
    async function read(){
        for(const api of [eda.pcb_Drc,eda.pcb_Layer]){
            for(const [key,fn] of Object.entries(api)){
                api[key]=()=>{calls.push(key);return fn()};
            }
        }
        return JSON.parse((await run(eda,{args})).json);
    }
    return {eda,read,active,calls};
}
test('one read per method, no setter, missing physical is independent',async()=>{
    const {read,calls}=setup();
    const {scopes}=await read();
    assert.equal(scopes.physical.status,'unsupported');
    assert.equal(scopes.configuration.value.config.future,1);
    assert.equal(scopes.net.setterAvailable,true);
    assert.deepEqual(scopes.net.value,[]);
    assert.equal(calls.length,5);
    assert.equal(new Set(calls).size,5);
});
test('partial scopes distinguish missing data and errors',async()=>{
    const {eda,read}=setup();
    eda.pcb_Drc.getRegionRules=()=>[null];
    eda.pcb_Drc.getNetRules=()=>null;
    eda.pcb_Drc.getNetByNetRules=()=>{throw Error('bad')};
    eda.pcb_Layer.getStackup=()=>new Promise(()=>{});
    const {scopes}=await read();
    assert.equal(scopes.net.status,'empty');
    assert.equal(scopes.region.status,'malformed');
    assert.equal(scopes.stackup.status,'timeout');
    assert.equal(scopes.net_by_net.status,'error');
});
test('drift and cancellation stop the capture',async()=>{
    const {eda,read,active}=setup();
    eda.pcb_Drc.getNetRules=()=>{active.tabId='other';return []};
    await assert.rejects(read(),/TARGET_MISMATCH/);
    const other=setup();
    other.eda.pcb_Drc.getNetRules=()=>{throw Object.assign(Error('cancel'),{name:'AbortError'})};
    await assert.rejects(other.read(),/cancel/);
});
test('oversized scope does not hide other readings',async()=>{
    const {eda,read}=setup();
    eda.pcb_Drc.getNetRules=()=>[{name:'x'.repeat(8*1024*1024)}];
    const {scopes}=await read();
    assert.equal(scopes.net.status,'oversized');
    assert.equal(scopes.stackup.status,'ok');
    assert.ok(!('value' in scopes.net));
});

function transfer() {
    const {eda, active} = setup();
    const before = {name:'test',config:{Physics:{Track:{t:{isSetDefault:true,
        form:{data:{'1':{defaultValue:6,minValue:4,maxValue:100}}}}}}}};
    const after=structuredClone(before);
    after.config.Physics.Track.t.form.data['1'].defaultValue=8;
    let rules=before;
    const calls=[];
    eda.pcb_Drc.getCurrentRuleConfiguration=()=>rules;
    eda.pcb_Drc.checkDetailed=()=>({state:'passed',failedItems:0,totalCount:0,violations:[],groups:[{count:0}]});
    eda.pcb_Drc.overwriteCurrentRuleConfiguration=config=>{
        calls.push(config);
        rules={...rules,config};
        return true;
    };
    eda.pcb_Document={save:()=>{calls.push('save');return true;}};
    const write={expected:{configuration:structuredClone(before),net:[],region:[],net_by_net:{},stackup:{unit:'mil',layers:[{}]}},
        configuration:after};
    const apply=async()=>JSON.parse((await run(eda,{args:{...args,write}})).json);
    return {eda,active,apply,calls,before,after,write};
}

test('default transfer sends only the reviewed inner configuration once',async()=>{
    const {apply,after,calls}=transfer();
    const result=await apply();
    assert.equal(result.saved,true);
    assert.deepEqual(calls,[after.config,'save']);
    assert.deepEqual(result.scopes.configuration.value,after);
});

test('no-op, missing methods and stale reads never write',async()=>{
    for(const fault of ['stale','unavailable','mixed','unselected','drc','partial','unchanged']){
        const {eda,apply,calls,before,after}=transfer();
        if(fault==='stale') before.name='other';
        if(fault==='unavailable') delete eda.pcb_Drc.overwriteCurrentRuleConfiguration;
        if(fault==='mixed') eda.pcb_Drc.getNetRules=()=>[{name:'changed'}];
        if(fault==='unselected') after.config.extra='not allowed';
        if(fault==='drc') eda.pcb_Drc.checkDetailed=()=>({totalCount:1});
        if(fault==='partial') eda.pcb_Drc.getRegionRules=()=>null;
        if(fault==='unchanged') after.config=before.config;
        await assert.rejects(apply);
        assert.deepEqual(calls,[]);
    }
});

test('uncertain writes and focus drift stop before save without retry',async()=>{
    for(const fault of ['false','throw','timeout','focus','reset','wrong','save']){
        const {eda,active,apply,calls}=transfer();
        const setter=eda.pcb_Drc.overwriteCurrentRuleConfiguration;
        eda.pcb_Drc.overwriteCurrentRuleConfiguration=async value=>{
            setter(value);
            if(fault==='false')return false;
            if(fault==='wrong')return 1;
            if(fault==='throw')throw Error('failed');
            if(fault==='timeout')return new Promise(()=>{});
            if(fault==='focus')active.tabId='other';
            if(fault==='reset')eda.pcb_Drc.getNetRules=()=>[{name:'replaced'}];
            return true;
        };
        if(fault==='save')eda.pcb_Document.save=()=>{calls.push('save');return false;};
        await assert.rejects(apply);
        assert.equal(calls.length,fault==='save'?2:1);
    }
});

test('via dimensions and concurrent changes are checked before overwriting', async()=>{
    for(const fault of ['minimum','maximum','inverted','type','concurrent','none']){
        const {eda,before,after,write,apply,calls}=transfer();
        const via={v:{isSetDefault:true,form:{
            viaOuterdiameterDefault:20,viaOuterdiameterMin:16,viaOuterdiameterMax:40,
            viaInnerdiameterDefault:12,viaInnerdiameterMin:8,viaInnerdiameterMax:24
        }}};
        for(const rule of [before,after,write.expected.configuration]){
            rule.config.Physics['Via Size']=structuredClone(via);
        }
        const form=after.config.Physics['Via Size'].v.form;
        form.viaOuterdiameterDefault=22;
        form.viaInnerdiameterDefault=10;
        if(fault==='minimum')form.viaInnerdiameterDefault=7;
        if(fault==='maximum')form.viaOuterdiameterDefault=42;
        if(fault==='inverted')form.viaInnerdiameterDefault=23;
        if(fault==='type')form.viaInnerdiameterDefault='10';
        if(fault==='concurrent'){
            const check=eda.pcb_Drc.checkDetailed;
            eda.pcb_Drc.checkDetailed=()=>{before.config.extra=true;return check()};
        }
        if(fault==='none'){
            await apply();
            assert.deepEqual(calls,[after.config,'save']);
        }else{
            await assert.rejects(apply);
            assert.deepEqual(calls,[]);
        }
    }
});
