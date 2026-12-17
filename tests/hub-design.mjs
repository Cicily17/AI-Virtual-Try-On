// Read-only checks on the seeded demo. Use an isolated hub with example data.
import assert from 'node:assert/strict'
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
const {ORDOS_HUB_PORT:port,ORDOS_HUB_PREFIX:prefix='',SHOTS}=process.env
assert(port&&port!=='18768','请指定隔离实例的 ORDOS_HUB_PORT')
const base='http://127.0.0.1:'+port+prefix
const browser=await chromium.launch({channel:'chrome',headless:true})
const errors=[]
const themes=['cloud','night','field']
try{
 for(const width of [320,390,768,1024,1440]){
  const p=await browser.newPage({viewport:{width,height:900},reducedMotion:'reduce'})
  p.setDefaultTimeout(4000)
  p.on('pageerror',e=>errors.push(e.message))
  p.on('response',r=>{if(r.status()>=400)errors.push(r.url())})
  p.on('request',r=>{if(r.method()!=='GET')errors.push(r.method()+' '+r.url())})
  const fits=async label=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),label+' '+width)
  const choose=async theme=>{
   await p.locator('.theme-toggle').click()
   await p.locator(`[data-theme="${theme}"]`).click()
   assert.equal(await p.locator('html').getAttribute('data-design'),theme)
   assert.equal(new URL(p.url()).searchParams.get('design'),theme)
  }
  const shot=async tag=>{if(SHOTS&&[390,1440].includes(width))await p.screenshot({path:SHOTS+'/'+tag+'-'+width+'.png'})}
  await p.goto(base+'/')
  await p.locator('.island').waitFor()
  for(const theme of themes){
   await choose(theme)
   await fits('home '+theme)
   await p.locator('.hero .buddies img').evaluate(el=>el.decode())
   if(theme==='cloud'){
    const show=p.locator('.showroom-row button')
    for(const [index,scene] of ['knit-isle','mill-isle','steppe-isle'].entries()){
     if(index)await show.nth(index).click()
     const current=p.locator('.company-scene:visible')
     assert.equal(await current.getAttribute('href'),await p.locator('.company-body:visible a').getAttribute('href'))
     await current.locator('img').evaluate(el=>el.decode())
     assert((await current.locator('img').getAttribute('src')).endsWith('/'+scene+'.webp'))
     await fits('showroom')
    }
    await show.last().press('ArrowDown')
    assert.equal(await show.first().getAttribute('aria-expanded'),'true')
    await show.first().click()
    assert.equal(await p.locator('.company-body:visible').count(),0)
    await show.first().click()
    const launch=p.locator('.poster .launch[target="_blank"]').first()
    assert.equal(await launch.getAttribute('href'),'https://tryon.palandiyr.com')
    await launch.click({trial:true})
    await p.locator('.poster .story-link').first().click()
    await p.locator('.bigcover').waitFor()
    await p.locator('#sw-show').click()
    await p.locator('.call-row').first().click()
    await p.locator('[data-bid]').waitFor()
    await p.locator('#sw-show').click()
    await p.locator('.horizon img').evaluate(el=>el.decode())
    for(const type of ['need','person']){
     await p.locator(`.horizon [data-open="${type}"]`).click()
     await p.locator('#dlg[open]').waitFor()
     await p.keyboard.press('Escape')
    }
   }
   if(theme==='field'){
    await p.locator('[data-turn="1"]').click()
    assert.match(await p.locator('#story').textContent(),/帕阑蒂/)
    await p.locator('[data-turn="-1"]').click()
   }
   if(theme==='night'){
    await p.fill('#quick-match input','希望在线试穿羊绒衫')
    await p.locator('#quick-match button').click()
   }else{
    await p.locator('.hero .buddies').click()
    await p.locator('#guide [data-example="0"]').click()
   }
   await p.locator('#matches [href="#/work/w-tryon"]').waitFor()
   await shot(theme+'-guide')
   await p.locator('#brief').click()
   assert.equal(await p.inputValue('#dlg [name="kind"]'),'AI 试穿选品')
   assert.match(await p.inputValue('#dlg [name="background"]'),/试穿/)
   await p.keyboard.press('Escape')
   assert.equal(await p.locator('.capabilities .cap').count(),2)
   assert.equal(await p.locator('#app [href="#/work/w-content"]').count(),0)
   await p.locator('.studio-cover .cap-action').click()
   await p.locator('.studio-demo').waitFor()
   await fits('studio '+theme)
   assert.equal(await p.locator('.switch [aria-current]').getAttribute('href'),'#/tools')
   assert.equal(await p.locator('#script-copy span').count(),3)
   await p.locator('.materials input').first().uncheck()
   await p.locator('#to-models').click()
   await p.locator('.sponsor').waitFor()
   await fits('models '+theme)
   assert.match(await p.locator('.sponsor').textContent(),/OpenDev/)
   assert.match(await p.locator('#prompt-copy').textContent(),/〔套口〕/)
   assert.doesNotMatch(await p.locator('#prompt-copy').textContent(),/〔织片〕/)
   await p.locator('.model-tabs a').last().click()
   await p.locator('.model-example h2',{hasText:'Kling'}).waitFor()
   await fits('video '+theme)
   await p.locator('.switch [href="#/tools"]').click()
   await p.locator('.tool-entry').waitFor()
   await fits('tools '+theme)
   await p.locator('.directory-head [data-open="tool"]').click()
   await p.locator('#dlg [name="author"]').waitFor()
   await fits('submit tool '+theme)
   await p.keyboard.press('Escape')
   await p.locator('#sw-show').click()
   await p.locator('.hero').waitFor()
  }
  await p.goto(base+'/community?design=night')
  await p.locator('.cband').waitFor()
  assert.equal(await p.locator('html').getAttribute('data-design'),'night')
  await p.locator('[data-progress="征集中"]').click()
  await p.locator('[data-nk="品牌数字人"]').click()
  await p.locator('[data-nk="品牌数字人"].on').waitFor()
  assert.equal(await p.locator('.need').count(),1)
  assert.match(await p.locator('.need').textContent(),/征集中/)
  for(const theme of themes){
   await choose(theme)
   await fits('community '+theme)
   assert.equal(await p.locator('.facets .on').count(),2)
  }
  await p.locator('.need').first().click()
  await p.locator('.track').waitFor()
  await fits('need')
  await p.locator('#search').click()
  await p.fill('#guide input','OpenDev')
  await p.locator('#matches [href="#/models/text"]').click()
  await p.locator('.model-directory').waitFor()
  await p.locator('#search').click()
  await p.fill('#guide input','内容工厂')
  await p.locator('#matches [href="#/tool/content-factory"]').click()
  await p.locator('.tool-by').click()
  await p.locator('.detail [href="#/tool/content-factory"]').waitFor()
  await p.locator('#search').click()
  await p.fill('#guide input','帕阑蒂')
  await p.locator('#guide [href="#/work/w-tryon"]').click()
  await p.locator('.bigcover').waitFor()
  assert.equal(await p.locator('.bigcover img').getAttribute('src'),'img/work-tryon.jpg')
  await fits('work')
  for(const [path,selector] of [['people','.person'],['orgs','.org'],['flow','.steps'],['works','.work'],['org/palandi','.detail'],['person/rongxu','.detail']]){
   await p.goto(base+'/?design=field#/'+path)
   await p.locator(selector).first().waitFor()
   await fits(path)
  }
  await p.goto(base+'/admin')
  await p.locator('.pipeline').waitFor()
  for(const theme of themes){
   await choose(theme)
   await fits('admin '+theme)
  }
  await p.locator('[data-stage="征集中"]').click()
  assert.equal(await p.locator('.seg .on').getAttribute('data-filter'),'征集中')
  await p.locator('tbody tr').first().click()
  await p.locator('#drawer.open').waitFor()
  await fits('drawer')
  await shot('drawer')
  await p.keyboard.press('Escape')
  for(const view of ['orgs','bids','people','works','needs','tools']){
   await p.locator(`#nav [data-view="${view}"]`).click()
   await fits('list '+view)
  }
  await p.locator('[data-open="tools:content-factory"]').click()
  await p.locator('[data-review="已下线"]').waitFor()
  await fits('tool drawer')
  await p.close()
  console.log('hub designs ok',width)
 }
 assert.deepEqual(errors,[])
}finally{await browser.close()}
