// Pixel-based independent layers; exact scene-clock GSAP seeks, no Three.js dependency.
const scene = await (await fetch('/scene.json')).json();
const root=document.getElementById('stage');
const nodes=new Map(), originals=new Map(), rigs=[];
let rigPlay;
// A rig layer plays a rigc skeleton (skeleton.model.json) through the independent @rig-c/play player, driven by the scene clock.
// layer.rig is a package folder holding build/ and images/; layer.rig_tracks switch animations at scene times.
async function mountRig(layer,node){
  rigPlay??=await import('/rigplay/index.js');
  const modelUrl='/pkg/'+layer.rig.replace(/\/$/,'')+'/build/skeleton.model.json';
  const model=await (await fetch(modelUrl)).json();
  const assets=await rigPlay.loadModel({modelUrl});
  const scale=layer.width/(layer.rig_canvas?.[0]??1024),origin=layer.rig_origin??[.5,1];
  const holder=document.createElement('div');
  Object.assign(holder.style,{position:'absolute',left:origin[0]*layer.width+'px',top:origin[1]*layer.height+'px',transform:`scale(${scale})`,transformOrigin:'0 0'});
  node.append(holder);
  const player=new rigPlay.RigPlayer(holder,assets);player.pause();
  rigs.push({layer,holder,player,assets,durations:new Map(model.animations.map(a=>[a.name,a.duration])),current:null});
}
async function seekRigs(t){
  for(const r of rigs){
    let entry=r.layer.rig_tracks[0];for(const k of r.layer.rig_tracks)if(k.at<=t)entry=k;
    const loop=entry.loop??true;
    let name=entry.animation;
    // Lip-sync: same body motion with the mouth held on the shape the voice calls for at this scene time.
    if(r.layer.rig_mouth&&entry.mouth!==false){
      let state='closed';for(const m of r.layer.rig_mouth)if(m.at<=t)state=m.state;
      if(r.durations.has(`${entry.animation}__${state}`))name=`${entry.animation}__${state}`;
    }
    const duration=r.durations.get(name);
    let local=Math.max(0,t-entry.at)*(entry.speed??1)+(entry.offset??0);
    local=loop?(duration>0?local%duration:0):Math.min(local,duration);
    if(r.current!==name){r.player.play(name,{loop,mix:0});r.player.pause();r.current=name;}
    r.player.seek(local);r.player.draw();
    await Promise.all(Array.from(r.holder.querySelectorAll('img')).map(im=>im.decode().catch(()=>{})));
  }
}
async function picture(src) { const im=new Image(); im.src='/pkg/'+src;await im.decode();return im; }
for(const [index,layer] of scene.layers.entries()) {
  const node=document.createElement('div');node.className='layer';node.dataset.layer=layer.id;
  Object.assign(node.style,{left:(layer.x??0)+'px',top:(layer.y??0)+'px',width:layer.width+'px',height:layer.height+'px',zIndex:String(layer.z??index),transformOrigin:(layer.origin??[.5,.5]).map(n=>n*100+'%').join(' ')});
  if(layer.clip)node.style.clipPath='polygon('+layer.clip.map(p=>(p[0]*100)+'% '+(p[1]*100)+'%').join(',')+')';
  const images=new Map();
  if(layer.kind==='rig')await mountRig(layer,node);
  if(layer.src){const img=await picture(layer.src);img.style.objectFit=layer.fit??'fill';node.append(img);images.set('base',img);}
  for(const [pose,src] of Object.entries(layer.poses??{})){const img=await picture(src);img.style.opacity='0';node.append(img);images.set(pose,img);}
  (layer.parent?nodes.get(layer.parent):root).append(node);nodes.set(layer.id,node); originals.set(layer.id,{layer,node,images});
  gsap.set(node,{x:0,y:0,rotation:layer.rotation??0,scaleX:1,scaleY:1,opacity:layer.opacity??1});
}
const tl=gsap.timeline({paused:true});
for(const action of scene.actions??[]) {
  const {node,images}=originals.get(action.target);
  const repeat=action.repeat??0,duration=action.duration/(repeat+1);
  if(action.pose){
    const visible=images.get(action.pose);
    for(const im of images.values())tl.to(im,{opacity:im===visible?1:0,duration:action.duration,ease:'sine.inOut'},action.at??0);
  }else{
    const vars={...action.to,duration,ease:action.ease??'sine.inOut',repeat,yoyo:action.yoyo??false,immediateRender:false};
    if(action.from)tl.fromTo(node,action.from,vars,action.at??0);else tl.to(node,vars,action.at??0);
  }
}
// Include holds in the clock without requiring filler motion.
tl.to({}, {duration:scene.duration},0);
function anchor(layer,point) {
  let node=nodes.get(layer),matrix=new DOMMatrix();
  while(node&&node!==root){
    const s=getComputedStyle(node),origin=s.transformOrigin.split(' ').map(parseFloat),t=s.transform==='none'?new DOMMatrix():new DOMMatrix(s.transform);
    const local=new DOMMatrix().translate(parseFloat(s.left)||0,parseFloat(s.top)||0).translate(origin[0],origin[1]).multiply(t).translate(-origin[0],-origin[1]);
    matrix=local.multiply(matrix);node=node.parentElement;
  }
  return new DOMPoint(point[0],point[1]).matrixTransform(matrix);
}
async function seek(t){
  if(!Number.isFinite(t))throw new Error('Invalid seek');
  tl.totalTime(Math.max(0,Math.min(t,scene.duration)),false);
  await seekRigs(t);
  // HyperFrames can pause frame scheduling while awaiting readiness; GSAP writes styles synchronously.
  root.getBoundingClientRect();
  const contacts=[];
  for(const c of scene.contacts??[]){
    if(Math.abs(t-c.at)<=1/60){const a=anchor(c.from.layer,c.from.point),b=anchor(c.to.layer,c.to.point);const distance=Math.hypot(a.x-b.x,a.y-b.y);contacts.push({at:t,distance});if(distance>(c.tolerance??14))throw new Error(`Contact gap ${distance.toFixed(1)}px at ${t}: ${c.from.layer} -> ${c.to.layer}`);}
  }
  return {time:t,contacts};
}
window.__seek=seek;
window.addEventListener('message',async event=>{
  if(event.source!==window.parent||event.data?.type!=='cvp:seek'||!event.ports[0])return;
  try{event.ports[0].postMessage(await seek(Number(event.data.time)));}catch(e){event.ports[0].postMessage({error:e.message});}
});
await seek(0);
window.parent.postMessage({type:'cvp:ready'},'*');
