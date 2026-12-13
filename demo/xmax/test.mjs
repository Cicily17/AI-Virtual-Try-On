// SDK integration test in an isolated local Chrome instance. No webcam or microphone.
import {chromium} from 'playwright-core';
import {readFileSync, writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
process.chdir(fileURLToPath(new URL('.',import.meta.url)));
const live=process.argv.includes('--live');
const key=live?readFileSync(0,'utf8').trim():'';
if(live&&!key)throw Error('Provide Xmax key on stdin');
const browser=await chromium.launch({channel:'chrome',headless:true,args:['--autoplay-policy=no-user-gesture-required']});
try {
const page=await browser.newPage({viewport:{width:480,height:800}});
const host='http://127.0.0.1:19761';
await page.route(host+'/**',async route=>{
 const p=new URL(route.request().url()).pathname;
 if(p==='/')return route.fulfill({contentType:'text/html',body:'<body style="margin:0"><div style="width:480px;height:800px" id="view"></div></body>'});
 const file=p==='/ref.png'?'../C01/C01-jimeng.png':p==='/in.mp4'?(process.env.ORDOS_INPUT||'input.mp4'):/^\/(chunks\/)?[\w.-]+\.js$/.test(p)?'node_modules/@xmaxai/web-sdk/dist/browser'+p:null;
 if(!file)return route.abort();
 await route.fulfill({path:file,headers:{'Access-Control-Allow-Origin':host}});
});
await page.route('https://cloud.xmax.22duck.cn/open/api/v1/**',async route=>{
 const req=route.request();
 if(!live)return route.abort();
 const headers=req.headers();
 if(headers['x-api-key']==='local-sdk-test')headers['x-api-key']=key;
 try {
  const r=await route.fetch({headers,maxRedirects:0,timeout:12000});
  console.log('Xmax',r.status(),new URL(req.url()).pathname.split('/').slice(0,6).join('/'));
  await route.fulfill({response:r});
 } catch {console.log('Xmax request failed');await route.abort()}
});
await page.goto(host);
await page.exposeFunction('note',s=>console.log(s));
await page.exposeFunction('save',s=>writeFileSync(process.env.ORDOS_OUTPUT||'result.webm',Buffer.from(s,'base64')));
const out=await page.evaluate(async live=>{
 const sdk=await import('/index.js');
 const client=new sdk.XmaxClient(new sdk.XmaxConfiguration({apiKey:'local-sdk-test',environment:sdk.XmaxEnvironment.china}));
 const rt=client.createRealtimeManager(new sdk.RealtimeConfiguration({model:sdk.RealtimeModel.x2_2_flash}));
 let deadline;
 try{
 const media=await (await fetch('/in.mp4')).blob();
 const image=await (await fetch('/ref.png')).blob();
 const localStream=await rt.createLocalVideoStream({file:media,loop:true,includeAudio:false,videoFormat:new sdk.RealtimeVideoFormat({width:432,height:720,fps:20})});
 await window.note('Local video: '+localStream.videoTrack.mediaStreamTrack?.readyState+', audio: '+!!localStream.audioTrack);
 if(!live)return 'Offline OK';
 const stored=await client.createStorageService().uploadImage({data:image,fileName:'C01.png',contentType:'image/png'});
 await window.note('Reference uploaded');
 const start=performance.now();
 return await Promise.race([new Promise((_,reject)=>deadline=setTimeout(()=>reject(Error('20s limit')),20000)),(async()=>{
 const remote=await rt.startGeneration({localStream,context:new sdk.RealtimeContext({prompt:'视频中人物衣服替换成参考图中衣服',referencePath:stored.url})});
 const video=document.createElement('video');video.muted=true;video.style.width='100%';document.querySelector('#view').append(video);
 video.srcObject=new MediaStream([remote.videoTrack.mediaStreamTrack]);await video.play();
 await window.note('First playback ms: '+Math.round(performance.now()-start));
 const chunks=[],rec=new MediaRecorder(video.srcObject,{mimeType:'video/webm;codecs=vp8'});
 rec.ondataavailable=e=>chunks.push(e.data);
 const stopped=new Promise(resolve=>rec.onstop=resolve);
 rec.start();await new Promise(r=>setTimeout(r,3100));rec.stop();await stopped;
 const reader=new FileReader();const done=new Promise(r=>reader.onload=r);reader.readAsDataURL(new Blob(chunks));await done;await window.save(reader.result.split(',')[1]);
 return 'Frames: '+video.getVideoPlaybackQuality().totalVideoFrames;
 })()]);
 }catch(e){return 'Error '+e.code+' '+String(e.message).replace(/https?:\S+/g,'[endpoint]').slice(0,155)}
 finally{clearTimeout(deadline);await rt.close()}
},live);
console.log(out.replace(/uk-[\w-]+/g,'[private]'));
if(out.startsWith('Error'))process.exitCode=1;
}finally{await browser.close()}
