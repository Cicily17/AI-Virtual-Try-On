import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:'chrome',headless:true})
try{
for(const width of [1320,390]){
const p=await browser.newPage({viewport:{width,height:870}})
p.setDefaultTimeout(16000)
const errors=[]
p.on('pageerror',e=>errors.push(e.message))
const click=t=>p.getByRole('button',{name:t,exact:true}).first().click()
await p.goto('http://127.0.0.1:'+(process.env.ORDOS_DESK_PORT||18766))
await p.locator('#go').waitFor()
const check=async()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
await check()
if(process.env.SCREEN){
 await p.screenshot({path:'/tmp/desk'+width+'.png'})
 await click('制作与审核')
 await p.waitForFunction(()=>document.querySelector('video')?.duration>1,null,{timeout:120000})
 await check()
 await p.goto('http://127.0.0.1:18765')
 await p.locator('#hero').evaluate(el=>el.decode())
 await p.screenshot({path:'/tmp/shop'+width+'.png'})
}else{
 await p.locator('#online').uncheck()
 await click('抖音')
 await p.locator('#q').fill('通勤')
 await p.locator('#go').click()
 await p.getByText(/1 个平台/).waitFor()
 await click('全平台')
 await click('调整并重新调研')
 await p.getByText(/9 个平台/).waitFor()
 await check()
 await p.locator('#q').fill('火星观测站')
 await click('调整并重新调研')
 await p.getByText(/未找到直接匹配/).waitFor()
 assert.equal(await p.locator('section.grid:visible button[data-pick]').count(),0)
 await p.locator('#q').fill('通勤')
 await click('调整并重新调研')
 await click('采用选中原句')
 assert.match(await p.locator('textarea').first().inputValue(),/闺蜜/)
 await click('生成本地小样与分镜包')
 await p.waitForFunction(()=>document.querySelector('video')?.duration>1,null,{timeout:120000})
 await check()
 await click('复盘')
 await p.locator('summary').click()
 await p.locator('#file').setInputFiles({name:'test.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify([0,1].map(i=>({channel:'抖音',account:'测试',post:'a',at:'2026-12-1'+i+'T12:00:00Z',episode:'',views:40+10*i,actions:8}))))})
 await click('导入快照')
 await p.getByText(/增量 10/).waitFor()
}
assert.deepEqual(errors,[])
console.log('内容',width,'OK')
}
}finally{await browser.close()}
