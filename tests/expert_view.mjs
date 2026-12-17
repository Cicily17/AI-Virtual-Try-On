// 只读取现有送审单，不写审核意见。观看码仅从本机私有文件读取，不放进参数、日志或链接。
import { chromium } from '../demo/xmax/node_modules/playwright-core/index.mjs'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import assert from 'node:assert/strict'
const host = 'https://tryon.palandiyr.com'
const base = host + '/expert/'
const desk = process.env.REVIEW_ORIGIN || 'http://139.155.152.223:8096'
const key = readFileSync('var/private/专家看片室-观看码.txt', 'utf8').split('\n')[4]
const browser = await chromium.launch({channel:'chrome'})
try {
 for (const width of [1360,390]) {
  const context=await browser.newContext({viewport:{width,height:900}})
  const tab=await context.newPage()
  const req=context.request
  const seen=tab.waitForResponse(x=>x.url()===desk+'/api/reviews')
  await tab.goto(desk+'/operations#reviews')
  const rows=(await (await seen).json()).filter(x=>x.watch)
  assert.equal(rows.length,4)
  for (const r of rows) {
   assert.equal(r.watch,base+'?ticket='+r.ticket)
   assert.equal(await tab.locator('[data-ticket="'+r.ticket+'"] a[href*="/expert/"]').getAttribute('href'),r.watch)
  }
  const old=rows.find(r=>r.version!==r.currentVersion)
  await tab.goto(desk+'/?review='+old.ticket)
  await tab.waitForSelector('.r-watch')
  assert.equal(await tab.locator('.r-watch').getAttribute('href'),old.watch)
  const opened=tab.waitForEvent('popup')
  await tab.click('.r-watch')
  const p=await opened
  p.setDefaultTimeout(18000)
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  await p.waitForSelector('#code')
  assert.equal(p.url(),old.watch)
  assert.equal((await req.get(base+'video/'+old.ticket)).status(),401)
  await p.fill('#code',key)
  await p.click('#login button')
  await p.waitForSelector('video')
  assert.equal(await p.locator('#title').innerText(),old.title)
  for(const r of rows){
   await p.click('#list [data-ticket="'+r.ticket+'"]')
   await p.waitForFunction(name=>{
    const v=document.querySelector('video')
    return v && v.currentSrc.endsWith(name) && v.duration>1
   },r.ticket)
   const duration=await p.evaluate(async()=>{
    const v=document.querySelector('video')
    v.muted=true
    v.currentTime=v.duration*0.55
    await v.play()
    return v.duration
   })
   await p.waitForFunction(()=>{
    const v=document.querySelector('video')
    return v.currentTime>v.duration*0.55+0.18&&v.videoWidth>0&&v.videoHeight>0&&!v.error&&v.readyState>=2
   })
   await p.evaluate(()=>document.querySelector('video').pause())
   assert.equal(await p.locator('#title').innerText(),r.title)
   assert((await p.locator('#number').innerText()).includes(r.ticket))
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   if(width===1360){
    const url=base+'video/'+r.ticket
    const clip=await req.get(url)
    assert.equal(clip.status(),200)
    const sha=data=>createHash('sha256').update(data).digest('hex')
    const original=readFileSync('var/store/episodes/'+r.episode+'/'+r.version+'/成片/preview.mp4')
    assert.equal(sha(await clip.body()),sha(original))
    assert(clip.headers()['cache-control'].includes('no-store'))
    const slice=await req.get(url,{headers:{Range:'bytes=512-1535'}})
    assert.equal(slice.status(),206)
    assert((await slice.body()).equals(original.subarray(512,1536)))
    assert.equal((await req.get(desk+'/draft/'+r.episode+'/'+r.version)).status(),404)
   }
   if(process.env.SHOTS&&r.ticket===old.ticket){
    await p.screenshot({path:process.env.SHOTS+'/player'+width+'.png',fullPage:true})
   }
   console.log(width,r.ticket,duration.toFixed(2)+'s','解码和跳播 OK')
  }
  assert.equal((await req.get(base+'video/RV-123456789abc-1-S')).status(),404)
  const logout=p.waitForResponse(r=>r.url()===base+'session'&&r.request().method()==='DELETE')
  await p.click('#exit')
  assert.equal((await logout).status(),204)
  assert.equal((await req.get(base+'video/'+old.ticket)).status(),401)
  assert.deepEqual(errors,[])
  await context.close()
 }
}finally{await browser.close()}
