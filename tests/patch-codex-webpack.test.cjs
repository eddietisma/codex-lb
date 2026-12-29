'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const Module = require('node:module');
const vm = require('node:vm');
const { test } = require('node:test');

const scriptPath = path.join(__dirname, '..', 'Patch-Codex.ps1');
const engine = fs.readFileSync(scriptPath, 'utf8').match(/\$engineCode = @'\r?\n([\s\S]*?)\r?\n'@/)[1];
const loaded = new Module(scriptPath, module);
loaded._compile(engine.replace('if (true) {', 'if (false) {'), scriptPath);
const { transformWebpackPermissions, transformWebpackUsage } = loaded.exports;

const usageFixture = `export const __webpack_modules__={
target(e,t,n){let atom=(0,api.i1)(root,(thread)=>{return{activeWorkspaceRoot:null,conversationHostId:"local"}});n.d(t,{},{targetAtom:atom})},
config(e,t,n){let key=["user-saved-config"],atom=(0,api.vU)(root.scope,({cwd:dir=null,hostId:host})=>{});n.d(t,{},{configAtom:atom})},
provider(e,t,n){let atom=select(({summary:s})=>s.modelProvider||null);n.d(t,{},{threadProvider:atom})},
composer(e,t,n){
var hooks=n("qmMi"), route=n("route");
n.d(t,{ComposerContent:()=>ComposerContent});
function ComposerContent(input){let {sendBlocked:blocked}=function(opts){let threshold=1,{hostId:h,selectedModel:m,settings:s}=opts,host=void 0===h?"local":h,scope=(0,hooks.gh)(route.ctx);let active=(0,route.resolve)(scope);let thread=active,isMain="local"===scope.value.kind;
if(isMain)s.fallback();
let out={dataUpdatedAt:1,selectedModel:m,isUsageBannerEnabled:true,rateLimit:10,rateLimitWarningThreshold:threshold,sendBlocked:true},end=0;return end,out}(input),unused=0;return blocked}
},
banner(e,t,n){
n.d(t,{state:()=>state});
function state(){let account={hardBlocked:true},limit=true,banner=true,rate=10;let blocked=account.hardBlocked||limit;return {canShowUsageBanners:banner,imageGenerationLimit:null,onDismissImageGenerationLimit:null,rateLimit:rate,sendBlocked:blocked}}
},
adapter(e,t,n){
var hooks=n("qmMi"), threads=n("threads"), quota=n("a6kU");
n.d(t,{CodexComposerAdapter:()=>Adapter});
function Adapter(thread){let host=(0,hooks._U)(threads.qX,thread),reason=(0,hooks._U)(quota.o,host);return {submitDisabled:reason}}
},
capability(e,t,n){
n.d(t,{check:()=>check});
function check(request,host,provider){if(host==null)throw Error(\`Explicit-host capability requires hostId: \${request.name}\`);let checks=[];if(request.requiredRbacPermissions.length>0&&checks.push(true),request.requiresFirstPartyInference&&host==="local"){let request=provider,loading=false,error=false;checks.push({isCapable:!loading&&!error&&(request??"openai")==="openai"})}return checks[0]?.isCapable}
}
};`;

const currentUsageFixture = usageFixture.replaceAll('qmMi', 'Q840').replace(/composer\(e,t,n\)\{[\s\S]+?(?=banner\(e,t,n\))/, `composer(e,t,n){
var hooks=n("Q840"), route=n("route"), metadata=n("metadata");
n.d(t,{ComposerContent:()=>ComposerContent});
function routeThread(){let active,cache=[],scope=(0,hooks.gh)(route.ctx);cache[0]!==scope?(active=(0,route.resolve)(scope),cache[0]=scope):active=cache[1];return active}
function ComposerContent(input,thread){let {sendBlocked:blocked}=function(opts){let threshold=1,{hostId:h,selectedModel:m}=opts,host=void 0===h?"local":h,scope=(0,hooks.gh)(route.ctx),account=0;
let out={dataUpdatedAt:1,selectedModel:m,isUsageBannerEnabled:true,rateLimit:10,rateLimitWarningThreshold:threshold,sendBlocked:true},end=0;return end,out}(input),cwd=(0,hooks._U)(metadata.JN,thread),service=(0,hooks._U)(metadata.SG,thread);return blocked}
},
`);

const threadKeyUsageFixture = currentUsageFixture
  .replace('n.d(t,{ComposerContent:()=>ComposerContent});\nfunction routeThread', 'n.d(t,{ComposerContent:()=>ComposerContent,runFallback:()=>runFallback});\nfunction routeThread')
  .replace(/function routeThread.*\nfunction ComposerContent.*\n.*return blocked\}/, `var root=n("OWtl");
function ComposerContent(props){let {collaborationMode:mode,threadKey:key,usageBannerOptions:options,...rest}=props,model=mode?.settings.model??null,{sendBlocked:blocked}=function(opts){let threshold=1,{hostId:h,selectedModel:m}=opts,host=void 0===h?"local":h,scope=(0,hooks.gh)(root.u),key=0;
let out={dataUpdatedAt:1,selectedModel:m,isUsageBannerEnabled:true,rateLimit:10,rateLimitWarningThreshold:threshold,sendBlocked:true},end=0;return end,out}({hostId:rest.hostId,selectedModel:model}),unused=0;return blocked}
function runFallback(scope,thread){return function(e,{conversationId:t,hostId:h,selectedModel:m,modelList:l,settings:s}){if("local"!==h)return;return {fallbackModel:m}}(scope,{conversationId:thread,hostId:"local",selectedModel:"test"})}`)
  .replace('n.d(t,{state:()=>state});', `n.d(t,{state:()=>state});
var hooks=n("Q840"), route=n("Sd8U");
function routeThread(){let active,cache=[],scope=(0,hooks.gh)(route.PR);cache[0]!==scope?(active=(0,route.resolve)(scope),cache[0]=scope):active=cache[1];return active}`);

