// 默认只读。显式设置 INDUSTRY_TEST_WRITE=1 时，只允许对带假模型、隔离数据的本机服务跑写入回归。
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
const base=process.env.INDUSTRY_URL||'http://127.0.0.1:'+process.env.ORDOS_DESK_PORT
const write=process.env.INDUSTRY_TEST_WRITE==='1'
if(write)assert.equal(new URL(base).hostname,'127.0.0.1')
const browser=await chromium.launch({channel:'chrome'})
try{
 for(const width of [1380,390]){
  const p=await browser.newPage({viewport:{width,height:940}})
  const errors=[]
  p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)})
  p.setDefaultTimeout(15000)
  const fits=async()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'横向溢出')
  async function snap(name){if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+'/kb-'+width+'-'+name+'.png'})}
  const packResponse=p.waitForResponse(r=>r.url()===base+'/api/industry')
  await p.goto(base+'/research')
  const {packs}=await (await packResponse).json()
  await p.waitForSelector('#kbUse')
  await fits();await snap('index')
  await p.click('[data-kbtab=evidence]')
  await p.waitForSelector('.kb-source')
  await fits()
  await p.click('[data-kbtab=cases]')
  const selected=await p.inputValue('#industry')
  const active=packs.find(x=>x.id===selected)
  assert.equal(await p.locator('.kb-grid article').count(),active.cases.length)
  await p.click('[data-kbtab=results]')
  await p.click('[data-kbtab=topics]')
  await p.selectOption('#kbKind','羊绒围巾')
  await p.selectOption('#kbWho','gift')
  await p.fill('#kbQuery','围巾')
  await p.click('[data-topic="wrap"]')
  await fits();await snap('wrap')
  await p.click('#kbUse')
  await p.waitForSelector('.kb-use')
  assert.match(await p.locator('.kb-use').textContent(),/给家人送礼/)
  await fits();await snap('agent')
  if(write){
   await p.click('#hints button')
   await p.waitForSelector('#screen')
   await p.click('#screen')
   await p.waitForSelector('[data-suggestion]')
   assert.equal(await p.locator('[data-suggestion]').count(),3)
   await fits();await snap('screen')
   await p.click('[data-suggestion="0"]')
   assert.match(await p.inputValue('#sayText'),/展示长度/)
   await p.click('#saySend')
   await p.waitForSelector('#make')
   await p.waitForSelector('#screen')
   await p.click('#screen')
   await p.waitForSelector('[data-suggestion]')
   assert.equal(await p.locator('[data-suggestion]').count(),1)
   await fits();await snap('script')
   await p.goto(base+'/research');await p.waitForSelector('#kbUse')
   await p.click('[data-view="1"]')
   await p.waitForSelector('[data-suggestion]')
   assert.match(await p.locator('.kb-use').textContent(),/给家人送礼/)
   await p.goto(base+'/industry-admin.html')
   await p.waitForSelector('#which option',{state:'attached'})
   await p.click('[href="#edit"]')
   await p.click('#load');await p.click('#check')
   await p.waitForSelector('#publish:enabled')
  }
  assert.deepEqual(errors,[])
  console.log(width,'行业研究、来源、选方向与编导交接',write?'含试映及管理页':'只读','OK')
  await p.close()
 }
}finally{await browser.close()}
