import {chromium} from '../xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:'chrome',headless:true})
try{
for(const width of [1366,390]){
 const p=await browser.newPage({viewport:{width,height:880}})
 p.setDefaultTimeout(3500)
 const errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 await p.goto(new URL('index.html',import.meta.url).href)
 const click=async s=>{await p.getByText(s,{exact:false}).first().click();assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))}
 await click('查看款式')
 await p.locator('img').evaluate(x=>x.decode())
 await click('查看试穿')
 await p.locator('video').evaluate(x=>x.play())
 await p.waitForFunction(()=>document.querySelector('video').currentTime>0)
 await click('个人购买')
 await p.getByText(/不发起交易/).waitFor()
 await click('批发询价')
 await p.getByText(/12-30/).first().waitFor()
 await click('模拟两色加急')
 await p.getByText(/赶得上/).waitFor()
 await click('核对草稿')
 await p.getByText(/QUO-26/).waitFor()
 await p.selectOption('select','V2')
 assert.equal(await p.locator('article a').count(),0)
 await click('返回制版')
 await p.getByText('待重新出图').waitFor()
 assert.deepEqual(errors,[])
 console.log(width,'OK')
}
}finally{await browser.close()}
