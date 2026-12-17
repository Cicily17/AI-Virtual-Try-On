// 上身图验真：真实页面走一遍魔镜，出图换成评测里存的一张（围巾画黄了、毛衣画红了），看校色、验真卡和脸。不联网，不花额度。
// 用法：node tests/proof.mjs evals.serve的数据目录 端口   （evals.serve 用 --shot "evals/出图/17-男3-褐色T恤领+米色围巾.jpg" 起）
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const [home,port]=process.argv.slice(2),b=await chromium.launch({channel:'chrome',headless:true}),p=await b.newPage({viewport:{width:1280,height:1000}}),bad=[],proofs=[]
p.on('pageerror',e=>bad.push(e.message));p.on('response',async r=>{if(r.url().endsWith('/api/magic/proof'))proofs.push(await r.json())})
fs.writeFileSync(home+'/plan.json',JSON.stringify({keys:['a08de1828544/','d4033dfad9d3/']}))
await p.goto(`http://127.0.0.1:${port}/#magic`);await p.evaluate(()=>{const h=document.querySelector('#hello');if(h)h.hidden=true})
const studio=p.waitForResponse(async r=>r.url().endsWith('/api/magic/render')&&(await r.json()).light==='studio',{timeout:90000})
await p.locator('#shot').setInputFiles('evals/人物/男3.jpg');await p.locator('#begin [data-want="男"]').click()
await studio;await p.waitForTimeout(1500)
// 摄影光出来以后，验真卡还得在。
const card=await p.locator('.proof').innerText({timeout:2000})
assert.equal((card.match(/校色前/g)||[]).length,2,card);assert.ok(card.includes('毛衣')&&card.includes('围巾')&&!card.includes('以商品图为准'),card)
// 图上那句结论：平光图才有，点它滚到逐件对比。
await p.locator('#shots button').first().click()
assert.equal(await p.locator('#seal').innerText(),'和商品图对得上 ✓');await p.locator('#seal').click()
await p.locator('#shots button').nth(1).click();assert(!await p.locator('#seal').isVisible())
assert.deepEqual(proofs.map(x=>x.act),['tune',''],JSON.stringify(proofs));assert.ok(proofs[1].items.every(r=>r.gap<=5&&r.before>r.gap),JSON.stringify(proofs[1]))
// 点删除：校色前、校色后、摄影光三张都要从盘上删掉，不等过期。
const left=()=>fs.readdirSync(home+'/magic').filter(x=>/\.(jpg|png)$/.test(x))
assert.equal(left().length,2,'校过色的旧图没有当场删')
const gone=p.waitForResponse(r=>r.url().endsWith('/api/magic/forget'));await p.locator('#wipe').click();await gone
assert.deepEqual(left(),[],'点了删除还有图留着')
assert.deepEqual(bad,[])
console.log(card.split('\n').slice(0,5).join(' '));console.log('proof OK');await b.close()
