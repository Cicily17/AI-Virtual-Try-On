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
// 品类小标签带件数，再点一次是取消
const sort=t=>p.locator('#kinds button',{hasText:t}).click()
const hero=()=>p.locator('#hero').evaluate(x=>new URL(x.src).pathname)
const fits=async()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
const mirror=()=>p.locator('#mirror').evaluate(d=>d.open)
await p.goto(base)
// 从首页进来先是欢迎页：品牌故事、创始人照片和「走近帕阑蒂」，点进去后这次打开浏览器不再出；点顶部品牌标能回来看，Esc 关掉
await p.locator('#hello h1',{hasText:'择一事'}).waitFor()
await fits()
await click('走近帕阑蒂')
assert.equal(await p.locator('#hello').isHidden(),true)
await p.locator('#home').click();await p.locator('#hello').waitFor()
await p.keyboard.press('Escape');await p.locator('#hello').waitFor({state:'hidden'})
// 等服务端的本厂款摆上来
await p.locator('#rack button',{hasText:'驼色'}).waitFor()
await p.locator('#hero').evaluate(x=>x.decode())
await fits()
// 顶部三个栏目，右侧三个品类，预览上叠一张商品信息卡，底部是「AI 试穿这一件」和「购买」两个键，商品页不收顾客照片
assert.deepEqual(await p.locator('#tabs button').allInnerTexts(),['AI 试穿','AI 魔镜','AI 定制'])
// 分类：没有推荐、也没有标男女的款时，第一层只剩「全部」，整排不摆；第二层是有货的品类和件数
assert.equal(await p.locator('#shelves').isHidden(),true)
assert.deepEqual((await p.locator('#kinds button:visible').allInnerTexts()).map(t=>t.replace(/\s/g,'')),['羊绒衫5','大衣外套1','围巾1'])
assert.deepEqual(await p.locator('.stage button:visible').evaluateAll(a=>a.map(b=>b.textContent).filter(t=>/[一-龥]/.test(t))),['商品信息','AI 试穿这一件','购买'])
// 信息卡宽屏默认展开，窄屏收成一条；点一下换
assert.equal(await p.locator('#factsKey').getAttribute('aria-expanded'),String(width>1160))
assert.equal(await p.locator('#caption').isVisible(),width>1160)
await p.locator('#factsKey').click();assert.equal(await p.locator('#caption').isVisible(),width<=1160);await p.locator('#factsKey').click()
assert.equal(await p.locator('#tryCard').count(),0)
await p.locator('#tryState',{hasText:/试穿/}).waitFor()
assert.equal(await p.locator('#shop input[type=file]').count(),0)
// 没设推荐的公开试衣间也能进文化体验。两款不算商品，不混入羊绒示例或购买动作。
await p.getByRole('button',{name:/蒙古服饰体验/}).click()
assert.equal(await mirror(),true)
assert.match(await p.locator('#mirrorTitle').innerText(),/蒙古服饰体验.*非卖品/s)
assert.deepEqual(await p.locator('#picks button').allInnerTexts(),['绛红女款','藏蓝男款'])
for(const [i,style] of ['women','men'].entries()){
 if(i)await p.locator('#picks button').nth(i).click()
 assert.equal(await p.locator('#garment').getAttribute('src'),'/fit/catalog/mongol-'+style+'.jpg')
 await p.locator('#garment').evaluate(x=>x.decode())
 assert.equal(await p.locator('#mirror :is(#after,#auto,#replay):visible').count(),0)
 assert.equal(await p.locator('#preview').isVisible(),true)
 await fits()
}
assert.match(await p.locator('#costumeDetail').innerText(),/男款由 AI 生成/)
await p.locator('#shut').click()
assert.equal(await mirror(),false)
// 左右键看同一商品的不同款式：主款有模特图和平铺图
assert.equal(await hero(),'/model')
await p.locator('#next').click();assert.equal(await hero(),'/goods')
await p.keyboard.press('ArrowRight');assert.equal(await hero(),'/model')
// 只有一个款式的商品不摆左右键
await p.locator('#rack button',{hasText:'雾蓝'}).click()
assert.match(await p.locator('#heroName').innerText(),/雾蓝/)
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
await sort('外套');assert.match(await p.locator('#heroName').innerText(),/可可大衣/)
assert.equal(await p.locator('#rack button').count(),1)
await sort('外套');assert.equal(await p.locator('#rack button').count(),7)
await sort('围巾');assert.match(await p.locator('#heroName').innerText(),/围巾/)
await p.locator('#next').click();assert.match(await hero(),/scarf-grey/)
// 试衣镜弹窗：带着正在看的款式进去；没接 Xmax 时只能预览镜头和看录制示例；关掉回到商品页
await click('AI 试穿这一件')
assert.equal(await mirror(),true)
assert.equal(await p.locator('#mirrorTitle').innerText(),'AI 实时试穿')
assert.equal(await p.locator('#costumeDetail').isHidden(),true)
assert.match(await p.locator('#garment').evaluate(x=>x.src),/scarf-grey/)
assert.equal(await p.locator('#open').isHidden(),true)
await click('看录制示例')
await p.waitForFunction(()=>document.querySelector('#film').currentTime>0)
await p.locator('#shut').click()
assert.equal(await mirror(),false)
// 同品类有多件时，弹窗里可以直接换；Esc 也能关
await sort('羊绒衫');await click('AI 试穿这一件')
await p.locator('#picks button',{hasText:'雾蓝'}).click()
assert.match(await p.locator('#mbadge').innerText(),/雾蓝/)
await p.keyboard.press('Escape')
assert.equal(await mirror(),false)
await fits()
// 页面开着时改地址栏的 # 也换栏目
await p.route('**/api/magic/status',r=>r.fulfill({json:{live:true,code:false,wants:['女'],probe:{'C01/燕麦':'/goods'}}}))
await p.evaluate(()=>{location.hash='#magic'});await p.locator('#magic').waitFor()
await p.evaluate(()=>{location.hash=''});await p.locator('#shop').waitFor()
// AI 魔镜：传照片、点一下就出一套，先平光再摄影光，接着说就换（分析和出图用假数据，不花额度，照片是 AI 生成的模特图）
const asks=[],marks=[],jobs=[],item=(color,extra={})=>({id:'C01',name:'燕麦圆领',kind:'羊绒衫',color,src:'/goods',listing:false,offer:'',...extra})
const spots={white:[100,300],hair:true}
const set=(n,title,color)=>({n,title,why:[{k:'色彩',v:'燕麦和你的肤色都偏暖'}],partner:[{part:'下装',what:'深灰直筒羊毛裤'}],goods:[item(color)],jobs:{flat:'f'+n,studio:'s'+n}})
const self={color:{name:'柔秋',second:'柔夏',feel:'低饱和、优雅',palette:['#b59f89','#a98d80'],sure:true,traits:['肤色偏暖','深浅适中','对比柔和']},body:{facts:['肩比胯略宽'],goals:['弱化肩宽']},notes:['照片光线偏黄，颜色判断仅供参考。']}
await p.route('**/api/magic/read',r=>{asks.push(r.request().postDataJSON());r.fulfill(asks.length===1?{status:422,json:{error:'照片里要只有你一个人，换一张试试'}}:{json:{spots}})})
let flop=null
await p.route('**/api/magic/chat',r=>{if(!flop){flop=r.request().postDataJSON();return r.fulfill({status:502,json:{error:'魔镜走神了，请再说一次'}})}marks.push(r.request().postDataJSON());r.fulfill({json:marks.length===1?{text:'先试这套。',next:['太素了'],keep:[],profile:self,look:set(1,'燕麦日常','燕麦')}:marks.length===2?{text:'羊绒平铺晾干就好。',next:[],profile:self}:{text:'换了一套。',next:[],keep:[],profile:self,look:set(2,'灰调通勤','灰')}})})
// 第一套的摄影光第一次假装没画好；第二套的平光压一会儿，看等图时画面上是什么
let free;const slow=new Promise(ok=>free=ok)
await p.route('**/api/magic/render',async r=>{const id=r.request().postDataJSON().job;jobs.push(id)
 if(id==='s1'&&jobs.filter(x=>x==='s1').length===1)return r.fulfill({status:502,json:{error:'这张没画好，可以再试一次'}})
 if(id==='f2')await slow
 r.fulfill({json:{n:+id[1],light:id[0]==='f'?'flat':'studio',src:id[0]==='f'?'/model':'/goods',checked:true}})})