const scopedUsageFixture = threadKeyUsageFixture
  .replaceAll('Q840', 'fo2r')
  .replace('api.i1', 'api.Q8')
  .replace('route=n("route"), metadata=n("metadata");', 'route=n("route"), metadata=n("metadata"), bindings=n("bindings"), store=n("store");')
  .replace('var root=n("OWtl");', 'var root=n("OWtl"),threadState=metadata.JN;')
  .replace('}=props,model=', '}=props,scope=(0,hooks.gh)(route.PR),state=(0,store.L7)((0,bindings.WT)(threadState,key)),model=')
  .replace('threads=n("threads"), quota=n("a6kU");', 'threads=n("threads"), quota=n("a6kU"), bindings=n("bindings"), store=n("store");')
  .replace('(0,hooks._U)(threads.qX,thread),reason=(0,hooks._U)(quota.o,host)', '(0,store.L7)((0,bindings.WT)(threads.qX,thread)),reason=(0,store.L7)((0,bindings.WT)(quota.o,host))');

const shortExportUsageFixture = scopedUsageFixture
  .replace('(0,api.Q8)(', 'api.Q(')
  .replace('(0,api.vU)(', 'api.O(')
  .replaceAll('(0,hooks.gh)(', 'hooks.g(')
  .replaceAll('route.PR', 'route.P')
  .replace('(0,route.resolve)(', 'route.resolve(')
  .replace('(0,store.L7)((0,bindings.WT)(threadState,key)),model=', 'store.L(bindings.W(threadState,key)),context=(0,react.use)(root.u),model=')
  .replace('threadState=metadata.JN;', 'threadState=metadata.JN,react=n("react");')
  .replaceAll('(0,store.L7)(', 'store.L(')
  .replaceAll('(0,bindings.WT)(', 'bindings.W(')
  .replace('threads.qX', 'threads.n9');

// 26.1218 renumbered the webpack modules without changing these layouts.
const renumberedUsageFixture = shortExportUsageFixture
  .replaceAll('"fo2r"', '"KQsa"').replaceAll('"OWtl"', '"K9HU"').replaceAll('"Sd8U"', '"acXn"').replaceAll('"a6kU"', '"nbh6"');
function usageEntrypoints({ provider, configuredProvider = 'openai', targetHost = 'local', thread = 'existing' }, fixture = usageFixture) {
  const { output } = transformWebpackUsage(new Map([['usage.js', fixture]]));
  const modules = vm.runInNewContext(output.get('usage.js').replace('export const ', 'const ') + '\n;__webpack_modules__');
  const hooks = { _U: (read, input) => read(input), gh: () => ({ value: { kind: 'local' } }) };
  const bind = (read, input) => () => read(input);
  const read = atom => atom();
  const route = { resolve: () => thread };
  const scopedHooks = { ...hooks, _: hooks._U, g: hooks.gh };
  const imports = {
    qmMi: hooks,
    Q840: hooks,
    fo2r: scopedHooks,
    KQsa: scopedHooks,
    bindings: { WT: bind, W: bind },
    store: { L7: read, L: read },
    react: { use: () => null },
    route,
    Sd8U: route,
    acXn: route,
    OWtl: { u: 'root' },
    K9HU: { u: 'root' },
    target: { targetAtom: () => ({ cwd: '/repo', hostId: targetHost }) },
    config: { configAtom: () => ({ data: { model_provider: configuredProvider } }) },
    provider: { threadProvider: typeof provider === 'function' ? provider : () => provider },
    metadata: { JN: () => '/repo', SG: () => null },
    threads: { qX: () => 'local', n9: () => 'local' },
    a6kU: { o: () => 'reserve-limit,usage-limit' },
    nbh6: { o: () => 'reserve-limit,usage-limit' },
  };
  const load = id => {
    const exports = {};
    const requireModule = name => imports[name];
    requireModule.d = (target, fields) => {
      for (const [name, get] of Object.entries(fields)) Object.defineProperty(target, name, { get, enumerable: true });
    };
    modules[id]({}, exports, requireModule);
    return exports;
  };
  return { ...load('composer'), ...load('banner'), ...load('adapter'), ...load('capability') };
}

