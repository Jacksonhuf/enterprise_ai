import { chromium } from 'playwright-core';
import { preview } from 'vite';
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { accessSync, constants } from 'node:fs';
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import assert from 'node:assert/strict';
function resolveChromium(){
 const candidates=[process.env.CHROMIUM_EXECUTABLE_PATH,'/usr/bin/chromium','/usr/bin/chromium-browser','/usr/bin/google-chrome-stable','/usr/bin/google-chrome','/usr/local/bin/google-chrome'].filter(Boolean);
 for(const path of candidates){try{accessSync(path,constants.X_OK);return path;}catch{}}
 throw new Error('No Chromium/Chrome executable found; set CHROMIUM_EXECUTABLE_PATH');
}
const chromiumPath=resolveChromium();
const temp=await mkdtemp(join(tmpdir(),'cognara-browser-'));
const wslBackend=process.env.COGNARA_SMOKE_WSL_BACKEND?.trim()||'';
const backendData=wslBackend?`/tmp/cognara-browser-${process.pid}-${Date.now()}.json`:join(temp,'state.json');
const backendArgs=['--demo','--port','18080','--mock-port','18081','--data',backendData];
if(process.env.COGNARA_SMOKE_COGNITIVE_URL)backendArgs.push('--cognitive-url='+process.env.COGNARA_SMOKE_COGNITIVE_URL);
const a4BaseURL=process.env.ABC_BASE_URL||'http://127.0.0.1:18084';
let a4Server;
if(!process.env.ABC_BASE_URL){
 a4Server=createServer((request,response)=>{
  const url=new URL(request.url||'/',a4BaseURL);
  const send=(status,body)=>{response.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});response.end(JSON.stringify(body));};
  if(request.method!=='GET')return send(405,{error:{code:'METHOD_NOT_ALLOWED'}});
  if(url.pathname==='/api/a4/assets'){
   return send(200,{items:[
    {asset_id:'chip-gap-metric',kind:'B2_METRIC',name:'物料原始缺口',status:'EFFECTIVE',lifecycle_revision:1},
    {asset_id:'inventory-policy',kind:'B32_METHOD',name:'渠道库存管理制度',status:'EFFECTIVE',lifecycle_revision:1},
   ],next_after:null,status:'MATCHES',completeness:'COMPLETE'});
  }
  const prefix='/api/a4/assets/',suffix='/context';
  if(url.pathname.startsWith(prefix)&&url.pathname.endsWith(suffix)){
   const assetID=decodeURIComponent(url.pathname.slice(prefix.length,-suffix.length));
   const metric=assetID==='chip-gap-metric';
   return send(200,{
    level:url.searchParams.get('level')||'STANDARD',
    asset:{asset_id:assetID,kind:metric?'B2_METRIC':'B32_METHOD',name:metric?'物料原始缺口':'渠道库存管理制度',status:'EFFECTIVE',version:{package_version:'v1',activation_revision:1},professional_ref:{object_id:metric?'metric-shortage-qty':'inventory-policy'}},
    professional:{object_id:metric?'metric-shortage-qty':'inventory-policy',definition:metric?'max(0, target_quantity - inventory.available_qty)':'库存可用量需核对在途与占用。',definition_digest:'a'.repeat(64)},
   });
  }
  return send(404,{error:{code:'ASSET_UNAVAILABLE'}});
 });
 await new Promise((resolve,reject)=>{a4Server.once('error',reject);a4Server.listen(18084,'127.0.0.1',resolve);});
}
const backendEnv={...process.env,ABC_BASE_URL:a4BaseURL};
const backend=wslBackend?spawn('wsl.exe',['-e','env',`ABC_BASE_URL=${a4BaseURL}`,wslBackend,...backendArgs],{stdio:'ignore'}):spawn(process.env.COGNARA_SMOKE_BINARY||'/tmp/cognara-dev',backendArgs,{stdio:'ignore',env:backendEnv});
let server,browser;
const r18CaptureDir=process.env.COGNARA_R18_CAPTURE;
const r18Manifest=[];
const r18IdentityValues=new Set(['demo-user','demo-engineer','demo-admin']);
let expectedFailureConsole=false;
const ontologyFixture={
 key:{domain:'supply',model:'ontology',version:'1.1'},
 entities:[
  {iri:'urn:cognara:supply:Order',kinds:['CLASS'],labels:[['客户订单']],comments:[['客户下达的订单。']],domains:[],ranges:[],superclasses:[],restrictions:[],external_placeholder:false,annotation:{name:'客户订单',description:'客户下达的订单。'}},
  {iri:'urn:cognara:supply:Customer',kinds:['CLASS'],labels:[['客户']],comments:[],domains:[],ranges:[],superclasses:[],restrictions:[],external_placeholder:false,annotation:{name:'客户'}},
  {iri:'urn:cognara:supply:orders',kinds:['OBJECT_PROPERTY'],labels:[['下达订单']],comments:[[]],domains:['urn:cognara:supply:Customer'],ranges:['urn:cognara:supply:Order'],superclasses:[],restrictions:[],external_placeholder:false,annotation:{name:'下达订单'}},
 ]};
