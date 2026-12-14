import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:'chrome',headless:true})
try{
for(const width of [1366,390]){
const p=await browser.newPage({viewport:{width,height:880}})
p.setDefaultTimeout(4500)
const errors=[]
p.on('pageerror',e=>errors.push(e.message))
await p.goto('http://127.0.0.1:'+(process.env.ORDOS_PORT||18765))
await p.locator('#hero').evaluate(x=>x.decode())
assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
const click=t=>p.getByRole('button',{name:t,exact:true}).click()
await click('平铺细节');await click('观看换装对比')
await p.waitForFunction(()=>document.querySelector('video').currentTime>0)
assert.equal(await p.locator('#open').isDisabled(),true)
await p.locator('#rack button',{hasText:'雾蓝'}).click()
assert.match(await p.locator('#styleName').innerText(),/雾蓝/)
assert.equal(await p.locator('input[type=file]').count(),0)
await click('男装')
await p.locator('#hero').evaluate(x=>x.decode())
assert.match(await p.locator('#styleName').innerText(),/岩灰/)
await click('女装')
await p.locator('summary').click()
await click('批发询价');await p.getByLabel('燕麦M').fill('240')
await p.getByText('暂无实拍图').waitFor();await p.locator('#due').fill('2026-12-26')
await p.locator('textarea').fill('演示测试，呼和浩特，12月26日')
await click('登记需求');await p.getByText(/已登记/).waitFor()
const prev=await p.locator('output').innerText()
await click('登记需求');assert.equal(await p.locator('output').innerText(),prev)
await click('商家定制');await p.locator('textarea').fill('测试衣长64厘米')
await click('登记需求');await p.getByText(/已登记/).waitFor()
// 换到另一个本厂款，询单表跟着换颜色和尺码
await click('男装');await click('批发询价');await p.getByLabel('岩灰L').fill('30')
await p.locator('textarea').fill('演示测试，男装半拉链')
await click('登记需求');await p.getByText(/已登记/).waitFor()
// 从商户链接进来：只摆这个商户选的款，询单记在商户名下
if(process.env.ORDOS_TEST_MERCHANT){
 await p.goto('http://127.0.0.1:'+(process.env.ORDOS_PORT||18765)+'/?m='+process.env.ORDOS_TEST_MERCHANT+'&ch=抖音')
 await p.waitForFunction(()=>document.querySelector('#brand').textContent.includes('回归商户'))
 await p.locator('#rack button',{hasText:'燕麦'}).waitFor()
 assert.equal(await p.locator('#rack button',{hasText:'驼色'}).count(),0)
 await p.locator('summary').click()
 await click('批发询价');await p.getByLabel('燕麦M').fill('12')
 await p.locator('textarea').fill('演示测试，商户链接')
 await click('登记需求');await p.getByText(/已登记/).waitFor()
}
assert.deepEqual(errors,[])
console.log(width,'OK')
}
}finally{await browser.close()}
