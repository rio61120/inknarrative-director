// Local installation test only: synthetic test texture, no Rio art, TTS or episode rendering.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createRequire} from 'node:module';
import {mkdtempSync,mkdirSync,readFileSync,writeFileSync,rmSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,resolve,extname} from 'node:path';
import {fileURLToPath} from 'node:url';
import http from 'node:http';
const root=dirname(fileURLToPath(import.meta.url)),project=resolve(root,'../..');
const work=mkdtempSync(join(tmpdir(),'rio-rigc-check-'));
let browser,server;
function command(args){
 const r=spawnSync(process.execPath,[join(root,'rigc.mjs'),...args],{cwd:work,encoding:'utf8',env:{...process.env}});
 assert.equal(r.status,0,(r.stdout+'\n'+r.stderr).slice(-6000));return r.stdout;
}
try{
 const config=JSON.parse(readFileSync(join(root,'package.json')));
 const lock=JSON.parse(readFileSync(join(root,'package-lock.json')));
 for(const name of ['@rig-c/core','@rig-c/play','bun'])assert.equal(config.dependencies[name],lock.packages['node_modules/'+name].version);
 assert(!Object.keys(lock.packages).some(k=>k.includes('@esotericsoftware/')),'Unexpected official Spine runtime');
 mkdirSync(join(work,'images'));
 const require=createRequire(join(project,'engine/package.json'));
 const sharp=require('sharp');
 const pixels=Buffer.alloc(16*64*4);
 for(let y=2;y<62;y++)for(let x=2;x<14;x++){const i=(y*16+x)*4;pixels[i]=240;pixels[i+1]=180;pixels[i+2]=50;pixels[i+3]=255;}
 await sharp(pixels,{raw:{width:16,height:64,channels:4}}).png().toFile(join(work,'images/box.png'));
 const rig={spec:'rigc-rig/1',name:'local-check',images:'images',skeleton:{width:400,height:300},bones:[{name:'root'},{name:'box',parent:'root',x:0,y:100}],slots:[{name:'box',bone:'box',attachment:'box'}],skins:{default:{box:{box:{image:'box.png'}}}}};
 const motion={spec:'rigc-motion/1',archetype:'local-check',cut:'local-check',easings:{smooth:[.25,0,.75,1]},animations:{bob:{duration:1,loop:true,tracks:[{bone:'box',property:'translate',keys:[{t:0,v:[0,0],ease:'smooth'},{t:.5,v:[0,40],ease:'smooth'},{t:1,v:[0,0]}]}]}}};
 writeFileSync(join(work,'rig.json'),JSON.stringify(rig));writeFileSync(join(work,'motion.json'),JSON.stringify(motion));
 command(['build','--rig',join(work,'rig.json'),'--motion',join(work,'motion.json'),'--images',join(work,'images'),'--out',join(work,'built'),'--profile','rig-play']);
 assert(existsSync(join(work,'built/skeleton.model.json')));
 // This published core-only entry refuses standalone validate; build already runs its core gate.
 command(['explain','--rig',join(work,'rig.json'),'--motion',join(work,'motion.json'),'--out',join(work,'built')]);
 const page=`<!doctype html><div id="root" style="position:absolute;left:200px;top:250px"></div><script type="module">import{loadModel,RigPlayer}from'/player.js';try{const a=await loadModel({modelUrl:'/built/skeleton.model.json'});const p=new RigPlayer(document.querySelector('#root'),a);p.play('bob');window.test={a,p};window.ready=true;}catch(e){window.failure=e.stack;}</script>`;
 server=http.createServer((req,res)=>{
  const pathname=new URL(req.url,'http://local').pathname;
  if(pathname==='/'){res.setHeader('Content-Type','text/html');res.end(page);return;}
  const library=pathname==='/player.js'||/^\/_[a-zA-Z0-9_-]+\.js$/.test(pathname);
  const f=library?join(root,'node_modules/@rig-c/play/dist',pathname==='/player.js'?'index.js':pathname.slice(1)):resolve(work,'.'+decodeURIComponent(pathname));
  if(!library&&!f.startsWith(work+'/')){res.writeHead(403).end();return;}
  if(!existsSync(f)){res.writeHead(404).end();return;}
  res.setHeader('Content-Type',({'.js':'text/javascript','.json':'application/json','.png':'image/png'})[extname(f)]||'application/octet-stream');res.end(readFileSync(f));
 });
 await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
 const puppeteer=require('puppeteer-core');
 browser=await puppeteer.launch({executablePath:process.env.CHROME_PATH||process.env.HYPERFRAMES_BROWSER_PATH||['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser'].find(existsSync),headless:true});
 const tab=await browser.newPage(),requests=[];
 tab.on('pageerror',error=>console.error('Browser:',error.message));
 tab.on('request',req=>requests.push(req.url()));
 await tab.goto('http://127.0.0.1:'+server.address().port);
 await tab.waitForFunction(()=>window.ready||window.failure,{timeout:20000});
 const evidence=await tab.evaluate(()=>{
  if(window.failure)throw new Error(window.failure);
  const {p,a}=window.test;
  const transforms=()=>Array.from(document.querySelectorAll('#root *')).map(x=>x.style.transform);
  p.seek(0);p.draw();const first=transforms();p.seek(.5);p.draw();const middle=transforms();p.seek(0);p.draw();const repeat=transforms();
  p.dispose();a.dispose();return{first,middle,repeat,html:document.querySelector('#root').outerHTML};
 });
 await tab.reload();await tab.waitForFunction(()=>window.ready||window.failure,{timeout:20000});
 await tab.evaluate(async()=>{if(window.failure)throw new Error(window.failure);window.test.p.seek(0);window.test.p.draw();await Promise.all(Array.from(document.querySelectorAll('#root img')).map(im=>im.decode()));});
 const firstPixels=await tab.screenshot();
 await tab.evaluate(()=>{window.test.p.seek(.5);window.test.p.draw();});
 const middlePixels=await tab.screenshot();assert(!firstPixels.equals(middlePixels),'Animation did not change rendered browser pixels');
 await tab.evaluate(()=>{window.test.p.dispose();window.test.a.dispose();});
 assert(evidence.first.length>0);assert.notDeepEqual(evidence.first,evidence.middle,'Player did not animate');assert.deepEqual(evidence.first,evidence.repeat,'Seek is not deterministic');
 assert(requests.every(url=>url.startsWith('http://127.0.0.1:')||url.startsWith('blob:')||url.startsWith('data:')),'Unexpected network call during playback');
 for(const name of ['rigc','rigc-rigging','rigc-motion','rigc-face','rigc-ingest','rig-play'])assert(existsSync(join(project,'.agents/skills',name,'SKILL.md')));
 console.log(JSON.stringify({status:'PASS',versions:config.dependencies,build:'PASS',build_core_gate:'PASS',official_roundtrip_validate:'NOT_AVAILABLE_WITHOUT_SPINE_RUNTIME',browser_player:'PASS',rendered_pixels_change:'PASS',deterministic_seek:'PASS',external_playback_requests:0,official_spine_runtime_installed:false,rio_rig_created:false},null,2));
}finally{
 if(browser)await browser.close();if(server)await new Promise(ok=>server.close(ok));rmSync(work,{recursive:true,force:true});
}
