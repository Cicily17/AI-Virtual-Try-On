// AI 试穿页：左边商品预览（左右键或手指滑动看同一商品的不同图，下面一排小图标换颜色款式），商品信息是叠在大图上的半透明卡片；
// 右边按分类选商品。试穿走弹窗 mirror.js。
import {openMirror,service,example} from '/fit/mirror.js'
const KINDS=['羊绒衫','羊绒外套','羊绒围巾','羊绒裤装','羊绒内衣','羊绒配饰']
// 品类小标签上的短名：整家店都是羊绒，不用每个都写。
const SHORT={羊绒衫:'羊绒衫',羊绒外套:'大衣外套',羊绒围巾:'围巾',羊绒裤装:'裤装',羊绒内衣:'内衣',羊绒配饰:'配饰'}
// 试衣镜只会换上衣、外套和围巾，内衣裤、手套这些先不给试穿。
const WEARABLE=['羊绒衫','羊绒外套','羊绒围巾']
// 分类两层。第一层先看什么、给谁穿；第二层是这一栏里有的品类，带件数，再点一次取消。没有货的都不摆，男女通用的两边都摆。
const SHELVES=[{label:'推荐',has:x=>x.pick},{label:'全部',has:()=>true},{label:'女士',has:x=>/女/.test(x.gender||'')},{label:'男士',has:x=>/男/.test(x.gender||'')},{label:'童装',has:x=>x.gender==='童'}]
const ALL=1
const inside=item=>SHELVES[shelf].has(item)&&(!sort||item.kind===sort)
// 本厂款由服务端的款式配置（services/scenario.json）给出，取不到时用下面这份。
// preset 是 Xmax 示范款，demo 是 AI 生成的示意款，两者都只供试穿，不在售。
// views 是同一商品的不同图（左右键切换）；model 标的是模特上身图、detail 是局部细节图，都不能当试穿参考图。
// variants 是颜色款式（预览下面的小图标）：src 是小图，photo 是这个颜色的大图（没有就放大小图）。
let catalog=[
 {label:'燕麦圆领',src:'/goods',desc:'C01-V1 · M 码样版　衣长 62 cm　半胸宽 56 cm　袖长 48 cm',code:'C01',kind:'羊绒衫',views:[{label:'模特上身',src:'/model',model:1},{label:'平铺细节',src:'/goods'}]},
 {label:'雾蓝开衫',src:'/fit/catalog/image6.png',desc:'Xmax 示范款 · 雾蓝渐变开衫与浅色衬衣',preset:1,kind:'羊绒衫'},
 {label:'珍珠白衫',src:'/fit/catalog/image7.png',desc:'Xmax 示范款 · 高领系带衬衫',preset:1,kind:'羊绒衫'},
 {label:'可可大衣',src:'/fit/catalog/real_image4.png',desc:'Xmax 示范款 · 棕色外套配浅色内搭',preset:1,kind:'羊绒外套'},
 {label:'格纹流苏围巾',src:'/fit/catalog/scarf-camel.jpg',desc:'AI 生成的示意款 · 仅供试穿和定制参考',demo:1,kind:'羊绒围巾',views:[{label:'驼色格',src:'/fit/catalog/scarf-camel.jpg'},{label:'雾灰格',src:'/fit/catalog/scarf-grey.jpg'}],variants:[{name:'驼色格',src:'/fit/catalog/scarf-camel.jpg'},{name:'雾灰格',src:'/fit/catalog/scarf-grey.jpg'}]}
]
// shelf、sort 是选中的第一层、第二层分类；pick 是选中的颜色款式（-1 没有），onPick 为真时大图显示这个颜色（它不在商品图里）。
let current=0,shelf=ALL,sort='',view=0,pick=-1,onPick=false,lead='C01',contact={}
const hero=$('#hero'),frame=hero.parentElement,say=$('#shopMsg')
const phone=matchMedia('(max-width:980px)'),wide=matchMedia('(min-width:1161px)')
// 推荐里的文化体验单独开镜，不进商品目录。顾客看整套示意照，开镜只上传无人物的服饰图。
const culture=$('#culture')
const firstShelf=()=>catalog.some(SHELVES[0].has)?0:ALL
culture?.addEventListener('click',()=>openMirror([
 {kind:'蒙古服饰',look:true,label:'绛红女款',show:'/fit/catalog/mongol-women.jpg',src:'/fit/catalog/mongol-women-ref.jpg',
  detail:'高冠两侧的珊瑚色珠串垂到肩头，银色流苏与绣花飘带沿衣襟展开。',
  say:'绛红色金边刺绣长袍、深蓝下摆、绣花高冠、额前珠帘和两侧垂至胸前的珊瑚色珠饰与银色流苏'},
 {kind:'蒙古服饰',look:true,label:'藏蓝男款',show:'/fit/catalog/mongol-men.jpg',src:'/fit/catalog/mongol-men-ref.jpg',
  detail:'金色回纹沿斜襟延伸，朱红腰带呼应帽顶红缨。男款由 AI 生成。',
  say:'藏蓝暗纹立领斜襟蒙古袍、金色织边和盘扣、朱红宽腰带、红缨翻边帽和黑色长靴'}
]))
const views=item=>item.views||[{label:item.preset?'示范图':item.listing?'店铺图':'平铺细节',src:item.src}]
// 试穿参考图：选了颜色就用这个颜色的图；否则用正在看的图，看的是模特图或细节图时用平铺图。
const reference=(item,i,p=-1)=>{const c=item.variants?.[p];if(c)return c.photo||c.src;const v=views(item)[i];return v&&!v.model&&!v.detail?v.src:item.src}
function show(){
 const item=catalog[current],all=views(item),v=all[view],colors=item.variants||[]
 // 翻到的图正好是某个颜色时，下面的小图标跟着选中它。
 if(!onPick){const same=colors.findIndex(c=>c.name===v.label);if(same>=0)pick=same}
 const c=onPick&&colors[pick]
 hero.src=c?c.photo||c.src:v.src
 hero.alt=item.label+' '+(c?c.name:v.label)
 // 平铺图是白底，和底色相乘就融进去；封面和模特图有自己的影棚底色，见下面的 hero.onload。
 hero.classList.toggle('flat',c?true:!v.model&&!(item.listing&&view===0))
 // 只有小图的颜色放大会糊，限制在画面中间一块。
 hero.classList.toggle('tile',!!c&&!c.photo)
 $('#badge').textContent=c?c.name:v.label+(all.length>1?'　'+(view+1)+' / '+all.length:'')
 $('#back').hidden=$('#next').hidden=all.length<2
 $('#heroName').textContent=item.label
 $('#heroNote').textContent=item.code?'本厂款 '+item.code:item.listing?item.channels.join('、')+'在售 · '+(item.price?'¥'+item.price+'，以店铺页为准':'价格以店铺页为准'):'示范款 · 仅供试穿，不在售'
 $('#offer').hidden=!item.offer
 $('#offer span').textContent='加微信享 '+item.offer
 $('#try').disabled=!!item.noimage||!WEARABLE.includes(item.kind)
 swatches(item)
 say.value=WEARABLE.includes(item.kind)?'':'这一类先不支持 AI 试穿，可以直接去店铺看。'
}
// 封面和模特图：取图左右两条边的颜色，从上到下铺成画框的底，图和画框接得上，看不到白方块。
const edge=Object.assign(document.createElement('canvas'),{width:2,height:6})
hero.onload=()=>{
 if(hero.classList.contains('flat'))return frame.style.background=''
 const g=edge.getContext('2d',{willReadFrequently:true}),w=hero.naturalWidth,h=hero.naturalHeight,strip=Math.max(1,w*.015)
 g.imageSmoothingQuality='high'
 g.drawImage(hero,0,0,strip,h,0,0,1,6);g.drawImage(hero,w-strip,0,strip,h,1,0,1,6)
 const side=x=>'linear-gradient('+[0,1,2,3,4,5].map(y=>'rgb('+g.getImageData(x,y,1,1).data.slice(0,3).join()+')').join()+')'
 frame.style.background=side(0)+' 0 0/50% 100% no-repeat,'+side(1)+' 100% 0/50% 100% no-repeat'
}
// 颜色款式小图标：选一个，大图换成这个颜色，试穿也用它。
function swatches(item){
 const colors=item.variants||[],box=$('#swatches')
 $('#variants').hidden=colors.length<2
 $('#variantName').textContent=colors.length+' 色'+(colors[pick]?' · '+colors[pick].name:'')
 if(box.owner!==item){
  box.owner=item
  box.replaceChildren(...colors.map((c,j)=>{
   const b=document.createElement('button'),img=document.createElement('img')
   img.src=c.src;img.alt='';b.title=c.name;b.setAttribute('aria-label',c.name);b.append(img)
   // 这个颜色的大图就在商品图里时直接翻到那张，页码还在；不在的单独显示。
   b.onclick=()=>{const at=c.photo?views(item).findIndex(v=>v.src===c.photo||v.label===c.name):-1;pick=j;onPick=at<0;if(at>=0)view=at;show()}
   return b
  }))
 }
 ;[...box.children].forEach((b,j)=>{b.classList.toggle('on',j===pick);b.setAttribute('aria-pressed',j===pick)})
}
function step(delta){
 const n=views(catalog[current]).length
 if(n<2)return
 onPick=false
 view=(view+n+delta)%n;show()
}
// 右边的分类和商品卡。商品卡用店铺里的封面图，顾客扫码进店看到的是同一张。
function rack(){
 const row=$('#rack'),held=row.contains(document.activeElement)
 shelves()
 // 没设推荐时，在公开试衣间的「全部」首页也能找到体验。
 if(culture)culture.hidden=!!(src.m||src.ep||sort||shelf!==firstShelf())
 row.replaceChildren()
 let n=0
 catalog.forEach((item,i)=>{
  if(!inside(item))return
  n++
  const btn=document.createElement('button'),pic=document.createElement('span'),img=document.createElement('img'),name=document.createElement('b')
  img.alt='';img.loading='lazy';img.src=item.cover||item.src
  pic.className='pic'+(item.cover?' photo':'');pic.append(img)
  if(item.pick&&SHELVES[shelf].label!=='推荐')pic.append(note('i','推荐'))
  name.textContent=item.label
  btn.append(pic,name)
  if(item.price)btn.append(note('small','¥'+item.price))
  if(item.offer)btn.append(note('em','加微信 '+item.offer))
  btn.title=item.label
  btn.setAttribute('aria-pressed',i===current)
  btn.classList.toggle('on',i===current)
  // 手机上商品卡在大图下面，选中后把大图滚回眼前。
  btn.onclick=()=>{choose(i);if(phone.matches)$('.stage').scrollIntoView({behavior:'smooth',block:'start'})}
  row.append(btn)
 })
 // 推荐只摆几件，后面接一个键去看整家店，免得以为只有这几件。
 if(SHELVES[shelf].label==='推荐'&&catalog.length>n){
  const more=note('button','看全部 '+catalog.length+' 件');more.className='more'
  more.onclick=()=>browse(ALL,'');row.append(more)
 }
 if(held)row.querySelector('.on')?.focus()
 $('#count').textContent=n+' 件'
 lucky.hidden=!live||worth().length<2
 const item=catalog[current]
 facts(item)
}
const note=(tag,text)=>{const el=document.createElement(tag);el.textContent=text;return el}
// 两层分类。第一层只剩「全部」时不摆；第二层只有一种品类时不摆，推荐本来就几件，也不再分。
function shelves(){
 const tabs=SHELVES.map((x,j)=>[x,j]).filter(([x])=>catalog.some(x.has))
 $('#shelves').hidden=tabs.length<2
 $('#shelves').replaceChildren(...tabs.map(([x,j])=>{
  const b=note('button',x.label);b.classList.toggle('on',j===shelf);b.setAttribute('aria-pressed',j===shelf)
  b.onclick=()=>browse(j,'');return b
 }))
 const here=catalog.filter(SHELVES[shelf].has),sorts=KINDS.filter(k=>here.some(x=>x.kind===k))
 $('#kinds').hidden=sorts.length<2||SHELVES[shelf].label==='推荐'
 $('#kinds').replaceChildren(...sorts.map(k=>{
  const b=note('button',SHORT[k]);b.append(note('i',here.filter(x=>x.kind===k).length))
  b.classList.toggle('on',k===sort);b.setAttribute('aria-pressed',k===sort)
  b.onclick=()=>browse(shelf,k===sort?'':k);return b
 }))
}
// 换分类：正在看的这件还在这一栏就不动它，不在就看这一栏的第一件。
function browse(j,k){
 const box=document.activeElement?.parentElement?.id,label=document.activeElement?.firstChild?.textContent
 shelf=j;sort=k
 if(inside(catalog[current]))rack();else choose(catalog.findIndex(inside))
 // 标签是重新摆的，键盘焦点还给刚点的那个。
 if(box==='shelves'||box==='kinds')[...$('#'+box).children].find(b=>b.firstChild.textContent===label)?.focus()
}
// 商品信息卡叠在大图上。宽屏默认展开，大图往左让；窄屏和手机上收成一条，只露最要紧的两项，点开再看全部。
let opened=null
function facts(item){
 const rows=[...(item.params||[])]
 if(item.listing){
  if(item.article)rows.push(['货号',item.article])
  if(item.services.length)rows.push(['服务',item.services.join(' · ')])
 }
 $('#specs').replaceChildren(...rows.flatMap(([k,v])=>[note('dt',k),note('dd',v)]))
 $('#caption').textContent=item.desc||''
 $('#facts').hidden=!rows.length&&!item.desc
 $('#facts').dataset.line=(item.params||[]).slice(0,2).map(x=>x[1]).join(' · ')||'商品信息'
 fold()
}
function fold(){
 const open=!$('#facts').hidden&&(opened??wide.matches)
 frame.classList.toggle('open',open)
 $('#factsKey').setAttribute('aria-expanded',open)
 $('#factsKey span').textContent=open?'商品信息':$('#facts').dataset.line
}
$('#factsKey').onclick=()=>{opened=!frame.classList.contains('open');fold()}
wide.onchange=()=>{opened=null;fold()}
// 换商品时默认选中试穿参考图那个颜色，大图从第一张商品图看起。
function choose(i){
 if(current===i)return
 current=i;view=0;onPick=false
 const item=catalog[i];pick=(item.variants||[]).findIndex(c=>c.photo&&c.photo===item.src)
 rack();show()
}
// 组织者台上架的在售商品：不是本厂款，购买出店铺码。
// 采过资料的：大图按主图组翻（第一张是店铺封面），试穿用平铺图或裁好的衣服图，颜色款式做小图标。
// pick 是推荐位，offer 是加微信好友的优惠（如「4 折」），都由上架命令设。
const goods=list=>list.map(x=>{
 const cover=x.cover||x.image||'',src=x.tryon||x.image||cover||'/fit/catalog/pending.svg'
 return {label:x.title,src,cover,noimage:!cover,kind:KINDS.includes(x.kind)?x.kind:KINDS[0],listing:x.id,channels:x.channels,
  article:x.article||'',gender:x.gender||'',price:x.price||'',params:x.params||[],services:x.services||[],pick:x.pick,offer:x.offer||'',
  views:x.gallery?.length?x.gallery:undefined,variants:x.variants?.length?x.variants:undefined}
})
function wardrobe(styles,main,list=[],only=false){
 const own=styles.map(s=>({
  label:s.style_name,src:s.image,code:s.style,kind:KINDS.includes(s.kind)?s.kind:KINDS[0],
  desc:s.revision+' · '+(s.desc||'')+(s.demo?'（演示数据，待换真款）':''),
  // 只有主款拍了模特上身图。
  views:s.style===main?[{label:'模特上身',src:'/model',model:1},{label:'平铺细节',src:s.image}]:undefined
 }))
 // 公开试衣间（不是商户链接、也不是带货链接进来的）有在售商品时只摆在售的；否则照旧摆本厂款、在售和示范款。
 catalog=only&&list.length?goods(list):[...own,...goods(list),...catalog.filter(x=>x.preset||x.demo)]
 // 录制示例拍的是本厂款 C01，只摆在售商品时和货对不上，不放。
 example(!(only&&list.length))
 lead=main;sort=''
 // 公开试衣间有推荐的先看推荐；商户链接和带货链接照旧从本厂款看起。
 shelf=only?firstShelf():ALL
 current=-1;choose(catalog.findIndex(inside))
}
$('#back').onclick=()=>step(-1)
$('#next').onclick=()=>step(1)
document.addEventListener('keydown',e=>{
 if($('#shop').hidden||$('#mirror').open||e.target.closest?.('input,textarea,select,[contenteditable]'))return
 if(e.key==='ArrowLeft')step(-1)
 if(e.key==='ArrowRight')step(1)
})
// 放大只动预览图，换款式或换商品时回到 100%。
let scale=100
function zoom(next){
 scale=Math.min(250,Math.max(100,next))
 hero.style.setProperty('--zoom',scale/100)
 $('#scale').textContent=scale+'%'
 $('#minus').disabled=scale===100
 $('#plus').disabled=scale===250
 if(scale===100)hero.style.removeProperty('--focus')
}
$('#minus').onclick=()=>zoom(scale-25)
$('#plus').onclick=()=>zoom(scale+25)
$('#scale').onclick=()=>zoom(100)
new MutationObserver(()=>zoom(100)).observe(hero,{attributes:true,attributeFilter:['src']})
// 手指左右滑换图；放大着看细节时不换。
let from
hero.ontouchstart=e=>{from=e.touches.length===1&&scale===100?e.touches[0]:null}
hero.ontouchend=e=>{
 const to=e.changedTouches[0]
 if(!from||Math.abs(to.clientX-from.clientX)<40||Math.abs(to.clientX-from.clientX)<1.5*Math.abs(to.clientY-from.clientY))return
 step(to.clientX<from.clientX?1:-1);from=null
}
hero.onpointermove=hero.onpointerdown=e=>{
 if(scale===100)return
 const r=hero.parentElement.getBoundingClientRect()
 const x=Math.max(0,Math.min(100,100*(e.clientX-r.left)/r.width))
 const y=Math.max(0,Math.min(100,100*(e.clientY-r.top)/r.height))
 hero.style.setProperty('--focus',x+'% '+y+'%')
}
// 购买：弹出这一款在抖音、微信小店的店铺商品码，顾客扫码去店里下单，这里不成交。
// 每款配了哪些渠道由服务端的款式配置（services/scenario.json 的 shop）决定；没配就照实说。
const HOW={'抖音':'打开抖音，用「扫一扫」','微信小店':'打开微信，用「扫一扫」'}
// 只有口令的店铺码指向本站中转页：扫开后一键复制口令，再去 App 里打开。
const RELAY={'抖音':'手机扫码，一键复制口令去抖音','微信小店':'手机扫码，一键复制链接去微信'}
let qr
const library=()=>qr||=new Promise((ok,fail)=>{const s=document.createElement('script');s.src='/fit/vendor/qrcode.js';s.onload=()=>{qrcode.stringToBytes=qrcode.stringToBytesFuncs['UTF-8'];ok()};s.onerror=()=>{qr=null;fail(Error('二维码组件没有加载出来'))};document.head.append(s)})
function picture(url){const q=qrcode(0,'M');q.addData(url);q.make();return q.createDataURL(6,12)}
async function pay(item,shops){
 if(shops.some(x=>x.url||x.go))await library()
 const color=item.listing&&item.variants?.[pick]
 $('#payPic').src=item.cover||item.src
 $('#payGoods').textContent=item.label
 $('#payName').textContent=(item.code?'本厂款 '+item.code:item.article?'货号 '+item.article:'')+(color?'　选的是'+color.name+'，下单时在店里选颜色':'')
 $('#payOffer').hidden=!item.offer
 $('#payOffer b').textContent=item.offer
 $('#codes').replaceChildren(...shops.map(x=>{
  const box=document.createElement('figure'),img=document.createElement('img'),cap=document.createElement('figcaption')
  box.className='code'
  const link=x.go?location.origin+x.go:x.url
  img.src=x.image||picture(link);img.alt=x.channel+'店铺商品码'
  const name=document.createElement('b'),how=document.createElement('small')
  name.textContent=x.channel;how.textContent=(x.go?RELAY:HOW)[x.channel]||'用手机扫码'
  cap.append(name,how);box.append(img,cap)
  if(link){const a=document.createElement('a');Object.assign(a,{href:link,target:'_blank',rel:'noopener',textContent:'去'+x.channel+'购买'});box.append(a)}
  return box
 }))
 // 从本机地址打开时码里也是本机地址，手机扫不开，照实提醒。
 $('#payLocal').hidden=!['127.0.0.1','localhost'].includes(location.hostname)
 $('#pay').showModal()
}
$('#payShut').onclick=()=>$('#pay').close()
$('#pay').onclick=e=>{if(e.target===$('#pay'))$('#pay').close()}
$('#payOffer').onclick=()=>{$('#pay').close();offer()}
// 加微信好友享优惠：配了顾问二维码就扫码，配了微信号就能复制；都没配或不方便扫的，留手机号由顾问来加。
// 二维码和微信号在 services/scenario.json 的 contact 里填。
const told={}
async function copy(text){
 try{await navigator.clipboard.writeText(text);return true}catch{}
 // 裸 IP 是 http，浏览器不给剪贴板接口，用老办法。
 const t=document.createElement('textarea');t.value=text;t.readOnly=true;t.style='position:fixed;opacity:0';$('#deal').append(t);t.select()
 try{return document.execCommand('copy')}catch{return false}finally{t.remove()}
}
function offer(){
 const item=catalog[current],color=item.variants?.[pick]
 if(!item.offer)return
 $('#dealTitle').textContent='加微信好友，享 '+item.offer
 $('#dealPic').src=item.cover||item.src
 $('#dealGoods').textContent=item.label
 $('#dealNote').textContent=[item.article&&'货号 '+item.article,color?.name].filter(Boolean).join(' · ')
 const code=contact.qr||'',direct=!!(code||contact.wechat)
 $('#dealCode').hidden=!direct
 $('#dealQr').hidden=!code;if(code)$('#dealQr').src=code
 $('#dealWho').textContent=contact.name||'定制顾问'
 $('#dealHow').textContent=code?(/MicroMessenger/i.test(navigator.userAgent)?'长按二维码，选「识别图中二维码」':phone.matches?'长按保存二维码，用微信「扫一扫」从相册选它':'用微信「扫一扫」'):''
 $('#dealCopy').hidden=!contact.wechat
 $('#dealCopy').textContent='复制微信号 '+(contact.wechat||'')
 $('#dealAsk').textContent=direct?'不方便扫码？留手机号，顾问来加你':'留个手机号，顾问来加你微信'
 $('#dealForm').hidden=!!told[item.listing]
 $('#dealMsg').value=told[item.listing]||''
 $('#deal').showModal()
}
$('#offer').onclick=offer
$('#dealShut').onclick=()=>$('#deal').close()
$('#deal').onclick=e=>{if(e.target===$('#deal'))$('#deal').close()}
$('#dealCopy').onclick=async()=>{$('#dealMsg').value=await copy(contact.wechat)?'已复制。打开微信，点「添加朋友」粘贴搜索。':'没复制上，请手动记下微信号 '+contact.wechat}
$('#dealForm').onsubmit=async e=>{
 e.preventDefault()
 const item=catalog[current],number=$('#dealPhone').value.replace(/\s|-/g,''),out=$('#dealMsg')
 if(!/^1[3-9]\d{9}$/.test(number)){$('#dealPhone').focus();return out.value='请填 11 位手机号。'}
 $('#dealSend').disabled=true
 try{
  await post('inquiry',{kind:'优惠',listing:item.listing,color:item.variants?.[pick]?.name||'',phone:number,id:newId()})
  out.value=told[item.listing]='收到了。顾问会用这个手机号加你微信，通过后告诉他想要哪一件。'
  $('#dealForm').hidden=true
 }catch(e){out.value=e.message==='请检查数量和需求说明'?'没有提交上，请稍后再试一次。':e.message}
 finally{$('#dealSend').disabled=false}
}
$('#buy').onclick=async()=>{
 const item=catalog[current]
 if(!item.code&&!item.listing)return say.value='这件是示范款，只供试穿，不在售。想要类似的可以去「AI 定制」。'
 $('#buy').disabled=true
 try{
  const x=await post('shop',item.listing?{listing:item.listing}:{code:item.code}).catch(()=>({}))
  if(x.shops?.length)return await pay(item,x.shops)
  say.value=item.code===lead?'店铺商品链接还没有接入，这里不能直接下单。':'这一款还没有上架店铺，这里不能直接下单。'
 }catch(e){say.value=e.message||'店铺码没有出来，请稍后再试。'}
 finally{$('#buy').disabled=false}
}
// 交给试衣镜的一件：i 是它在商品里的第几件，c 是选的颜色。
const after=x=>x.offer?{text:'喜欢这件？加微信享 '+x.offer,run:offer}:x.listing?{text:'喜欢这件？去店铺购买',run:()=>$('#buy').click()}:undefined
const one=(x,i,c)=>({label:x.label+(c?' · '+c.name:''),short:c?c.name:x.label,kind:x.kind,who:x.gender,preset:x.preset,
 src:c?c.photo||c.src:i===current?reference(x,view):reference(x,0),show:c||i===current&&!views(x)[view].model?undefined:x.cover,rough:!!c&&!c.photo,
 // 关镜去买或加微信时，商品页先切到刚试的那件、那个颜色。
 after:after(x)&&{...after(x),run:()=>{choose(i);if(c){pick=x.variants.indexOf(c);onPick=true;show()}after(x).run()}}})
