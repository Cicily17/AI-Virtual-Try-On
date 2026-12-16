import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:'chrome',headless:true})
const base='http://127.0.0.1:'+(process.env.ORDOS_PORT||18765)
try{
for(const width of [1366,390]){
const p=await browser.newPage({viewport:{width,height:880}})
p.setDefaultTimeout(4500)
const errors=[]
p.on('pageerror',e=>errors.push(e.message))
const click=t=>p.getByRole('button',{name:t,exact:true}).click()
const hero=()=>p.locator('#hero').evaluate(x=>new URL(x.src).pathname)
const fits=async()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
const mirror=()=>p.locator('#mirror').evaluate(d=>d.open)
await p.goto(base)
// 等服务端的本厂款摆上来
await p.locator('#rack button',{hasText:'驼色'}).waitFor()
await p.locator('#hero').evaluate(x=>x.decode())
await fits()
// 顶部三个栏目，右侧三个品类，预览底部是「AI 试穿这一件」和「购买」两个键，商品页不收顾客照片
assert.deepEqual(await p.locator('#tabs button').allInnerTexts(),['AI 试穿','批发询价','DIY 定制'])
// 分类：全部一直在；没有标男女的款时不摆女士、男士
assert.deepEqual(await p.locator('#kinds button:visible').allInnerTexts(),['全部','羊绒衫','羊绒外套','羊绒围巾'])
assert.deepEqual(await p.locator('.stage button:visible').evaluateAll(a=>a.map(b=>b.textContent).filter(t=>/[一-龥]/.test(t))),['AI 试穿这一件','购买'])
assert.equal(await p.locator('#tryCard').count(),0)
await p.locator('#tryState',{hasText:/试穿/}).waitFor()
assert.equal(await p.locator('#shop input[type=file]').count(),0)
// 左右键看同一商品的不同款式：主款有模特图和平铺图
assert.equal(await hero(),'/model')
await p.locator('#next').click();assert.equal(await hero(),'/goods')
await p.keyboard.press('ArrowRight');assert.equal(await hero(),'/model')
// 只有一个款式的商品不摆左右键
await p.locator('#rack button',{hasText:'雾蓝'}).click()
assert.match(await p.locator('#styleName').innerText(),/雾蓝/)
assert.equal(await p.locator('#next').isHidden(),true)
// 示范款不卖；店铺链接只对应主款，其他本厂款说还没上架，主款没配链接时照实说。回话就在购买按钮旁边，手机上不用翻
await click('购买');await p.getByText(/示范款，只供试穿/).waitFor()
assert(await p.locator('.stage #shopMsg').evaluate(x=>{const r=x.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight}))
await p.locator('#rack button',{hasText:'岩灰'}).click()
await click('购买');await p.getByText(/这一款还没有上架店铺/).waitFor()
await p.locator('#rack button',{hasText:'燕麦'}).click()
await click('购买');await p.getByText(/店铺商品链接还没有接入/).waitFor()
// 配了店铺的款：弹出各渠道的店铺码，链接生成二维码，码图直接摆；关掉回到商品页
await p.route('**/api/shop',r=>r.fulfill({json:{shops:[{channel:'抖音',url:'https://v.douyin.com/abc/'},{channel:'微信小店',image:'/fit/catalog/scarf-grey.jpg'}]}}))
await click('购买');await p.locator('#pay[open] #codes figure').first().waitFor()
assert.deepEqual(await p.locator('#codes figcaption b').allInnerTexts(),['抖音','微信小店'])
assert.match(await p.locator('#codes img').first().getAttribute('src'),/^data:image\/gif/)
assert.equal(await p.locator('#codes a').getAttribute('href'),'https://v.douyin.com/abc/')
assert(await p.locator('#codes img').first().evaluate(x=>x.complete&&x.naturalWidth>100))
await fits()
await p.locator('#payShut').click()
assert.equal(await p.locator('#pay').evaluate(d=>d.open),false)
await p.unroute('**/api/shop')
// 三个品类各有商品，围巾有两个配色
await click('羊绒外套');assert.match(await p.locator('#styleName').innerText(),/可可大衣/)
await click('羊绒围巾');assert.match(await p.locator('#styleName').innerText(),/围巾/)
await p.locator('#next').click();assert.match(await hero(),/scarf-grey/)
// 试衣镜弹窗：带着正在看的款式进去；没接 Xmax 时只能预览镜头和看录制示例；关掉回到商品页
await click('AI 试穿这一件')
assert.equal(await mirror(),true)
assert.match(await p.locator('#garment').evaluate(x=>x.src),/scarf-grey/)
assert.equal(await p.locator('#open').isHidden(),true)
await click('看录制示例')
await p.waitForFunction(()=>document.querySelector('#film').currentTime>0)
await p.locator('#shut').click()
assert.equal(await mirror(),false)
// 同品类有多件时，弹窗里可以直接换；Esc 也能关
await click('羊绒衫');await click('AI 试穿这一件')
await p.locator('#picks button',{hasText:'雾蓝'}).click()
assert.match(await p.locator('#mbadge').innerText(),/雾蓝/)
await p.keyboard.press('Escape')
assert.equal(await mirror(),false)
await fits()
// 页面开着时改地址栏的 # 也换栏目
await p.evaluate(()=>{location.hash='#wholesale'});await p.locator('#wholesale').waitFor()
await p.evaluate(()=>{location.hash=''});await p.locator('#shop').waitFor()
// 批发询价：同一份内容重复登记只记一次
await click('批发询价')
assert.equal(await p.locator('#shop').isHidden(),true)
await p.getByLabel('燕麦M').fill('240')
await p.getByText('暂无实拍图').waitFor();await p.locator('#due').fill('2026-12-26')
await p.locator('#note').fill('演示测试，呼和浩特，12月26日')
await click('登记需求');await p.locator('#quoteMsg',{hasText:'已登记'}).waitFor()
const prev=await p.locator('#quoteMsg').innerText()
await click('登记需求');await p.waitForTimeout(300)
assert.equal(await p.locator('#quoteMsg').innerText(),prev)
// 下拉换到另一个本厂款，询价表跟着换颜色和尺码
await p.locator('#quoteStyle').selectOption('C02')
await p.getByLabel('岩灰L').fill('30')
await p.locator('#note').fill('演示测试，男装半拉链')
await click('登记需求');await p.locator('#quoteMsg',{hasText:'已登记'}).waitFor()
// 在试穿页选了本厂款，询价表也跟着换
await click('AI 试穿');await p.locator('#rack button',{hasText:'驼色'}).click();await click('批发询价')
assert.equal(await p.locator('#quoteStyle').inputValue(),'C03')
await p.getByLabel('驼色M').waitFor()
await fits()
// DIY 定制：对话组件里说需求，出图后试穿、交给版师（对话和出图用假数据，不花额度）
await p.route('**/api/diy/status',r=>r.fulfill({json:{live:true}}))
await p.route('**/api/diy/chat',r=>r.fulfill({json:{text:'好的，按格纹出图。',job:'j1',title:'回归格纹围巾',kind:'羊绒围巾'}}))
// 第一次出图假装上游超时：对话里给「再试一次」，原请求重发后出图
let renders=0
await p.route('**/api/diy/render',r=>renders++?r.fulfill({json:{id:'ab12cd34ef56ab78',src:'/fit/catalog/scarf-grey.jpg',label:'回归格纹围巾',kind:'羊绒围巾'}}):r.fulfill({status:502,json:{error:'这张图没出成，可以再发一次或换个说法'}}))
await click('DIY 定制')
await p.locator('deep-chat #text-input').click()
await p.keyboard.type('格纹羊绒围巾，带流苏');await p.keyboard.press('Enter')
await p.getByText('好的，按格纹出图。').waitFor()
await p.getByText('这张图没出成').waitFor()
await click('再试一次')
await click('立即试穿')
assert.equal(renders,2)
assert.equal(await mirror(),true)
assert.match(await p.locator('#mbadge').innerText(),/回归格纹围巾/)
assert.match(await p.locator('#garment').evaluate(x=>x.src),/scarf-grey/)
await p.locator('#shut').click()
// 交给版师：备注写明是新设计、带效果图完整地址；再点不会重复登记
const sent=[]
p.on('request',r=>{if(r.url().endsWith('/api/inquiry'))sent.push(r.postDataJSON())})
// 定制要留手机号：没留先提醒，不登记
await click('交给版师打样');await p.locator('deep-chat').getByText(/先在对话框下面留一个手机号/).waitFor()
assert.equal(sent.length,0)
await p.locator('#phone').fill('13800138000')
await click('交给版师打样');await p.locator('deep-chat').getByText(/「回归格纹围巾」已登记 · /).waitFor()
await click('交给版师打样');await p.locator('deep-chat').getByText(/已经登记过了/).waitFor()
assert.equal(sent.length,1)
assert.equal(sent[0].note,'DIY 新设计，未对应本厂款：回归格纹围巾（羊绒围巾），效果图 '+base+'/fit/catalog/scarf-grey.jpg')
assert.equal(sent[0].phone,'13800138000')
// 连接断了说人话，下一句照样能发
await p.unroute('**/api/diy/chat')
await p.route('**/api/diy/chat',r=>r.abort())
await p.locator('deep-chat #text-input').click()
await p.keyboard.type('再来一条');await p.keyboard.press('Enter')
await p.locator('deep-chat').getByText('连接断了，请检查网络后再试').waitFor()
// 不出图，直接留言：记在选中的本厂款名下；回到对话时前面的内容还在
await click('不出图，直接留言给版师')
await p.locator('#leaveWhy',{hasText:'C03'}).waitFor()
await p.locator('#wish').fill('测试袖长加 2 厘米')
await click('留言给版师');await p.locator('#leaveMsg',{hasText:'已登记'}).waitFor()
assert.equal(sent.length,2);assert.equal(sent[1].code,'C03');assert.equal(sent[1].kind,'定制')
await click('回到对话出图')
await p.locator('deep-chat').getByText('好的，按格纹出图。').waitFor()
await fits()
// 对外开放设了试衣码：第一句先问码并带上；码不对时下一句重新问
await p.unroute('**/api/diy/status');await p.unroute('**/api/diy/chat')
await p.route('**/api/diy/status',r=>r.fulfill({json:{live:true,code:true}}))
const codes=[]
await p.route('**/api/diy/chat',r=>{codes.push(r.request().postDataJSON().code);r.fulfill(codes.length>1?{json:{text:'想要什么颜色？'}}:{status:403,json:{error:'试衣码不正确'}})})
const asked=[]
p.on('dialog',d=>{asked.push(d.message());d.accept(asked.length>1?'2468':'0000')})
await p.goto(base+'/?from=code#diy')
const turn=async(say,reply,nth=0)=>{
 await p.locator('deep-chat #text-input').click()
 await p.keyboard.type(say);await p.keyboard.press('Enter')
 await p.locator('deep-chat').getByText(reply).nth(nth).waitFor()
}
await turn('围巾','试衣码不正确');await turn('羊绒围巾','想要什么颜色？');await turn('驼色','想要什么颜色？',1)
assert.deepEqual(codes,['0000','2468','2468']);assert.equal(asked.length,2)
// 出图服务没接通时退回留言表，定制要求照样能交给版师
await p.unroute('**/api/diy/status')
await p.route('**/api/diy/status',r=>r.fulfill({json:{live:false}}))
await p.goto(base+'/?from=leave#diy')
await p.locator('#leaveWhy',{hasText:/出图服务暂时没有接通.*C01/}).waitFor()
assert.equal(await p.locator('#leaveSwitch').isHidden(),true)
await p.locator('#wish').fill('测试衣长64厘米')
await click('留言给版师');await p.locator('#leaveMsg',{hasText:'手机号'}).waitFor()
await p.locator('#phone').fill('13900139000')
await click('留言给版师');await p.locator('#leaveMsg',{hasText:'已登记'}).waitFor()
assert.equal(await p.locator('deep-chat').count(),0)
// 从商户链接进来：只摆这个商户选的款，询单记在商户名下
if(process.env.ORDOS_TEST_MERCHANT){
 await p.goto(base+'/?m='+process.env.ORDOS_TEST_MERCHANT+'&ch=抖音')
 await p.waitForFunction(()=>document.querySelector('#brand').textContent.includes('回归商户'))
 await p.locator('#rack button',{hasText:'燕麦'}).waitFor()
 assert.equal(await p.locator('#rack button',{hasText:'驼色'}).count(),0)
 await click('批发询价');await p.getByLabel('燕麦M').fill('12')
 assert.equal(await p.locator('#quoteStyle option').count(),2)
 await p.locator('#note').fill('演示测试，商户链接')
 await click('登记需求');await p.locator('#quoteMsg',{hasText:'已登记'}).waitFor()
}
// 商户没选主款：首屏和换品类后都不摆主款模特图，也没有可切的款式
if(process.env.ORDOS_TEST_MERCHANT_SIDE){
 // 这家的款还没取回来时，不先摆出它没选的主款
 let release
 const held=new Promise(r=>release=r)
 await p.route('**/api/catalog',async r=>{await held;r.continue()})
 await p.goto(base+'/?m='+process.env.ORDOS_TEST_MERCHANT_SIDE)
 await p.waitForTimeout(300)
 assert.equal(await p.locator('#hero').getAttribute('src'),null)
 assert.equal(await p.locator('#rack button').count(),0)
 assert.equal(await p.locator('#quoteStyle option').count(),0)
 release();await p.unroute('**/api/catalog')
 await p.waitForFunction(()=>document.querySelector('#brand').textContent.includes('回归副款商户'))
 await p.locator('#rack button.on',{hasText:'驼色'}).waitFor()
 assert.notEqual(await hero(),'/model')
 assert.equal(await p.locator('#next').isHidden(),true)
 await click('羊绒外套');await click('羊绒衫')
 assert.notEqual(await hero(),'/model')
 assert.equal(await p.locator('#styleName').innerText(),await p.locator('#rack button.on').innerText())
}
assert.deepEqual(errors,[])
console.log(width,'OK')
}
}finally{await browser.close()}
