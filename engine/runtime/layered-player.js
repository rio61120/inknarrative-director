// Pixel-based independent layers; exact scene-clock GSAP seeks, no Three.js dependency.
const scene = await (await fetch('/scene.json')).json();
const root=document.getElementById('stage');
const nodes=new Map(), originals=new Map();
async function picture(src) { const im=new Image(); im.src='/pkg/'+src;await im.decode();return im; }
for(const [index,layer] of scene.layers.entries()) {
  const node=document.createElement('div');node.className='layer';node.dataset.layer=layer.id;
  Object.assign(node.style,{left:(layer.x??0)+'px',top:(layer.y??0)+'px',width:layer.width+'px',height:layer.height+'px',zIndex:String(layer.z??index),transformOrigin:(layer.origin??[.5,.5]).map(n=>n*100+'%').join(' ')});
  if(layer.clip)node.style.clipPath='polygon('+layer.clip.map(p=>(p[0]*100)+'% '+(p[1]*100)+'%').join(',')+')';
  const images=new Map();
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
