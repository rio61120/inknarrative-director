// Shared output contract for captured compositions and existing scene clips.
import {spawnSync} from 'node:child_process';
import {copyFileSync,renameSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
export function probe(file){
 const p=spawnSync('ffprobe',['-v','error','-count_frames','-show_streams','-show_format','-of','json',file],{encoding:'utf8'});
 if(p.status)throw new Error(p.stderr);return JSON.parse(p.stdout);
}
export function checks(data,duration){
 const v=data.streams.find(s=>s.codec_type==='video');if(!v)throw new Error('Video stream missing');
 const rate=n=>{const [a,b]=n.split('/').map(Number);return a/b;};
 return {resolution:v.width===1080&&v.height===1920,fps:rate(v.avg_frame_rate)===30&&rate(v.r_frame_rate)===30,duration:Math.abs(Number(v.duration)-duration)<.02,frame_count:Number(v.nb_read_frames)===Math.round(duration*30),codec:v.codec_name==='h264',bitrate:Number(v.bit_rate)>=1e7&&Number(v.bit_rate)<=2e7,pix_fmt:v.pix_fmt==='yuv420p',sdr:['color_space','color_primaries','color_transfer'].every(k=>v[k]==='bt709')&&v.color_range==='tv',no_audio:!data.streams.some(s=>s.codec_type==='audio')};
}
export async function exportMedia(input,scene,out,run,renderer){
 const part=join(out,'action.part.mp4'),start=scene.clip_start??0;
 let reuse=false;
 if(scene.clip){
  const source=probe(input),v=source.streams.find(s=>s.codec_type==='video');
  if(!v||Number(v.duration)+1/60<start+scene.duration)throw new Error('Clip has insufficient action coverage; no freeze/loop fallback');
  const profile=checks(source,scene.duration);
  if(!profile.sdr)throw new Error('Reused clip requires reviewed SDR BT.709; do not relabel HDR/unknown colour');
  reuse=start===0&&Object.values(profile).every(Boolean);
 }
 if(reuse)copyFileSync(input,part);
 else await run('ffmpeg',['-v','error','-y',...(start?['-ss',String(start)]:[]),'-i',input,'-map','0:v:0','-an','-map_metadata','-1','-vf','scale=1080:1920:out_range=tv:out_color_matrix=bt709,format=yuv420p','-c:v','libx264','-preset','medium','-b:v','15M','-minrate','15M','-maxrate','15M','-bufsize','30M','-x264-params','nal-hrd=cbr:filler=1','-r','30','-fps_mode','cfr','-t',String(scene.duration),'-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart',part]);
 const data=probe(part),result=checks(data,scene.duration);
 const decoded=spawnSync('ffmpeg',['-v','error','-i',part,'-f','null','-'],{encoding:'utf8'});result.integrity=decoded.status===0;
 if(!Object.values(result).every(Boolean))throw new Error('Scene technical QA failed '+JSON.stringify(result));
 if(scene.export_source){await run('ffmpeg',['-v','error','-y','-i',part,'-frames:v','1',join(out,'source.part.png')]);renameSync(join(out,'source.part.png'),join(out,'source.png'));}
 renameSync(part,join(out,'action.mp4'));
 const report={status:'PASS',renderer:reuse?'reused-clip':renderer.name,...(renderer.version?{hyperframes_version:renderer.version}:{}),checks:result,video:data.streams.find(s=>s.codec_type==='video'),reencoded:!reuse,source_png_exported:!!scene.export_source,visual_review:'NOT_REVIEWED',motion_review:'NOT_REVIEWED'};
 writeFileSync(join(out,'technical-qa.json'),JSON.stringify(report,null,2));return report;
}
