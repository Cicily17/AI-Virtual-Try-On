// 试衣镜「让镜子帮我挑」的回归：假摄像头放一张 AI 生成的人像，Xmax 的 SDK 换成假的，不联网、不花积分。
// 用法：node tests/pick.mjs 人像.y4m [端口]
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
import {resolve} from 'node:path'
const [cam,port=18765,shot]=process.argv.slice(2)
const b=await chromium.launch({channel:'chrome',headless:true,args:['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--use-file-for-fake-video-capture='+resolve(cam)]})
const p=await b.newPage({viewport:{width:1240,height:910}}),errors=[],sent=[],worn=[]
p.on('pageerror',e=>errors.push(e.message))
await p.exposeFunction('wearing',x=>worn.push(x))
await p.route('**/sdk/index.js',r=>r.fulfill({contentType:'text/javascript',body:`
 const sleep=ms=>new Promise(ok=>setTimeout(ok,ms)),any=new Proxy({},{get:(_,k)=>k})
 export const XmaxEnvironment=any,RealtimeModel=any,RtcProvider=any,CameraPosition=any,VideoContentMode=any
 export class XmaxConfiguration{};export class RealtimeConfiguration{};export class RealtimeVideoFormat{};export const RealtimeCamera={position:x=>x}
 export class RealtimeContext{constructor(x){Object.assign(this,x)}}
 export class XmaxRealtimeVideoView{constructor(){this.element=document.createElement('div');this.videoElement=document.createElement('video');this.videoElement.muted=true;this.videoElement.style='width:100%;height:100%;object-fit:contain';this.element.append(this.videoElement)}
  attach(n){n.replaceChildren(this.element)} detach(){this.element.remove()} set track(t){this.t=t;if(t)this.videoElement.srcObject=new MediaStream([t.mediaStreamTrack])} get track(){return this.t}}
 export class XmaxClient{createStorageService(){return {uploadImage:async()=>({url:'https://x/'+Math.random()})}}
  createRealtimeManager(){let on=()=>{};return {setUplinkVideoStatisticsListener:async()=>{},setDownlinkVideoStatisticsListener:async()=>{},setStateListener:async f=>{on=f},close:async()=>{},
   createLocalCameraStream:async()=>({videoTrack:{mediaStreamTrack:(await navigator.mediaDevices.getUserMedia({video:true})).getVideoTracks()[0]}}),
   startGeneration:async({localStream,context})=>{await sleep(400);window.wearing(context.prompt);on({connectionState:'Generating'});return {videoTrack:localStream.videoTrack}}}}}`}))
await p.route('**/api/start',r=>r.fulfill({json:{live:true,seconds:60,points:60}}))
await p.route('**/api/open',r=>r.fulfill({json:{key:'test',seconds:60,session:'offline'}}))
await p.route('**/api/end',r=>r.fulfill({json:{ended:true}}))
p.on('request',r=>r.url().endsWith('/api/magic/match')&&sent.push(r.postData()))
// 14 秒换一件太久，回归里调快。
await p.route('**/fit/mirror.js',async r=>{const x=await r.fetch();await r.fulfill({response:x,body:(await x.text()).replace('STAY=14000','STAY=1500')})})
await p.goto('http://127.0.0.1:'+port)
await p.locator('#enter').click()
await p.locator('#rack button').first().waitFor()
await p.locator('#try').click()
const few=await p.locator('#picks button').count()
await p.locator('#auto').click()
assert(await p.locator('#picks button').count()>=few,'帮我挑应该把店里其余的也摆上')
await p.waitForFunction(()=>!document.querySelector('#why').hidden,null,{timeout:15000})
const first=await p.locator('#why').innerText(),name=await p.locator('#picks .on').innerText()
console.log(first,'|',name.replace('\n',' '))
assert.match(first,/你像..型 · 最衬你 · \d+ 分/)
assert.equal(sent.length,1)
const body=JSON.parse(sent[0]);console.log('发给服务端的',sent[0].length,'字节',JSON.stringify(body.skin))
assert.deepEqual(Object.keys(body).sort(),['skin','tints']);assert(sent[0].length<3000,'只该有颜色数值')
const scores=await p.locator('#picks button').evaluateAll(x=>x.map(b=>+(b.querySelector('small')?.textContent.match(/\d+/)||[0])[0]))
assert.equal(Math.max(...scores),+first.match(/(\d+) 分/)[1],'先上的不是分最高的')
await p.waitForFunction(()=>!document.querySelector('#compare').hidden,null,{timeout:15000})
assert.equal(worn.length,1);assert(worn[0].includes((await p.locator('#picks .on').getAttribute('title'))),'第一件没有直接换成最衬的')
if(shot)await p.screenshot({path:shot})
await p.waitForTimeout(5600)
console.log(worn.map(x=>x.match(/参考图中的(.+?)，/)?.[1]).join(' → '))
assert.equal(worn.length,4);assert.equal(worn[3],worn[0],'转完没有回到最衬的')
// 自己点了一件，就不再自动换
await p.locator('#stop').click();await p.waitForFunction(()=>document.querySelector('#auto').offsetParent&&!document.querySelector('#auto').disabled)
assert.match(await p.locator('#status').innerText(),/最衬你的是/)
worn.length=0
await p.locator('#auto').click();await p.waitForFunction(()=>!document.querySelector('#compare').hidden,null,{timeout:15000})
await p.locator('#picks button:not(.on)').last().click();await p.waitForTimeout(2600)
assert.equal(worn.length,2,'点了以后还在自动换')
// 首页列表顶上直接进：先问挑女款还是男款，挑男款就只在男款和男女都能戴的里面比
await p.locator('#stop').click();await p.waitForFunction(()=>document.querySelector('#auto').offsetParent&&!document.querySelector('#auto').disabled)
await p.locator('#shut').click();worn.length=0;sent.length=0
await p.locator('#lucky').click()
assert.deepEqual(await p.locator('#mirror .panel button:visible').evaluateAll(x=>x.map(b=>b.id||b.textContent)),['shut','挑女款','挑男款'],'还没选就摆了别的键')
assert.match(await p.locator('#status').innerText(),/从店里 \d+ 件里挑/)
await p.locator('#whom [data-who="男"]').click();await p.waitForFunction(()=>!document.querySelector('#compare').hidden,null,{timeout:15000})
const men=await p.locator('#picks button').evaluateAll(x=>x.map(b=>b.title))
console.log('挑男款：',men.join('、'))
assert(men.length>1&&men.every(x=>!x.includes('女')),'男款里混进了女款');assert.equal(worn.length,1);assert.equal(sent.length,1)
// 关掉再从商品进来，照旧不问
await p.locator('#stop').click();await p.waitForFunction(()=>document.querySelector('#auto').offsetParent&&!document.querySelector('#auto').disabled)
await p.locator('#shut').click();await p.locator('#try').click()
assert(await p.locator('#open').isVisible()&&!await p.locator('#whom').isVisible())
assert.deepEqual(errors,[])
console.log('pick OK');await b.close()
