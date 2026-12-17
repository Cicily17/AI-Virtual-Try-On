// 商品上架：组织者台贴抖音、微信小店的分享文字 + 一张商品图 → 试衣间摆出这件 → 点「购买」出两个码 → 扫码页一键复制口令 → 下架后不再摆。
// 用隔离数据目录的那套服务跑（acceptance.sh 里的 ORDOS_PORT、ORDOS_DESK_PORT）。分享文字是编的样例。
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
import {mkdtempSync,copyFileSync,writeFileSync} from 'node:fs'
import {join} from 'node:path'
import {tmpdir} from 'node:os'
import {execFileSync} from 'node:child_process'
const room='http://127.0.0.1:'+(process.env.ORDOS_PORT||18765),desk='http://127.0.0.1:'+(process.env.ORDOS_DESK_PORT||18766)
const text='5:/ :6pm k@p.dN 09/04 【样例品牌 | 1234567纯山羊绒双面羊绒女大衣】长按此条消息，查看商品详情##AbCdEf12345##\n#微信小店://样例羊绒/AbCdEf123456'
const browser=await chromium.launch({channel:'chrome',headless:true})
try{
 const errors=[],watch=p=>{p.setDefaultTimeout(6000);p.on('pageerror',e=>errors.push(e.message));return p}
 // 组织者台：贴文字就认出品牌、货号、两个渠道，商品名和品类自动填上
 const d=watch(await browser.newPage({viewport:{width:1280,height:900}}))
 await d.goto(desk+'/operations#goods')
 await d.click('#newGoods summary')
 await d.locator('#paste').fill(text)
 await d.locator('#gFound',{hasText:'微信小店链接（样例羊绒）'}).waitFor()
 assert.match(await d.locator('#gFound').innerText(),/品牌 样例品牌.*货号 1234567.*抖音口令/)
 assert.equal(await d.locator('#gTitle').inputValue(),'纯山羊绒双面羊绒女大衣')
 assert.equal(await d.locator('#gKind').inputValue(),'羊绒外套')
 // 没图也能上架，列表标「待补图」；同一段文字再上一次不重复
 await d.locator('#gAdd').click();await d.locator('#gMsg',{hasText:'还没有商品图'}).waitFor()
 await d.locator('#gList td',{hasText:'待补图'}).waitFor()
 await d.locator('#paste').fill(text);await d.locator('#gFound',{hasText:'微信小店链接'}).waitFor()
 await d.locator('#gAdd').click();await d.locator('#gMsg',{hasText:'已经在售，没有重复上架'}).waitFor()
 assert.equal(await d.locator('#gList tr').count(),2)
 // 还没有图的不摆进试衣间
 {const p=await browser.newPage(),r=await p.request.post(room+'/api/catalog',{headers:{Origin:room},data:{}});assert.deepEqual((await r.json()).listings,[]);await p.close()}
 // 补图
 await d.locator('#gList input[type=file]').first().setInputFiles('web/fit/catalog/real_image4.png')
 await d.locator('#gList img').first().waitFor()
 assert(await d.locator('#gList img').first().evaluate(x=>x.complete&&x.naturalWidth>0))
 await d.getByRole('button',{name:'换图',exact:true}).waitFor()
 // 公开试衣间有在售商品时只摆在售的：分类有全部、女士（商品名带「女」），没有推荐、男士；只有一种品类时不再分第二层。
 // 商户链接照旧摆本厂款。上架的这件标明店铺在售；点购买出抖音、微信小店两个码，码指向本站扫码页
 let relay
 for(const width of [1366,390]){
  const p=watch(await browser.newPage({viewport:{width,height:880}}))
  await p.goto(room);await p.getByRole('button',{name:'走近帕阑蒂'}).click();await p.locator('#rack button',{hasText:'双面羊绒女大衣'}).waitFor()
  assert.equal(await p.locator('#rack button').count(),1)
  assert.deepEqual(await p.locator('#shelves button:visible').allInnerTexts(),['全部','女士'])
  assert.equal(await p.locator('#kinds').isHidden(),true)
  assert.equal(await p.locator('#offer').isHidden(),true)
  await p.getByRole('button',{name:'女士',exact:true}).click()
  await p.locator('#rack button',{hasText:'双面羊绒女大衣'}).click()
  assert.match(await p.locator('#heroNote').innerText(),/抖音、微信小店在售 · 价格以店铺页为准/)
  await p.getByRole('button',{name:'购买',exact:true}).click()
  await p.locator('#pay[open] #codes figure').nth(1).waitFor()
  assert.deepEqual(await p.locator('#codes figcaption b').allInnerTexts(),['抖音','微信小店'])
  const links=await p.locator('#codes a').evaluateAll(a=>a.map(x=>decodeURIComponent(new URL(x.href).pathname)))
  relay=links[0]
  assert.match(links[0],/^\/go\/[a-f0-9]{12}\/抖音$/);assert.match(links[1],/^\/go\/[a-f0-9]{12}\/微信小店$/)
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await p.locator('#payShut').click()
  if(width===390){
   // 扫码页（按微信里扫开的样子）：点一下复制口令，不去拉别的 App
   const ctx=await browser.newContext({viewport:{width:390,height:780},userAgent:'Mozilla/5.0 (iPhone) MicroMessenger/8.0'})
   await ctx.grantPermissions(['clipboard-read','clipboard-write'],{origin:room})
   const g=watch(await ctx.newPage())
   await g.goto(room+encodeURI(links[0]))
   assert.equal(await g.locator('h1').innerText(),'纯山羊绒双面羊绒女大衣')
   await g.getByRole('button',{name:'复制口令，打开抖音'}).click()
   await g.locator('#done',{hasText:'已复制'}).waitFor()
   assert.match(await g.evaluate(()=>navigator.clipboard.readText()),/##AbCdEf12345##/)
   await g.goto(room+encodeURI(links[1]))
   await g.getByRole('button',{name:'复制链接，去微信打开'}).click()
   assert.equal(await g.evaluate(()=>navigator.clipboard.readText()),'#微信小店://样例羊绒/AbCdEf123456')
   await ctx.close()
  }
  await p.close()
 }
 // 商户链接：照旧摆这家选的本厂款，在售的也在
 {
  const p=watch(await browser.newPage())
  await p.goto(room+'/?m='+process.env.ORDOS_TEST_MERCHANT);await p.locator('#rack button',{hasText:'燕麦'}).waitFor()
  assert(await p.locator('#culture').isHidden())
  assert.equal(await p.locator('#rack button',{hasText:'双面羊绒女大衣'}).count(),1)
  await p.close()
 }
 // 采来的资料：多张主图左右翻、颜色款式小图标、商品卡用店铺封面（第一张主图）、参数和服务；选了颜色，试穿和购买都带着这个颜色
 {
  const id=relay.split('/')[2],dir=mkdtempSync(join(tmpdir(),'info-'))
  copyFileSync('web/fit/catalog/scarf-camel.jpg',join(dir,'camel.jpg'));copyFileSync('web/fit/catalog/scarf-grey.jpg',join(dir,'grey.jpg'));copyFileSync('web/fit/catalog/image7.png',join(dir,'model.png'))
  writeFileSync(join(dir,'info.json'),JSON.stringify({collected:'2026-12-16',shop:'样例羊绒',gender:'女',price:'',
   params:[['面料','山羊绒 100%'],['产地','鄂尔多斯']],services:['7 天无理由退货','包邮'],
   gallery:[{file:'model.png',label:'模特上身',model:true},{file:'camel.jpg',label:'驼色'},{file:'grey.jpg',label:'雾灰'}],
   variants:[{name:'驼色',file:'camel.jpg',photo:'camel.jpg'},{name:'雾灰',file:'grey.jpg'}],try:'camel.jpg',raw:{note:'回归样例'}}))
  const out=JSON.parse(execFileSync('python3',['-B','-m','services.goods','info',id,dir]).toString())
  assert.equal(out.variants,2)
  const p=watch(await browser.newPage({viewport:{width:1366,height:880}}))
  await p.goto(room);await p.getByRole('button',{name:'走近帕阑蒂'}).click();await p.locator('#rack button',{hasText:'双面羊绒女大衣'}).waitFor()
  assert.match(await p.locator('#rack img').first().getAttribute('src'),new RegExp('/listing/'+id+'-model\\.png'))
  assert.match(await p.locator('#hero').getAttribute('src'),/-model\.png$/)
  assert.equal(await p.locator('#swatches button').count(),2)
  assert.match(await p.locator('#variantName').innerText(),/2 色 · 驼色/)
  assert.match(await p.locator('#specs').innerText(),/面料\s*山羊绒 100%[\s\S]*货号\s*1234567[\s\S]*服务\s*7 天无理由退货 · 包邮/)
  await p.locator('#next').click();assert.match(await p.locator('#badge').innerText(),/驼色　2 \/ 3/)
  await p.getByRole('button',{name:'雾灰',exact:true}).click()
  assert.match(await p.locator('#hero').getAttribute('src'),/-grey\.jpg$/)
  assert.equal(await p.locator('#badge').innerText(),'雾灰')
  await p.getByRole('button',{name:'AI 试穿这一件',exact:true}).click()
  assert.match(await p.locator('#garment').evaluate(x=>x.src),/-grey\.jpg$/)
  await p.keyboard.press('Escape')
  await p.route('**/api/shop',r=>r.fulfill({json:{shops:[{channel:'抖音',url:'https://v.douyin.com/abc/'}]}}))
  await p.getByRole('button',{name:'购买',exact:true}).click()
  await p.locator('#payName',{hasText:'选的是雾灰'}).waitFor()
  await p.locator('#payShut').click()
  // 定制询单：组织者台单独一行写联系电话，看图页地址是能点的链接
  const r=await p.request.post(room+'/api/inquiry',{headers:{Origin:room},data:{id:'9'.repeat(32),kind:'定制',counts:[0,0,0,0,0,0],phone:'13700137000',note:'DIY 新设计，看图 '+room+'/look/ab12cd34ef56ab75 留言：回归'}})
  assert.equal(r.status(),200)
  await d.goto(desk+'/operations#leads')
  const made=d.locator('#list article',{hasText:'13700137000'});await made.waitFor({timeout:9000});await made.locator('summary').click()
  assert.equal(await made.locator('a',{hasText:'设计图'}).getAttribute('href'),room+'/look/ab12cd34ef56ab75')
  assert.match(await made.innerText(),/联系电话　13700137000/)
  await p.close()
 }
 // 推荐和加微信优惠：组织者台点两下设好，试衣间默认停在「推荐」，商品卡、预览、购买弹窗都有入口；留手机号记成「优惠」线索，不进 ERP
 {
  await d.goto(desk+'/operations#goods')
  await d.getByRole('button',{name:'设为推荐',exact:true}).click()
  await d.getByRole('button',{name:'取消推荐',exact:true}).waitFor()
  d.once('dialog',x=>x.accept('4 折'));await d.getByRole('button',{name:'微信优惠',exact:true}).click()
  await d.locator('#gList td',{hasText:'在售 · 推荐 · 加微信 4 折'}).waitFor()
  const p=watch(await browser.newPage({viewport:{width:390,height:844}}))
  await p.goto(room);await p.getByRole('button',{name:'走近帕阑蒂'}).click()
  await p.locator('#shelves .on',{hasText:'推荐'}).waitFor()
  assert.deepEqual(await p.locator('#shelves button').allInnerTexts(),['推荐','全部','女士'])
  // 彩蛋独立于在售推荐。进出试衣镜后，商品、数量和优惠都不变。
  assert.equal(await p.locator('#count').innerText(),'1 件')
  await p.locator('#culture',{hasText:'非卖品'}).click()
  await p.locator('#mirror[open] #picks button',{hasText:'男款'}).click()
  assert(await p.locator('#after').isHidden())
  await p.locator('#shut').click()
  await p.locator('#shelves button',{hasText:'全部'}).click()
  assert(await p.locator('#culture').isHidden())
  await p.locator('#shelves button',{hasText:'推荐'}).click()
  assert(await p.locator('#culture').isVisible())
  assert.equal(await p.locator('#rack em').innerText(),'加微信 4 折')
  // 没配顾问二维码、微信号时只收手机号，不摆空的码框
  await p.getByRole('button',{name:'加微信享 4 折',exact:true}).click()
  await p.locator('#deal[open] #dealTitle',{hasText:'加微信好友，享 4 折'}).waitFor()
  assert.equal(await p.locator('#dealCode').isHidden(),true)
  await p.locator('#dealSend').click();await p.locator('#dealMsg',{hasText:'请填 11 位手机号'}).waitFor()
  await p.locator('#dealPhone').fill('136 0013 6000');await p.locator('#dealSend').click()
  await p.locator('#dealMsg',{hasText:'收到了'}).waitFor()
  assert.equal(await p.locator('#dealForm').isHidden(),true)
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await p.locator('#dealShut').click()
  await p.getByRole('button',{name:'购买',exact:true}).click()
  await p.locator('#payOffer').click();await p.locator('#deal[open]').waitFor()
  assert.equal(await p.locator('#pay').evaluate(x=>x.open),false)
  await p.close()
  await d.goto(desk+'/operations#leads')
  const lead=d.locator('#list article',{hasText:'13600136000'});await lead.waitFor({timeout:9000});await lead.locator('summary').click()
  assert.match(await lead.innerText(),/加微信享 4 折，在售款「样例品牌 纯山羊绒双面羊绒女大衣 货号 1234567」/)
  assert.equal(await lead.getByText(/交给|试算交期|接单排产/).count(),0)
  // 配了二维码和微信号的：弹窗摆码，微信号点一下就复制
  const ctx=await browser.newContext();await ctx.grantPermissions(['clipboard-read','clipboard-write'],{origin:room})
  const q=watch(await ctx.newPage())
  await q.route('**/api/catalog',async r=>{const x=await(await r.fetch()).json();x.contact={name:'样例顾问',qr:'/fit/brand/mark.png',wechat:'sample-wx'};r.fulfill({json:x})})
  await q.goto(room);await q.getByRole('button',{name:'走近帕阑蒂'}).click();await q.locator('#offer').click()
  assert(await q.locator('#dealQr').isVisible())
  await q.locator('#dealCopy').click();await q.locator('#dealMsg',{hasText:'已复制'}).waitFor()
  assert.equal(await q.evaluate(()=>navigator.clipboard.readText()),'sample-wx')
  await ctx.close()
 }
 // 下架：试衣间不再摆，扫码页也打不开
 await d.goto(desk+'/operations#goods')
 await d.getByRole('button',{name:'下架',exact:true}).first().click()
 await d.locator('#gList td',{hasText:'已下架'}).waitFor()
 const p=watch(await browser.newPage())
 await p.goto(room);await p.getByRole('button',{name:'走近帕阑蒂'}).click();await p.locator('#rack button',{hasText:'驼色'}).waitFor()
 assert.equal(await p.locator('#rack button',{hasText:'双面羊绒女大衣'}).count(),0)
 const gone=await p.request.get(room+encodeURI(relay))
 assert.equal(gone.status(),404)
 assert.deepEqual(errors,[])
 console.log('listing OK')
}finally{await browser.close()}
