// 采一件抖音商品页的公开资料，存进一个目录，给上架用。
//   node .claude/skills/shop-listing/collect.mjs <分享短链 v.douyin.com/… 或商品页链接 haohuo.jinritemai.com/…?id=…> <输出目录>
// 链接要用顾客分享出来的原样：自己拼的 ?id= 链接会被平台拦（「环境存在安全风险」），拦了就停，不换花样重试。
// 用本机 Chrome 无头、手机尺寸打开，不登录。页面上看得到的才采：标题、主图、参数、服务、店铺名、详情长图。
// 价格在不登录的网页上是打码的（如「3??」），照原样记下，不猜。
// 输出：raw/（页面接口的原始返回）、g1… 主图、d1… 详情长图、collected.json（整理好的字段，人或智能体再挑选成 info.json）。
import fs from 'node:fs'
import path from 'node:path'
const {chromium}=await import(new URL('../../../demo/xmax/node_modules/playwright-core/index.mjs',import.meta.url))
const [url,out]=process.argv.slice(2)
if(!/^https:\/\/(haohuo\.jinritemai\.com|v\.douyin\.com)\/[\w./?=&%-]+$/.test(url||'')||!out){console.error('用法：node collect.mjs <抖音分享短链或商品页链接> <输出目录>');process.exit(1)}
fs.mkdirSync(path.join(out,'raw'),{recursive:true})
const UA='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'
const got={}
let landed='',words=''
const browser=await chromium.launch({channel:'chrome',headless:true})
try{
 const ctx=await browser.newContext({viewport:{width:390,height:844},deviceScaleFactor:2,isMobile:true,hasTouch:true,userAgent:UA})
 const p=await ctx.newPage()
 p.on('response',async r=>{
  const u=r.url()
  const key=/promotion\/pack\/h5\//.test(u)?'h5':/promotion\/pack\/detail\//.test(u)?'detail':''
  if(key)try{got[key]=JSON.parse(await r.text())}catch{}
 })
 await p.goto(url,{waitUntil:'networkidle',timeout:40000}).catch(()=>{})
 await p.waitForTimeout(1500)
 await p.screenshot({path:path.join(out,'page.png')})
 // 详情和参数在往下滑时才加载；滚的是页内容器，不是窗口。
 for(let i=0;i<10&&!got.detail;i++){
  await p.evaluate(()=>[document.scrollingElement,...document.querySelectorAll('*')].forEach(e=>{if(e&&e.scrollHeight>e.clientHeight+20)e.scrollTop+=900}))
  await p.waitForTimeout(500)
 }
 landed=p.url();words=await p.locator('body').innerText().catch(()=>'')
}finally{await browser.close()}
if(!got.h5?.promotion_h5){
 console.error(/安全风险/.test(words)?'平台拦下了这次打开（「环境存在安全风险」）：请用抖音里「分享 → 复制链接」得到的原链接，别自己拼':/\/share\/(user|video)/.test(landed)?'这是主页或视频链接，不是商品链接：请在商品页点「分享 → 复制链接」':'没取到商品页数据：链接失效、商品下架，或页面要求登录')
 process.exit(1)
}
for(const k in got)fs.writeFileSync(path.join(out,'raw',k+'.json'),JSON.stringify(got[k],null,1))
const h5=got.h5.promotion_h5,detail=got.detail?.detail_info||{}
const texts=coms=>(coms||[]).filter(c=>c.type==='text').map(c=>c.text).join('')
const support=h5.product_support_info_data||{}
const gallery=(h5.head_figure_data?.media_list||[]).filter(m=>m.type==='image').flatMap(m=>m.content_list.map(c=>c.url))
const video=(h5.head_figure_data?.media_list||[]).filter(m=>m.type==='video').flatMap(m=>m.content_list.map(c=>c.url))
const params=(detail.product_format?.[0]?.format||[]).map(f=>[f.name,f.message.map(m=>m.desc).join('、')])
// 详情长图按原图整张取（接口给的是切片）。
const longs=[...new Set((detail.detail_imgs||[]).map(x=>x.uri))].map(uri=>{
 const [,w,h]=uri.match(/www(\d+)-(\d+)/)||[]
 return w?`https://p3-item.ecombdimg.com/img/${uri}~tplv-5mmsx3fupr-xy:0:0:${w}:${h}.jpeg`:''
}).filter(Boolean)
async function save(u,name){
 const r=await fetch(u,{headers:{'User-Agent':UA}})
 if(!r.ok)throw Error('图片下载失败 '+r.status+' '+u)
 const buf=Buffer.from(await r.arrayBuffer())
 const ext=buf.slice(8,12).toString()==='WEBP'?'webp':buf[0]===0x89?'png':'jpg'
 fs.writeFileSync(path.join(out,name+'.'+ext),buf);return name+'.'+ext
}
const files={gallery:[],detail:[]}
for(const [i,u] of gallery.entries())files.gallery.push(await save(u,'g'+(i+1)))
for(const [i,u] of longs.entries())files.detail.push(await save(u,'d'+(i+1)))
const collected={
 source:url,
 product:String(h5.basic_info_data?.product_id||''),
 collected:new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'}),
 title:h5.basic_info_data?.title_info?.title||'',
 price_shown:h5.basic_info_data?.price_info?.price?.min_price||'',
 shop:h5.shop_info?.basic_info?.shop_name||'',
 services:(support.safety_content?.safety_popup_content||[]).map(x=>x.title).filter(t=>!/享受上述/.test(t)),
 logistics:(support.logistics_content?.content_list||[]).map(x=>texts(x.coms)).filter(Boolean),
 params,
 gallery:files.gallery,
 detail:files.detail,
 video:video.length,
}
fs.writeFileSync(path.join(out,'collected.json'),JSON.stringify(collected,null,1))
console.log(JSON.stringify(collected,null,1))
