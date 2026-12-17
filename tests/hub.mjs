// 暖城多味页面回归：企业从展示平台申请入驻、贡献者从社区报名接单，运营在后台通过、选定，公开页随之变化。
// 会往数据里写，只对隔离实例跑：ORDOS_HUB_DATA=$(mktemp -d) ORDOS_HUB_PORT=18769 python -m services.hub
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
const port=process.env.ORDOS_HUB_PORT
assert(port&&port!=='18768','只对隔离实例跑：设 ORDOS_HUB_PORT（不是 18768）')
// ORDOS_HUB_PREFIX：模拟服务器上挂在 /nuancheng 下面（nginx 去掉前缀再转发）。
const base='http://127.0.0.1:'+port+(process.env.ORDOS_HUB_PREFIX||''), shots=process.env.SHOTS
const browser=await chromium.launch({channel:'chrome',headless:true})
const errors=[]
try{
for(const width of [1366,390]){
 const p=await browser.newPage({viewport:{width,height:860}})
 p.setDefaultTimeout(4000)
 p.on('pageerror',e=>errors.push(e.message))
 const fits=async()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'横向溢出 '+width)
 const fill=async(o)=>{for(const [k,v] of Object.entries(o)){const el=p.locator(`#dlg [name="${k}"]`);(await el.evaluate(e=>e.tagName))==='SELECT'?await el.selectOption(v):await el.fill(v)}}
 const tag=width>500?'d':'m', org='测试企业'+tag, who='测试工作室'+tag
 // 展示平台首页：帕阑蒂 AI 试衣间在首屏，链到线上
 await p.goto(base+'/')
 await p.locator('.hero h1').waitFor(); await fits()
 assert.equal(await p.locator('.frame').count(),1)
 // 封面和企业标志都要加载出来（挂在 /nuancheng 下面时走的是相对路径）
 await p.waitForLoadState('networkidle')
 for(const selector of ['.studio-art','.frame img','.showroom .logo img']){
  assert(await p.locator(selector).first().evaluate(x=>x.complete&&x.naturalWidth>0),'图片没加载出来 '+selector)
 }
 await p.getByRole('button',{name:'企业申请入驻'}).click()
 // 必填没填：提示，不提交
 await p.locator('#dlg [data-submit]').click()
 assert.match(await p.locator('#dlg .err').textContent(),/企业名称/)
 await fill({name:org,industry:'羊绒纺织',intro:'源头工厂',person:'王经理',phone:'13800000000'})
 await p.locator('#dlg [data-submit]').click()
 await p.locator('#dlg .done').waitFor()
 await p.locator('#dlg [data-close]').click()
 // 社区：找一个征集中的需求报名
 await p.locator('.switch a',{hasText:'贡献者社区'}).click()
 await p.locator('.cband h1').waitFor(); await fits()
 await p.locator('.filters button',{hasText:'征集中'}).click()
 await p.locator('.need').first().click()
 await p.locator('.track').waitFor(); await fits()
 const title=await p.locator('.detail h1').textContent()
 await p.getByRole('button',{name:'报名接单'}).click()
 await fill({name:who,message:'两周交付',person:'李',phone:'13900000000'})
 await p.locator('#dlg [data-submit]').click()
 await p.locator('#dlg .done').waitFor()
 await p.locator('#dlg [data-close]').click()
 if(shots) await p.screenshot({path:`${shots}/e2e-${tag}-need.png`,fullPage:true})
 // 贡献者页：企业可以直接邀请
 await p.goto(base+'/#/people'); await p.locator('.person').first().waitFor(); await fits()
 await p.locator('.person [data-invite]').first().click()
 await p.locator('#dlg h2',{hasText:'邀请对接'}).waitFor()
 await p.keyboard.press('Escape')
 // 工具独立投稿，展示前须由后台核实署名。
 const tool='口播分镜助手'+tag
 await p.locator('.cband [data-open="tool"]').click()
 await fill({title:tool,author:'投稿人'+tag,summary:'拆分拍摄脚本',tags:'分镜，脚本',link:'https://example.com/storyboard',person:'李',phone:'13900000000'})
 await p.locator('#dlg [data-submit]').click()
 await p.locator('#dlg .done').waitFor()
 await p.locator('#dlg [data-close]').click()
 await p.locator('.switch [href="#/tools"]').click()
 await p.locator('.tool-entry').first().waitFor()
 assert.equal(await p.locator('.tool-entry',{hasText:tool}).count(),0)

 // 运营后台：工作台有待办，通过入驻、选定报名
 const a=await browser.newPage({viewport:{width:Math.max(width,1100),height:860}})
 a.setDefaultTimeout(4000); a.on('pageerror',e=>errors.push(e.message))
 await a.goto(base+'/admin')
 await a.locator('tr',{hasText:tool}).click()
 await a.locator('[data-review="已发布"]').click()
 await a.locator('#err',{hasText:'认证'}).waitFor()
 await a.selectOption('#drawer [name="person_id"]','rongxu')
 await a.locator('[data-review="已发布"]').click()
 await a.locator('#drawer .st',{hasText:'已发布'}).waitFor()
 await a.keyboard.press('Escape')
 await p.reload()
 await p.locator('.tool-entry',{hasText:tool}).locator('h2 a').click()
 await p.locator('.tool-detail').waitFor()
 assert.equal(await p.locator('.tool-choices a').getAttribute('href'),'https://example.com/storyboard')
 assert.equal(await p.locator('.tool-by').getAttribute('href'),'#/person/rongxu')
 await p.locator('.tool-choices [data-invite]').click()
 await p.locator('#dlg header',{hasText:'绒序团队'}).waitFor()
 assert((await p.inputValue('#dlg textarea[name=message]')).includes(tool))
 await p.keyboard.press('Escape')
 await a.locator('#nav [data-view="tools"]').click()
 await a.locator('tr',{hasText:tool}).click()
 await a.locator('[data-review="已下线"]').click()
 await a.locator('#drawer .st',{hasText:'已下线'}).waitFor()
 await p.reload()
 await p.locator('.empty',{hasText:'已下线'}).waitFor()
 await a.keyboard.press('Escape')
 await a.locator('#nav [data-view="home"]').click()
 await a.locator('tr',{hasText:org}).click()
 await a.locator('#drawer.open').waitFor()
 if(shots&&tag==='d') await a.screenshot({path:`${shots}/e2e-admin-org.png`})
 await a.locator('#drawer').getByRole('button',{name:'通过入驻'}).click()
 await a.locator('#drawer .st',{hasText:'已入驻'}).waitFor()
 await a.locator('#nav [data-view="bids"]').click()
 await a.locator('tr',{hasText:who}).click()
 await a.locator('#drawer').getByRole('button',{name:'选定这位'}).click()
 await a.locator('#drawer .st',{hasText:'已选定'}).waitFor()
 await a.locator('#nav [data-view="needs"]').click()
 await a.locator('tr',{hasText:title}).click()
 await a.locator('#drawer .st',{hasText:'对接中'}).waitFor()
 if(shots&&tag==='d') await a.screenshot({path:`${shots}/e2e-admin-need.png`})
 await a.close()

 // 公开页随之变化：企业出现在入驻企业里，需求显示承接的贡献者
 await p.goto(base+'/#/orgs'); await p.locator('.org',{hasText:org}).waitFor()
 await p.goto(base+'/#/community'); await p.locator('.need',{hasText:title}).click()
 await p.locator('.detail h2',{hasText:'承接的贡献者'}).waitFor()
 assert.equal(await p.locator('[data-bid]').count(),0,'对接中的需求不能再报名')
 await p.close()
}
assert.deepEqual(errors,[])
console.log('hub pages ok')
}finally{await browser.close()}
