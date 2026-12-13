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
await p.locator('#flow').getByText(/PO-26-00001/).waitFor()
const r=p.locator('article').filter({hasText:'RFQ-01'}).first()
await r.getByText('试算交期').click()
await r.getByText(/普通 2026-12-30.*加急 2026-12-26/).waitFor()
const download=p.waitForEvent('download')
await p.locator('#download').click()
assert.equal((await download).suggestedFilename(),'绒序经营简报.docx')
assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
assert.deepEqual(errors,[])
console.log('desk',width,'OK')
}
}finally{await browser.close()}
