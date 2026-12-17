// Only on isolated test storage. Expert actions require a test-only ERP document.
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import {execFileSync} from 'node:child_process'
import assert from 'node:assert/strict'
import {writeFileSync} from 'node:fs'
import {randomUUID} from 'node:crypto'
const port=process.env.ORDOS_DESK_PORT
assert(port&&port!=='18766'&&process.env.ORDOS_DATA)
const marker='【回归测试】'+randomUUID().slice(0,8),events=[]
const browser=await chromium.launch({channel:'chrome',headless:true})
try{
const page=await browser.newPage({viewport:{width:1280,height:950}})
page.setDefaultTimeout(30000)
await page.goto('http://127.0.0.1:'+port)
const click=async name=>page.getByRole('button',{name,exact:true}).first().click()
// 进门是内容库，调研在「选题」页签。
await page.locator('.funnel').waitFor()
await click('选题')
await page.locator('#toStudy').click()
await page.locator('#go').waitFor()
await page.locator('#q').fill('通勤保暖')
await page.locator('#go').click()
// 原句默认不勾选：第一次点会展开选段，勾三句再采用。
await click('采用选中原句')
const card=page.locator('article',{has:page.locator('.seg')}).first()
for(const i of [0,1,2])await card.locator('.seg input').nth(i).check()
await card.getByRole('button',{name:'采用选中原句'}).click()
await page.locator('#title').fill(marker+'通勤羊绒')
const submitted=async stage=>{
 const promise=page.waitForResponse(r=>r.url().endsWith('/api/send'))
 await click(stage+'送审')
 const data=await (await promise).json()
 if(data.error)throw Error(data.error)
 const review=data.reviews.at(-1)
 assert(review.todo&&review.ticket&&review.state==='待专家审核')
 events.push(review)
 return review.ticket
}
const decide=async(ticket,action,opinion)=>{
 assert(/^RV-[a-f0-9]{12}-\d+-[SPV]$/.test(ticket))
 const source=`import frappe,json
from frappe.model.workflow import apply_workflow
frappe.init("c01-ordos-7b29.lab.localhost")
frappe.connect()
try:
    frappe.set_user("review@ordos.example")
    d=frappe.get_doc("Ordos Review",${JSON.stringify(ticket)})
    assert d.brief.startswith("${marker}") and d.workflow_state=="待专家审核"
    if d.ticket.endswith("-2-S"):assert "补充来源" in d.brief
    assert "口播逐句与依据" in d.brief
    if d.stage=="成片":assert "/draft/" in d.brief
    if d.stage=="工艺":assert "620" in d.brief
    task=frappe.db.get_value("ToDo",{"reference_type":"Ordos Review","reference_name":d.name,"allocated_to":frappe.session.user},"name")
    assert task and frappe.db.get_value("ToDo",task,"status")=="Open"
    d.opinion="${opinion}"
    d.save()
    apply_workflow(d,"${action}")
    assert frappe.db.get_value("ToDo",task,"status")=="Closed"
    frappe.db.commit()
finally:
    frappe.db.rollback()
    frappe.destroy()`
 execFileSync('docker',['exec','-i','-w','/home/frappe/frappe-bench/sites','erpnext-lab-erp-1','/home/frappe/frappe-bench/env/bin/python','-'],{input:source})
 const next=page.waitForResponse(r=>r.url().endsWith('/api/sync'))
 await click('同步审核意见')
 const d=await (await next).json()
 const r=d.reviews.find(x=>x.ticket===ticket)
 assert.equal(r.opinion,opinion);assert.equal(r.state,action==='审核通过'?'专家通过':'退回修改')
 events.push({...r,todoClosed:true})
}
await decide(await submitted('脚本'),'退回修改','测试退回，请补充来源')
await page.locator('.warning').waitFor()
await page.locator('textarea').last().fill('测试已补充来源与时间码')
await click('另存新版')
await page.getByText(/第 2 版　·/).first().waitFor()
await decide(await submitted('脚本'),'审核通过','测试复审，来源已补')
await click('生成本地小样与分镜包')
await page.waitForFunction(()=>document.querySelector('video')?.duration>1)
await decide(await submitted('成片'),'审核通过','测试成片已核对')
await decide(await submitted('工艺'),'审核通过','测试工艺已核对，未封样')
await page.locator('article small').filter({hasText:/脚本通过、成片通过、工艺通过/}).first().waitFor()
writeFileSync('docs/实测/审核流.json',JSON.stringify({marker,events},null,2))
await page.screenshot({path:'docs/实测/复审结果.png',fullPage:true})
console.log('ERP review OK',marker)
}finally{await browser.close()}