test('quota blocks and automatic fallback are suppressed only for the matching codex-lb thread', () => {
  for (const [state, blocked] of [
    [{ provider: 'codex-lb' }, false],
    [{ thread: null, configuredProvider: 'codex-lb' }, false],
    [{ provider: 'openai', configuredProvider: 'codex-lb' }, true],
    [{ provider: 'codex-lb', targetHost: 'remote' }, true],
  ]) {
    const ui = usageEntrypoints(state);
    let fallbacks = 0;
    assert.equal(ui.ComposerContent({ selectedModel: 'test', settings: { fallback: () => fallbacks++ } }), blocked);
    assert.equal(fallbacks, Number(blocked));
    const banner = ui.state();
    assert.equal(banner.canShowUsageBanners, blocked);
    assert.equal(banner.sendBlocked, blocked);
    assert.equal(banner.rateLimit, blocked ? 10 : null);
    const adapterThread = state.thread === undefined ? 'existing' : state.thread;
    assert.equal(ui.CodexComposerAdapter(adapterThread).submitDisabled, blocked ? 'reserve-limit,usage-limit' : '');
  }
});

test('the 26.1120 composer uses its own thread rather than the active route for quota state', () => {
  const ui = usageEntrypoints({
    thread: 'external',
    provider: thread => thread === 'external' ? 'codex-lb' : 'openai',
  }, currentUsageFixture);
  const input = { hostId: 'local', selectedModel: 'test' };
  assert.equal(ui.ComposerContent(input, 'openai'), true);
  assert.equal(ui.ComposerContent(input, 'external'), false);
  assert.equal(ui.state().sendBlocked, false);
});

for (const [layout, fixture] of [
  ['thread-key', threadKeyUsageFixture], ['scoped reads', scopedUsageFixture], ['short exports', shortExportUsageFixture],
  ['renumbered modules', renumberedUsageFixture],
]) {
  test(`${layout}: composer and fallback use their own thread, while standalone banners follow the route`, () => {
    const ui = usageEntrypoints({
      thread: 'external',
      provider: thread => thread === 'external' ? 'codex-lb' : 'openai',
    }, fixture);
    const props = { hostId: 'local', collaborationMode: { settings: { model: 'test' } } };
    assert.equal(ui.ComposerContent({ ...props, threadKey: { threadId: 'openai' } }), true);
    assert.equal(ui.ComposerContent({ ...props, threadKey: { threadId: 'external' } }), false);
    assert.equal(ui.CodexComposerAdapter('openai').submitDisabled, 'reserve-limit,usage-limit');
    assert.equal(ui.CodexComposerAdapter('external').submitDisabled, '');
    assert.equal(ui.state().sendBlocked, false);
    const scope = { get: (read, input) => read(input) };
    assert.equal(ui.runFallback(scope, 'openai').fallbackModel, 'test');
    assert.equal(ui.runFallback(scope, 'external'), undefined);
  });
}

test('the first-party exception on the new layout stays limited to dictation and navigation', () => {
  const { check } = usageEntrypoints({});
  const request = name => ({ name, requiredRbacPermissions: [], requiresFirstPartyInference: true });
  assert.equal(check(request('dictation.transcribe'), 'local', 'codex-lb'), true);
  assert.equal(check(request('orbit.navigation'), 'local', 'codex-lb'), true);
  assert.equal(check(request('another-feature'), 'local', 'codex-lb'), false);
  assert.equal(check(request('another-feature'), 'local', 'openai'), true);
  assert.equal(check(request('dictation.transcribe'), 'local', 'other'), false);
});

const source = `export const __webpack_modules__={eYlV(e,t,n){
var i=n("thread"),p=n("atoms"),_=n("feature"),b=n("adjust"),u=n("client");
async function config(e,t){await (0,u.V)(e,t).sendRequest("config/read")}
function J(e,t,n,r,a){if(null==t)return null;let o=(0,i.JXB)(t);if(null!=r){if(r!==n)return null}else if(e.get(p.Qk,o)!==n)return null;let s=e.get(p.we,o),l=e.get(p.JN,o),d=null!=a&&l===a&&e.get(_.a,n)?(0,b.o)(s,e.get(p.h2,o)):s;if(null==d)return null;let c=(0,i.weu)(d);return null==c?null:{agentMode:c,permissions:d,permissionProfileId:d.activePermissionProfile?.id??null,sourceCwd:l}}
function next(){}
async function local(e,t,n,r,a){return {sourcePermissionSelection:J(e,t,n,r,a)}}
async function worktree(e,t,n,r){return {sourcePermissionSelection:J(e,t,n,r)}}
t.local=local;t.worktree=worktree;
}};
// sourceMappingURL=fixture.map`;