// 弹窗里先排这件的其他颜色（有大图的才排，小图试出来会糊；正选着的颜色一定在），再排这一栏的其他商品，试穿中点一下就换。
$('#try').onclick=()=>{
 const item=catalog[current],picked=item.variants?.[pick]
 const colors=(item.variants||[]).filter(c=>c.photo||c===picked)
 const list=colors.length?colors.map(c=>one(item,current,c)):[one(item,current)]
 const start=Math.max(0,colors.indexOf(picked)),rest=[]
 catalog.forEach((x,i)=>{if(i!==current&&!x.noimage&&WEARABLE.includes(x.kind))(inside(x)?list:rest).push(one(x,i))})
 openMirror(list,start,rest)
}
// 首页直接点「让镜子帮我挑」：店里能试穿的都拿去比，先问挑女款还是男款。镜子没接通、或者只有一件时不摆。
const lucky=$('#lucky')||document.createElement('button')
let live=false
const worth=()=>catalog.map((x,i)=>({x,i})).filter(({x})=>!x.noimage&&WEARABLE.includes(x.kind))
lucky.onclick=()=>{
 const all=worth()
 openMirror(all.map(({x,i})=>one(x,i)),Math.max(0,all.findIndex(({i})=>i===current)),[],true)
}
// 魔镜的一套：整套排第一个，后面是里面的每一件，从点的那个开始试。
document.addEventListener('wear',({detail:{goods,look,id}})=>{
 const list=goods.flatMap(g=>{
  const i=catalog.findIndex(x=>(x.listing||x.code)===g.id),x=catalog[i]
  return !x||x.noimage||!WEARABLE.includes(x.kind)?[]:[{...one(x,i,x.variants?.find(c=>c.name===g.color)),short:SHORT[x.kind],id:g.id}]
 })
 if(look)list.unshift(look)
 openMirror(list,id?list.findIndex(x=>x.id===id):0)
})
// 魔镜里挑中的那件去购买：商品页先切到它和那个颜色，再照着点购买，弹窗盖在当前栏目上。
document.addEventListener('goods',({detail:d})=>{
 const i=catalog.findIndex(x=>(x.listing||x.code)===d.id)
 if(i<0)return
 // 不在当前分类里时切到「全部」，右边才有选中的那件，试衣镜的候选也按分类取。
 if(!inside(catalog[i])){shelf=ALL;sort='';rack()}
 choose(i)
 const j=(catalog[i].variants||[]).findIndex(c=>c.name===d.color)
 if(j>=0){pick=j;onPick=true;show()}
 $(d.act).click()
})
service.then(x=>{
 live=!!x.live;lucky.hidden=!live||worth().length<2
 $('#tryDot').classList.toggle('green',!!x.live)
 $('#tryState').textContent=x.live?'可以开始试穿':'实时试穿暂未接通'
 $('#tryHint').textContent=x.live?'对着摄像头实时换上，效果仅供看款':'可以先预览镜头'
}).catch(()=>{$('#tryState').textContent='服务未就绪';$('#tryHint').textContent='请稍后再试'})
// 等服务端给出商品再摆，免得先闪出示范款或这家商户没选的主款；取不到时只摆示范款。
let ready=false
if(src.m)catalog=catalog.filter(x=>!x.code)
zoom(100)
const settle=()=>{if(!ready){ready=true;current=-1;choose(0)}}
post('catalog').then(x=>{
 contact=x.contact||{}
 if(x.merchant)$('#brand').textContent=x.merchant+'　 /　 绒都商户'
 // 商户以服务端认出的为准（代号写错时当作没有商户）；带货链接（ep）讲的是本厂款，照旧摆。
 if(x.styles?.length){ready=true;wardrobe(x.styles,x.style,x.listings||[],!x.merchant&&!src.ep)}
 settle()
}).catch(settle)
