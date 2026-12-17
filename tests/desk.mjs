import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:'chrome',headless:true})
try{
for(const width of [1366,390]){
const p=await browser.newPage({viewport:{width,height:880}})
p.setDefaultTimeout(10000)
const errors=[]
p.on('pageerror',e=>errors.push(e.message))
await p.goto('http://127.0.0.1:'+(process.env.ORDOS_DESK_PORT||18766)+'/operations')
async function go(id){
 if(width<960)await p.click('.menu')
 await p.click('[data-page="'+id+'"]')
}
await go('procurement')
await p.locator('#flow').getByText(/PO-26-00001/).waitFor()
await go('reviews')
await p.locator('#tally').getByText(/待审 \d+/).waitFor()
await go('shops')
await p.locator('#shops').getByText('回归商户').waitFor()
await go('leads')
await p.locator('#list article',{hasText:'商户 回归商户'}).first().waitFor()
const r=p.locator('article').filter({hasText:'RFQ-01'}).first()
const planResponse=p.waitForResponse(res=>new URL(res.url()).pathname==='/api/plan')
// 询单收着时，试算交期就在行上，一点就展开出结果。
await r.locator('summary .ahead',{hasText:'试算交期'}).click()
const plan=await (await planResponse).json()
// 联合验收会把 ERP 拨到固定基线。独立跑页面时使用当前 ERP 的完工日，不调整台账。
if(process.env.ORDOS_KEEP_BASELINE==='1'){
 assert.equal(plan.普通.finish,'2026-12-30')
 assert.equal(plan.加急.finish,'2026-12-26')
}
for(const k of ['普通','加急'])assert.match(plan[k].finish,/^\d{4}-\d{2}-\d{2}$/)
// 第一组是接了 ERP 的厂，后面是按产能表估算的厂
await r.locator('tr',{hasText:'普通'}).first().getByText(plan.普通.finish).waitFor()
await r.locator('tr',{hasText:'加急'}).first().getByText(plan.加急.finish).waitFor()
assert.match(await r.locator('tr',{hasText:'ERP 实算'}).innerText(),/青川/)
const plant=r.locator('tr',{hasText:'东胜'})
await plant.getByText('按表估算').waitFor()
p.once('dialog',d=>d.accept())
await plant.getByRole('button',{name:'分给这家'}).click()
await r.getByText(/已分给东胜小厂/).waitFor()
await r.getByText(/已分配 · 东胜小厂/).waitFor()
await go('channels')
const download=p.waitForEvent('download')
await p.locator('#download').click()
assert.equal((await download).suggestedFilename(),'绒序经营简报.docx')
assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
assert.deepEqual(errors,[])
console.log('desk',width,'OK')
}
}finally{await browser.close()}
