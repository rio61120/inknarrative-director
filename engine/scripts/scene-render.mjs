// Actual HyperFrames capture of a DOM/GSAP layered scene, then silent SDR H.264 encoding.
import http from 'node:http';
import {spawn,spawnSync} from 'node:child_process';
import {readFileSync,writeFileSync,existsSync,mkdirSync,createReadStream,rmSync} from 'node:fs';
import {resolve,join,dirname,extname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {tmpdir} from 'node:os';
import {exportMedia} from './scene-media.mjs';
const skill=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const args=process.argv.slice(2),arg=name=>args[args.indexOf('--'+name)+1];
const pkg=resolve(arg('pkg')),sceneFile=resolve(arg('scene')),out=resolve(arg('out'));
const scene=JSON.parse(readFileSync(sceneFile,'utf8'));
const scratch=join(tmpdir(),'cvp-layered-'+process.pid);mkdirSync(scratch,{recursive:true});mkdirSync(out,{recursive:true});
const run=async(command,argv,env={})=>new Promise((ok,bad)=>{const p=spawn(command,argv,{cwd:scratch,env:{...process.env,...env},stdio:['ignore','pipe','pipe']});let log='';for(const s of [p.stdout,p.stderr])s.on('data',d=>log=(log+d).slice(-10000));p.once('error',bad);p.once('close',code=>code===0?ok(log):bad(new Error(log||`${command} exit ${code}`)));});
async function capture(){
const discovery=spawnSync('python3',['-B','-c',"import json,sys;sys.path.insert(0,sys.argv[1]);from engine.context import select_renderer;print(json.dumps(select_renderer(sys.argv[2],'hyperframes')))",join(skill,'scripts'),process.cwd()],{encoding:'utf8'});
if(discovery.status)throw new Error(discovery.stderr);
const renderer=JSON.parse(discovery.stdout);if(!renderer.supported)throw new Error(renderer.error);
const browser=process.env.HYPERFRAMES_BROWSER_PATH||process.env.CHROME_PATH||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';if(!existsSync(browser))throw new Error('Installed Chrome is required');
const roots={runtime:join(skill,'runtime'),node_modules:join(skill,'node_modules'),rigplay:join(skill,'..','tools/rig-animation/node_modules/@rig-c/play/dist'),pkg};
const server=http.createServer((req,res)=>{
  try{
    const pathname=decodeURIComponent(new URL(req.url,'http://local').pathname);
    if(pathname==='/scene.json'){res.setHeader('Content-Type','application/json');res.end(JSON.stringify(scene));return;}
    const [,top,...rest]=pathname.split('/'),base=roots[top],path=base&&resolve(base,rest.join('/'));
    if(!base||!(path===base||path.startsWith(base+'/'))||!existsSync(path)){res.writeHead(404);res.end();return;}
    const mime={'.js':'text/javascript','.html':'text/html','.json':'application/json','.svg':'image/svg+xml','.png':'image/png','.webp':'image/webp','.jpg':'image/jpeg'};
    res.setHeader('Content-Type',mime[extname(path)]||'application/octet-stream');createReadStream(path).on('error',()=>res.destroy()).pipe(res);
  }catch(e){res.writeHead(400);res.end(e.message);}
});
await new Promise((ok,bad)=>{server.once('error',bad);server.listen(0,'127.0.0.1',ok);});
const origin='http://127.0.0.1:'+server.address().port;

try{
 writeFileSync(join(scratch,'gsap.min.js'),readFileSync(join(skill,'node_modules/gsap/dist/gsap.min.js')));
 const html=`<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;overflow:hidden}iframe{border:0;width:1080px;height:1920px}#root{width:1080px;height:1920px}</style><script src="./gsap.min.js"></script></head><body><div id="root" data-composition-id="cvp" data-duration="${scene.duration}" data-width="1080" data-height="1920" data-fps="30"><iframe id="cvp-scene" class="clip" data-start="0" data-duration="${scene.duration}" data-track-index="0" data-track-kind="graphics" data-src="${origin}/runtime/layered-player.html"></iframe></div><script>${readFileSync(join(skill,'runtime/hyperframes/bridge.js'),'utf8')}</script></body></html>`;
 writeFileSync(join(scratch,'index.html'),html);
 const raw=join(scratch,'capture.mp4');
 await run(process.execPath,[join(renderer.hyperframes.path,'bin/hyperframes.mjs'),'render',scratch,'--output',raw,'--fps','30','--workers','1','--quality','delivery','--frames-cache-dir','off','--no-best-effort'],{HYPERFRAMES_BROWSER_PATH:browser,HYPERFRAMES_NO_TELEMETRY:'1',HYPERFRAMES_NO_UPDATE_CHECK:'1'});
 return {input:raw,renderer:{name:'hyperframes',version:renderer.hyperframes.version}};
}finally{server.close();}
}
try{
 let source;
 if(scene.clip){const input=resolve(pkg,scene.clip);if(!input.startsWith(pkg+'/'))throw new Error('Unsafe clip path');source={input,renderer:{name:'ffmpeg'}};}
 else source=await capture();
 const report=await exportMedia(source.input,scene,out,run,source.renderer);console.log(JSON.stringify(report));
}finally{rmSync(scratch,{recursive:true,force:true});}