const gone=[]
await p.route('**/api/magic/forget',r=>{gone.push(r.request().postDataJSON().session);r.fulfill({json:{ok:true}})})
await click('AI 魔镜')
assert.equal(await p.locator('#shop').isHidden(),true)
// 一眼能懂：只有两个大按钮，没有别的要填；店里没有的那类不摆；点之前写明照片怎么用
await p.locator('#begin button[data-want="男"]').waitFor({state:'hidden'})
assert.equal(await p.locator('#begin :is(input,select,textarea)').count(),0)
assert.match(await p.locator('#begin').innerText(),/即同意[\s\S]*第三方 AI 服务[\s\S]*24 小时/)
await fits()
if(width>980)assert.equal(await p.locator('#magic .stage').evaluate(x=>Math.round(x.getBoundingClientRect().height)),await p.locator('#advice').evaluate(x=>Math.round(x.getBoundingClientRect().height)))
// 还没传照片就点：直接打开选照片，选好自动开始
const me=new URL('../demo/C01/C01-model.png',import.meta.url).pathname
const chooser=p.waitForEvent('filechooser');await click('搭女款');await (await chooser).setFiles(me)
// 照片不合适时说清楚哪里不行
await p.locator('#beginMsg',{hasText:'只有你一个人'}).waitFor()
assert.equal(asks[0].consent,true);assert.equal(asks[0].want,'女');assert.match(asks[0].photo,/^data:image\/jpeg;base64,/)
await click('搭女款')
// 第一句没送到：再试一次，量好的肤色照样带着；肤色取在脸上（不是毛衣、墙和头发），白色参照取在墙上，商品颜色也量好带上
await p.locator('#feed .bad',{hasText:'走神了'}).waitFor();await p.locator('#feed').getByRole('button',{name:'再试一次'}).click()
await p.locator('.sheet',{hasText:'燕麦日常'}).waitFor()
assert.deepEqual(marks[0],flop)
const face=marks[0].skin,tan=([r,g,b])=>r>g+20&&g>b+5
assert([...face.cheeks,face.forehead].every(tan)&&Math.max(...face.hair)<70&&Math.min(...face.white)>180&&!tan(face.white),JSON.stringify(face))
// 没有脸的图不量肤色，不拿别处的颜色充数
assert.equal(await p.evaluate(async()=>{const {skin}=await import('/fit/face.js'),c=document.createElement('canvas');c.width=600;c.height=800;const g=c.getContext('2d');g.fillStyle='#b59b81';g.fillRect(0,0,600,800);return skin(c,{white:null,hair:true})}),null)
assert.match(marks[0].tints['C01/燕麦'],/^#[0-9a-f]{6}$/)
// 一张卡里结论、理由、羊绒、搭配都有，搭配标明店里不卖；分析收着，点开才看
assert.match(await p.locator('.sheet',{hasText:'燕麦日常'}).innerText(),/先试这套[\s\S]*燕麦和你的肤色都偏暖[\s\S]*店里不卖：深灰直筒羊毛裤/)
assert.equal(await p.locator('.sheet').getByText('柔秋型').isVisible(),false)
await p.locator('.sheet summary').click();await p.locator('.sheet').getByText('柔秋型').waitFor()
// 两张都自动画：平光先出，摄影光没画好能再试
await p.locator('#you:not(.raw)').waitFor()
assert.match(await p.locator('#you').getAttribute('src'),/^blob:/);assert.equal(await p.locator('#steps').isHidden(),true)
await click('摄影光');await p.locator('#magicMsg',{hasText:'这张没画好'}).waitFor()
await p.locator('#magicMsg').getByRole('button',{name:'再试一次'}).click();await p.locator('#you[alt*="摄影光"]').waitFor()
assert.deepEqual(jobs,['f1','s1','s1'])
await fits()
// 问问题只回话；接着说就换一套，等图时留着上一张；之后的摄影光点了才画
await p.locator('#saying').fill('怎么洗');await click('发送');await p.locator('#feed').getByText('羊绒平铺晾干就好。').waitFor()
await p.locator('#saying').fill('太素了');await click('发送')
await p.locator('.sheet',{hasText:'灰调通勤'}).waitFor();await p.locator('#scan',{hasText:'正在画正面平光'}).waitFor()
assert.equal(await p.locator('#you.raw').count(),0);assert.equal(await p.locator('#wearSet').isHidden(),true)
free();await p.locator('#you[alt*="灰调通勤 正面平光"]').waitFor()
assert.deepEqual(jobs,['f1','s1','s1','f2'])
await click('摄影光');await p.locator('#you[alt*="灰调通勤 摄影光"]').waitFor()
// 试穿：「AI 试穿整套」从整套开始，卡片里「试穿这件」从那一件开始，同一面镜子里点小图就换
await click('AI 试穿整套')
assert.equal(await mirror(),true);assert.match(await p.locator('#mbadge').innerText(),/整套 · 灰调通勤/)
assert.deepEqual(await p.locator('#picks button').allInnerTexts(),['整套','羊绒衫'])
await p.locator('#picks button',{hasText:'羊绒衫'}).click();assert.match(await p.locator('#mbadge').innerText(),/燕麦圆领/)
await fits();await p.locator('#shut').click()
await p.locator('.sheet',{hasText:'灰调通勤'}).getByRole('button',{name:'试穿这件'}).click()
assert.match(await p.locator('#mbadge').innerText(),/燕麦圆领/);assert.equal(await p.locator('#picks .on').innerText(),'羊绒衫')
await p.locator('#shut').click()
// 交给试衣镜的整套参考图裁掉了脸
assert.deepEqual(await p.evaluate(async()=>{const {find,below}=await import('/fit/face.js'),im=await createImageBitmap(await (await fetch('/model')).blob()),c=document.createElement('canvas');c.width=im.width;c.height=im.height;c.getContext('2d').drawImage(im,0,0);const t=below(c);return [!!await find(c),await find(await t),(await t).height>im.height/2]}),[true,null,true])
// 删除：服务端和页面都清掉，回到第一步
await click('删除');await p.locator('#magicMsg',{hasText:'都删掉了'}).waitFor()
assert.deepEqual(gone,[asks[1].session]);assert.equal(await p.locator('#you').isHidden(),true);assert.equal(await p.locator('#begin').isVisible(),true)
await fits()
// DIY 定制：说一句话先给四个方向，挑一个接着改，两张图、试穿、登记（对话和出图用假数据，不花额度）
await p.route('**/api/diy/status',r=>r.fulfill({json:{live:true}}))
const talks=[],job=n=>({job:'j'+n,n,label:'回归围巾'+n,kind:'羊绒围巾'})
await p.route('**/api/diy/chat',r=>{talks.push(r.request().postDataJSON());r.fulfill({json:talks.length===1?{text:'先看四个方向。',jobs:[1,2,3,4].map(job),keep:['别太花'],next:['流苏短一点']}:{text:'流苏改短了。',jobs:[job(5)],keep:['别太花'],next:[]}})})
// 第 2 个方向第一次假装上游超时：那一格点一下原样再试
const renders=[]
const look=(n,flat='')=>({id:'ab12cd34ef56ab7'+n,n,label:'回归围巾'+n,line:'低调耐看',kind:'羊绒围巾',match:'灰大衣',points:['细格纹','长流苏'],colors:[{name:'雾灰',hex:'#9a9a98'}],src:'/fit/catalog/scarf-'+(n%2?'grey':'camel')+'.jpg',flat})
await p.route('**/api/diy/card',r=>r.fulfill({json:{job:'flat'}}))
await p.route('**/api/diy/render',r=>{const id=r.request().postDataJSON().job;renders.push(id)
 if(id==='j2'&&renders.filter(x=>x==='j2').length===1)return r.fulfill({status:502,json:{error:'这张图没出成'}})
 r.fulfill({json:id==='flat'?look(5,'/fit/catalog/scarf-grey.jpg'):look(+id.slice(1))})})
await click('AI 定制')
// 没开始时画架上是示例；宽屏上左右两块一样高，输入框里两个图标上下居中
await p.locator('#board',{hasText:'示例'}).waitFor()
await p.locator('deep-chat #text-input').waitFor()
const tall=s=>p.locator(s).evaluate(x=>Math.round(x.getBoundingClientRect().height))
if(width>980)assert.equal(await tall('#diy .stage'),await tall('#talk'))
assert.deepEqual(await p.locator('deep-chat').evaluate(x=>{const mid=e=>{const r=e.getBoundingClientRect();return r.top+r.height/2},q=s=>x.shadowRoot.querySelector(s),t=mid(q('#text-input-container'));return ['.inside-start','.inside-end'].map(s=>Math.abs(mid(q(s))-t)<1.5)}),[true,true])
assert.equal(await p.locator('#board .tile').count(),4)
await p.locator('deep-chat').getByText('送男朋友的格纹围巾，低调耐看').click()
await p.locator('deep-chat').getByText('先看四个方向。').waitFor()
await p.locator('.tile.bad',{hasText:'点这里再试'}).click()
await p.locator('#reel button[title="2 回归围巾2"]').waitFor()
assert.equal(await p.locator('.tile.ok').count(),4)
assert.equal(talks[0].seen,0)
assert.match(await p.locator('#keep').innerText(),/别太花/)
await fits()
// 挑第 3 个接着改：带上正在看的版号，改完存成第 5 版，前面的都还在
await p.locator('.tile',{hasText:'3 回归围巾3'}).click()
assert.equal(await p.locator('#lookName').innerText(),'回归围巾3')
await p.locator('deep-chat').getByText('流苏短一点').click()
await p.locator('#lookName',{hasText:'回归围巾5'}).waitFor()
assert.equal(talks[1].seen,3)
assert.equal(await p.locator('#reel button').count(),6)
// 介绍图排成 3:4 的一张图；同一版再看不重做
await click('介绍图')
await p.locator('#look.ad').waitFor()
assert.deepEqual(await p.locator('#look').evaluate(async x=>{await x.decode();return [x.naturalWidth,x.naturalHeight]}),[1080,1440])
await click('试穿图');await click('介绍图')
assert.equal(renders.filter(x=>x==='flat').length,1)
await fits()
// 试穿：各版都带进试衣镜，先试正在看的
await click('上身试穿')
assert.equal(await mirror(),true)
assert.match(await p.locator('#mbadge').innerText(),/回归围巾5/)
assert.equal(await p.locator('#picks button').count(),5)
await p.locator('#shut').click()
// 就要这件：弹窗带着设计图，留言可以不写；备注写明是新设计、带看图页地址；没留手机号先提醒；再点不会重复登记
const sent=[]
p.on('request',r=>{if(r.url().endsWith('/api/inquiry'))sent.push(r.postDataJSON())})
assert.equal(await p.locator('#phone').isHidden(),true)
await click('就要这件');await p.locator('#ask[open] #askTitle',{hasText:'就要这件 · 回归围巾5'}).waitFor()
assert.match(await p.locator('#askPic').getAttribute('src'),/scarf-grey/)
await fits()
await click('提交');await p.locator('#askMsg',{hasText:'11 位手机号'}).waitFor()
assert.equal(sent.length,0)
await p.locator('#phone').fill('138 0013 8000');await p.locator('#wish').fill('流苏再密一点')
await click('提交');await p.locator('#askMsg',{hasText:'已提交 · '}).waitFor()
await click('完成');assert.equal(await p.locator('#ask').evaluate(d=>d.open),false)
await click('已登记');await p.locator('#diyMsg',{hasText:'已经登记过了'}).waitFor()
assert.equal(sent.length,1)
assert.equal(sent[0].note,'DIY 新设计，未对应本厂款：回归围巾5（羊绒围巾），看图 '+base+'/look/ab12cd34ef56ab75 留言：流苏再密一点')
assert.equal(sent[0].phone,'13800138000')
// 连接断了说人话，下一句照样能发
await p.unroute('**/api/diy/chat')
await p.route('**/api/diy/chat',r=>r.abort())
await p.locator('deep-chat #text-input').click()
await p.keyboard.type('再来一条');await p.keyboard.press('Enter')
await p.locator('deep-chat').getByText('连接断了，请检查网络后再试').waitFor()
// 给设计师留言：同一个弹窗，不带图，要写一句话；手机号沿用刚才填的；关掉后对话还在
await click('给设计师留言');await p.locator('#ask[open] #askTitle',{hasText:'给设计师留言'}).waitFor()
assert.equal(await p.locator('#askPic').isHidden(),true)
assert.equal(await p.locator('#wish').getAttribute('placeholder'),'给设计师留言')
await click('提交');await p.locator('#askMsg',{hasText:'写一句'}).waitFor()
assert.equal(sent.length,1)
await p.locator('#wish').fill('测试袖长加 2 厘米')
await click('提交');await p.locator('#askMsg',{hasText:'已提交 · '}).waitFor()
assert.equal(sent.length,2);assert.equal(sent[1].note,'给设计师留言：测试袖长加 2 厘米');assert.equal(sent[1].kind,'定制');assert.equal(sent[1].phone,'13800138000')
await p.locator('#askShut').click()
await p.locator('deep-chat').getByText('流苏改短了。').waitFor()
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
// 出图服务没接通时照样能给设计师留言
await p.unroute('**/api/diy/status')
await p.route('**/api/diy/status',r=>r.fulfill({json:{live:false}}))
await p.goto(base+'/?from=leave#diy')
await p.locator('#chatHost',{hasText:'出图服务暂时没有接通'}).waitFor()
await click('给设计师留言');await p.locator('#wish').fill('测试衣长64厘米')
await click('提交');await p.locator('#askMsg',{hasText:'手机号'}).waitFor()
await p.locator('#phone').fill('13900139000')
await click('提交');await p.locator('#askMsg',{hasText:'已提交 · '}).waitFor()
await p.locator('#askShut').click()
assert.equal(await p.locator('deep-chat').count(),0)
// 从商户链接进来：只摆这个商户选的款
if(process.env.ORDOS_TEST_MERCHANT){
 await p.goto(base+'/?m='+process.env.ORDOS_TEST_MERCHANT+'&ch=抖音')
 await p.waitForFunction(()=>document.querySelector('#brand').textContent.includes('回归商户'))
 await p.locator('#rack button',{hasText:'燕麦'}).waitFor()
 assert.equal(await p.locator('#rack button',{hasText:'驼色'}).count(),0)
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
 release();await p.unroute('**/api/catalog')
 await p.waitForFunction(()=>document.querySelector('#brand').textContent.includes('回归副款商户'))
 await p.locator('#rack button.on',{hasText:'驼色'}).waitFor()
 assert.notEqual(await hero(),'/model')
 assert.equal(await p.locator('#next').isHidden(),true)
 await sort('外套');await sort('羊绒衫')
 assert.notEqual(await hero(),'/model')
 assert.equal(await p.locator('#heroName').innerText(),await p.locator('#rack button.on').innerText())
}
assert.deepEqual(errors,[])
console.log(width,'OK')
}
}finally{await browser.close()}
