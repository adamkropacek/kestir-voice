"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const root = path.join(__dirname, "..", "extension");
const read = file => fs.readFileSync(path.join(root, file), "utf8");
const manifest = JSON.parse(read("manifest.json"));
const id = crypto.createHash("sha256").update(Buffer.from(manifest.key, "base64"))
  .digest("hex").slice(0, 32).replace(/./g, c => String.fromCharCode(97+parseInt(c,16)));
const base = "chrome-extension://" + id;
const origin = "https://meet.google.com";
const url = origin + "/abc-defg-hij";
const other = origin + "/xyz-qrst-uva";
const tab = {id:123, url:url + "?authuser=1", active:true};
const sender = {id, frameId:0, url:tab.url, origin, tab};
const popup = {id, origin:base, url:base+"/popup.html"};
const idle = {ok:true, mode:"ask", status:"idle", prompt:true, scheduled:false};
const live = {...idle, status:"recording", prompt:false, id:"voice-123"};
const json = x => JSON.parse(JSON.stringify(x));
const tick = () => new Promise(resolve => setImmediate(resolve));

function worker() {
  let listener;
  const calls = [], notify = [];
  const api = {
    runtime: {
      id, getURL:p => base+"/"+p,
      sendNativeMessage: async (name,msg) => {
        calls.push({name, msg:json(msg)});
        return idle;
      },
      onMessage:{addListener:fn => {listener = fn;}}
    },
    tabs:{
      query:async () => [tab], get:async () => tab,
      sendMessage:async (...args) => {notify.push(json(args));}
    }
  };
  const ctx=vm.createContext({chrome:api, clearTimeout, setTimeout});
  ctx.importScripts = name => vm.runInContext(read(name),ctx);
  vm.runInContext(read("background.js"),ctx);
  const send = (msg, from=sender) => new Promise(resolve => {
    assert.equal(listener(msg, from, out=>resolve(json(out))), true);
  });
  return {api, calls, notify, send, protocol:ctx.VoiceProtocol, ctx};
}

