import {spawn} from 'node:child_process';
import {mkdtemp,readFile,rm,mkdir,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {resolve,join,extname} from 'node:path';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
const chrome=process.argv[2], out=process.argv[3]==='--screenshots'&&process.argv[4];if(!chrome)throw Error('Pass a Chromium browser executable');
const profile=await mkdtemp(join(tmpdir(),'skydesk-demo-')),files=new Set(['demo.html','demo.css','demo-showcase.html','demo.js',...['hero.svg','mark.svg','system.svg','scene-preview.gif','oled-gallery.png','track-preview.wav'].map(x=>'media/'+x)]);
const server=createServer(async(req,res)=>{let n=req.url.slice(1)||'demo.html';if(!files.has(n)){res.writeHead(404).end();return}try{res.setHeader('Content-Type',({'.css':'text/css','.js':'text/javascript','.svg':'image/svg+xml','.gif':'image/gif','.png':'image/png','.wav':'audio/wav'})[extname(n)]||'text/html; charset=utf-8');res.end(await readFile(resolve('docs',n)))}catch{res.writeHead(404).end()}});
await new Promise(ok=>server.listen(0,'127.0.0.1',ok));const origin='http://127.0.0.1:'+server.address().port;
const child=spawn(chrome,['--headless','--disable-gpu','--disable-background-networking','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank']);
let ws;const sleep=ms=>new Promise(r=>setTimeout(r,ms));
try{
const port=await new Promise((ok,fail)=>{let t=setTimeout(()=>fail(Error('Browser startup timeout')),15000);child.stderr.on('data',d=>{let m=String(d).match(/ws:\/\/127\.0\.0\.1:(\d+)\//);if(m){clearTimeout(t);ok(m[1])}});child.on('error',fail)});
const tabs=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise((ok,fail)=>{ws.onopen=ok;ws.onerror=fail});
let seq=0;const pending=new Map();ws.onmessage=e=>{const d=JSON.parse(e.data),p=pending.get(d.id);if(p){pending.delete(d.id);d.error?p[1](Error(d.error.message)):p[0](d.result)}};
const cmd=(method,params={})=>new Promise((ok,fail)=>{const id=++seq;pending.set(id,[ok,fail]);ws.send(JSON.stringify({id,method,params}))});
const ev=async expression=>{let r=await cmd('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
const until=async expression=>{for(let i=0;i<100;i++){if(await ev(expression))return;await sleep(60)}throw Error('Timeout: '+expression)};
const press=async k=>{await cmd('Input.dispatchKeyEvent',{type:'keyDown',key:k});await cmd('Input.dispatchKeyEvent',{type:'keyUp',key:k})};
const capture=async name=>{if(out){await mkdir(out,{recursive:true});let p=await cmd('Page.captureScreenshot',{format:'png'});await writeFile(join(out,name+'.png'),Buffer.from(p.data,'base64'))}};
await cmd('Page.navigate',{url:origin+'/demo.html'});await until("document.querySelectorAll('#keypad button').length===16 && [...document.images].every(i=>i.complete&&i.naturalWidth)");
for(const width of [1100,390,320]){await cmd('Emulation.setDeviceMetricsOverride',{width,height:width>600?920:890,deviceScaleFactor:1,mobile:width<600});assert.ok(await ev('document.documentElement.scrollWidth<=innerWidth'));await capture('demo-'+width)}
await press('5');assert.equal(await ev('screenValue.textContent'),'25:00');await press('2');assert.equal(await ev('screenValue.textContent'),'26:00');await press('#');await ev("document.querySelector('[data-page=room]').click()");await sleep(1150);await ev("document.querySelector('[data-page=focus]').click()");assert.notEqual(await ev('screenValue.textContent'),'26:00');assert.equal(await ev('screenDetail.textContent'),'RUNNING');await press('#');assert.equal(await ev('screenDetail.textContent'),'PAUSED');
await press('*');await press('2');await ev("document.getElementById('network').click()");assert.equal(await ev('screenValue.textContent'),'-- °C');await press('4');assert.equal(await ev('screenTitle.textContent'),'INDOOR');await ev("document.getElementById('network').click()");await press('B');assert.equal(await ev("document.querySelectorAll('.lit').length"),0);
await press('*');await press('6');for(const k of '#2359#')await press(k);assert.equal(await ev('screenValue.textContent'),'23:59');
await press('*');await press('8');await press('3');assert.equal(await ev('screenValue.textContent'),'COAST');await press('#');assert.equal(await ev('screenDetail.textContent'),'PAUSED');
await press('*');await press('A');await ev("document.querySelector('audio').load()");await until("document.querySelector('audio').duration>0");assert.ok(Math.abs(await ev("document.querySelector('audio').duration")-14617/4000)<.005);
assert.ok(await ev("performance.getEntriesByType('resource').every(e=>e.name.startsWith(location.origin+'/'))"));
await cmd('Page.navigate',{url:origin+'/demo-showcase.html'});await until("location.pathname.endsWith('showcase.html') && document.readyState==='complete' && document.images.length===4 && [...document.images].every(i=>i.naturalWidth>0)");assert.ok(await ev('document.documentElement.scrollWidth<=innerWidth'));await capture('showcase-320');
console.log('PASS Chromium: 1100/390/320 px; local assets, keyboard, focus continuity, offline, ring, alarm editing, travel, soundtrack and product tour.');
}finally{ws?.close();child.kill();server.closeAllConnections();server.close();try{await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:150})}catch{}}
