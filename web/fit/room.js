// AI 试穿页：左边商品预览（左右键看同一商品的不同图，下面一排小图标换颜色款式），右边按分类选商品。试穿走弹窗 mirror.js。
import {openMirror,service} from '/fit/mirror.js'
const KINDS=['羊绒衫','羊绒外套','羊绒围巾']
// 顶部分类：全部、女士、男士，再按品类。商品少时先看「全部」；没有货的分类不摆。男女通用的两边都摆。
const FILTERS=[{label:'全部'},{label:'女士',gender:'女'},{label:'男士',gender:'男'},...KINDS.map(k=>({label:k,kind:k}))]
const fits=(item,f)=>f.kind?item.kind===f.kind:f.gender?item.gender===f.gender||item.gender==='男女':true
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
// shelf 是顶部选中的分类；pick 是选中的颜色款式（-1 没有），onPick 为真时大图显示这个颜色。
let current=0,shelf=0,view=0,pick=-1,onPick=false,lead='C01'
const hero=$('#hero'),say=$('#shopMsg')
const views=item=>item.views||[{label:item.preset?'示范图':item.listing?'店铺图':'平铺细节',src:item.src}]
// 试穿参考图：选了颜色就用这个颜色的图；否则用正在看的图，看的是模特图或细节图时用平铺图。
const reference=(item,i,p=-1)=>{const c=item.variants?.[p];if(c)return c.photo||c.src;const v=views(item)[i];return v&&!v.model&&!v.detail?v.src:item.src}
function show(){
 const item=catalog[current],all=views(item),v=all[view],colors=item.variants||[]
 // 翻到的图正好是某个颜色时，下面的小图标跟着选中它。
 if(!onPick){const same=colors.findIndex(c=>c.name===v.label);if(same>=0)pick=same}
 const c=onPick&&colors[pick]
 hero.src=c?c.photo||c.src:v.src
 hero.classList.toggle('flat',c?true:!v.model)
 // 只有小图的颜色放大会糊，限制在画面中间一块。
 hero.classList.toggle('tile',!!c&&!c.photo)
 $('#badge').textContent=c?c.name:v.label+(all.length>1?'　'+(view+1)+' / '+all.length:'')
 $('#back').hidden=$('#next').hidden=all.length<2
 $('#heroName').textContent=item.label
 $('#heroNote').textContent=item.code?'本厂款 '+item.code:item.listing?[item.store||'店铺',item.price&&'¥'+item.price,'在售'].filter(Boolean).join(' · '):'示范款 · 仅供试穿，不在售'
 swatches(item)
 say.value=''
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
   b.onclick=()=>{pick=j;onPick=true;show()}
   return b
  }))
 }
 ;[...box.children].forEach((b,j)=>{b.classList.toggle('on',j===pick);b.setAttribute('aria-pressed',j===pick)})
}
function step(delta){
 const n=views(catalog[current]).length
 if(n<2)return
 // 正显示颜色大图时，左右键回到商品图，从当前这张接着翻。
 if(onPick){onPick=false;show();return}
 view=(view+n+delta)%n;show()
}
function rack(){
 const row=$('#rack'),held=row.contains(document.activeElement)
 row.replaceChildren()
 catalog.forEach((item,i)=>{
  if(!fits(item,FILTERS[shelf]))return
  const btn=document.createElement('button'),img=document.createElement('img')
  // 货架小图用平铺的商品图（thumb），模特图缩小后看不清是哪件。
  img.alt='';img.src=item.thumb||item.src
  btn.append(img,item.label)
  btn.setAttribute('aria-pressed',i===current)
  btn.classList.toggle('on',i===current)
  btn.onclick=()=>choose(i)
  row.append(btn)
 })
 if(held)row.querySelector('.on')?.focus()
 select('#kinds',shelf)
 $('#styleName').textContent=catalog[current].label
 $('#caption').textContent=catalog[current].desc
 specs(catalog[current])
 // 询价表跟着选中的本厂款换颜色和尺码；选的是示范款时款号为空。
 $('#styleName').dataset.code=catalog[current].code||''
 document.dispatchEvent(new CustomEvent('style',{detail:catalog[current].code||''}))
}
// 在售商品的参数：价格、面料、尺寸、产地这些顾客最先要看的，采来的资料里排在前面。
function specs(item){
 const box=$('#specs'),rows=item.listing?[['价格',item.price?'¥'+item.price:'以店铺页为准'],...(item.params||[])]:[]
 if(item.services?.length)rows.push(['服务',item.services.join(' · ')])
 box.hidden=!item.params?.length
 box.replaceChildren(...rows.flatMap(([k,v])=>{const dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=k;dd.textContent=v;return [dt,dd]}))
}
// 换商品时默认选中试穿参考图那个颜色，大图从第一张商品图看起。
function choose(i){
 if(current===i)return
 current=i;view=0;onPick=false
 const item=catalog[i];pick=(item.variants||[]).findIndex(c=>c.photo&&c.photo===item.src)
 rack();show()
}
;[...$('#kinds').children].forEach((b,j)=>b.onclick=()=>{
 if(shelf===j)return
 const first=catalog.findIndex(x=>fits(x,FILTERS[j]))
 if(first<0)return
 shelf=j
 if(fits(catalog[current],FILTERS[j]))rack();else choose(first)
})
// 组织者台上架的在售商品：不是本厂款，没有批发询价，购买出店铺码。
// 采过资料的：大图按主图组翻，货架用平铺小图，试穿用平铺图，颜色款式做小图标。
const goods=list=>list.map(x=>{
 const src=x.tryon||x.image||'/fit/catalog/pending.svg'
 return {label:x.title,src,thumb:x.thumb||src,noimage:!x.tryon&&!x.image,kind:KINDS.includes(x.kind)?x.kind:KINDS[0],listing:x.id,store:[x.brand,x.shop].filter(Boolean).join(' · '),
  gender:x.gender||'',price:x.price||'',params:x.params||[],services:x.services||[],
  views:x.gallery?.length?x.gallery:undefined,variants:x.variants?.length?x.variants:undefined,
  desc:[x.brand,x.article&&'货号 '+x.article].filter(Boolean).join(' · ')+'　店铺在售，点「购买」扫码去'+x.channels.join('、')+'下单'+(x.collected?'。资料采自店铺页（'+x.collected+'）':'')}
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
 lead=main
 current=-1;shelf=0;choose(0)
}
// 没有货的分类不摆出来，「全部」一直在。
function shelves(){[...$('#kinds').children].forEach((b,j)=>b.hidden=j>0&&!catalog.some(x=>fits(x,FILTERS[j])))}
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
 $('#payName').textContent=item.label+'　'+(item.code?'本厂款 '+item.code:item.store||'店铺在售')+(color?'　选的是'+color.name+'，下单时在店里选颜色':'')
 $('#codes').replaceChildren(...shops.map(x=>{
  const box=document.createElement('figure'),img=document.createElement('img'),cap=document.createElement('figcaption')
  box.className='code'
  const link=x.go?location.origin+x.go:x.url
  img.src=x.image||picture(link);img.alt=x.channel+'店铺商品码'
  const name=document.createElement('b'),how=document.createElement('small')
  name.textContent=x.channel;how.textContent=(x.go?RELAY:HOW)[x.channel]||'用手机扫码'
  cap.append(name,how);box.append(img,cap)
  if(link){const a=document.createElement('a');Object.assign(a,{href:link,target:'_blank',rel:'noopener',textContent:x.go?'在这台手机上打开':'在'+x.channel+'打开'});box.append(a)}
  return box
 }))
 // 从本机地址打开时码里也是本机地址，手机扫不开，照实提醒。
 $('#payLocal').hidden=!['127.0.0.1','localhost'].includes(location.hostname)
 $('#pay').showModal()
}
$('#payShut').onclick=()=>$('#pay').close()
$('#pay').onclick=e=>{if(e.target===$('#pay'))$('#pay').close()}
$('#buy').onclick=async()=>{
 const item=catalog[current]
 if(!item.code&&!item.listing)return say.value='这件是示范款，只供试穿，不在售。想要类似的可以去「DIY 定制」。'
 $('#buy').disabled=true
 try{
  const x=await post('shop',item.listing?{listing:item.listing}:{code:item.code}).catch(()=>({}))
  if(x.shops?.length)return await pay(item,x.shops)
  say.value=item.code===lead?'店铺商品链接还没有接入，这里不能直接下单。批量采购请走「批发询价」。':'这一款还没有上架店铺，这里不能直接下单。批量采购请走「批发询价」。'
 }catch(e){say.value=e.message||'店铺码没有出来，请稍后再试。'}
 finally{$('#buy').disabled=false}
}
// 弹窗里带上同品类的其他商品，试穿中可以直接换。
$('#try').onclick=()=>{
 // 还没补商品图的在售商品不能试穿：没有衣服图可给 AI。
 if(catalog[current].noimage)return say.value='这件还没有商品图，补上图才能试穿。'
 const same=catalog.flatMap((x,i)=>fits(x,FILTERS[shelf])&&(!x.noimage||i===current)?[i]:[])
 const color=catalog[current].variants?.[pick]
 openMirror(same.map(i=>({label:catalog[i].label+(i===current&&color?' · '+color.name:''),kind:catalog[i].kind,preset:catalog[i].preset,src:i===current?reference(catalog[i],view,pick):reference(catalog[i],0)})),same.indexOf(current))
}
service.then(x=>{
 $('#tryDot').classList.toggle('green',!!x.live)
 $('#tryState').textContent=x.live?'可以开始试穿':'实时试穿暂未接通'
 $('#tryHint').textContent=x.live?'对着摄像头实时换上这一件':'可以预览镜头，或看录制示例'
}).catch(()=>{$('#tryState').textContent='服务未就绪';$('#tryHint').textContent='请检查本机服务'})
// 从商户链接进来的，等服务端给出这家选的款再摆，免得先闪出这家没选的主款；取不到时只摆示范款。
// 等服务端给出商品再摆，免得先闪出示范款或这家商户没选的主款；取不到时只摆示范款。
let ready=false
if(src.m)catalog=catalog.filter(x=>!x.code)
zoom(100)
const settle=()=>{if(!ready){ready=true;current=-1;choose(0)}shelves()}
post('catalog').then(x=>{
 if(x.merchant)$('#brand').textContent=x.merchant+'　 /　 绒都商户'
 // 商户以服务端认出的为准（代号写错时当作没有商户）；带货链接（ep）讲的是本厂款，照旧摆。
 if(x.styles?.length){ready=true;wardrobe(x.styles,x.style,x.listings||[],!x.merchant&&!src.ep)}
 settle()
}).catch(settle)