test("manifest limits access, local files resolve and public key is stable", () => {
  assert.equal(manifest.manifest_version,3);
  assert.deepEqual(manifest.permissions,["nativeMessaging"]);
  assert.deepEqual(manifest.host_permissions,[origin+"/*"]);
  assert.equal(id,"gfifmejcdmcmehlkkdceladpihflfecm");
  assert.equal(manifest.content_scripts[0].all_frames,false);
  for (const file of [...manifest.content_scripts[0].js,"background.js","popup.js"]) {
    new vm.Script(read(file));
    assert.doesNotMatch(read(file), /getDisplayMedia|getUserMedia|tabCapture|\.innerHTML|\.click\(/);
  }
  for(const file of ["popup.html","popup.css","icon.png","fonts/Geist-latin.woff2",
    "fonts/Geist-latin-ext.woff2","fonts/KestirLogo.woff2"]) assert.ok(read(file).length);
});

test("only canonical Google Meet rooms, no login or query data", () => {
  const {room}=worker().protocol;
  for (const suffix of ["","/","?authuser=1","/#tab","?x=1#x"]) assert.equal(room(url+suffix),url);
  for (const bad of [origin,origin+"/","http://meet.google.com/abc-defg-hij",
    origin+".example.com/abc-defg-hij", origin+"/lookup/abc-defg-hij",
    origin+"/../abc-defg-hij",url+"/preview",url+"3",url.toUpperCase(),
    "https://x@meet.google.com/abc-defg-hij",null,undefined,123]) assert.equal(room(bad),null);
});

test("message origin, frame, tab and payload are checked before native dispatch", async () => {
  const {send, calls, api}=worker();
  const join={url,action:"join",consent:true};
  for (const change of [{id:"other"},{origin:"null"},{url:other},{tab:{...tab,url:other}},
    {frameId:2},{documentLifecycle:"prerender"},{tab:null},{url:base+"/popup.html"}])
    assert.equal((await send(join,{...sender,...change})).ok,false);
  for (const bad of [null,{}, {action:"join",url}, {...join,consent:1}, {...join,tabId:123},
    {...join,url:tab.url},{...join,id:"a"}, {action:"status",url,consent:true},
    {action:"finish",url},{action:"discard",url,id:"../path"},{action:"echo",url}])
    assert.equal((await send(bad)).ok,false);
  for (const patch of [{id:2},{url:other},{active:false},{pendingUrl:other},{discarded:true}]) {
    api.tabs.get=async()=>({...tab,...patch});
    assert.equal((await send(join)).ok,false);
  }
  assert.equal(calls.length,0);
});

test("popup bound to current room, native call strips tabId, tab receives refresh", async () => {
  const {send,calls,notify}=worker();
  const join={url,action:"join",consent:true};
  assert.equal((await send({...join,tabId:1},popup)).ok,false);
  assert.equal((await send({...join,tabId:123},{...popup,url:base+"/popup.html?x=1"})).ok,false);
  assert.equal((await send({...join,tabId:123},popup)).ok,true);
  for (const msg of [{action:"status",url},{action:"skip",url},
    {action:"finish",url,id:live.id},{action:"discard",url,id:live.id}]) {
    assert.equal((await send(msg)).ok,true);
    assert.deepEqual(calls.at(-1),{name:"co.kestir.voice.local",msg});
  }
  assert.deepEqual(calls[0],{name:"co.kestir.voice.local",msg:join});
  assert.deepEqual(notify,[[123,{refresh:url},{frameId:0}]]);
});

test("host offline, timeout, malformed replies and recovery do not leak diagnostics", async () => {
  const {send,api,ctx}=worker();
  const status=()=>send({action:"status",url});
  api.runtime.sendNativeMessage=async()=>{throw Error("Native host not found");};
  assert.equal((await status()).error,"missing");
  api.runtime.sendNativeMessage=async()=>{throw Error("disconnected");};
  assert.equal((await status()).error,"offline");
  api.runtime.sendNativeMessage=async()=>({ok:false,error:"private"});
  assert.deepEqual(await status(),{ok:false,error:"host"});
  api.runtime.sendNativeMessage=async()=>({...live,id:undefined});
  assert.equal((await status()).error,"incompatible");
  api.runtime.sendNativeMessage=async()=>({...live,private:"abc"});
  assert.deepEqual(await status(),live);
  ctx.setTimeout=fn=>setTimeout(fn,1);
  api.runtime.sendNativeMessage=()=>new Promise(()=>{});
  assert.equal((await status()).error,"timeout");
  api.runtime.sendNativeMessage=async()=>idle;
  assert.deepEqual(await status(),idle);
});

// Isolated DOM stub. No browser, network, real host or media devices.
function view({href=url, isPopup=false, respond=()=>idle}={}) {
  const events={}, calls=[], timers=new Map();
  class Node {
    constructor(tag) { this.tag=tag;this.children=[];this.handlers={};this.label=""; }
    attachShadow({mode}) {assert.equal(mode,"closed");this.shadow=new Node("shadow");this.shadow.parentNode=this;return this.shadow;}
    set textContent(value){this.label=value;}
    get textContent(){return [this.label,...this.children.map(n=>n.textContent)].join("");}
    get isConnected(){return this.tag==="html" || !!this.parentNode?.isConnected;}
    get childElementCount(){return this.children.length;}
    append(...nodes){for(const node of nodes){node.parentNode=this;this.children.push(node);}}
    removeChild(node){this.children=this.children.filter(child=>child!==node);node.parentNode=null;}
    replaceChildren(){for(const child of [...this.children])this.removeChild(child);}
    querySelectorAll(query){return this.children.flatMap(n=>[...(query.split(",").includes(n.tag)?[n]:[]),...n.querySelectorAll(query)]);}
    setAttribute(k,v){this[k]=v;}
    removeAttribute(k){this[k]=undefined;}
    addEventListener(name,fn){this.handlers[name]=fn;}
  }
  const doc = {documentElement:new Node("html"),body:new Node("body"),createElement:tag=>new Node(tag),
    addEventListener:(name,fn)=>{events[name]=fn;}};
  doc.documentElement.append(doc.body);
  const win = {addEventListener:doc.addEventListener};
  win.top=win;
  const chrome = {runtime:{
    id, getURL:p=>base+"/"+p, onMessage:{addListener:fn=>{events.message=fn;}},
    sendMessage:async msg=>{calls.push(json(msg));return respond(msg);}
  }, tabs:{query:async()=>[{...tab,url:href}]}};
  const ctx=vm.createContext({
    document:doc,window:win,location:{href},chrome, CSSStyleSheet:class{replaceSync(){}},
    setInterval:fn=>{events.route=fn;},clearInterval(){},
    setTimeout:fn=>{timers.set(fn,fn);return fn;},clearTimeout:fn=>timers.clear()
  });
  for (const script of ["protocol.js","panel.js",isPopup?"popup.js":"content.js"])
    vm.runInContext(read(script),ctx);
  const root=()=> (isPopup?doc.body:doc.documentElement).children.find(n=>n.shadow)?.shadow;
  function press(label, trusted=true){
    const node=root()?.querySelectorAll("button").find(n=>n.textContent===label);
    assert.ok(node,label);
    node.handlers.click({isTrusted:trusted});
  }
  return {root,ctx,calls,events,doc,press, timers, text:()=>root()?.textContent||""};
}

test("SPA routing and explicit decline survive reload through native state", async()=>{
  let declined=false;
  const respond=msg=>{
    if(msg.action==="skip") declined=true;
    return {...idle,prompt:!declined};
  };
  const page=view({href:origin,respond});
  await tick();
  assert.equal(page.calls.length,0);
  page.ctx.location.href=url+"?authuser=1";
  page.events.route();
  await tick();
  assert.match(page.text(),/všichni souhlasí s nahráváním obrazu a zvuku/);
  page.press("Připojit agenta",false);
  assert.deepEqual(page.calls,[{action:"status",url}]);
  page.press("Tentokrát ne");
  await tick();
  assert.equal(page.text(),"");
  const reload=view({respond});
  await tick();
  assert.equal(reload.text(),"");
  assert.deepEqual(page.calls.at(-1),{action:"skip",url});
  page.ctx.location.href=origin;
  page.events.route();
  assert.equal(page.text(),"");
});

test("scheduled and disabled modes do not auto-join, popup offers manual actions", async()=>{
  for (const mode of ["all","selected","never"]) {
    const respond=msg=>msg.action==="join"?live:{...idle,mode,prompt:false,scheduled:mode!=="never"};
    const page=view({respond}), popup=view({respond,isPopup:true});
    await tick();
    assert.equal(page.text(),"");
    assert.deepEqual(page.calls,[{action:"status",url}]);
    assert.match(popup.text(),/Připojit agenta/);
    assert.equal(popup.root().querySelectorAll("a").length,0);
    popup.press("Připojit agenta");
    await tick();
    assert.deepEqual(popup.calls.at(-1),{action:"join",url,consent:true,tabId:123});
    assert.match(popup.text(),/Agent nahrává/);
  }
  const elsewhere=view({isPopup:true,href:"https://example.com"});
  await tick();
  assert.equal(elsewhere.calls.length,0);
  assert.match(elsewhere.text(),/Otevřete schůzku/);
});

test("one join per user gesture, stop outruns stale status, discard carries the active id", async()=>{
  for (const [label,action] of [["Ukončit a uložit","finish"],["Zastavit bez uložení","discard"]]) {
    let count=0, release;
    const page=view({respond:msg=>{
      if(msg.action==="status")return ++count===1?idle:new Promise(resolve=>{release=resolve;});
      if(msg.action==="join")return live;
      return {...live,status:action==="finish"?"ready":"discarded"};
    }});
    await tick();
    page.press("Připojit agenta"); page.press("Připojit agenta");
    await tick();
    assert.equal(page.calls.filter(m=>m.action==="join").length,1);
    page.events.pageshow();
    page.press(label);
    await tick();
    assert.deepEqual(page.calls.at(-1),{action,url,id:live.id});
    release(live);
    await tick();
    assert.doesNotMatch(page.text(),/Agent nahrává/);
    assert.match(page.text(),action==="finish"?/připravený/:/neuložil/);
  }
});

test("offline diagnostics recover on explicit check without joining", async()=>{
  const {send,api}=worker();
  api.runtime.sendNativeMessage=async()=>({ok:false,error:"offline"});
  const popupView=view({isPopup:true,respond:msg=>send(msg,popup)});
  await tick();
  assert.match(popupView.text(),/počítači neodpovídá/);
  api.runtime.sendNativeMessage=async()=>idle;
  popupView.press("Zkontrolovat stav");
  await tick();
  assert.match(popupView.text(),/Připojit agenta/);
  assert.deepEqual(popupView.calls.map(x=>x.action),["status","status"]);
});

test("late replies cannot show the previous room or let a stale control start recording", async()=>{
  let release;
  const page=view({respond:msg=>msg.url===url?new Promise(r=>{release=r;}):idle});
  page.ctx.location.href=other;
  page.events.route();
  await tick();
  release(live);
  await tick();
  assert.match(page.text(),/xyz-qrst-uva/);
  assert.doesNotMatch(page.text(),/Agent nahrává/);
  page.ctx.location.href=url;
  page.press("Připojit agenta");
  assert.deepEqual(page.calls.map(m=>m.action),["status","status"]);
});

test("an active guest can be collapsed, expanded and cancelled", async()=>{
  const page=view({respond:msg=>({...live,status:msg.action==="discard"?"discarded":"joining"})});
  await tick();
  page.press("-");
  assert.doesNotMatch(page.text(),/Zrušit připojení/);
  page.press("Agent čeká na vstup");
  page.press("Zrušit připojení");
  await tick();
  assert.deepEqual(page.calls.at(-1),{action:"discard",url,id:live.id});
  assert.match(page.text(),/neuložil/);
});