function transformed(sources = new Map([['fixture.js', source]])) {
  return transformWebpackPermissions(sources);
}
function entrypoints(code, permissions, adjusted) {
  const client = {
    async getThreadListSummary() { return { hostId: 'local' }; },
    async getCurrentPermissions() { return permissions; },
    async getFollowUpContext() { return { cwd: 'F:/project' }; },
  };
  const imports = {
    thread: { JXB: value => value, weu: value => value.mode, uL: value => value, fD: value => value.mode },
    atoms: { Qk: 'host', we: 'permissions', JN: 'cwd', h2: 'extra', u: 'host', d: 'permissions', t: 'cwd', uw: 'extra', Yq: 'reviewer' },
    feature: { a: 'feature' }, adjust: { o: value => adjusted ?? value }, client: { V: () => client },
  };
  const modules = vm.runInNewContext(code.replaceAll('export const ', 'const ') + '\n;__webpack_modules__');
  const exports = {};
  (modules.eYlV ?? modules.A8df ?? modules.efTH)({}, exports, name => imports[name]);
  return exports;
}

test('webpack delegated permissions use canonical server state and preserve the destination adjustment', async () => {
  const permissions = { mode: 'full-access', activePermissionProfile: { id: ':danger-full-access' } };
  const adjusted = { mode: 'auto', activePermissionProfile: { id: ':workspace' } };
  const { output } = transformed();
  const entry = entrypoints(output.get('fixture.js'), permissions, adjusted);
  const scope = { get: atom => atom === 'feature' ? true : null };
  assert.equal((await entry.worktree(scope, 'source', 'local')).sourcePermissionSelection.permissions, permissions);
  assert.equal((await entry.local(scope, 'source', 'local', null, 'F:/project')).sourcePermissionSelection.permissions, adjusted);
  assert.equal((await entry.local(scope, 'source', 'local', 'remote')).sourcePermissionSelection, null);
});

test('new delegated resolver preserves reviewer state and verifies the owning server when UI state is missing', async () => {
  const shortExports = source.replace('eYlV(e,t,n)', 'A8df(e,t,n)')
    .replace('(0,u.V)(', 'u.V(').replace('(0,i.JXB)(', 'i.uL(')
    .replace('p.Qk', 'p.u').replace('p.we', 'p.d').replace('p.JN', 'p.t').replace('p.h2', 'p.uw')
    .replace('(0,b.o)(', 'b.o(').replace('(0,i.weu)(', 'i.fD(')
    .replace('agentMode:c,permissions:d', 'agentMode:c,reviewer:e.get(p.Yq,o)??d.approvalsReviewer,next:e.get(p.uw,o),permissions:d')
    .replace('return {sourcePermissionSelection:J(e,t,n,r)}', 'let q=J(e,t,n,r,a);return {sourcePermissionSelection:q}')
    .replace('async function worktree(e,t,n,r)', 'async function worktree(e,t,n,r,a)');
  // 26.1218 renamed the module and prefixed the resolver with a compiler directive.
  const renumbered = shortExports.replace('A8df(e,t,n)', 'efTH(e,t,n)').replace('function J(e,t,n,r,a){', 'function J(e,t,n,r,a){"use owl ic1:12sss";');
  for (const updated of [shortExports, renumbered]) {
    const { output } = transformed(new Map([['fixture.js', updated]]));
    const permissions = { mode: 'auto', approvalsReviewer: 'user' };
    const entry = entrypoints(output.get('fixture.js'), permissions);
    const scope = { get: atom => atom === 'extra' ? 'next' : null };
    const result = (await entry.worktree(scope, 'source', 'local')).sourcePermissionSelection;
    assert.equal(result.permissions, permissions);
    assert.equal(result.reviewer, 'user');
    assert.equal(result.next, 'next');
    assert.equal((await entry.local(scope, 'source', 'remote')).sourcePermissionSelection, null);
  }
});

test('webpack duplicate chunks are all patched and changed resolver layouts fail', () => {
  const result = transformed(new Map([['a.js', source], ['b.js', source]]));
  assert.equal(result.output.size, 2);
  assert.equal(result.changes[0].copies, 2);
  assert.throws(() => transformed(new Map([['a.js', source.replace('let c=(0,i.weu)(d)', 'let c=unknown(d)')]])), /helper changed/);
});
