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
await p.locator('summary',{hasText:'采购跟催'}).click()
await p.locator('#flow').getByText(/PO-26-00001/).waitFor()
await p.locator('#tally').getByText(/待审 \d+/).waitFor()
await p.locator('#shops').getByText('回归商户').waitFor()
await p.locator('#list article',{hasText:'商户 回归商户'}).first().waitFor()
const r=p.locator('article').filter({hasText:'RFQ-01'}).first()
await r.getByText('试算交期').click()
// 第一组是接了 ERP 的厂，后面是按产能表估算的厂
await r.locator('tr',{hasText:'普通'}).first().getByText('2026-12-30').waitFor()
await r.locator('tr',{hasText:'加急'}).first().getByText('2026-12-26').waitFor()
assert.match(await r.locator('tr',{hasText:'ERP 实算'}).innerText(),/青川/)
const plant=r.locator('tr',{hasText:'东胜'})
await plant.getByText('按表估算').waitFor()
p.once('dialog',d=>d.accept())
await plant.getByRole('button',{name:'分给这家'}).click()
await r.getByText(/已分给东胜小厂/).waitFor()
await r.getByText(/已分配 · 东胜小厂/).waitFor()
await p.locator('summary',{hasText:'渠道核对'}).click()
const download=p.waitForEvent('download')
await p.locator('#download').click()
assert.equal((await download).suggestedFilename(),'绒序经营简报.docx')
assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
assert.deepEqual(errors,[])
console.log('desk',width,'OK')
}
}finally{await browser.close()}
