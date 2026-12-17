import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
import {resolve} from 'node:path'
import {statSync} from 'node:fs'
assert(process.argv[2]?.endsWith('.y4m') && statSync(process.argv[2]).isFile(), 'Use a Y4M demo file for the virtual camera')
const local=process.argv.includes('--local-sdk'),paid=process.argv.includes('--live')||local
const b=await chromium.launch({channel:'chrome',headless:true,args:['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--use-file-for-fake-video-capture='+resolve(process.argv[2]),'--autoplay-policy=no-user-gesture-required']})
const record=paid&&!local&&process.argv.includes('--record-demo')
const p=await b.newPage({viewport:{width:1240,height:910}})
let frames,taking=false
const t=Date.now(),log=(...x)=>console.log(((Date.now()-t)/1000).toFixed(2),...x)
p.on('pageerror',e=>log('error',e.name,e.message.split('https')[0].slice(0,70)))
p.on('response',r=>{const u=new URL(r.url());if(['127.0.0.1','cloud.xmax.22duck.cn'].includes(u.hostname)&&['POST','PUT','DELETE'].includes(r.request().method()))log(r.status(),u.hostname,u.pathname.split('/').slice(0,5).join('/'))})
p.on('console',m=>{if(local&&m.text().startsWith("STATE"))log(m.text().slice(0,250));if(m.type()==='error')log('browser',m.type(),m.text().split(/http|tk-|uk-/)[0].slice(0,70))})
p.setDefaultTimeout(10000)
if(local){
 await p.route('**/api/open',r=>r.fulfill({json:{key:'local-sdk-test',seconds:60,session:'offline'}}))
 await p.route('**/api/start',r=>r.fulfill({json:{live:true,seconds:60,points:60}}))
 await p.route('https://**',r=>r.abort())
 await p.route('**/fit/mirror.js',async r=>{const resp=await r.fetch();await r.fulfill({response:resp,body:(await resp.text()).replace("await apply(r)","return").replaceAll('catch(e){','catch(e){console.log("STATE "+e.message);')})})
}
try{
 await p.goto('http://127.0.0.1:'+(process.env.ORDOS_PORT||18765))
 await p.getByRole('button',{name:'走近帕阑蒂'}).click()
 await p.locator('#rack button').first().waitFor()
 await p.locator('#hero').evaluate(x=>x.decode())
 await p.screenshot({path:'/tmp/ord-room.png'})
 // 试衣镜在弹窗里：从商品页开镜，弹窗里带着同品类的其他衣服
 await p.locator('#try').click()
 await p.locator('#picks button').first().waitFor()
 if(paid&&!local){
 await p.evaluate(()=>new MutationObserver(()=>console.log('STATE sdk '+document.querySelector('#state').dataset.connection)).observe(document.querySelector('#state'),{attributes:true}))
 p.on('response',async r=>{if(r.url().endsWith('/api/end'))log('end',await r.json())})
 }
 await p.locator(paid?'#open':'#preview').click()
 await p.evaluate(()=>new MutationObserver(()=>console.log('STATE',document.querySelector('#state').textContent)).observe(document.querySelector('#state'),{childList:true}))
 p.on('console',m=>{if(m.text().startsWith('STATE'))log(m.text().slice(0,80))})
 await p.waitForFunction(()=>document.querySelector('#stop').hidden||document.querySelector('#local video:not(.warm)')?.currentTime>0,null,{timeout:30000})
 log(await p.locator('#state').innerText())
 assert(await p.locator('#local video').count(),'No camera track')
 const cam=await p.evaluateHandle(()=>document.querySelector('#local video').srcObject?.getVideoTracks()[0])
 if(paid&&!local){
 const samples=setInterval(async()=>{try{log(await p.evaluate(()=>[document.querySelector('#local').dataset.fps,document.querySelector('#remote').dataset.fps,...[...document.querySelectorAll('#remote video,#local video')].map(v=>[v.readyState,v.videoWidth,v.currentTime])]))}catch{}},3500);samples.unref()
 await p.waitForFunction(()=>document.querySelector('#stop').hidden||!document.querySelector('#compare').hidden,null,{timeout:54000})
 assert(await p.locator('#compare').isVisible(),'No generated frames')
 if(record){
 const fs=await import('node:fs/promises')
 const dir=await fs.mkdtemp('/tmp/ord-evidence-')
 log(dir)
 frames=setInterval(async()=>{if(taking)return;taking=true;try{await p.screenshot({type:'jpeg',quality:88,path:dir+'/'+Date.now()+'.jpg',timeout:1000})}catch{}finally{taking=false}},108)
 }
 await p.waitForTimeout(2300)
 await p.screenshot({path:'/tmp/ord-live-a.png'})
 // 摆什么货随当天在售的来：点弹窗里没选中的第一件换装
 const other=p.locator('#picks button:not(.on)').first(),name=(await other.innerText()).trim().replace(/…$/,'');await other.click()
 await p.waitForFunction(n=>document.querySelector('#state').innerText.startsWith('已选 · ')&&document.querySelector('#state').innerText.includes(n)||document.querySelector('#stop').hidden,name,{timeout:18000})
 await p.waitForTimeout(5000)
 await p.screenshot({path:'/tmp/ord-live-b.png'})
 const box=await p.locator('#compare').boundingBox()
 await p.mouse.move(box.x+10,box.y+10);await p.mouse.down()
 await p.waitForTimeout(1150);await p.screenshot({path:'/tmp/ord-compare.png'});await p.mouse.up();await p.waitForTimeout(650)
 assert(await p.evaluate(c=>!!c&&c===document.querySelector('#local video')?.srcObject?.getVideoTracks()[0],cam),'Camera changed')
 }
 clearInterval(frames);await p.click('#stop')
 await p.waitForFunction(()=>!document.querySelector('#preview').disabled,null,{timeout:30000})
 log(await p.locator('#status').textContent(),await cam.evaluate(t=>t?.readyState))
 assert.equal(await cam.evaluate(t=>t.readyState),'ended')
}finally{
 clearInterval(frames)
 if(await p.locator('#stop').isVisible()){await p.click('#stop');await p.waitForTimeout(2500)}
 if(paid)await p.waitForFunction(()=>!document.querySelector('#preview').disabled,null,{timeout:30000}).catch(()=>{})
 log(await p.locator('#state').innerText())
 await b.close()

}