function jsonResponse(route,status,body){return route.fulfill({status,contentType:'application/json',headers:{'Cache-Control':'no-store'},body:JSON.stringify(body)});}
async function installOntologyMocks(page){
 const calls=[];
 const pattern='**/api/v1/cognitive/authoring/**';
 const handler=async route=>{
  const request=route.request(),url=new URL(request.url()),id=url.pathname.split('/').pop();
  calls.push({method:request.method(),path:url.pathname});
  if(request.method()!=='POST')return jsonResponse(route,405,{error:{code:'METHOD_NOT_ALLOWED'}});
  const body=request.postDataJSON?.()??{};
  if(id==='model-discovery')return jsonResponse(route,200,{items:[{name:'供应链本体',domain:'supply',model:'ontology'}],next_after:null});
  if(id==='model-versions')return jsonResponse(route,200,{name:'供应链本体',versions:['1.0','1.1'],next_after:null});
  if(id==='version-browser'){
   if(body.iri){
    const entity=ontologyFixture.entities.find(item=>item.iri===body.iri);
    return entity?jsonResponse(route,200,{entity}):jsonResponse(route,404,{error:{code:'NOT_FOUND'}});
   }
   return jsonResponse(route,200,{digest:'sha256:2222222222222222222222222222222222222222222222222222222222222222',entities:ontologyFixture.entities,next_after:null,validation:[{stage:1,status:'PASSED'},{stage:2,status:'PASSED'},{stage:3,status:'PASSED'},{stage:4,status:'PASSED'}]});
  }
  if(id==='version-graph')return jsonResponse(route,200,{nodes:[{iri:ontologyFixture.entities[0].iri,name:'客户订单',external:false},{iri:ontologyFixture.entities[1].iri,name:'客户',external:false}],edges:[{source:ontologyFixture.entities[1].iri,predicate:ontologyFixture.entities[2].iri,target:ontologyFixture.entities[0].iri,kind:'PROJECTION'}],total_classes:2,matched_classes:2,matched_edges:1});
  if(id==='version-comparison'){
   if(body.iri)return jsonResponse(route,200,{fields:[{field:'comments',before:{values:['候选版本说明'],total:1,truncated:false},after:{values:['已确认版本说明'],total:1,truncated:false}}]});
   return jsonResponse(route,200,{baseline_digest:'sha256:1111111111111111111111111111111111111111111111111111111111111111',target_digest:'sha256:2222222222222222222222222222222222222222222222222222222222222222',totals:{ADDED:0,REMOVED:0,CHANGED:1},items:[{type:'ENTITY',action:'CHANGED',iri:ontologyFixture.entities[0].iri,fields:['comments']}],next_offset:null,matched_count:1});
  }
  if(id==='version-references')return jsonResponse(route,200,{items:[{source:{domain:'supply',model:'ontology',version:'1.1'},target:{domain:'customer',model:'master-data',version:'2.0'},source_iri:'urn:cognara:supply:Order',relation_iri:'urn:cognara:supply:placedBy',target_iri:'urn:cognara:customer:Account',status:'RESOLVED'}],truncated:false});
  if(id==='model-imports')return jsonResponse(route,200,{domain:body.domain,model:body.model,version:body.version,created:true,digest:'sha256:2222222222222222222222222222222222222222222222222222222222222222',validation:[{stage:1,status:'PASSED'},{stage:2,status:'PASSED'},{stage:3,status:'PASSED'},{stage:4,status:'PASSED'}],technical_status:'CANDIDATE'});
  return jsonResponse(route,404,{error:{code:'NOT_FOUND'}});
 };
 await page.route(pattern,handler);
 return {calls,pattern,handler};
}
async function closeOntologyMocks(page,mock){
 if(mock)await page.unroute(mock.pattern,mock.handler);
}
async function ontologyFailureStates(page,captureDir){
 const results=[];
 const directory='/assets/ontology-models';
 const version='/assets/ontology-models/supply/ontology/versions/1.1';
 const discoveryPattern='**/api/v1/cognitive/authoring/model-discovery';
 const browserPattern='**/api/v1/cognitive/authoring/version-browser';
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-engineer'));
 const capture=async name=>{
  if(!captureDir)return;
  await mkdir(captureDir,{recursive:true});
  await page.locator('#main-content').screenshot({path:join(captureDir,name+'-1280.png')});
 };

 let releaseDiscovery;
 const discoveryGate=new Promise(resolve=>{releaseDiscovery=resolve});
 const discoveryLoading=async route=>{await discoveryGate;return jsonResponse(route,200,{items:[{name:'供应链本体',domain:'supply',model:'ontology'}],next_after:null});};
 await page.route(discoveryPattern,discoveryLoading);
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+directory,{waitUntil:'domcontentloaded'});
  await page.getByRole('button',{name:'搜索模型',exact:true}).click();
  await page.getByText('正在搜索模型…',{exact:true}).waitFor();
  await capture('ontology-directory-loading');
  results.push({route:directory,state:'loading',viewport:[1280,720],passed:true});
  releaseDiscovery();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{releaseDiscovery();await page.unroute(discoveryPattern,discoveryLoading);}

 const discoveryError=async route=>jsonResponse(route,403,{error:{code:'AUTHORIZATION_DENIED'}});
 await page.route(discoveryPattern,discoveryError);
 try{
  expectedFailureConsole=true;
  await page.goto('http://127.0.0.1:14173'+directory);
  await page.getByRole('button',{name:'搜索模型',exact:true}).click();
  await page.getByRole('alert').filter({hasText:'当前无法搜索模型'}).waitFor();
  await capture('ontology-directory-error');
  results.push({route:directory,state:'error-retryable',viewport:[1280,720],passed:true});
 }finally{await page.unroute(discoveryPattern,discoveryError);}
 const discoveryRecovered=await installOntologyMocks(page);
 try{
  await page.getByRole('button',{name:'重试搜索',exact:true}).click();
  await page.getByRole('button',{name:'供应链本体',exact:true}).waitFor();
  results.push({route:directory,state:'retry-recovered',viewport:[1280,720],passed:true});
 }finally{await closeOntologyMocks(page,discoveryRecovered);}

 let releaseVersion;
 const versionGate=new Promise(resolve=>{releaseVersion=resolve});
 const versionLoading=async route=>{await versionGate;return jsonResponse(route,200,{digest:'sha256:2222222222222222222222222222222222222222222222222222222222222222',entities:ontologyFixture.entities,next_after:null,validation:[{stage:1,status:'PASSED'},{stage:2,status:'PASSED'},{stage:3,status:'PASSED'},{stage:4,status:'PASSED'}]});};
 await page.route(browserPattern,versionLoading);
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+version,{waitUntil:'domcontentloaded'});
  await page.getByText('正在读取本体版本…',{exact:true}).waitFor();
  await capture('ontology-version-loading');
  results.push({route:version,state:'loading',viewport:[1280,720],passed:true});
  releaseVersion();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{releaseVersion();await page.unroute(browserPattern,versionLoading);}

 const versionDenied=async route=>jsonResponse(route,403,{error:{code:'AUTHORIZATION_DENIED'}});
 await page.route(browserPattern,versionDenied);
 try{
  expectedFailureConsole=true;
  await page.goto('http://127.0.0.1:14173'+version);
  await page.getByRole('alert').filter({hasText:'无法读取该版本'}).waitFor();
  await capture('ontology-version-denied');
  results.push({route:version,state:'denied-retryable',viewport:[1280,720],passed:true});
 }finally{await page.unroute(browserPattern,versionDenied);}
 const versionRecovered=await installOntologyMocks(page);
 try{
  await page.getByRole('button',{name:'重试',exact:true}).click();
  await page.getByRole('heading',{name:'客户订单',exact:true}).waitFor();
  results.push({route:version,state:'retry-recovered',viewport:[1280,720],passed:true});
 }finally{await closeOntologyMocks(page,versionRecovered);}

 const importMock=await installOntologyMocks(page);
 try{
  await page.goto('http://127.0.0.1:14173/assets/ontology-models/import');
  await page.getByText('1. 模型与版本',{exact:true}).waitFor();
  await capture('ontology-import-ready');
  results.push({route:'/assets/ontology-models/import',state:'ready',viewport:[1280,720],passed:true});
 }finally{await closeOntologyMocks(page,importMock);}
 await page.waitForTimeout(250);
 expectedFailureConsole=false;
 return results;
}
async function exerciseOntologySpot(page,spot){
 if(spot.ontologyKind==='directory'){
  await page.getByLabel('模型名称、业务域或标识').fill('供应链');
  await page.getByRole('button',{name:'搜索模型',exact:true}).click();
  await page.getByRole('button',{name:'供应链本体',exact:true}).waitFor();
  await page.getByRole('button',{name:'供应链本体',exact:true}).click();
  await page.locator('section[aria-label="查询结果"]').getByRole('link',{name:'1.1',exact:true}).waitFor();
  return;
 }
 if(spot.ontologyKind==='import'){
  await page.getByRole('heading',{name:'导入本体模型',level:1}).waitFor();
  assert.equal(await page.getByText('1. 模型与版本',{exact:true}).count(),1);
  return;
 }
 if(spot.ontologyTab==='版本对比'){
  await page.getByText('新增 0 项，移除 0 项，变更 1 项。',{exact:false}).waitFor();
  return;
 }
 await page.locator('.entity-list button').first().waitFor();
 const entities=page.locator('.entity-list button');
 assert.ok(await entities.count()>=2);
 await entities.first().focus();
 await page.keyboard.press('ArrowDown');
 assert.equal(await entities.nth(1).evaluate(el=>el===document.activeElement),true);
 await page.keyboard.press('Home');
 assert.equal(await entities.first().evaluate(el=>el===document.activeElement),true);
 const tab=page.getByRole('tab',{name:spot.ontologyTab,exact:true});
 if(spot.ontologyTab!=='结构列表'){
  await tab.click();
 }else{
  await entities.first().click();
 }
 if(spot.ontologyTab==='三元组拓扑'){
  await page.getByRole('button',{name:'下达订单',exact:true}).click();
  await page.getByText('rdfs:domain →',{exact:false}).waitFor();
 }else if(spot.ontologyTab==='导入校验'){
  await page.getByText('第 1 级',{exact:false}).waitFor();
 }else if(spot.ontologyTab==='全图概览'){
  await page.getByRole('region',{name:'本体全图画布'}).waitFor();
  await page.getByText('当前显示 2 个类、1 条关系。',{exact:false}).waitFor();
 }else if(spot.ontologyTab==='跨模型引用'){
  const references=page.locator('.reference-panel');
  await references.getByRole('combobox',{name:'引用方向'}).selectOption('incoming');
  await references.getByRole('textbox',{name:'其他模型的精确版本'}).fill('supply/ontology/1.0');
  await references.getByRole('textbox',{name:'当前版本的目标 IRI'}).fill('urn:cognara:supply:Order');
  await references.getByRole('button',{name:'查询引用',exact:true}).click();
  await references.getByRole('alert').waitFor();
  await references.getByRole('combobox',{name:'引用方向'}).selectOption('outgoing');
  await references.getByRole('textbox',{name:/其他模型的精确版本/}).fill('');
  await references.getByRole('textbox',{name:/当前版本的来源 IRI/}).fill('urn:cognara:supply:Order');
  await references.getByRole('button',{name:'查询引用',exact:true}).click();
  await references.getByRole('link',{name:/打开 customer\/master-data\/2.0 的对象/}).waitFor();
 }
}
function r18ExpectedIdentity(spot){
 const identity=spot.publicLogin?null:spot.identity;
 if(spot.publicLogin&&identity)throw new Error('R18 public spot must not declare an identity: '+spot.slug);
 if(!spot.publicLogin&&!r18IdentityValues.has(identity))throw new Error('R18 non-public spot requires a supported explicit identity: '+spot.slug);
 return identity;
}
async function assertBasicA11y(page,label){
 const issues=await page.evaluate(()=>{
  const visible=el=>{const style=getComputedStyle(el),rect=el.getBoundingClientRect();return style.display!=='none'&&style.visibility!=='hidden'&&rect.width>0&&rect.height>0;};
  const text=el=>String(el?.innerText||el?.textContent||'').replace(/\s+/g,' ').trim();
  const name=el=>{
   const direct=el.getAttribute('aria-label')?.trim();if(direct)return direct;
   const labelled=el.getAttribute('aria-labelledby');if(labelled){const value=labelled.split(/\s+/).map(id=>text(document.getElementById(id))).filter(Boolean).join(' ');if(value)return value;}
   const label=el.labels?.[0]?text(el.labels[0]):text(el.closest('label'));if(label)return label;
   return el.getAttribute('title')?.trim()||text(el);
  };
  const failures=[];
  for(const el of document.querySelectorAll('button, [role="button"]')){
   if(visible(el)&&!name(el))failures.push('Button without accessible name: '+el.outerHTML.slice(0,180));
  }
  for(const el of document.querySelectorAll('input, textarea, select')){
   if(!visible(el)||['hidden','submit','button'].includes(el.type))continue;
   const accessible=name(el)||el.getAttribute('placeholder')?.trim()||'';
   if(!accessible)failures.push('Form control without accessible name: '+el.outerHTML.slice(0,180));
  }
  for(const el of document.querySelectorAll('img')){
   if(!el.hasAttribute('alt'))failures.push('Image without alt: '+el.outerHTML.slice(0,180));
  }
  for(const table of document.querySelectorAll('table')){
   const accessible=table.getAttribute('aria-label')?.trim()||text(table.querySelector('caption'));
   if(!accessible)failures.push('Table without accessible name: '+table.outerHTML.slice(0,180));
   for(const header of table.querySelectorAll('th')){
    if(!header.hasAttribute('scope'))failures.push('Table header without scope: '+header.outerHTML.slice(0,180));
   }
  }
  for(const el of document.querySelectorAll('a[href]')){
   if(visible(el)&&!name(el))failures.push('Link without accessible name: '+el.outerHTML.slice(0,180));
  }
  const h1s=[...document.querySelectorAll('h1')].filter(visible);if(h1s.length!==1)failures.push('Expected exactly one visible h1, found '+h1s.length);
  for(const root of document.querySelectorAll('.t-tabs')){
   const tablist=root.querySelector('[role="tablist"]');
   const tabs=[...root.querySelectorAll('[role="tab"]')];
   if(!tablist||!tablist.getAttribute('aria-label'))failures.push('Tabs requires a labelled tablist');
   if(!tabs.length)failures.push('Tabs requires role=tab navigation');
   if(tabs.filter(tab=>tab.getAttribute('aria-selected')==='true').length!==1)failures.push('Tabs requires exactly one selected tab');
   for(const tab of tabs){
    const panelId=tab.getAttribute('aria-controls');
    const panel=panelId?document.getElementById(panelId):null;
    if(!panel||panel.getAttribute('role')!=='tabpanel')failures.push('Tab and tabpanel ARIA relationship is incomplete');
    else if(tab.getAttribute('aria-selected')==='true'&&panel.getAttribute('aria-labelledby')!==tab.id)failures.push('Selected tab must label its controlled tabpanel');
   }
  }
  // Ignore decorative SVG internal IDs (TDesign icon paths reuse close/stroke1).
  // Still flag duplicate IDs on non-SVG elements that participate in page structure.
  const ids=new Map();
  for(const el of document.querySelectorAll('[id]')){
   const id=el.id;if(!id)continue;
   if(el.closest('svg'))continue;
   ids.set(id,(ids.get(id)||0)+1);
  }
  for(const [id,count] of ids)if(count>1)failures.push('Duplicate id '+id+' ('+count+')');
  return failures;
 });
 assert.deepEqual(issues,[],'Basic accessibility failures at '+label+':\n'+issues.join('\n'));
}
async function keyboardTraversal(page, route, identity, steps=8){
 if(identity)await page.evaluate(id=>localStorage.setItem('cognara_demo_identity',id),identity);
 else await page.evaluate(()=>localStorage.removeItem('cognara_demo_identity'));
 await page.goto('http://127.0.0.1:14173'+route);
 await page.waitForLoadState('networkidle');
 const main=page.locator('#main-content');
 if(await main.count())await main.focus();
 else await page.locator('body').focus();
 const order=[];
 for(let i=0;i<steps;i++){
  await page.keyboard.press('Tab');
  await page.waitForTimeout(500);
  const item=await page.evaluate(()=>{
   const el=document.activeElement;
   if(!el||el===document.body||el===document.documentElement)return {tag:'BODY',visible:false,name:'',focusVisible:false};
   const rect=el.getBoundingClientRect(),style=getComputedStyle(el);
   const focusHost=el.closest('.t-input,.t-select__wrap,.t-radio-button,.t-button')||el;
   const hostStyle=getComputedStyle(focusHost);
   const labelled=el.getAttribute('aria-labelledby');
   const labelText=labelled?labelled.split(/\s+/).map(id=>document.getElementById(id)?.textContent||'').join(' '):'';
   const labels=el.labels?.[0]?.textContent||'';
   const name=(el.getAttribute('aria-label')||labelText||labels||el.getAttribute('placeholder')||el.getAttribute('title')||el.textContent||'').replace(/\s+/g,' ').trim();
   return {
    tag:el.tagName,
    role:el.getAttribute('role')||'',
    name:name.slice(0,160),
    visible:style.display!=='none'&&style.visibility!=='hidden'&&rect.width>0&&rect.height>0&&!el.closest('[aria-hidden="true"]'),
    focusVisible:(parseFloat(style.outlineWidth)>0&&style.outlineStyle!=='none')||style.boxShadow!=='none'||(parseFloat(hostStyle.outlineWidth)>0&&hostStyle.outlineStyle!=='none')||hostStyle.boxShadow!=='none',
   };
  });
  if(item.tag==='BODY'){
   assert.ok(order.length>0,`${route}: no focusable content controls were found`);
   break;
  }
  assert.equal(item.visible,true,`${route}: Tab reached a hidden or zero-size element at step ${i+1}`);
  assert.ok(item.name,`${route}: focused element has no accessible name at step ${i+1}`);
  assert.equal(item.focusVisible,true,`${route}: focused element has no visible focus indicator at step ${i+1}`);
  order.push(item);
 }
 return {route,identity:identity||null,requested_steps:steps,completed_steps:order.length,exited_document:order.length<steps,order};
}
async function applicationsFailureStates(page,path,captureDir,identity='demo-user',prefix='apps'){
 const pattern='**/api/v1/cognitive/apps?**';
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(id=>localStorage.setItem('cognara_demo_identity',id),identity);
 const run=async(name,handler,verify)=>{
  await page.route(pattern,handler);
  try{
   await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
   await verify();
   await page.waitForLoadState('networkidle');
   if(captureDir){await mkdir(captureDir,{recursive:true});await page.locator('#main-content').screenshot({path:join(captureDir,`${prefix}-${name}-1280.png`)});}
   results.push({route:path,state:name,viewport:[1280,720],passed:true});
  }finally{await page.unroute(pattern,handler);}
 };
 await run('empty',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({items:[],next_cursor:null})}),async()=>{
  await page.getByText('当前没有可用应用',{exact:true}).waitFor();
 });
 expectedFailureConsole=true;
 await run('denied',route=>route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'应用访问授权已撤销'}})}),async()=>{
  const main=page.locator('#main-content');
  await main.getByText('应用访问授权已撤销',{exact:true}).waitFor();
  await main.getByRole('button',{name:'重试加载',exact:true}).waitFor();
  assert.equal(await main.getByText('当前没有可用应用',{exact:true}).count(),0);
  assert.equal(await main.locator('.application-card').count(),0);
 });
 await run('error',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'测试环境不可用'}})}),async()=>{
  const main=page.locator('#main-content');
  await main.getByText('测试环境不可用',{exact:true}).waitFor();
  await main.getByRole('button',{name:'重试加载',exact:true}).waitFor();
  assert.equal(await main.getByText('当前没有可用应用',{exact:true}).count(),0);
 });
 expectedFailureConsole=false;
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 await page.route(pattern,async route=>{await gate;await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({items:[],next_cursor:null})});});
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  await page.locator('#main-content section[aria-busy="true"]').waitFor();
  assert.equal(await page.locator('#main-content').getByText('当前没有可用应用',{exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await page.locator('#main-content').screenshot({path:join(captureDir,`${prefix}-loading-1280.png`)});}
  results.push({route:path,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 return results;
}
async function catalogFailureStates(page,path,captureDir){
 const kind=path==='/services'?'services':'assets';
 const pattern=`**/api/v1/cognitive/selectors/${kind}?**`;
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-engineer'));
 const run=async(name,handler,verify)=>{
  await page.route(pattern,handler);
  try{
   await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
   await verify();
   if(captureDir){await mkdir(captureDir,{recursive:true});await page.locator('#main-content').screenshot({path:join(captureDir,`${kind}-${name}-1280.png`)});}
   results.push({route:path,state:name,viewport:[1280,720],passed:true});
  }finally{await page.unroute(pattern,handler);}
 };
 await run('empty',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({items:[],next_cursor:null,catalog_source:'ABC_A4'})}),async()=>{
  await page.locator('#main-content').getByText('暂无可引用内容',{exact:true}).waitFor();
 });
 expectedFailureConsole=true;
 await run('denied',route=>route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'目录访问授权已拒绝'}})}),async()=>{
  const main=page.locator('#main-content');
  await main.getByText('目录访问授权已拒绝',{exact:true}).waitFor();
  await main.getByRole('button',{name:'重试加载',exact:true}).waitFor();
  assert.equal(await main.getByText('暂无可引用内容',{exact:true}).count(),0);
  assert.equal(await main.locator('.catalog-card').count(),0);
 });
 await run('error',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'目录测试不可用'}})}),async()=>{
  const main=page.locator('#main-content');
  await main.getByText('目录测试不可用',{exact:true}).waitFor();
  await main.getByRole('button',{name:'重试加载',exact:true}).waitFor();
  assert.equal(await main.getByText('暂无可引用内容',{exact:true}).count(),0);
 });
 expectedFailureConsole=false;
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 await page.route(pattern,async route=>{await gate;await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({items:[],next_cursor:null,catalog_source:'ABC_A4'})});});
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  await page.locator('#main-content section[aria-busy="true"]').waitFor();
  assert.equal(await page.locator('#main-content').getByText('暂无可引用内容',{exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await page.locator('#main-content').screenshot({path:join(captureDir,`${kind}-loading-1280.png`)});}
  results.push({route:path,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 return results;
}
async function governanceFailureStates(page,path,section,emptyText,captureDir,isPaged=true){
 const pattern=`**/api/v1/cognitive/governance/${section}`+(isPaged?'?**':'');
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-admin'));
 const run=async(name,handler,verify)=>{
  await page.route(pattern,handler);
  try{
   await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
   await verify();
   if(captureDir){await mkdir(captureDir,{recursive:true});await page.locator('#main-content').screenshot({path:join(captureDir,`governance-${section}-${name}-1280.png`)});}
   results.push({route:path,state:name,viewport:[1280,720],passed:true});
  }finally{await page.unroute(pattern,handler);}
 };
 await run('empty',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({items:[],next_cursor:null,sampled_at:new Date().toISOString()})}),async()=>{
  await page.locator('#main-content').getByText(emptyText,{exact:true}).waitFor();
 });
 expectedFailureConsole=true;
 await run('denied',route=>route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'治理访问授权已拒绝'}})}),async()=>{
  const main=page.locator('#main-content');
  await main.getByText('治理访问授权已拒绝',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:isPaged?'重新加载列表':'刷新',exact:true});
  await retry.waitFor();
  assert.equal(await retry.isEnabled(),true);
  assert.equal(await main.getByText(emptyText,{exact:true}).count(),0);
  assert.equal(await main.locator('.governance-table tbody tr').count(),0);
 });
 await run('error',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'治理测试不可用'}})}),async()=>{
  const main=page.locator('#main-content');
  await main.getByText('治理测试不可用',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:isPaged?'重新加载列表':'刷新',exact:true});
  await retry.waitFor();
  assert.equal(await retry.isEnabled(),true);
  assert.equal(await main.getByText(emptyText,{exact:true}).count(),0);
 });
 expectedFailureConsole=false;
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 await page.route(pattern,async route=>{await gate;await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({items:[],next_cursor:null,sampled_at:new Date().toISOString()})});});
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  await page.locator('#main-content section[aria-busy="true"]').waitFor();
  assert.equal(await page.locator('#main-content').getByText(emptyText,{exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await page.locator('#main-content').screenshot({path:join(captureDir,`governance-${section}-loading-1280.png`)});}
  results.push({route:path,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 return results;
}
async function statusFailureStates(page,path,captureDir){
 const pattern='**/api/v1/cognitive/governance/status';
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-admin'));
 const run=async(name,handler,verify)=>{
  await page.route(pattern,handler);
  try{
   await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
   await verify();
   if(captureDir){await mkdir(captureDir,{recursive:true});await page.locator('#main-content').screenshot({path:join(captureDir,`governance-status-${name}-1280.png`)});}
   results.push({route:path,state:name,viewport:[1280,720],passed:true});
  }finally{await page.unroute(pattern,handler);}
 };
 await run('empty',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({modules:[],sampled_at:new Date().toISOString()})}),async()=>{
  const main=page.locator('#main-content');
  await main.getByText('当前没有服务状态记录',{exact:true}).waitFor();
  assert.equal(await main.getByText('当前是验证适配器状态；原文档解析服务未启用，不能据此判断生产服务可用。',{exact:true}).count(),0);
 });
 expectedFailureConsole=true;
 await run('denied',route=>route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'服务状态访问授权已拒绝'}})}),async()=>{
  const main=page.locator('#main-content');
  await main.getByText('服务状态访问授权已拒绝',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:'刷新',exact:true});
  await retry.waitFor();assert.equal(await retry.isEnabled(),true);
  assert.equal(await main.getByText('当前没有服务状态记录',{exact:true}).count(),0);
  assert.equal(await main.locator('.status-card').count(),0);
 });
 await run('error',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'服务状态测试不可用'}})}),async()=>{
  const main=page.locator('#main-content');
  await main.getByText('服务状态测试不可用',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:'刷新',exact:true});
  await retry.waitFor();assert.equal(await retry.isEnabled(),true);
  assert.equal(await main.getByText('当前没有服务状态记录',{exact:true}).count(),0);
 });
 expectedFailureConsole=false;
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 await page.route(pattern,async route=>{await gate;await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({modules:[],sampled_at:new Date().toISOString()})});});
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.locator('section[aria-busy="true"]').waitFor();
  assert.equal(await main.getByText('当前没有服务状态记录',{exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'governance-status-loading-1280.png')});}
  results.push({route:path,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 return results;
}
async function editorFailureStates(page,captureDir){
 const path='/build/apps/channel-replenishment/edit';
 const pattern='**/api/v1/cognitive/apps/channel-replenishment';
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-engineer'));
 const deniedHandler=route=>route.request().method()==='GET'
  ?route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'应用配置访问授权已拒绝'}})})
  :route.continue();
 await page.route(pattern,deniedHandler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('应用配置访问授权已拒绝',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:'重新加载草稿',exact:true});
  await retry.waitFor();assert.equal(await retry.isEnabled(),true);
  assert.equal(await main.getByRole('button',{name:'保存草稿',exact:true}).count(),0);
  assert.equal(await main.getByRole('button',{name:'检查并发布',exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'editor-denied-1280.png')});}
  results.push({route:path,state:'denied',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,deniedHandler);}
 expectedFailureConsole=false;
 const handler=route=>route.request().method()==='GET'
  ?route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'配置测试不可用'}})})
  :route.continue();
 await page.route(pattern,handler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('配置测试不可用',{exact:true}).waitFor();
  await main.getByRole('button',{name:'重新加载草稿',exact:true}).waitFor();
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'editor-error-1280.png')});}
  results.push({route:path,state:'error',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,handler);}
 expectedFailureConsole=false;
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 const loadingHandler=async route=>{
  if(route.request().method()!=='GET')return route.continue();
  await gate;
  return route.continue();
 };
 await page.route(pattern,loadingHandler);
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  await page.locator('#main-content').getByText('正在读取应用配置',{exact:true}).waitFor();
  if(captureDir){await mkdir(captureDir,{recursive:true});await page.locator('#main-content').screenshot({path:join(captureDir,'editor-loading-1280.png')});}
  results.push({route:path,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 return results;
}
async function detailFailureStates(page,captureDir){
 const path='/build/apps/channel-replenishment';
 const pattern='**/api/v1/cognitive/apps/channel-replenishment';
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-engineer'));
 const deniedHandler=route=>route.request().method()==='GET'
  ?route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'应用详情访问授权已拒绝'}})})
  :route.continue();
 await page.route(pattern,deniedHandler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('应用详情访问授权已拒绝',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:'重新加载',exact:true});
  await retry.waitFor();assert.equal(await retry.isEnabled(),true);
  assert.equal(await main.getByRole('tab',{name:'发布历史'}).count(),0);
  assert.equal(await main.getByRole('button',{name:'编辑草稿',exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'detail-denied-1280.png')});}
  results.push({route:path,state:'denied',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,deniedHandler);}
 expectedFailureConsole=false;
 const handler=route=>route.request().method()==='GET'
  ?route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'详情测试不可用'}})})
  :route.continue();
 await page.route(pattern,handler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('详情测试不可用',{exact:true}).waitFor();
  await main.getByRole('button',{name:'重新加载',exact:true}).waitFor();
  assert.equal(await main.getByRole('tab',{name:'发布历史'}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'detail-error-1280.png')});}
  results.push({route:path,state:'error',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,handler);}
 expectedFailureConsole=false;
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 const loadingHandler=async route=>{
  if(route.request().method()!=='GET')return route.continue();
  await gate;
  try{return await route.continue()}catch(error){if(String(error).includes('Route is already handled'))return;throw error}
 };
 await page.route(pattern,loadingHandler);
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('正在读取应用详情',{exact:true}).waitFor();
  assert.equal(await main.getByRole('tab',{name:'发布历史'}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'detail-loading-1280.png')});}
  results.push({route:path,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 return results;
}
async function settingsFailureStates(page,captureDir){
 const path='/settings/general';
 const pattern='**/api/v1/cognitive/settings/general';
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-user'));
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 let settingsGets=0;
 const settingsBody={section:'general',revision:'r1',values:{density:'comfortable',language:'zh-CN',timezone:'Asia/Shanghai'},mode:'validation',connections_verified:false};
 const loadingHandler=async route=>{
  if(route.request().method()!=='GET')return route.continue();
  if(++settingsGets===1)return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(settingsBody)});
  await gate;
  try{
   return await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(settingsBody)});
  }catch(error){
   if(String(error).includes('Route is already handled'))return;
   throw error;
  }
 };
 await page.route(pattern,loadingHandler);
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  await page.locator('#main-content section[aria-busy="true"]').waitFor();
  if(captureDir){await mkdir(captureDir,{recursive:true});await page.locator('#main-content').screenshot({path:join(captureDir,'settings-loading-1280.png')});}
  results.push({route:path,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 const deniedHandler=route=>route.request().method()==='GET'
  ?route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'设置访问授权已拒绝'}})})
  :route.continue();
 await page.route(pattern,deniedHandler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('设置访问授权已拒绝',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:'重试加载',exact:true});
  await retry.waitFor();assert.equal(await retry.isEnabled(),true);
  assert.equal(await main.getByRole('button',{name:'保存',exact:true}).isDisabled(),true);
  await main.getByText('无法编辑',{exact:true}).waitFor();
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'settings-denied-1280.png')});}
  results.push({route:path,state:'denied',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,deniedHandler);}
 expectedFailureConsole=false;
 const handler=route=>route.request().method()==='GET'
  ?route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'设置测试不可用'}})})
  :route.continue();
 await page.route(pattern,handler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('设置测试不可用',{exact:true}).waitFor();
  await main.getByRole('button',{name:'重试加载',exact:true}).waitFor();
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'settings-error-1280.png')});}
  results.push({route:path,state:'error',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,handler);}
 expectedFailureConsole=false;
 return results;
}
async function settingsSectionFailureStates(page,path,section,identity,title,captureDir){
 const pattern=`**/api/v1/cognitive/settings/${section}`;
 const results=[];
 const values=section==='profile'?{display_name:'张敏'}:section==='public'?{notice:'当前企业公告'}:{};
 const body={section,revision:'r1',values,mode:'validation',connections_verified:false};
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(id=>localStorage.setItem('cognara_demo_identity',id),identity);
 const deniedHandler=route=>route.request().method()==='GET'
  ?route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'设置访问授权已拒绝'}})})
  :route.continue();
 await page.route(pattern,deniedHandler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByRole('heading',{name:title,level:1,exact:true}).waitFor();
  await main.getByText('设置访问授权已拒绝',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:'重试加载',exact:true});
  await retry.waitFor();assert.equal(await retry.isEnabled(),true);
  if(section==='profile'||section==='public'){
   assert.equal(await main.getByRole('button',{name:'保存',exact:true}).isDisabled(),true);
   await main.getByText('无法编辑',{exact:true}).waitFor();
  }else if(section!=='tenant'){
   assert.equal(await main.getByRole('button',{name:'保存',exact:true}).count(),0);
  }
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,`settings-${section}-denied-1280.png`)});}
  results.push({route:path,state:'denied',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,deniedHandler);}
 expectedFailureConsole=false;
 const handler=route=>route.request().method()==='GET'
  ?route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'设置测试不可用'}})})
  :route.continue();
 await page.route(pattern,handler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByRole('heading',{name:title,level:1,exact:true}).waitFor();
  await main.getByText('设置测试不可用',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:'重试加载',exact:true});
  await retry.waitFor();assert.equal(await retry.isEnabled(),true);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,`settings-${section}-error-1280.png`)});}
  results.push({route:path,state:'error',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,handler);}
 expectedFailureConsole=false;
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 const loadingHandler=async route=>{
  if(route.request().method()!=='GET')return route.continue();
  await gate;
  try{return await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});}
  catch(error){if(String(error).includes('Route is already handled'))return;throw error;}
 };
 await page.route(pattern,loadingHandler);
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByRole('heading',{name:title,level:1,exact:true}).waitFor();
  await main.locator('section[aria-busy="true"]').waitFor();
  assert.equal(await main.getByRole('button',{name:'重试加载',exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,`settings-${section}-loading-1280.png`)});}
  results.push({route:path,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 return results;
}
async function permissionDenialStates(page,captureDir){
 const cases=[
  {path:'/build/apps',identity:'demo-user',prefix:'build-user',apiPattern:'**/api/v1/cognitive/apps?*purpose=MANAGE*'},
  {path:'/governance/access?tab=users',identity:'demo-engineer',prefix:'governance-engineer',apiPattern:'**/api/v1/cognitive/governance/users'},
  {path:'/settings/models',identity:'demo-user',prefix:'settings-models-user',apiPattern:'**/api/v1/cognitive/models'},
 ];
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 for(const test of cases){
  let restrictedRequests=0;
  const countRestricted=async route=>{restrictedRequests++;await route.continue();};
  await page.route(test.apiPattern,countRestricted);
  try{
   await page.evaluate(id=>localStorage.setItem('cognara_demo_identity',id),test.identity);
   await page.goto('http://127.0.0.1:14173'+test.path,{waitUntil:'domcontentloaded'});
   await page.waitForURL('**/forbidden');
   const main=page.locator('#main-content');
   await main.getByRole('heading',{name:'当前无法访问此功能',level:1,exact:true}).waitFor();
   await main.getByText('403',{exact:true}).waitFor();
   await main.getByText('平台不会通过隐藏菜单来判断权限；服务端仍会重新校验。',{exact:true}).waitFor();
   assert.equal(await main.locator('section[aria-busy="true"]').count(),0);
   assert.equal(restrictedRequests,0);
   if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,`permission-${test.prefix}-forbidden-1280.png`)});}
   results.push({route:test.path,state:'forbidden',viewport:[1280,720],passed:true});
  }finally{await page.unroute(test.apiPattern,countRestricted);}
 }
 return results;
}
async function lifecycleNavigationStress(browser,reportPath){
 const page=await browser.newPage({timezoneId:'UTC'});
 const failures=[];
 page.on('pageerror',error=>{failures.push(error.message);console.error('R03 pageerror at '+page.url()+'\n'+error.stack);});
 page.on('console',message=>{const text=message.text();if(message.type()==='error'&&!text.includes('Failed to load resource: the server responded with a status of 404 (Not Found)'))failures.push(text);});
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.goto('http://127.0.0.1:14173/login',{waitUntil:'domcontentloaded'});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-admin'));
 const auditPattern='**/api/v1/cognitive/governance/audit?**';
 for(let round=0;round<5;round++){
  let release;
  const gate=new Promise(resolve=>{release=resolve});
  const handler=async route=>{
   await gate;
   try{return await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({items:[],next_cursor:null,sampled_at:new Date().toISOString()})});}
   catch(error){if(/Route is already handled|Target page, context or browser has been closed|Request is already handled/.test(String(error)))return;throw error;}
  };
  await page.route(auditPattern,handler);
  try{
   const navigation=page.goto('http://127.0.0.1:14173/governance/audit',{waitUntil:'domcontentloaded'});
   await page.locator('#main-content section[aria-busy="true"]').waitFor();
   await page.goto('http://127.0.0.1:14173/apps',{waitUntil:'domcontentloaded'});
   release();
   await navigation.catch(()=>{});
   await page.waitForTimeout(25);
   assert.equal(await page.locator('.t-drawer:visible').count(),0);
   results.push({scenario:'late-audit-after-leave',round,passed:true});
  }finally{release();await page.unroute(auditPattern,handler);}
 }
 for(let round=0;round<6;round++){
  await page.goto('http://127.0.0.1:14173/apps',{waitUntil:'domcontentloaded'});
  await page.getByRole('heading',{name:'应用',level:1,exact:true}).waitFor();
  await page.locator('.sidebar a.nav-link[href="/governance/access"]').click();
  await page.waitForURL('**/governance/access');
  await page.getByRole('button',{name:'详情',exact:true}).first().click();
  await page.locator('.t-drawer').waitFor();
  await page.goBack();await page.waitForURL('**/apps');
  await page.goForward();await page.waitForURL('**/governance/access');
  await page.locator('#main-content h1').waitFor();
  await page.waitForLoadState('networkidle');
  assert.equal(await page.locator('.t-drawer:visible').count(),0);
  results.push({scenario:'drawer-back-forward',round,passed:true});
 }
 for(let round=0;round<3;round++){
  await page.goto('http://127.0.0.1:14173/governance/access',{waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:'资源授权',exact:true}).click();
  await page.waitForURL('**/governance/access?tab=grants');
  await page.getByRole('button',{name:'新增授权',exact:true}).click();
  const drawer=page.getByRole('dialog',{name:'新增资源授权',exact:true});
  await drawer.waitFor();
  if(round===1){
   await drawer.getByRole('button',{name:'审阅授权',exact:true}).click();
   await drawer.getByRole('button',{name:'确认授权',exact:true}).waitFor();
  }
  await page.goBack();
  await page.waitForURL(url=>url.pathname==='/governance/access'&&!url.searchParams.has('tab'));
  await drawer.waitFor({state:'hidden'});
  assert.equal(await page.getByRole('tab',{name:'企业用户',exact:true}).getAttribute('aria-selected'),'true');
  assert.equal(await page.evaluate(()=>!!document.activeElement?.closest('[aria-label="新增资源授权"]')),false);
  await page.goForward();
  await page.waitForURL('**/governance/access?tab=grants');
  await page.getByRole('button',{name:'新增授权',exact:true}).waitFor();
  assert.equal(await drawer.isVisible(),false);
  results.push({scenario:'grant-create-drawer-back-forward',round,passed:true});
 }
 await page.goto('http://127.0.0.1:14173/governance/access',{waitUntil:'domcontentloaded'});
 await page.getByRole('tab',{name:'资源授权',exact:true}).click();
 await page.waitForURL('**/governance/access?tab=grants');
 const revoke=page.getByRole('button',{name:'撤销',exact:true}).first();
 const revokeDialog=page.getByRole('dialog',{name:'撤销授权'});
 const grantReload=page.getByRole('button',{name:'重新加载授权列表',exact:true});
 const revokePattern='**/api/v1/cognitive/governance/grants/*';
 let releaseRevoke;
 let revokeCalls=0;
 const revokeGate=new Promise(resolve=>{releaseRevoke=resolve});
 const revokeHandler=async route=>{
  if(route.request().method()!=='DELETE')return route.continue();
  revokeCalls++;
  await revokeGate;
  await route.fulfill({status:200,json:{success:false}});
 };
 await page.route(revokePattern,revokeHandler);
 try{
  await revoke.click();
  await revokeDialog.waitFor();
  const started=page.waitForRequest(request=>request.method()==='DELETE'&&request.url().includes('/governance/grants/'));
  const returned=page.waitForResponse(response=>response.request().method()==='DELETE'&&response.url().includes('/governance/grants/'));
  await revokeDialog.getByRole('button',{name:'确认撤销',exact:true}).click();
  await started;
  await page.goBack();
  await page.waitForURL(url=>url.pathname==='/governance/access'&&!url.searchParams.has('tab'));
  await revokeDialog.waitFor({state:'hidden'});
  releaseRevoke();
  await returned;
  assert.equal(await grantReload.isVisible(),false);
  await page.goForward();
  await page.waitForURL('**/governance/access?tab=grants');
  await grantReload.waitFor();
  assert.equal(await revokeDialog.isVisible(),false);
  assert.equal(await page.getByRole('button',{name:'新增授权',exact:true}).isDisabled(),true);
  assert.equal(revokeCalls,1);
  await page.goBack();
  await page.waitForURL(url=>url.pathname==='/governance/access'&&!url.searchParams.has('tab'));
  assert.equal(await grantReload.isVisible(),false);
  await page.goForward();
  await page.waitForURL('**/governance/access?tab=grants');
  await grantReload.click();
  await grantReload.waitFor({state:'hidden'});
  results.push({scenario:'grant-pending-revoke-after-tab-leave',round:0,passed:true});
 }finally{releaseRevoke();await page.unroute(revokePattern,revokeHandler);}
 for(let round=0;round<5;round++){
  await page.goto('http://127.0.0.1:14173/build/apps/channel-replenishment',{waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:'发布历史',exact:true}).click();
  await page.waitForURL('**/build/apps/channel-replenishment?tab=releases');
  const releaseRow=page.locator('table[aria-label="应用发布历史"] tbody tr').first();
  await releaseRow.waitFor();
  await releaseRow.getByRole('button',{name:'查看配置差异',exact:true}).click();
  await page.locator('.t-drawer').waitFor();
  await page.locator('.t-drawer').getByText('当前草稿',{exact:true}).waitFor();
  await page.setViewportSize({width:1280+round*8,height:720});
  await page.goBack();
  await page.waitForURL(url=>url.pathname==='/build/apps/channel-replenishment'&&!url.searchParams.has('tab'));
  await page.locator('.t-drawer').waitFor({state:'hidden'});
  results.push({scenario:'release-drawer-back-to-overview',round,passed:true});
 }
 for(let round=0;round<5;round++){
  await page.goto('http://127.0.0.1:14173/build/apps/channel-replenishment',{waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:'发布历史',exact:true}).click();
  await page.waitForURL('**/build/apps/channel-replenishment?tab=releases');
  const releaseRow=page.locator('table[aria-label="应用发布历史"] tbody tr').nth(1);
  await releaseRow.waitFor();
  await releaseRow.getByRole('button',{name:'查看配置差异',exact:true}).click();
  const drawer=page.locator('.t-drawer');
  await drawer.waitFor();
  const restoreButton=drawer.getByRole('button',{name:'恢复为草稿',exact:true});
  await restoreButton.waitFor();assert.equal(await restoreButton.isEnabled(),true);
  await restoreButton.click();
  const restoreDialog=page.getByRole('dialog',{name:'确认恢复为草稿'});
  await restoreDialog.waitFor();
  await page.goBack();
  await page.waitForURL(url=>url.pathname==='/build/apps/channel-replenishment'&&!url.searchParams.has('tab'));
  await restoreDialog.waitFor({state:'hidden'});
  await drawer.waitFor({state:'hidden'});
  results.push({scenario:'restore-dialog-back-to-overview',round,passed:true});
 }
 await page.goto('http://127.0.0.1:14173/settings/profile',{waitUntil:'domcontentloaded'});
 for(let round=0;round<5;round++){
  await page.getByRole('link',{name:'通用偏好',exact:true}).click();
  await page.waitForURL('**/settings/general');
  const timezone=page.getByRole('textbox',{name:'时区',exact:true});
  await timezone.waitFor();
  await timezone.fill('Europe/London');
  await page.goBack();
  const prompt=page.getByRole('dialog',{name:'离开未保存设置？'});
  await prompt.waitFor();
  await prompt.getByRole('button',{name:'离开',exact:true}).click();
  await page.waitForURL('**/settings/profile');
  await page.goForward();
  await page.waitForURL('**/settings/general');
  await timezone.waitFor();
  assert.equal(await prompt.isVisible(),false);
  results.push({scenario:'unsaved-settings-back-forward',round,passed:true});
 }
 for(let round=0;round<5;round++){
  await page.goto('http://127.0.0.1:14173/governance/access',{waitUntil:'networkidle'});
  await page.getByRole('tab',{name:'资源授权',exact:true}).click();
  await page.waitForURL('**/governance/access?tab=grants');
  await page.getByRole('button',{name:'新增授权',exact:true}).click();
  const grantDrawer=page.getByRole('dialog',{name:'新增资源授权'});
  await grantDrawer.waitFor();
  await page.goBack();
  await page.waitForURL(url=>url.pathname==='/governance/access'&&!url.searchParams.has('tab'));
  await grantDrawer.waitFor({state:'hidden'});
  results.push({scenario:'governance-grant-drawer-back-to-users',round,passed:true});
 }
 for(let round=0;round<5;round++){
  await page.goto('http://127.0.0.1:14173/governance/access',{waitUntil:'networkidle'});
  await page.getByRole('tab',{name:'资源授权',exact:true}).click();
  await page.waitForURL('**/governance/access?tab=grants');
  await page.locator('button[aria-controls="account-panel"]').click();
  const accountPanel=page.locator('#account-panel');
  await accountPanel.waitFor();
  await page.goBack();
  await page.waitForURL(url=>url.pathname==='/governance/access'&&!url.searchParams.has('tab'));
  await accountPanel.waitFor({state:'hidden'});
  results.push({scenario:'account-panel-tab-back-forward',round,passed:true});
 }
 const editorAssetsPattern='**/api/v1/cognitive/selectors/assets*';
 for(let round=0;round<5;round++){
  let release;
  const gate=new Promise(resolve=>{release=resolve});
  const handler=async route=>{
   try{
    const resp=await route.fetch();
    await gate;
    return await route.fulfill({response:resp});
   }catch(error){
    if(/Route is already handled|Target page, context or browser has been closed|Request is already handled|aborted|closed/i.test(String(error)))return;
    throw error;
   }
  };
  await page.route(editorAssetsPattern,handler);
  try{
   await page.goto('http://127.0.0.1:14173/build/apps/channel-replenishment/edit',{waitUntil:'networkidle'});
   const configNav=page.getByRole('navigation',{name:'同页配置分组'});
   await configNav.getByRole('link',{name:'能力引用',exact:true}).click();
   await page.getByRole('button',{name:'选择资产',exact:true}).click();
   await configNav.getByRole('link',{name:'基础信息',exact:true}).click();
   release();
   await page.waitForTimeout(40);
   assert.equal(await page.locator('.t-drawer:visible').count(),0);
   results.push({scenario:'editor-picker-slow-network-tab-switch',round,passed:true});
  }finally{release();await page.unroute(editorAssetsPattern,handler);}
 }
 for(let round=0;round<5;round++){
  await page.goto('http://127.0.0.1:14173/apps',{waitUntil:'domcontentloaded'});
  await page.locator('.sidebar a.nav-link[href="/build/apps"]').click();
  await page.waitForURL('**/build/apps');
  await page.getByRole('button',{name:'新建应用',exact:true}).click();
  const createDrawer=page.getByRole('dialog',{name:'创建认知应用'});
  await createDrawer.waitFor();
  await createDrawer.getByText('从现有应用复制',{exact:true}).click();
  await page.setViewportSize({width:1280+round*8,height:720});
  await page.goBack();await page.waitForURL('**/apps');
  await page.goForward();await page.waitForURL('**/build/apps');
  await page.locator('#main-content h1').waitFor();
  assert.equal(await page.locator('.t-drawer:visible').count(),0);
  results.push({scenario:'create-app-drawer-radiogroup-back-forward',round,passed:true});
 }
 const contextPattern='**/api/v1/cognitive/selectors/assets/*/context*';
 for(let round=0;round<5;round++){
  let release;
  const gate=new Promise(resolve=>{release=resolve});
  const handler=async route=>{
   await gate;
   try{return await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({asset_id:'chip-gap-metric',summary:'delayed'})});}
   catch(error){if(/Route is already handled|Target page, context or browser has been closed|Request is already handled/i.test(String(error)))return;throw error;}
  };
  await page.route(contextPattern,handler);
  try{
   await page.goto('http://127.0.0.1:14173/apps',{waitUntil:'domcontentloaded'});
   await page.locator('.sidebar a.nav-link[href="/assets"]').click();
   await page.waitForURL('**/assets');
   await page.getByRole('button',{name:'查看详情',exact:true}).first().click();
   await page.getByRole('dialog',{name:'引用详情'}).waitFor();
   await page.goBack();await page.waitForURL('**/apps');
   release();
   await page.waitForTimeout(40);
   assert.equal(await page.locator('.t-drawer:visible').count(),0);
   results.push({scenario:'references-asset-drawer-slow-network-back',round,passed:true});
  }finally{release();await page.unroute(contextPattern,handler);}
 }
 await page.goto('http://127.0.0.1:14173/apps',{waitUntil:'networkidle'});
 await page.getByRole('button',{name:/^进入应用：/}).first().click();
 await page.waitForURL('**/chat/**');
 const stressChatUrl=page.url();
 const stressInput=page.locator('textarea');
 await stressInput.waitFor();
 await stressInput.fill('SO1002需求增加到350');
 await stressInput.press('Enter');
 await page.getByRole('button',{name:/^查看(?:依据与来源|全部依据)/}).last().waitFor();
 const evidencePattern='**/api/v1/cognitive/evidence/*';
 for(let round=0;round<5;round++){
  let release;
  const gate=new Promise(resolve=>{release=resolve});
  const handler=async route=>{
   await gate;
   try{return await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({execution_id:'exec-delayed',status:'succeeded'})});}
   catch(error){if(/Route is already handled|Target page, context or browser has been closed|Request is already handled/i.test(String(error)))return;throw error;}
  };
  await page.route(evidencePattern,handler);
  try{
   await page.goto('http://127.0.0.1:14173/apps',{waitUntil:'domcontentloaded'});
   await page.goto(stressChatUrl,{waitUntil:'networkidle'});
   await page.getByRole('button',{name:/^查看(?:依据与来源|全部依据)/}).last().click();
   await page.getByRole('dialog',{name:'依据与来源'}).waitFor();
   await page.goBack();await page.waitForURL('**/apps');
   release();
   await page.waitForTimeout(40);
   assert.equal(await page.locator('.t-drawer:visible').count(),0);
   results.push({scenario:'chat-evidence-drawer-slow-network-back',round,passed:true});
  }finally{release();await page.unroute(evidencePattern,handler);}
 }
 await page.setViewportSize({width:1280,height:720});
 if(reportPath)await writeFile(reportPath,JSON.stringify({schema:'COGNARA_R03_LIFECYCLE_STRESS_V1',results},null,2)+'\n');
 assert.deepEqual(failures,[]);
 await page.close();
 return results;
}
async function chatFailureStates(page,captureDir){
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-user'));
 await page.goto('http://127.0.0.1:14173/apps',{waitUntil:'networkidle'});
 await page.locator('.application-card').first().getByRole('button',{name:/^进入应用：/}).click();
 await page.waitForURL('**/chat/**');await page.locator('textarea').waitFor();
 const chatPath=new URL(page.url()).pathname;
 const messagePattern='**/api/v1/messages/*/load?**';
 const emptyHandler=route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({success:true,data:[],has_more:false,next_before_message_id:null})});
 await page.route(messagePattern,emptyHandler);
 try{
  await page.goto('http://127.0.0.1:14173'+chatPath,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  const welcomeHeading=main.getByRole('heading',{name:'从一个业务问题开始',level:2,exact:true});
  await welcomeHeading.waitFor();
  await main.getByLabel('继续提问',{exact:true}).waitFor();
  assert.equal(await main.locator('.message').count(),0);
  assert.equal(await main.getByText(/Cannot read properties/).count(),0);
  const scrollBox=await main.locator('.chat-scroll').boundingBox();
  const headingBox=await welcomeHeading.boundingBox();
  assert.ok(scrollBox&&headingBox);
  assert.ok(headingBox.y>=scrollBox.y&&headingBox.y+headingBox.height<=scrollBox.y+scrollBox.height);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'chat-empty-1280.png')});}
  results.push({route:chatPath,state:'empty',viewport:[1280,720],passed:true});
 }finally{await page.unroute(messagePattern,emptyHandler);}
 const pattern='**/api/v1/sessions/*?include_messages=false';
 const deniedHandler=route=>route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'会话访问授权已拒绝'}})});
 await page.route(pattern,deniedHandler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+chatPath,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('会话访问授权已拒绝',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:'重试进入会话',exact:true});
  await retry.waitFor();assert.equal(await retry.isEnabled(),true);
  assert.equal(await main.getByLabel('继续提问',{exact:true}).isVisible(),false);
  assert.equal(await main.locator('.message').count(),0);
  assert.equal(await main.locator('.chat-welcome').isVisible(),false);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'chat-denied-1280.png')});}
  results.push({route:chatPath,state:'denied',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,deniedHandler);}
 expectedFailureConsole=false;
 const handler=route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'聊天测试不可用'}})});
 await page.route(pattern,handler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+chatPath,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('聊天测试不可用',{exact:true}).waitFor();
  await main.getByRole('button',{name:'重试进入会话',exact:true}).waitFor();
  assert.equal(await main.getByLabel('继续提问',{exact:true}).isVisible(),false);
  assert.equal(await main.locator('.message').count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'chat-error-1280.png')});}
  results.push({route:chatPath,state:'error',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,handler);}
 expectedFailureConsole=false;
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 const loadingHandler=async route=>{await gate;try{return await route.continue()}catch(error){if(String(error).includes('Route is already handled'))return;throw error}};
 await page.route(pattern,loadingHandler);
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+chatPath,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.locator('section[aria-busy="true"]').waitFor();
  await main.getByText('正在进入应用会话',{exact:true}).waitFor();
  assert.equal(await main.getByLabel('继续提问',{exact:true}).isVisible(),false);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'chat-loading-1280.png')});}
  results.push({route:chatPath,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 await chatTurnRecovery(page,chatPath,pattern,messagePattern);
 results.push({route:chatPath,state:'turn-recovery',viewport:[1280,720],passed:true});
 return results;
}
async function assetCreationDrafts(page){
 const download=async drawer=>{
  const [file]=await Promise.all([
   page.waitForEvent('download'),
   drawer.getByRole('button',{name:'下载草稿',exact:true}).click(),
  ]);
  return JSON.parse(await readFile(await file.path(),'utf8'));
 };
 const assetTrigger=page.getByRole('button',{name:'资产登记',exact:true});
 await assetTrigger.click();
 const asset=page.getByRole('dialog',{name:'登记资产',exact:true});
 await asset.getByLabel('业务域标识').fill('supply');
 await asset.getByLabel('专业对象标识').fill('inventory');
 await asset.getByLabel('责任主体标识').fill('demo-engineer');
 assert.deepEqual(await download(asset),{
  type:'asset-registration-draft',
  professional_ref:{kind:'B1_MODEL',object_id:'inventory',domain:'supply'},
  owner:{kind:'USER',subject:'demo-engineer'},
 });
 await page.keyboard.press('Escape');
 await asset.waitFor({state:'hidden'});
 await assetTrigger.and(page.locator(':focus')).waitFor();
 await page.setViewportSize({width:390,height:844});
 try{
  await page.getByRole('button',{name:'本体模型导入',exact:true}).click();
  const model=page.getByRole('dialog',{name:'导入本体模型',exact:true});
  await model.getByLabel('业务域标识').fill('supply');
  await model.getByLabel('模型标识').fill('inventory');
  await model.getByLabel('模型名称').fill('库存本体');
  await model.getByLabel('版本标识').fill('v1');
  const files=model.getByLabel('TTL 模型文件');
  await files.setInputFiles({name:'inventory.txt',mimeType:'text/plain',buffer:Buffer.from('invalid extension')});
  await model.getByRole('button',{name:'下载草稿',exact:true}).click();
  await model.getByRole('alert').getByText('请选择 TTL 模型文件。').waitFor();
  await files.setInputFiles({name:'inventory.ttl',mimeType:'text/turtle',buffer:Buffer.from('@prefix ex: <urn:example:> .')});
  assert.deepEqual(await download(model),{
   type:'ontology-model-draft',domain:'supply',model:'inventory',name:'库存本体',version:'v1',filenames:['inventory.ttl'],
  });
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
  if(process.env.COGNARA_SMOKE_ABC_AUTHORING==='1'){
   await files.setInputFiles({name:'inventory.ttl',mimeType:'text/turtle',buffer:Buffer.from('invalid Turtle')});
   await model.getByRole('button',{name:'导入模型',exact:true}).click();
   await model.getByRole('alert').waitFor();
   assert.equal(await model.getByLabel('模型标识').inputValue(),'inventory');
   const ttl='@prefix owl: <http://www.w3.org/2002/07/owl#> . <urn:supply:Inventory> a owl:Class .';
   await files.setInputFiles({name:'inventory.ttl',mimeType:'text/turtle',buffer:Buffer.from(ttl)});
   await model.getByRole('button',{name:'导入模型',exact:true}).click();
   await model.getByRole('status').filter({hasText:/B1 候选版本已保存。包摘要 [a-f0-9]{64}/}).waitFor();
  }
  await page.keyboard.press('Escape');
  await model.waitFor({state:'hidden'});
 }finally{
  await page.setViewportSize({width:1280,height:720});
 }
 if(process.env.COGNARA_SMOKE_ABC_AUTHORING==='1'){
  await assetTrigger.click();
  await asset.getByLabel('业务域标识').fill('supply');
  await asset.getByLabel('专业对象标识').fill('inventory');
  await asset.getByLabel('责任主体标识').fill('demo-engineer');
  await asset.getByRole('button',{name:'登记资产',exact:true}).click();
  await asset.getByRole('status').filter({hasText:/资产已登记。资产标识 [a-f0-9]{32}/}).waitFor();
  await page.keyboard.press('Escape');
  await asset.waitFor({state:'hidden'});
  const denied=await page.request.post(new URL('/api/v1/cognitive/authoring/assets',page.url()).href,{
   headers:{Authorization:'Bearer demo-user'},data:{},
  });
  assert.equal(denied.status(),403);
 }
}
async function chatTurnRecovery(page,chatPath,metadataPattern,messagePattern){
 let pending=false,recovered=false,sends=0,attempts=0;
 const sendPattern='**/api/v1/agent-chat/*';
 const recoveryPattern='**/api/v1/sessions/*/recover';
 const metadata=async route=>{
  const response=await route.fetch();
  const json=await response.json();
  if(pending) json.session.active_turn_id='interrupted-turn';
  await route.fulfill({response,json});
 };
 const send=async route=>{
  sends++;
  pending=true;
  await route.fulfill({status:200,contentType:'text/event-stream',body:''});
 };
 const recover=async route=>{
  assert.equal(route.request().method(),'POST');
  assert.deepEqual(route.request().postDataJSON(),{});
  if(++attempts===1){
   await route.fulfill({status:409,json:{error:{code:'REFERENCE_NOT_READY',message:'原轮次仍在执行，请稍后查询'}}});
   return;
  }
  pending=false;
  recovered=true;
  await route.fulfill({json:{state:'COMPLETED',message_id:'recovered-answer'}});
 };
 const history=route=>recovered
  ?route.fulfill({json:{success:true,data:[{id:'recovered-answer',role:'assistant',content:'原轮次恢复的业务回答'}],has_more:false}})
  :route.continue();
 const routes=[[metadataPattern,metadata],[sendPattern,send],[recoveryPattern,recover],[messagePattern,history]];
 for(const [pattern,handler] of routes) await page.route(pattern,handler);
 expectedFailureConsole=true;
 try{
  await page.reload({waitUntil:'domcontentloaded'});
  const composer=page.locator('.composer textarea');
  const sendButton=page.getByRole('button',{name:'发送',exact:true});
  const recoverButton=page.getByRole('button',{name:'恢复原轮次',exact:true});
  await composer.fill('原问题');
  await sendButton.click();
  await recoverButton.waitFor();
  await page.reload({waitUntil:'domcontentloaded'});
  await recoverButton.waitFor();
  await composer.fill('下一轮草稿');
  assert.equal(await sendButton.isEnabled(),false);
  await composer.press('Enter');
  await recoverButton.click();
  await page.getByText('原轮次仍在执行，请稍后查询',{exact:true}).waitFor();
  assert.equal(await sendButton.isEnabled(),false);
  await recoverButton.click();
  await page.getByText('原轮次恢复的业务回答',{exact:true}).waitFor();
  await page.getByText('原轮次已完成，请查看会话记录。',{exact:true}).waitFor();
  assert.equal(await composer.inputValue(),'下一轮草稿');
  assert.equal(await sendButton.isEnabled(),true);
  assert.equal(sends,1);
  assert.equal(attempts,2);
 }finally{
  expectedFailureConsole=false;
  for(const [pattern,handler] of routes) await page.unroute(pattern,handler);
 }
}
async function modelSettingsFailureStates(page,captureDir){
 const path='/settings/models';
 const pattern='**/api/v1/cognitive/models';
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-admin'));
 const emptyHandler=route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({items:[]})});
 await page.route(pattern,emptyHandler);
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('当前没有可用模型',{exact:true}).waitFor();
  assert.equal(await main.getByRole('button',{name:'测试连接',exact:true}).count(),0);
  assert.equal(await main.getByRole('button',{name:'重试加载',exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'settings-models-empty-1280.png')});}
  results.push({route:path,state:'empty',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,emptyHandler);}
 const deniedHandler=route=>route.request().method()==='GET'
  ?route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'模型配置访问授权已拒绝'}})})
  :route.continue();
 await page.route(pattern,deniedHandler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('模型配置访问授权已拒绝',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:'重试加载',exact:true});
  await retry.waitFor();assert.equal(await retry.isEnabled(),true);
  assert.equal(await main.locator('.settings-model-row').count(),0);
  assert.equal(await main.getByRole('button',{name:'测试连接',exact:true}).count(),0);
  assert.equal(await main.getByText('当前没有可用模型',{exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'settings-models-denied-1280.png')});}
  results.push({route:path,state:'denied',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,deniedHandler);}
 expectedFailureConsole=false;
 const handler=route=>route.request().method()==='GET'
  ?route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'模型测试不可用'}})})
  :route.continue();
 await page.route(pattern,handler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('模型测试不可用',{exact:true}).waitFor();
  await main.getByRole('button',{name:'重试加载',exact:true}).waitFor();
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'settings-models-error-1280.png')});}
  results.push({route:path,state:'error',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,handler);}
 expectedFailureConsole=false;
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 const loadingHandler=async route=>{
  if(route.request().method()!=='GET')return route.continue();
  await gate;
  try{return await route.continue()}catch(error){if(String(error).includes('Route is already handled'))return;throw error}
 };
 await page.route(pattern,loadingHandler);
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  await page.locator('#main-content section[aria-busy="true"]').waitFor();
  if(captureDir){await mkdir(captureDir,{recursive:true});await page.locator('#main-content').screenshot({path:join(captureDir,'settings-models-loading-1280.png')});}
  results.push({route:path,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 return results;
}
async function releaseHistoryFailureStates(page,captureDir){
 const path='/build/apps/channel-replenishment?tab=releases';
 const pattern='**/api/v1/cognitive/apps/channel-replenishment/releases?**';
 const results=[];
 await page.setViewportSize({width:1280,height:720});
 await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-engineer'));
 const detailPattern='**/api/v1/cognitive/apps/channel-replenishment';
 const detailHandler=async route=>{
  const response=await route.fetch(),body=await response.json();
  body.current_release_id=null;body.releases=[];
  await route.fulfill({response,json:body});
 };
 const emptyHandler=route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({items:[],next_cursor:null})});
 await page.route(detailPattern,detailHandler);await page.route(pattern,emptyHandler);
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('草稿',{exact:true}).waitFor();
  await main.getByText('尚无发布记录',{exact:true}).waitFor();
  await main.getByRole('button',{name:'完善草稿并开始发布',exact:true}).waitFor();
  assert.equal(await main.getByRole('button',{name:'重试加载',exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'releases-empty-1280.png')});}
  results.push({route:path,state:'empty',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,emptyHandler);await page.unroute(detailPattern,detailHandler);}
 const deniedHandler=route=>route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'发布历史访问授权已拒绝'}})});
 await page.route(pattern,deniedHandler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('发布历史访问授权已拒绝',{exact:true}).waitFor();
  const retry=main.getByRole('button',{name:'重试加载',exact:true});
  await retry.waitFor();assert.equal(await retry.isEnabled(),true);
  assert.equal(await main.locator('.release-table tbody tr').count(),0);
  assert.equal(await main.getByText('尚无发布记录',{exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'releases-denied-1280.png')});}
  results.push({route:path,state:'denied',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,deniedHandler);}
 expectedFailureConsole=false;
 const handler=route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'UNAVAILABLE',message:'发布历史测试不可用'}})});
 await page.route(pattern,handler);
 expectedFailureConsole=true;
 try{
  await page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.getByText('发布历史测试不可用',{exact:true}).waitFor();
  await main.getByRole('button',{name:'重试加载',exact:true}).waitFor();
  assert.equal(await main.getByText('尚无发布记录',{exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'releases-error-1280.png')});}
  results.push({route:path,state:'error',viewport:[1280,720],passed:true});
 }finally{await page.unroute(pattern,handler);}
 expectedFailureConsole=false;
 let release;
 const gate=new Promise(resolve=>{release=resolve});
 const loadingHandler=async route=>{await gate;try{return await route.continue()}catch(error){if(String(error).includes('Route is already handled'))return;throw error}};
 await page.route(pattern,loadingHandler);
 try{
  const navigation=page.goto('http://127.0.0.1:14173'+path,{waitUntil:'domcontentloaded'});
  const main=page.locator('#main-content');
  await main.locator('section[aria-busy="true"]').waitFor();
  assert.equal(await main.getByText('尚无发布记录',{exact:true}).count(),0);
  if(captureDir){await mkdir(captureDir,{recursive:true});await main.screenshot({path:join(captureDir,'releases-loading-1280.png')});}
  results.push({route:path,state:'loading',viewport:[1280,720],passed:true});
  release();
  await navigation;
  await page.waitForLoadState('networkidle');
 }finally{release();await page.unroute(pattern);}
 return results;
}
async function assertR18Spot(page,spot){
 const [w,h]=spot.viewport||[1280,720];
 const identity=r18ExpectedIdentity(spot);
 await page.setViewportSize({width:w,height:h});
 let captureTarget,ontologyMock;
 if(spot.publicLogin){
  await page.evaluate(()=>localStorage.removeItem('cognara_demo_identity'));
  await page.goto('http://127.0.0.1:14173/login');await page.waitForLoadState('networkidle');
  await page.getByRole('heading',{name:'登录 Cognara'}).waitFor();
  const loginText=await page.locator('.login-page').innerText();assert.doesNotMatch(loginText,/schema\s*[0-9]|R20\b|架构编号/i);
  captureTarget=page.locator('.login-page');
 }else{
  await page.evaluate(id=>{
    localStorage.removeItem('cognara_demo_identity');
    localStorage.setItem('cognara_demo_identity',id);
  },identity);
  if(spot.ontologyKind)ontologyMock=await installOntologyMocks(page);
  await page.goto('http://127.0.0.1:14173'+spot.path);await page.waitForLoadState('networkidle');
  if(spot.publishReview){
  await page.locator('h1, .wk-empty-state__title').first().waitFor();
  assert.ok(await page.locator('.app-shell').isVisible());
  await page.getByRole('button',{name:'检查并发布',exact:true}).click();
  await page.locator('.publish-review').waitFor();
  captureTarget=page.locator('.publish-review');
  }else if(spot.sessionSidebar){
  await page.locator('.application-card').first().getByRole('button',{name:/^进入应用：/}).click();
  await page.waitForURL('**/chat/**');await page.locator('textarea').waitFor();
  if(w>=500){
   await page.getByRole('button',{name:'搜索会话',exact:true}).click();await page.waitForLoadState('networkidle');
  }
  captureTarget=page.locator('.app-shell');
  }else if(spot.chatEntry){
  await page.locator('.application-card').first().getByRole('button',{name:/^进入应用：/}).click();
  await page.waitForURL('**/chat/**');await page.locator('textarea').waitFor();
  captureTarget=page.locator('.app-shell');
  }else if(spot.forbidden){
  await page.waitForURL('**/forbidden');await page.getByText('当前无法访问此功能',{exact:true}).waitFor();
  captureTarget=page.locator('.center-state');
  }else if(!spot.chatEntry && !spot.publishReview && !spot.sessionSidebar){
  await page.locator('h1, .wk-empty-state__title').first().waitFor();
  assert.ok(await page.locator('.app-shell').isVisible());await page.getByRole('button',{name:'账户菜单'}).waitFor();
  const shellText=await page.locator('.app-shell').innerText();assert.doesNotMatch(shellText,/schema\s*[0-9]|R20\b|架构编号/i);
  if(spot.ontologyKind)await exerciseOntologySpot(page,spot);
  captureTarget=page.locator('.app-shell');
  }
 }
 if(r18CaptureDir){
  await mkdir(r18CaptureDir,{recursive:true});
  const file=join(r18CaptureDir,spot.slug+'.png');
  await captureTarget.screenshot({path:file});
  r18Manifest.push({slug:spot.slug,path:spot.path,viewport:[w,h],identity,forbidden:!!spot.forbidden,publicLogin:!!spot.publicLogin,chatEntry:!!spot.chatEntry,publishReview:!!spot.publishReview,sessionSidebar:!!spot.sessionSidebar,ontologyKind:spot.ontologyKind||null,ontologyTab:spot.ontologyTab||null,file:spot.slug+'.png'});
 }
 await closeOntologyMocks(page,ontologyMock);
 if(w<640&&await page.locator('.governance-table-scroll').count()){
  const tableScroll=page.locator('.governance-table-scroll');
  assert.equal(await tableScroll.getAttribute('role'),'region');
  assert.equal(await tableScroll.getAttribute('tabindex'),'0');
  assert.equal(await tableScroll.evaluate(el=>el.scrollWidth>el.clientWidth),true,'narrow governance table must scroll inside its container');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true,'narrow governance table must not overflow the page');
  await tableScroll.focus();
  await page.keyboard.press('ArrowRight');
  assert.ok(await tableScroll.evaluate(el=>el.scrollLeft>0),'keyboard must scroll a narrow governance table');
 }
}
try {
 for(let i=0;;i++){try{if((await fetch('http://127.0.0.1:18080/ready')).ok)break;}catch{} if(i===100)throw Error('Backend did not become ready');await new Promise(r=>setTimeout(r,100));}
 server=await preview({preview:{port:14173,strictPort:true,proxy:{'/api':{target:'http://127.0.0.1:18080',changeOrigin:true}}}});
 browser=await chromium.launch({executablePath:chromiumPath,args:['--no-sandbox']});
 const page=await browser.newPage({timezoneId:'UTC'});const failures=[],diagnostics=[];
 page.on('response',response=>{if(response.status()===404)console.error('HTTP 404: '+response.url());});
 page.on('pageerror',e=>{
  failures.push(e.message);console.error('Browser pageerror at '+page.url()+'\\n'+e.stack);
  const location=e.stack?.match(/(http:\/\/127\.0\.0\.1:14173\/assets\/[^\s)]+\.js):(\d+):(\d+)/);
  if(location)diagnostics.push((async()=>{
   const source=await(await fetch(location[1])).text(),line=source.split(String.fromCharCode(10))[Number(location[2])-1]||'',column=Number(location[3])-1;
   console.error('Browser source context: '+line.slice(Math.max(0,column-350),column+350));
  })().catch(error=>console.error('Browser source lookup failed: '+error.message)));
  });page.on('console',m=>{const text=m.text();if(text.includes('Failed to load resource: the server responded with a status of 404 (Not Found)'))return;if(expectedFailureConsole&&/Failed to load resource: the server responded with a status of (403 \(Forbidden\)|409 \(Conflict\)|503 \(Service Unavailable\))/.test(text))return;if(m.type()==='error'||/Failed to resolve component|injection.*not found/.test(text))failures.push(text);});
 await page.goto('http://127.0.0.1:14173/login');await page.waitForLoadState('networkidle');await assertBasicA11y(page,'login');await page.getByRole('button',{name:'进入验证工作台'}).click();await page.waitForURL('**/apps');await assertBasicA11y(page,'apps');
  const categoryScope=page.getByRole('group',{name:'全部分类，分类筛选待接入资产分类权威'});
  assert.equal(await categoryScope.getByRole('textbox').isDisabled(),true);
  assert.equal(await categoryScope.getByRole('textbox').inputValue(),'全部分类');
  const accountTrigger=page.getByRole('button',{name:'账户菜单'});await accountTrigger.click();
  const accountPanel=page.getByRole('dialog',{name:'账户与当前企业'});const accountClose=accountPanel.getByRole('button',{name:'关闭账户菜单'});
  const switchOrganization=accountPanel.getByRole('button',{name:'切换组织',exact:true});
  assert.equal(await switchOrganization.isDisabled(),true);
  assert.equal(await switchOrganization.getAttribute('title'),'真实组织切换待 R09/R10 身份契约接入');
  await accountClose.focus();await page.keyboard.press('Shift+Tab');
  assert.equal(await accountPanel.getByRole('button',{name:'退出当前账户'}).evaluate(el=>el===document.activeElement),true);
  await page.keyboard.press('Tab');
  assert.equal(await accountClose.evaluate(el=>el===document.activeElement),true);
  await page.keyboard.press('Escape');await accountPanel.waitFor({state:'hidden'});
  assert.equal(await accountTrigger.evaluate(el=>el===document.activeElement),true);
  assert.equal(await page.locator('[role="dialog"]').count(),0);
  await accountTrigger.click();await accountPanel.waitFor();
  await accountPanel.getByRole('button',{name:'取消',exact:true}).click();
  await accountPanel.waitFor({state:'hidden'});
  assert.equal(await accountTrigger.evaluate(el=>el===document.activeElement),true);
 const navSearch=page.getByPlaceholder('搜索导航',{exact:true});
 await navSearch.fill('不存在的导航');
 await page.getByRole('button',{name:'清除导航搜索',exact:true}).click();
 assert.equal(await navSearch.inputValue(),'');
 assert.equal(await navSearch.evaluate(el=>el===document.activeElement),true);
 await navSearch.fill('再次输入无效导航');
 await page.keyboard.press('Escape');
 assert.equal(await navSearch.inputValue(),'');
 assert.equal(await navSearch.evaluate(el=>el===document.activeElement),true);
 await page.getByRole('button',{name:/^进入应用：/}).first().click();await page.waitForURL('**/chat/**');
 const validChatPath=new URL(page.url()).pathname;
 await page.goto('http://127.0.0.1:14173/apps/wrong-app/chat/'+validChatPath.split('/chat/')[1]);
 await page.getByRole('button',{name:'重试进入会话',exact:true}).waitFor();
 assert.equal(await page.locator('.composer').isVisible(),false);
 assert.equal(await page.locator('.history-actions').isVisible(),false);
 await page.goto('http://127.0.0.1:14173'+validChatPath);await page.getByLabel('继续提问',{exact:true}).waitFor();
 const input=page.locator('textarea');await input.fill('SO1002需求增加到350');await input.press('Shift+Enter');assert.equal(await page.locator('.message').count(),0);
 await input.fill('SO1002需求增加到350');await input.press('Enter');await page.locator('.message.assistant').waitFor();assert.match(await page.locator('.message.assistant').innerText(),/276.6/);
 const evidenceTrigger=page.getByRole('button',{name:'查看依据与来源',exact:true}).last();
 await evidenceTrigger.click();
 const evidenceDrawer=page.getByRole('dialog',{name:'依据与来源'});
 await evidenceDrawer.waitFor();
 await evidenceDrawer.getByText('形成业务结论',{exact:true}).waitFor();
 const explanation = await evidenceDrawer.innerText();
 assert.match(explanation,/芯片：需要 336\.6，当前可用 60，原始缺口 276\.6/);
 assert.doesNotMatch(explanation,/返回 0 行|无法从这份记录还原/);
 await page.keyboard.press('Escape');await evidenceDrawer.waitFor({state:'hidden'});
 await page.goto('http://127.0.0.1:14173/apps');await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-admin'));
 const routes=['/apps','/build/apps','/build/apps/channel-replenishment','/build/apps/channel-replenishment/edit','/assets','/services','/governance/access','/governance/audit','/governance/operations','/governance/operations?tab=services','/settings/profile','/settings/general','/settings/models','/forbidden'];
 for(const route of routes){await page.goto('http://127.0.0.1:14173'+route);await page.locator('h1, .wk-empty-state__title').first().waitFor();await page.waitForLoadState('networkidle');assert.ok((await page.locator('h1, .wk-empty-state__title').first().innerText()).trim());await assertBasicA11y(page,route);}
  await page.goto('http://127.0.0.1:14173/apps');await page.waitForLoadState('networkidle');
  await page.getByRole('button',{name:'账户菜单'}).click();
  const adminAccountPanel=page.getByRole('dialog',{name:'账户与当前企业'});
  const manageEnterprise=adminAccountPanel.getByRole('link',{name:'管理企业',exact:true});
  assert.equal(await manageEnterprise.getAttribute('href'),'/settings/tenant');
  assert.match(await adminAccountPanel.innerText(),/企业上下文隔离/);
  await page.keyboard.press('Escape');await adminAccountPanel.waitFor({state:'hidden'});
  await page.goto('http://127.0.0.1:14173/build/apps/channel-replenishment/edit');await page.waitForLoadState('networkidle');
  const editorConfigNav=page.getByRole('navigation',{name:'同页配置分组'});
  await editorConfigNav.getByRole('link',{name:'能力引用',exact:true}).click();
  const assetSelect=page.getByRole('button',{name:'选择资产',exact:true});
  await assetSelect.focus();
  await page.keyboard.press('Enter');
  const assetPicker=page.getByRole('dialog',{name:'选择认知资产'});await assetPicker.waitFor();
  await assetPicker.locator('.selector-item').first().waitFor();
  const assetSearch=assetPicker.getByPlaceholder('搜索名称与用途',{exact:true});
  await assetSearch.waitFor();
  assert.equal(await assetSearch.evaluate(el=>el===document.activeElement),true);
  await assetSearch.fill('不存在的资产');
  await assetPicker.getByText('没有匹配的可选项',{exact:true}).waitFor();
  await assetPicker.getByRole('button',{name:'清除能力筛选',exact:true}).click();
  assert.ok(await assetPicker.locator('.selector-item').count()>0);
  await page.keyboard.press('Escape');await assetPicker.waitFor({state:'hidden'});
  await assetSelect.and(page.locator(':focus')).waitFor();
  expectedFailureConsole=true;
  const deniedAssets=async route=>route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:{code:'AUTHORIZATION_DENIED',message:'无权发现认知资产'}})});
  await page.route('**/api/v1/cognitive/selectors/assets*',deniedAssets);
  await assetSelect.click();
  await page.getByText('能力目录不可用：无权发现认知资产',{exact:true}).waitFor();
  assert.equal(await page.locator('.t-drawer:visible').count(),0);
  assert.equal(await page.getByRole('button',{name:'重试加载',exact:true}).count(),0);
  await page.unroute('**/api/v1/cognitive/selectors/assets*',deniedAssets);
  const unavailableAssets=async route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'CAPABILITY_UNAVAILABLE',message:'资产目录暂时不可用'}})});
  await page.route('**/api/v1/cognitive/selectors/assets*',unavailableAssets);
  await assetSelect.focus();
  await page.keyboard.press('Enter');
  await page.getByText('能力目录加载失败：资产目录暂时不可用',{exact:true}).waitFor();
  const pickerRetry=page.getByRole('button',{name:'重试加载',exact:true});
  await pickerRetry.waitFor();
  assert.equal(await page.locator('.t-drawer:visible').count(),0);
  await page.unroute('**/api/v1/cognitive/selectors/assets*',unavailableAssets);
  expectedFailureConsole=false;
  // Keyboard retry must restore to 选择资产, not the ephemeral 重试加载 control.
  await pickerRetry.focus();
  await page.keyboard.press('Enter');
  const assetPickerRecovered=page.getByRole('dialog',{name:'选择认知资产'});
  await assetPickerRecovered.waitFor();
  await assetPickerRecovered.locator('.selector-item').first().waitFor();
  const recoveredSearch=assetPickerRecovered.getByPlaceholder('搜索名称与用途',{exact:true});
  await recoveredSearch.waitFor();
  assert.equal(await recoveredSearch.evaluate(el=>el===document.activeElement),true);
  await page.keyboard.press('Escape');
  await assetPickerRecovered.waitFor({state:'hidden'});
  await assetSelect.and(page.locator(':focus')).waitFor();
  // Confirm path after a second 503→retry also restores the opener.
  expectedFailureConsole=true;
  await page.route('**/api/v1/cognitive/selectors/assets*',unavailableAssets);
  await assetSelect.focus();
  await page.keyboard.press('Enter');
  await pickerRetry.waitFor();
  await page.unroute('**/api/v1/cognitive/selectors/assets*',unavailableAssets);
  expectedFailureConsole=false;
  await pickerRetry.focus();
  await page.keyboard.press('Enter');
  await assetPickerRecovered.waitFor();
  await assetPickerRecovered.locator('.selector-item').first().waitFor();
  await assetPickerRecovered.getByRole('button',{name:'确认选择',exact:true}).click();
  await assetPickerRecovered.waitFor({state:'hidden'});
  await assetSelect.and(page.locator(':focus')).waitFor();
  await page.getByRole('button',{name:'选择服务版本',exact:true}).click();
  const servicePicker=page.getByRole('dialog',{name:'选择服务版本'});await servicePicker.waitFor();
  await servicePicker.locator('.selector-item').first().waitFor();
  const serviceSearch=servicePicker.getByPlaceholder('搜索名称与用途',{exact:true});
  await serviceSearch.fill('不存在的服务版本');
  await servicePicker.getByText('没有匹配的可选项',{exact:true}).waitFor();
  await servicePicker.getByRole('button',{name:'清除能力筛选',exact:true}).click();
  assert.ok(await servicePicker.locator('.selector-item').count()>0);
  await servicePicker.getByRole('button',{name:'取消',exact:true}).click();await servicePicker.waitFor({state:'hidden'});
  await editorConfigNav.getByRole('link',{name:'基础信息',exact:true}).click();
  const editorName=page.getByLabel('应用名称',{exact:true});
  await editorName.fill('渠道补货助手 · browser dirty');
  await page.getByRole('button',{name:'重新加载',exact:true}).click();
  const reloadDraftDialog=page.getByRole('dialog',{name:'重新加载未保存草稿？'});await reloadDraftDialog.waitFor();
  await reloadDraftDialog.getByRole('button',{name:'继续编辑',exact:true}).click();
  await reloadDraftDialog.waitFor({state:'hidden'});
  assert.equal(await editorName.inputValue(),'渠道补货助手 · browser dirty');
  await page.locator('.breadcrumb a').click();
  const leaveDraftDialog=page.getByRole('dialog',{name:'离开未保存草稿？'});await leaveDraftDialog.waitFor();
  await page.keyboard.press('Escape');await leaveDraftDialog.waitFor({state:'hidden'});
  assert.equal(new URL(page.url()).pathname,'/build/apps/channel-replenishment/edit');
  await page.locator('.breadcrumb a').click();await leaveDraftDialog.waitFor();
  await leaveDraftDialog.getByRole('button',{name:'放弃修改并离开',exact:true}).click();
  await page.waitForURL('**/build/apps');
  await page.goto('http://127.0.0.1:14173/governance/access?tab=grants');await page.waitForLoadState('networkidle');
  const grantsBefore=await page.locator('table tbody tr').count();assert.ok(grantsBefore>0);
  await page.locator('.governance-toolbar input').fill('不存在的授权记录');
  await page.getByRole('button',{name:'清除筛选条件',exact:true}).click();
  await page.waitForTimeout(350);assert.equal(await page.locator('table tbody tr').count(),grantsBefore);
  await page.goto('http://127.0.0.1:14173/build/apps/channel-replenishment');await page.waitForLoadState('networkidle');
  await page.locator('h1').evaluate(el=>el.setAttribute('data-instance-marker','application-detail-stable'));
  await page.getByRole('tab',{name:'发布历史'}).click();
  await page.waitForURL('**/build/apps/channel-replenishment?tab=releases');
  assert.equal(await page.locator('h1').getAttribute('data-instance-marker'),'application-detail-stable');
  assert.equal(await page.getByRole('tab',{name:'发布历史'}).evaluate(el=>el===document.activeElement),true);
  assert.equal(await page.getByRole('tabpanel',{name:'发布历史',exact:true}).locator('table').count(),1);
  await page.reload();await page.waitForLoadState('networkidle');
  assert.equal(await page.getByRole('tab',{name:'发布历史'}).getAttribute('aria-selected'),'true');
  assert.equal(await page.getByRole('tabpanel',{name:'发布历史',exact:true}).locator('table').count(),1);
  await page.goto('http://127.0.0.1:14173/apps');await page.waitForLoadState('networkidle');
  await page.locator('h1').evaluate(el=>el.setAttribute('data-instance-marker','application-list-stable'));
  await page.getByRole('tab',{name:'最近使用'}).click();
  await page.waitForURL('**/apps?view=recent');
  assert.equal(await page.locator('h1').getAttribute('data-instance-marker'),'application-list-stable');
  assert.equal(await page.getByRole('tab',{name:'最近使用'}).evaluate(el=>el===document.activeElement),true);
  await page.reload();await page.waitForLoadState('networkidle');
  assert.equal(await page.getByRole('tab',{name:'最近使用'}).getAttribute('aria-selected'),'true');
  await page.goto('http://127.0.0.1:14173/governance/operations');await page.waitForLoadState('networkidle');
  await page.locator('h1').evaluate(el=>el.setAttribute('data-instance-marker','governance-stable'));
  await page.getByRole('tab',{name:'基础用量'}).click();
  await page.waitForURL('**/governance/operations?tab=usage');
  assert.equal(await page.locator('h1').getAttribute('data-instance-marker'),'governance-stable');
  assert.equal(await page.getByRole('tab',{name:'基础用量'}).evaluate(el=>el===document.activeElement),true);
  assert.equal(await page.getByRole('tabpanel',{name:'基础用量',exact:true}).locator('table').count(),1);
  await page.locator('.sidebar a.nav-link[href="/assets"]').click();await page.waitForURL('**/assets');
  assert.equal(await page.locator('#main-content').evaluate(el=>el===document.activeElement),true);
  assert.equal(await page.title(),'认知资产目录 · Cognara');
  await page.goto('http://127.0.0.1:14173/apps');await page.waitForLoadState('networkidle');
  assert.equal(await page.getByRole('dialog',{name:'创建认知应用'}).count(),0);
  const applicationViewTabs=page.getByRole('tablist',{name:'应用视图'}).getByRole('tab');
  assert.equal(await applicationViewTabs.count(),2);
  await applicationViewTabs.nth(1).click();
  await page.getByRole('tabpanel',{name:'最近使用',exact:true}).waitFor();
  assert.equal(await page.getByRole('tabpanel',{name:'最近使用',exact:true}).locator('.application-card').count(),1);
  await page.getByText('本机最近使用 · 进入时重新鉴权',{exact:true}).waitFor();
  await applicationViewTabs.nth(0).click();
 await page.goto('http://127.0.0.1:14173/build/apps/channel-replenishment/edit');await page.waitForLoadState('networkidle');
 const overviewToggle=page.locator('button.config-view-toggle');
 assert.equal(await overviewToggle.innerText(),'分 Tab 查看');
 assert.equal(await overviewToggle.getAttribute('aria-pressed'),'true');
 assert.equal(await page.getByRole('tablist',{name:'应用配置分组'}).count(),0);
 const editorPanel=page.locator('#editor-config-panel');
 assert.equal(await editorPanel.getAttribute('role'),null);
 assert.deepEqual(await editorPanel.getByRole('heading',{level:2}).allTextContents(),
  ['基础信息','模型与提示词','能力引用','对话默认项']);
 const configNav=page.getByRole('navigation',{name:'同页配置分组'});
 const referenceJump=configNav.getByRole('link',{name:'能力引用',exact:true});
 await referenceJump.press('Enter');
 assert.equal(await editorPanel.getByRole('heading',{name:'能力引用',exact:true}).evaluate(el=>el===document.activeElement),true);
 assert.equal(new URL(page.url()).hash,'');
 const overviewName=editorPanel.getByRole('textbox',{name:'应用名称',exact:true});
 const originalName=await overviewName.inputValue();
 await overviewName.fill(originalName+' 同页草稿');
 await overviewToggle.click();
 assert.equal(await overviewToggle.getAttribute('aria-pressed'),'false');
 assert.equal(await overviewToggle.innerText(),'同页查看四组配置');
 const editorTabs=page.getByRole('tablist',{name:'应用配置分组'}).getByRole('tab');
 assert.equal(await editorTabs.count(),4);
 await page.getByRole('tabpanel',{name:'基本信息',exact:true}).waitFor();
 await editorTabs.nth(0).focus();await page.keyboard.press('ArrowRight');
 assert.equal(await editorTabs.nth(1).evaluate(el=>el===document.activeElement),true);
 await page.keyboard.press('Enter');
 await page.waitForFunction(()=>document.querySelectorAll('.t-tabs__nav-item')[1]?.getAttribute('aria-selected')==='true');
 await page.getByRole('tabpanel',{name:'模型与提示词',exact:true}).waitFor();
 assert.equal(await page.getByRole('tabpanel',{name:'模型与提示词',exact:true}).getByRole('textbox',{name:'提示词'}).count(),1);
 assert.equal(await page.getByRole('textbox',{name:'主模型'}).count(),1);
 assert.equal(await page.getByRole('textbox',{name:'提示词'}).count(),1);
 await overviewToggle.click();
 assert.equal(await overviewToggle.getAttribute('aria-pressed'),'true');
 assert.equal(await overviewToggle.innerText(),'分 Tab 查看');
 assert.equal(await overviewName.inputValue(),originalName+' 同页草稿');
 for(const width of [390,338]){
  await page.setViewportSize({width,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),true);
  await configNav.getByRole('link',{name:'对话默认项',exact:true}).click();
  assert.equal(await editorPanel.getByRole('heading',{name:'对话默认项',exact:true}).evaluate(el=>el===document.activeElement),true);
  await overviewName.click();
  assert.equal(await overviewName.evaluate(el=>el===document.activeElement),true);
 }
 await overviewName.fill(originalName);
 await page.setViewportSize({width:1280,height:720});
 // Exercise RadioGroup observer callbacks while a resized open drawer is unmounted by SPA back.
 await page.goto('http://127.0.0.1:14173/apps');
 for(let cycle=0;cycle<8;cycle++){
  await page.locator('.sidebar a.nav-link[href="/build/apps"]').click();await page.waitForURL('**/build/apps');
  await page.getByRole('button',{name:'新建应用',exact:true}).first().click();
  await page.getByText('从现有应用复制',{exact:true}).click();
  await page.setViewportSize({width:1280+cycle*8,height:720});
  await page.goBack();await page.waitForURL('**/apps');
 }
 await page.setViewportSize({width:1280,height:720});
 // Inspect the published service contract without executing it or inventing output fields.
 await page.goto('http://127.0.0.1:14173/services');
  const serviceDetailTrigger=page.locator('.resource-card').filter({hasText:'补货缺口分析'}).getByRole('button',{name:'查看详情',exact:true});
  await serviceDetailTrigger.click();
  const serviceDrawerClose=page.getByRole('button',{name:'关闭引用详情'});
  await serviceDrawerClose.waitFor();
  await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='关闭引用详情');
 await page.getByText('gap-contract-v1',{exact:true}).waitFor();
 const contract=page.locator('.service-contract');
 const quantityRow=contract.getByRole('row').filter({has:page.getByText('target_quantity',{exact:true})});
 assert.match(await quantityRow.innerText(),/integer/);assert.match(await quantityRow.innerText(),/最大值：100000/);
 assert.match(await quantityRow.innerText(),/最小值：1/);
 await page.getByText('输出契约',{exact:true}).click();
  assert.equal(await page.getByRole('tabpanel',{name:'输出契约',exact:true}).locator('.service-contract').count(),1);
 await contract.getByText('目录未提供具名字段明细，请查看原始定义。',{exact:true}).waitFor();
 assert.equal(await contract.getByRole('row').count(),2);
 await contract.locator('summary').click();
 assert.deepEqual(JSON.parse(await contract.locator('pre').innerText()),{type:'object'});
 await page.getByText('输入契约',{exact:true}).click();await quantityRow.waitFor();
  assert.equal(await page.getByRole('tabpanel',{name:'输入契约',exact:true}).locator('.service-contract').count(),1);
  await page.keyboard.press('Escape');await page.locator('.t-drawer').waitFor({state:'hidden'});
  await serviceDetailTrigger.and(page.locator(':focus')).waitFor();
 await page.goto('http://127.0.0.1:14173/assets');
 await page.waitForLoadState('networkidle');
 await assetCreationDrafts(page);
 const assetsBanner=await page.locator('.t-alert').first().innerText();
 assert.match(assetsBanner,/目录|D\/E|A4|验证桥接|认知平台|业务服务/);
 await page.locator('.resource-card').first().getByRole('button',{name:'查看详情',exact:true}).click();
 assert.equal(await page.locator('.service-contract').count(),0);
 await page.getByText('业务标识',{exact:true}).waitFor();
 const assetDetail=await page.locator('.t-drawer__body, .t-drawer').first().innerText();
 assert.match(assetDetail,/业务标识/);
 assert.match(assetDetail,/渠道库存|物料原始缺口|目录来源|ABC_A4/);
 // Change only the draft, then restore through the actual history drawer and dialog.
 const before=await page.evaluate(async()=>{
  const path='/api/v1/cognitive/apps/channel-replenishment',headers={'Content-Type':'application/json',Authorization:'Bearer '+localStorage.getItem('cognara_demo_identity')};
  const response=await fetch(path,{headers});if(!response.ok)throw Error('read draft failed');const app=await response.json();
  const changed=JSON.parse(JSON.stringify(app.draft));changed.basic.description='Browser restoration regression';
  const saved=await fetch(path,{method:'PUT',headers,body:JSON.stringify({...changed,expected_draft_revision:app.draft_revision})});
  if(!saved.ok)throw Error('prepare draft failed');return app;
 });
 await page.goto('http://127.0.0.1:14173/build/apps/channel-replenishment?tab=releases');
 await page.getByRole('button',{name:'查看配置差异',exact:true}).first().click();
 await page.getByRole('button',{name:'恢复为草稿',exact:true}).click();
 await page.getByRole('button',{name:'确认恢复',exact:true}).click();
 await page.waitForURL('**/build/apps/channel-replenishment/edit');
 await page.reload();await page.waitForLoadState('networkidle');
 const after=await page.evaluate(async()=>{const r=await fetch('/api/v1/cognitive/apps/channel-replenishment',{headers:{Authorization:'Bearer '+localStorage.getItem('cognara_demo_identity')}});if(!r.ok)throw Error('verify restore failed');return r.json()});
 assert.deepEqual(after.draft,before.releases.find(r=>r.release_id===before.current_release_id).config_snapshot);
 assert.equal(after.current_release_id,before.current_release_id);assert.deepEqual(after.releases,before.releases);
 assert.notEqual(after.draft_revision,before.draft_revision);
 // Review the unchanged baseline, then publish a visible, version-bound change.
 await page.getByRole('button',{name:'检查并发布',exact:true}).click();
 const publicationReview=page.locator('.publish-review');
 await publicationReview.getByText('配置与当前发布一致，确认仍会产生新发布版本。',{exact:true}).waitFor();
 await page.getByRole('button',{name:'取消',exact:true}).click();
 const descriptionInput=page.locator('.t-form__item').filter({hasText:'业务描述'}).locator('textarea');
 await descriptionInput.click();
 await page.keyboard.press('Control+A');
 await descriptionInput.pressSequentially('发布审阅浏览器回归');
 await descriptionInput.press('Tab');
 await page.waitForFunction(()=>[...document.querySelectorAll('.editor-actions button')].some(button=>button.textContent?.includes('保存草稿')&&!button.disabled));
 await page.getByRole('button',{name:'检查并发布',exact:true}).click();
 const descriptionReview=publicationReview.getByRole('row').filter({has:page.getByText('业务描述',{exact:true})});
 await descriptionReview.waitFor();
 assert.equal(await descriptionReview.locator('td').nth(1).innerText(),after.draft.basic.description || '（空）');
 assert.equal(await descriptionReview.locator('td').nth(2).innerText(),'发布审阅浏览器回归');
 const checkedDraft=await page.evaluate(async()=>{const r=await fetch('/api/v1/cognitive/apps/channel-replenishment',{headers:{Authorization:'Bearer '+localStorage.getItem('cognara_demo_identity')}});if(!r.ok)throw Error('read checked draft failed');return r.json()});
 assert.equal(checkedDraft.current_release_id,after.current_release_id);assert.deepEqual(checkedDraft.releases,after.releases);
 await publicationReview.getByText(checkedDraft.draft_revision,{exact:true}).waitFor();
 await page.getByRole('button',{name:'确认发布',exact:true}).click();
 await page.waitForURL('**/build/apps/channel-replenishment');
 const publishedDraft=await page.evaluate(async()=>{const r=await fetch('/api/v1/cognitive/apps/channel-replenishment',{headers:{Authorization:'Bearer '+localStorage.getItem('cognara_demo_identity')}});if(!r.ok)throw Error('verify published draft failed');return r.json()});
 assert.notEqual(publishedDraft.current_release_id,after.current_release_id);
 assert.equal(publishedDraft.releases.length,after.releases.length+1);
 assert.deepEqual(publishedDraft.releases.slice(0,after.releases.length),after.releases);
 assert.equal(publishedDraft.releases.find(r=>r.release_id===publishedDraft.current_release_id).config_snapshot.basic.description,'发布审阅浏览器回归');
 // Template sources must remain selectable when the application table search is empty.
 await page.goto('http://127.0.0.1:14173/build/apps');
 await page.locator('.resource-search-toolbar input').fill('不存在的模板筛选条件');
 await page.getByText('未找到匹配应用',{exact:true}).waitFor();
 await page.getByRole('button',{name:'新建应用',exact:true}).first().click();
 const creationForm=page.locator('.creation-form');
 await creationForm.getByRole('textbox',{name:'应用名称'}).waitFor();
 assert.equal(await creationForm.getByRole('textbox',{name:'应用名称'}).count(),1);
 assert.equal(await creationForm.getByRole('textbox',{name:'业务描述'}).count(),1);
 await page.waitForTimeout(500);
 await creationForm.getByRole('textbox',{name:'应用名称'}).fill('模板复制浏览器回归');
 await creationForm.getByRole('textbox',{name:'业务描述'}).fill('独立草稿验证');
 await page.waitForTimeout(350);
 const templateList=page.waitForResponse(r=>r.url().includes('/api/v1/cognitive/apps?')&&r.url().includes('purpose=MANAGE')&&r.url().includes('limit=100'));
 await page.getByText('从现有应用复制',{exact:true}).click();assert.equal((await templateList).status(),200);
 await creationForm.locator('.t-select').click();await page.getByRole('listitem').getByText(publishedDraft.draft.basic.name,{exact:true}).click();
 await creationForm.locator('.creation-preview').getByText(publishedDraft.draft_revision,{exact:true}).waitFor();
 const creationRequest=page.waitForRequest(r=>r.method()==='POST'&&r.url().endsWith('/api/v1/cognitive/apps'));
 await page.getByRole('button',{name:'创建并配置',exact:true}).click();
 const creationPayload=(await creationRequest).postDataJSON();
 assert.equal(creationPayload.template_id,'channel-replenishment');assert.equal(creationPayload.expected_template_revision,publishedDraft.draft_revision);
 await page.waitForURL('**/build/apps/*/edit');await page.waitForLoadState('networkidle');
 const copiedId=decodeURIComponent(new URL(page.url()).pathname.split('/')[3]);
 const copiedApp=await page.evaluate(async id=>{const r=await fetch('/api/v1/cognitive/apps/'+encodeURIComponent(id),{headers:{Authorization:'Bearer '+localStorage.getItem('cognara_demo_identity')}});if(!r.ok)throw Error('read copy failed');return r.json()},copiedId);
 assert.notEqual(copiedApp.app_id,publishedDraft.app_id);assert.notEqual(copiedApp.agent_id,publishedDraft.agent_id);
 assert.equal(copiedApp.current_release_id,null);assert.deepEqual(copiedApp.releases,[]);
 assert.deepEqual(copiedApp.draft,{...publishedDraft.draft,basic:{name:'模板复制浏览器回归',description:'独立草稿验证'}});
 await page.goto('http://127.0.0.1:14173/build/apps/'+encodeURIComponent(copiedId));
 await page.getByRole('heading',{name:copiedApp.draft.basic.name,level:1}).waitFor();
 assert.equal(await page.getByRole('link',{name:'管理使用授权',exact:true}).count(),0);
 await page.getByRole('button',{name:'编辑草稿',exact:true}).click();
 await page.waitForURL('**/build/apps/'+copiedId+'/edit');
 const unchangedSource=await page.evaluate(async()=>{const r=await fetch('/api/v1/cognitive/apps/channel-replenishment',{headers:{Authorization:'Bearer '+localStorage.getItem('cognara_demo_identity')}});if(!r.ok)throw Error('read source failed');return r.json()});
 assert.deepEqual(unchangedSource,publishedDraft);
 // Publish the copy, then grant user access through the reviewed governance form.
 await page.getByRole('button',{name:'检查并发布',exact:true}).click();
 await page.locator('.publish-review').getByText('首次发布 · 尚无线上的发布版本',{exact:true}).waitFor();
 const publishResponse=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/apps/'+copiedId+'/releases'));
 await page.getByRole('button',{name:'确认发布',exact:true}).click();
 assert.equal((await publishResponse).status(),200);
 await page.waitForURL('**/build/apps/'+copiedId);
 const beforeUserAccess=await page.evaluate(async()=>{const r=await fetch('/api/v1/cognitive/apps?purpose=USE&limit=100',{headers:{Authorization:'Bearer demo-user'}});if(!r.ok)throw Error('read user catalogue failed');return r.json()});
 assert.equal(beforeUserAccess.items.some(a=>a.app_id===copiedId),false);
 const grantOptions=page.waitForResponse(r=>r.url().includes('/api/v1/cognitive/apps?')&&r.url().includes('purpose=MANAGE')&&r.url().includes('limit=100'));
 await page.getByRole('link',{name:'管理使用授权',exact:true}).click();
 await page.waitForURL(url=>url.pathname==='/governance/access'&&url.searchParams.get('tab')==='grants'&&url.searchParams.get('app_id')===copiedId);
 assert.equal((await grantOptions).status(),200);
 await page.getByText('授权应用：'+copiedApp.draft.basic.name,{exact:true}).waitFor();
 await page.getByRole('button',{name:'新增授权',exact:true}).click();
 const grantForm=page.locator('.grant-form');
 assert.equal(await grantForm.locator('.t-form__item').nth(3).locator('input').isDisabled(),true);
 await grantForm.locator('.t-form__item').first().locator('.t-select').click();
 await page.locator('.t-select-option').filter({hasText:/^用户$/}).click();
 await grantForm.locator('.t-form__item').nth(1).locator('.t-select').click();
 await page.locator('.t-select-option').filter({hasText:/^张敏 \(demo-user\)$/}).click();
 await page.getByRole('button',{name:'审阅授权',exact:true}).click();
 const grantReview=page.locator('.grant-review');await grantReview.waitFor();
 assert.match(await grantReview.innerText(),/张敏/);assert.ok((await grantReview.innerText()).includes(copiedApp.draft.basic.name));
 const grantRequest=page.waitForRequest(r=>r.method()==='POST'&&r.url().endsWith('/api/v1/cognitive/governance/grants'));
 const grantResponse=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/v1/cognitive/governance/grants'));
 await page.getByRole('button',{name:'确认授权',exact:true}).click();
 const grantBody=(await grantRequest).postDataJSON();
 assert.equal(grantBody.subject_type,'USER');assert.equal(grantBody.subject_id,'demo-user');
 assert.equal(grantBody.resource_id,copiedId);assert.equal(grantBody.action,'application.use');
 const grantHTTP=await grantResponse;assert.equal(grantHTTP.status(),200);const createdAccessGrant=await grantHTTP.json();
 await page.getByRole('row').filter({hasText:copiedApp.draft.basic.name}).first().waitFor();
 await page.getByRole('link',{name:'返回应用详情',exact:true}).click();
 await page.getByRole('link',{name:'管理运行授权',exact:true}).click();
 await page.waitForURL(url=>url.pathname==='/governance/access'&&url.searchParams.get('app_id')===copiedId&&url.searchParams.get('grant')==='runtime');
 await page.getByText('运行授权：'+copiedApp.draft.basic.name,{exact:true}).waitFor();
 await page.getByRole('button',{name:'新增授权',exact:true}).click();
 const serviceGrantForm=page.locator('.grant-form');
 assert.equal(await serviceGrantForm.locator('.t-form__item').nth(1).locator('input').isDisabled(),true);
 await serviceGrantForm.locator('.t-form__item').nth(3).locator('.t-select').click();
 await page.locator('.t-select-option').filter({hasText:/^补货缺口分析$/}).click();
 await page.getByRole('button',{name:'审阅授权',exact:true}).click();
 const serviceReview=page.locator('.grant-review');
 await serviceReview.getByText('调用服务',{exact:true}).waitFor();
 assert.match(await serviceReview.innerText(),new RegExp(copiedId));
 const serviceGrantResponse=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/v1/cognitive/governance/grants'));
 await page.getByRole('button',{name:'确认授权',exact:true}).click();
 const serviceGrantHTTP=await serviceGrantResponse;
 assert.equal(serviceGrantHTTP.status(),200);
 const serviceGrantBody=serviceGrantHTTP.request().postDataJSON();
 assert.equal(serviceGrantBody.subject_type,'APPLICATION');
 assert.equal(serviceGrantBody.subject_id,copiedId);
 assert.equal(serviceGrantBody.resource_id,'replenishment-gap');
 assert.equal(serviceGrantBody.action,'service.invoke');
 await page.getByRole('dialog',{name:'新增资源授权',exact:true}).waitFor({state:'hidden'});
 await page.getByRole('button',{name:'新增授权',exact:true}).click();
 await serviceGrantForm.locator('.t-form__item').nth(2).locator('.t-select').click();
 await page.locator('.t-select-option').filter({hasText:/^认知资产$/}).click();
 await serviceGrantForm.locator('.t-form__item').nth(3).locator('.t-select').click();
 await page.locator('.t-select-option').filter({hasText:/^物料原始缺口$/}).click();
 await page.getByRole('button',{name:'审阅授权',exact:true}).click();
 await serviceReview.getByText('执行正式指标',{exact:true}).waitFor();
 const assetGrantResponse=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/v1/cognitive/governance/grants'));
 await page.getByRole('button',{name:'确认授权',exact:true}).click();
 const assetGrantHTTP=await assetGrantResponse;
 assert.equal(assetGrantHTTP.status(),200);
 const assetGrantBody=assetGrantHTTP.request().postDataJSON();
 assert.equal(assetGrantBody.subject_id,copiedId);
 assert.equal(assetGrantBody.resource_type,'ASSET');
 assert.equal(assetGrantBody.resource_id,'chip-gap-metric');
 assert.equal(assetGrantBody.action,'execution.invoke');
 // A real missing-model failure creates the exception and correlated request audit.
 // Use Node fetch for this expected 503, so browser console failures stay unexpected.
 const failedModel=await fetch('http://127.0.0.1:18080/api/v1/cognitive/models/not-configured/test',{method:'POST',headers:{Authorization:'Bearer demo-admin','Content-Type':'application/json'},body:'{}'});
 assert.equal(failedModel.status,503);const failedEnvelope=await failedModel.json(),traceRequest=failedEnvelope.request_id;
 assert.ok(traceRequest);assert.equal(failedModel.headers.get('x-request-id'),traceRequest);
 const exceptionHTTP=await fetch('http://127.0.0.1:18080/api/v1/cognitive/governance/exceptions?query='+encodeURIComponent(traceRequest),{headers:{Authorization:'Bearer demo-admin'}});
 assert.equal(exceptionHTTP.status,200);const originException=(await exceptionHTTP.json()).items[0];assert.equal(originException.request_id,traceRequest);
 await page.goto('http://127.0.0.1:14173/governance/operations?tab=exceptions');
 const exceptionRow=page.getByRole('row').filter({hasText:traceRequest});await exceptionRow.waitFor();
 await exceptionRow.getByRole('button',{name:'详情',exact:true}).click();
 const correlatedAudit=page.waitForResponse(r=>r.url().includes('/api/v1/cognitive/governance/audit?')&&new URL(r.url()).searchParams.get('query')===traceRequest);
 await page.getByRole('button',{name:'查看关联审计',exact:true}).click();
 await page.waitForURL(url=>url.pathname==='/governance/audit'&&url.searchParams.get('request_id')===traceRequest);
 const auditHTTP=await correlatedAudit;assert.equal(auditHTTP.status(),200);const correlated=(await auditHTTP.json()).items;
 assert.ok(correlated.length);assert.ok(correlated.every(event=>event.request_id===traceRequest));
 assert.equal(await page.locator('.list-toolbar input').first().inputValue(),traceRequest);
 // Exercise SPA back/forward repeatedly so pending component cleanup cannot hide behind full reloads.
 for(let round=0;round<20;round++){
  try{
   await page.goBack();await exceptionRow.waitFor();
   if(round%2===0){
    await exceptionRow.getByRole('button',{name:'详情',exact:true}).click();
    await page.getByRole('button',{name:'查看关联审计',exact:true}).click();
   }else await exceptionRow.getByRole('button',{name:'关联审计',exact:true}).click();
   await page.waitForURL(url=>url.pathname==='/governance/audit'&&url.searchParams.get('request_id')===traceRequest);
  }catch(error){
   throw new Error(`SPA audit round ${round} at ${page.url()}: ${error instanceof Error?error.message:String(error)}`);
  }
 }
 await page.goBack();await exceptionRow.waitFor();
 let exceptionRevision=originException.revision;
 for(const [action,status,label] of [['确认','ACKNOWLEDGED','已确认'],['标记解决','RESOLVED','已解决'],['重新打开','OPEN','待处理']]){
  await exceptionRow.getByRole('button',{name:action,exact:true}).click();
  const transitionRequest=page.waitForRequest(r=>r.method()==='POST'&&r.url().endsWith('/exceptions/'+originException.id+'/status'));
  const transitionResponse=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/exceptions/'+originException.id+'/status'));
  await page.getByRole('button',{name:'确认更新',exact:true}).click();
  const mutation=(await transitionRequest).postDataJSON();assert.equal(mutation.expected_revision,exceptionRevision);assert.equal(mutation.status,status);
  const response=await transitionResponse;assert.equal(response.status(),200);const updated=await response.json();
  assert.equal(updated.status,status);assert.equal(updated.request_id,traceRequest);assert.notEqual(updated.revision,exceptionRevision);exceptionRevision=updated.revision;
  await exceptionRow.getByText(label,{exact:true}).waitFor();
 }
 // Public configuration must show persisted text, without identity-label substitution or HTML.
 for(const notice of ['demo-user','企业公告 <img src=x onerror=alert(1)>']){
  await page.goto('http://127.0.0.1:14173/governance/operations?tab=settings');
  await page.getByRole('link',{name:'编辑公共配置',exact:true}).click();
  await page.waitForURL('**/settings/public');await page.waitForLoadState('networkidle');
  await page.locator('textarea').fill(notice);
  const noticeSaved=page.waitForResponse(r=>r.request().method()==='PUT'&&r.url().endsWith('/settings/public'));
  await page.getByRole('button',{name:'保存',exact:true}).click();assert.equal((await noticeSaved).status(),200);
  await page.goto('http://127.0.0.1:14173/governance/operations?tab=settings');
  const noticeRow=page.getByRole('row').filter({hasText:'企业公告'});
  await noticeRow.getByText(notice,{exact:true}).waitFor();assert.equal(await noticeRow.locator('img').count(),0);
  await page.reload();await noticeRow.getByText(notice,{exact:true}).waitFor();
 }
 // Exercise the saved preference through the actual form and a fresh page load.
 await page.goto('http://127.0.0.1:14173/settings/general');
 await page.waitForLoadState('networkidle');
  const densityField=page.getByRole('textbox',{name:'界面密度'});
  await densityField.click();await page.getByText('紧凑',{exact:true}).click();
  await page.getByRole('textbox',{name:'时区'}).fill('America/New_York');
 await page.getByRole('button',{name:'保存',exact:true}).click();
 await page.waitForFunction(()=>document.querySelector('.app-shell')?.getAttribute('data-density')==='compact');
 await page.reload();await page.waitForFunction(()=>document.querySelector('.app-shell')?.getAttribute('data-density')==='compact');
  const timezoneField=page.getByRole('textbox',{name:'时区'});
  await timezoneField.fill('Europe/London');
  await page.getByRole('link',{name:'个人资料',exact:true}).click();
  const unsavedDialog=page.getByRole('dialog',{name:'离开未保存设置？'});await unsavedDialog.waitFor();
  await unsavedDialog.getByRole('button',{name:'继续编辑',exact:true}).click();await unsavedDialog.waitFor({state:'hidden'});
  assert.equal(await page.url(),'http://127.0.0.1:14173/settings/general');
  assert.equal(await timezoneField.inputValue(),'Europe/London');
  await page.getByRole('link',{name:'个人资料',exact:true}).click();await unsavedDialog.waitFor();
  await unsavedDialog.getByRole('button',{name:'离开',exact:true}).click();await page.waitForURL('**/settings/profile');
 await page.goto('http://127.0.0.1:14173/build/apps');
 const displayedTime=page.locator('time').first();await displayedTime.waitFor();
 const instant=await displayedTime.getAttribute('datetime');
 assert.equal(await displayedTime.innerText(),new Intl.DateTimeFormat('zh-CN',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',timeZoneName:'shortOffset'}).format(new Date(instant)));
 await page.goto('http://127.0.0.1:14173/apps');await page.locator('.application-card').first().waitFor();
 assert.equal(await page.locator('.application-card').first().evaluate(el=>getComputedStyle(el).paddingTop),'18px');
 await page.getByRole('button',{name:'账户菜单'}).click();await page.getByRole('button',{name:'退出当前账户'}).click();await page.waitForURL('**/login');
 await page.getByRole('button',{name:'进入验证工作台'}).click();await page.waitForURL('**/apps');assert.equal(await page.getByRole('link',{name:'身份与权限',exact:true}).count(),0);
 assert.equal(await page.locator('.app-shell').getAttribute('data-density'),'comfortable');
 await page.locator('.application-card').first().waitFor();assert.equal(await page.locator('.application-card').first().evaluate(el=>getComputedStyle(el).paddingTop),'22px');
 // User can enter after authorization; revocation removes only the copied application's access.
 const copiedCard=page.locator('.application-card').filter({hasText:copiedApp.draft.basic.name});
 await copiedCard.waitFor();await copiedCard.getByRole('button',{name:/^进入应用：/}).click();await page.waitForURL('**/chat/**');
 const copiedChat=page.locator('textarea');
 await copiedChat.fill('SO1002需求增加到350');
 await copiedChat.press('Enter');
 const copiedResult=page.locator('.message.assistant').filter({hasText:'276.6'});
 await copiedResult.waitFor();
 await copiedResult.getByRole('button',{name:'查看依据与来源',exact:true}).click();
 await page.getByRole('dialog',{name:'依据与来源'}).getByText('受权只读投影',{exact:true}).waitFor();
 await page.goto('http://127.0.0.1:14173/apps');await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-admin'));
 await page.goto('http://127.0.0.1:14173/governance/access?tab=grants');
 const grantedRow=page.getByRole('row').filter({hasText:copiedApp.draft.basic.name}).filter({hasText:'使用应用'});await grantedRow.waitFor();
 const revokeTrigger=grantedRow.getByRole('button',{name:'撤销',exact:true});await revokeTrigger.click();
 const revokeDialog=page.getByRole('dialog',{name:'撤销授权'});await revokeDialog.waitFor();
 const revokeClose=revokeDialog.getByRole('button',{name:'关闭撤销授权'});
 await revokeClose.waitFor();
 await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='关闭撤销授权');
 await revokeClose.press('Shift+Tab');
 const revokeCancel=revokeDialog.getByRole('button',{name:'取消',exact:true});
 assert.equal(await revokeCancel.evaluate(el=>el===document.activeElement),true);
 await revokeCancel.press('Tab');
 assert.equal(await revokeClose.evaluate(el=>el===document.activeElement),true);
 await revokeClose.press('Escape');await revokeDialog.waitFor({state:'hidden'});
 await page.waitForFunction(()=>document.activeElement?.textContent?.trim()==='撤销');
 assert.equal(await revokeTrigger.evaluate(el=>el===document.activeElement),true);
 await revokeTrigger.click();await revokeDialog.waitFor();
 const revokeResponse=page.waitForResponse(r=>r.request().method()==='DELETE'&&r.url().endsWith('/governance/grants/'+createdAccessGrant.grant_id));
 await revokeDialog.getByRole('button',{name:'确认撤销',exact:true}).click();const revoked=await revokeResponse;assert.equal(revoked.status(),200);assert.equal((await revoked.json()).success,true);
 await page.goto('http://127.0.0.1:14173/apps');await page.evaluate(()=>localStorage.setItem('cognara_demo_identity','demo-user'));
 await page.goto('http://127.0.0.1:14173/apps');await page.waitForLoadState('networkidle');
 assert.equal(await page.locator('.application-card').filter({hasText:copiedApp.draft.basic.name}).count(),0);
 assert.equal(await page.locator('.application-card').filter({hasText:publishedDraft.draft.basic.name}).count(),1);
 await lifecycleNavigationStress(browser,process.env.COGNARA_R03_LIFECYCLE_REPORT);
 // R18 spot-page regression (v1.04): expanded surfaces + optional screenshot baseline.
 const r18Spots=[
  {slug:'login-public',path:'/login',publicLogin:true},
  {slug:'build-apps-engineer',path:'/build/apps',identity:'demo-engineer'},
  {slug:'assets-engineer',path:'/assets',identity:'demo-engineer'},
  {slug:'ontology-directory',path:'/assets/ontology-models',identity:'demo-engineer',ontologyKind:'directory'},
  {slug:'ontology-directory-narrow',path:'/assets/ontology-models',viewport:[390,844],identity:'demo-engineer',ontologyKind:'directory'},
  {slug:'ontology-import',path:'/assets/ontology-models/import',identity:'demo-engineer',ontologyKind:'import'},
  {slug:'ontology-import-narrow',path:'/assets/ontology-models/import',viewport:[390,844],identity:'demo-engineer',ontologyKind:'import'},
  {slug:'ontology-version-structure',path:'/assets/ontology-models/supply/ontology/versions/1.1',identity:'demo-engineer',ontologyKind:'version',ontologyTab:'结构列表'},
  {slug:'ontology-version-structure-narrow',path:'/assets/ontology-models/supply/ontology/versions/1.1',viewport:[390,844],identity:'demo-engineer',ontologyKind:'version',ontologyTab:'结构列表'},
  {slug:'ontology-version-topology',path:'/assets/ontology-models/supply/ontology/versions/1.1',identity:'demo-engineer',ontologyKind:'version',ontologyTab:'三元组拓扑'},
  {slug:'ontology-version-topology-narrow',path:'/assets/ontology-models/supply/ontology/versions/1.1',viewport:[390,844],identity:'demo-engineer',ontologyKind:'version',ontologyTab:'三元组拓扑'},
  {slug:'ontology-version-validation',path:'/assets/ontology-models/supply/ontology/versions/1.1',identity:'demo-engineer',ontologyKind:'version',ontologyTab:'导入校验'},
  {slug:'ontology-version-validation-narrow',path:'/assets/ontology-models/supply/ontology/versions/1.1',viewport:[390,844],identity:'demo-engineer',ontologyKind:'version',ontologyTab:'导入校验'},
  {slug:'ontology-version-graph',path:'/assets/ontology-models/supply/ontology/versions/1.1',identity:'demo-engineer',ontologyKind:'version',ontologyTab:'全图概览'},
  {slug:'ontology-version-graph-narrow',path:'/assets/ontology-models/supply/ontology/versions/1.1',viewport:[390,844],identity:'demo-engineer',ontologyKind:'version',ontologyTab:'全图概览'},
  {slug:'ontology-version-comparison',path:'/assets/ontology-models/supply/ontology/versions/1.1?compare=1.0',identity:'demo-engineer',ontologyKind:'version',ontologyTab:'版本对比'},
  {slug:'ontology-version-comparison-narrow',path:'/assets/ontology-models/supply/ontology/versions/1.1?compare=1.0',viewport:[390,844],identity:'demo-engineer',ontologyKind:'version',ontologyTab:'版本对比'},
  {slug:'ontology-version-references',path:'/assets/ontology-models/supply/ontology/versions/1.1',identity:'demo-engineer',ontologyKind:'version',ontologyTab:'跨模型引用'},
  {slug:'ontology-version-references-narrow',path:'/assets/ontology-models/supply/ontology/versions/1.1',viewport:[390,844],identity:'demo-engineer',ontologyKind:'version',ontologyTab:'跨模型引用'},
  {slug:'settings-tenant',path:'/settings/tenant',identity:'demo-admin'},
  {slug:'settings-profile',path:'/settings/profile',identity:'demo-user'},
  {slug:'settings-general',path:'/settings/general',identity:'demo-user'},
  {slug:'governance-ops-settings',path:'/governance/operations?tab=settings',identity:'demo-admin'},
  {slug:'settings-models',path:'/settings/models',identity:'demo-admin'},
  {slug:'governance-access',path:'/governance/access?tab=grants',identity:'demo-admin'},
  {slug:'governance-access-users',path:'/governance/access?tab=users',identity:'demo-admin'},
  {slug:'governance-access-groups',path:'/governance/access?tab=groups',identity:'demo-admin'},
  {slug:'governance-access-clients',path:'/governance/access?tab=clients',identity:'demo-admin'},
  {slug:'governance-access-roles',path:'/governance/access?tab=roles',identity:'demo-admin'},
  {slug:'governance-audit',path:'/governance/audit',identity:'demo-admin'},
  {slug:'forbidden-user',path:'/governance/access',identity:'demo-user',forbidden:true},
  {slug:'apps-user',path:'/apps',identity:'demo-user'},
  {slug:'apps-narrow',path:'/apps',viewport:[390,844],identity:'demo-user'},
  {slug:'chat-user',path:'/apps',identity:'demo-user',chatEntry:true},
  {slug:'editor-channel',path:'/build/apps/channel-replenishment/edit',identity:'demo-engineer'},
  {slug:'publish-review',path:'/build/apps/channel-replenishment/edit',identity:'demo-engineer',publishReview:true},
  {slug:'app-detail-build',path:'/build/apps/channel-replenishment',identity:'demo-engineer'},
  {slug:'session-sidebar',path:'/apps',identity:'demo-user',sessionSidebar:true},
  {slug:'build-releases',path:'/build/apps/channel-replenishment?tab=releases',identity:'demo-engineer'},
  {slug:'governance-usage',path:'/governance/operations?tab=usage',identity:'demo-admin'},
  {slug:'governance-ops-exceptions',path:'/governance/operations?tab=exceptions',identity:'demo-admin'},
  {slug:'governance-ops-audit',path:'/governance/operations?tab=audit',identity:'demo-admin'},
  {slug:'governance-grants-narrow',path:'/governance/access?tab=grants',identity:'demo-admin',viewport:[390,844]},
  {slug:'governance-access-users-narrow',path:'/governance/access?tab=users',identity:'demo-admin',viewport:[390,844]},
  {slug:'governance-access-clients-narrow',path:'/governance/access?tab=clients',identity:'demo-admin',viewport:[390,844]},
  {slug:'governance-ops-exceptions-narrow',path:'/governance/operations?tab=exceptions',identity:'demo-admin',viewport:[390,844]},
  {slug:'services-engineer',path:'/services',identity:'demo-engineer'},
  {slug:'services-narrow',path:'/services',viewport:[390,844],identity:'demo-engineer'},
  {slug:'assets-narrow',path:'/assets',viewport:[390,844],identity:'demo-engineer'},
  {slug:'build-apps-narrow',path:'/build/apps',viewport:[390,844],identity:'demo-engineer'},
  {slug:'chat-user-narrow',path:'/apps',viewport:[390,844],identity:'demo-user',chatEntry:true},
  {slug:'settings-tenant-narrow',path:'/settings/tenant',identity:'demo-admin',viewport:[390,844]},
  {slug:'settings-profile-narrow',path:'/settings/profile',identity:'demo-user',viewport:[390,844]},
  {slug:'settings-general-narrow',path:'/settings/general',identity:'demo-user',viewport:[390,844]},
  {slug:'settings-models-narrow',path:'/settings/models',identity:'demo-admin',viewport:[390,844]},
  {slug:'login-public-narrow',path:'/login',publicLogin:true,viewport:[390,844]},
  {slug:'forbidden-user-narrow',path:'/governance/access',identity:'demo-user',forbidden:true,viewport:[390,844]},
  {slug:'editor-channel-narrow',path:'/build/apps/channel-replenishment/edit',viewport:[390,844],identity:'demo-engineer'},
  {slug:'publish-review-narrow',path:'/build/apps/channel-replenishment/edit',viewport:[390,844],identity:'demo-engineer',publishReview:true},
  {slug:'app-detail-build-narrow',path:'/build/apps/channel-replenishment',viewport:[390,844],identity:'demo-engineer'},
  {slug:'session-sidebar-narrow',path:'/apps',viewport:[390,844],identity:'demo-user',sessionSidebar:true},
  {slug:'build-releases-narrow',path:'/build/apps/channel-replenishment?tab=releases',viewport:[390,844],identity:'demo-engineer'},
  {slug:'governance-usage-narrow',path:'/governance/operations?tab=usage',identity:'demo-admin',viewport:[390,844]},
  {slug:'governance-audit-narrow',path:'/governance/audit',identity:'demo-admin',viewport:[390,844]},
  {slug:'governance-ops-settings-narrow',path:'/governance/operations?tab=settings',identity:'demo-admin',viewport:[390,844]},
  {slug:'governance-ops-audit-narrow',path:'/governance/operations?tab=audit',identity:'demo-admin',viewport:[390,844]},
 ];
 for(const spot of r18Spots)await assertR18Spot(page,spot);
 const r02StateResults=await applicationsFailureStates(page,'/apps',process.env.COGNARA_R02_STATE_CAPTURE);
 r02StateResults.push(...await applicationsFailureStates(page,'/build/apps',process.env.COGNARA_R02_STATE_CAPTURE,'demo-engineer','build-apps'));
 r02StateResults.push(...await catalogFailureStates(page,'/services',process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await catalogFailureStates(page,'/assets',process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await ontologyFailureStates(page,process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await governanceFailureStates(page,'/governance/access?tab=grants','grants','没有匹配记录',process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await governanceFailureStates(page,'/governance/access?tab=users','users','没有匹配记录',process.env.COGNARA_R02_STATE_CAPTURE,false));
 r02StateResults.push(...await governanceFailureStates(page,'/governance/access?tab=groups','groups','没有匹配记录',process.env.COGNARA_R02_STATE_CAPTURE,false));
 r02StateResults.push(...await governanceFailureStates(page,'/governance/access?tab=clients','clients','没有匹配记录',process.env.COGNARA_R02_STATE_CAPTURE,false));
 r02StateResults.push(...await governanceFailureStates(page,'/governance/access?tab=roles','roles','没有匹配记录',process.env.COGNARA_R02_STATE_CAPTURE,false));
 r02StateResults.push(...await statusFailureStates(page,'/governance/operations?tab=services',process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await governanceFailureStates(page,'/governance/operations?tab=settings','settings','没有匹配记录',process.env.COGNARA_R02_STATE_CAPTURE,false));
 r02StateResults.push(...await governanceFailureStates(page,'/governance/audit','audit','没有匹配记录',process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await governanceFailureStates(page,'/governance/operations?tab=exceptions','exceptions','当前没有已记录异常',process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await governanceFailureStates(page,'/governance/operations?tab=usage','usage','当前尚无用量事件',process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await editorFailureStates(page,process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await detailFailureStates(page,process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await settingsFailureStates(page,process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await settingsSectionFailureStates(page,'/settings/tenant','tenant','demo-admin','企业设置',process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await settingsSectionFailureStates(page,'/settings/profile','profile','demo-user','个人资料',process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await settingsSectionFailureStates(page,'/settings/public','public','demo-admin','公共配置',process.env.COGNARA_R02_STATE_CAPTURE));
 for(const [section,title] of [['model-catalog','模型目录'],['mcp','MCP工具'],['skills','技能管理'],['websearch','网页搜索'],['credentials','凭据管理'],['storage','对象存储'],['vectorstore','向量存储'],['queues','任务队列'],['system','系统设置'],['api-keys','API密钥']])
  r02StateResults.push(...await settingsSectionFailureStates(page,'/settings/'+section,section,'demo-admin',title,process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await permissionDenialStates(page,process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await chatFailureStates(page,process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await modelSettingsFailureStates(page,process.env.COGNARA_R02_STATE_CAPTURE));
 r02StateResults.push(...await releaseHistoryFailureStates(page,process.env.COGNARA_R02_STATE_CAPTURE));
 if(process.env.COGNARA_R02_STATE_REPORT)await writeFile(process.env.COGNARA_R02_STATE_REPORT,JSON.stringify({schema:'COGNARA_R02_STATE_MATRIX_V1',cases:r02StateResults},null,2)+'\n');
 const keyboardMatrix=[];
 for(const test of [
  {path:'/login',identity:null,steps:2},
  {path:'/apps',identity:'demo-user'},
  {path:'/build/apps',identity:'demo-engineer'},
  {path:'/build/apps/channel-replenishment/edit',identity:'demo-engineer'},
  {path:'/governance/access?tab=grants',identity:'demo-admin'},
  {path:'/settings/general',identity:'demo-user'},
  {path:'/governance/access',identity:'demo-user',steps:2},
 ])keyboardMatrix.push(await keyboardTraversal(page,test.path,test.identity,test.steps));
 if(process.env.COGNARA_R02_KEYBOARD_REPORT)await writeFile(process.env.COGNARA_R02_KEYBOARD_REPORT,JSON.stringify({schema:'COGNARA_R02_KEYBOARD_MATRIX_V1',routes:keyboardMatrix},null,2)+'\n');
 if(r18CaptureDir)await writeFile(join(r18CaptureDir,'manifest.json'),JSON.stringify({generated_at:new Date().toISOString(),spots:r18Manifest},null,2)+'\n');
 await Promise.all(diagnostics);assert.deepEqual(failures,[]);console.log('PASS Chromium: login, chat Enter/Shift+Enter, business result, 13 routes, R18 spot pages ('+r18Spots.map(s=>s.slug).join(', ')+'), 7-route keyboard focus matrix, 8 RadioGroup resize/drawer/SPA unmount cycles, literal public notice/reload, service input/output contract and raw definition, historical release restore/reload/live snapshot protection, checked publication diff/unchanged baseline/real publish, independent template selector/preview/versioned copy, reviewed user grant/entry/revocation isolation, real failure/audit trace/20 repeated SPA/detail transitions/exception lifecycle, saved density/timezone/reload/account isolation, no component/runtime errors');
} finally {await browser?.close();if(server)await new Promise(r=>server.httpServer.close(r));if(a4Server)await new Promise(r=>a4Server.close(r));if(wslBackend){const stop=spawn('wsl.exe',['-e','pkill','-f',backendData],{stdio:'ignore'});await new Promise(r=>stop.once('exit',r));}backend.kill('SIGTERM');await new Promise(r=>backend.exitCode!==null?r():backend.once('exit',r));if(wslBackend){const cleanup=spawn('wsl.exe',['-e','rm','-f',backendData],{stdio:'ignore'});await new Promise(r=>cleanup.once('exit',r));}await rm(temp,{recursive:true,force:true});}
