// DIY 定制：左边画架看图，右边和设计师聊。对话界面是开源组件 Deep Chat（/fit/vendor，MIT），对话和出图走 /api/diy（services/diy.py）。
// 首轮给四个方向，之后在正在看的那一版上接着改，每改一次存一版。一版两张图：试穿图可以直接上身，介绍图由 card.js 排版。
// 「就要这件」和「给设计师留言」是同一个弹窗：留言、手机号、联系人二维码，前者多带一张设计图。
import {openMirror} from '/fit/mirror.js'
import {card} from '/fit/card.js'
// 不用 crypto.randomUUID：服务器走 http 时浏览器不给它
const sid=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')
// looks 是全部设计稿：n 编号、job 出图请求、state 是 wait/ok/bad，出好后带图和文字。
// cur 是正在看的编号（0 没有）；wide 是并排看的那几版；side 0 试穿图、1 介绍图。
const looks=[]
let cur=0,wide=[],side=0,hints=[]
let chat,mounted=false,locked=false,code=''
const narrow=matchMedia('(max-width:980px)'),now=()=>looks.find(v=>v.n===cur),msg=$('#diyMsg')
const make=(tag,set={},...kids)=>{const e=Object.assign(document.createElement(tag),set);e.append(...kids);return e}
async function call(path,data={}){
 const r=await fetch('/api/diy/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...data,session:sid})}).catch(()=>{throw Error('连接断了，请检查网络后再试')})
 const x=await r.json().catch(()=>({}))
 if(!r.ok)throw Object.assign(Error(x.error||'定制服务暂时不可用，请稍后再试'),{status:r.status})
 return x
}
// 图案先在本机缩到 1024 以内再传，省流量也省模型额度。
async function shrink(file){
 const img=await createImageBitmap(file).catch(()=>{throw Error('这张图片读不出来，请换一张 JPG 或 PNG')})
 const ratio=Math.min(1,1024/Math.max(img.width,img.height)),canvas=document.createElement('canvas')
 canvas.width=Math.round(img.width*ratio);canvas.height=Math.round(img.height*ratio)
 const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0,canvas.width,canvas.height)
 return canvas.toDataURL('image/jpeg',.85)
}
// Deep Chat 把顾客这一句交过来：纯文字是 {messages}，带图是 FormData（files 加 message1）。
async function handler(body,signals){
 try{
  let text='',files=[]
  if(body instanceof FormData){
   files=body.getAll('files').filter(f=>f instanceof File)
   for(const [k,v] of body)if(/^message\d+$/.test(k))try{text=JSON.parse(v).text||''}catch{}
  }else text=body?.messages?.at(-1)?.text||''
  const images=[]
  for(const f of files.slice(0,3))images.push(await shrink(f))
  // 对外开放时要现场试衣码，和开镜试穿是同一个；输错了下一句重新问。
  if(locked&&!code)code=prompt('请输入现场试衣码')||''
  const x=await call('chat',{text,images,seen:now()?.state==='ok'?cur:0,code:locked?code:undefined})
  await signals.onResponse({text:x.text})
  if(x.jobs)take(x)
 }catch(e){
  if(e.status===403)code=''
  signals.onResponse({error:e.message||'定制服务暂时不可用，请稍后再试'})
 }
}
// 新的一轮：几个方向就并排摆开等图；只改一版时先留着原来那张，新图到了再换上。
function take(x){
 hints=x.next||[]
 $('#keep').hidden=!x.keep?.length
 $('#keep').textContent='一直记着：'+(x.keep||[]).join(' · ')
 const fresh=x.jobs.map(j=>({...j,state:'wait'}))
 looks.push(...fresh)
 if(fresh.length>1||!now()){wide=fresh.map(v=>v.n);cur=0}else wide=[]
 side=0;msg.value=''
 chat.disableSubmitButton(true)
 show()
 if(narrow.matches)$('#easel').scrollIntoView({behavior:'smooth',block:'center'})
 fresh.forEach(v=>draw(v,fresh.length===1))
}
async function draw(v,jump){
 v.state='wait';show()
 try{Object.assign(v,await call('render',{job:v.job}),{state:'ok'});if(jump&&!wide.length)cur=v.n}
 // 上游偶尔超时：请求服务端还留着，原样再试不会重画已经出好的。额度用完或请求失效（4 开头）就不给再试。
 catch(e){Object.assign(v,{state:'bad',why:e.message||'这张图没出成',final:e.status>=400&&e.status<500})}
 show()
 if(looks.some(v=>v.state==='wait'))return
 chat.disableSubmitButton(false)
 // 图都到了，给几个可以直接点的改法。
 if(hints.length)chat.addMessage({role:'ai',html:'<div class="deep-chat-temporary-message">'+hints.map(h=>'<button class="deep-chat-suggestion-button diy-next">'+h.replace(/[&<>"]/g,'')+'</button>').join('')+'</div>'})
 hints=[]
}
// 画架、版本条、底下的名字和按钮，都按 looks、cur、wide、side 重画。
function tile(v){
 const box=make('button',{className:'tile '+v.state,disabled:v.state==='wait'||v.final})
 if(v.state==='ok')box.append(make('img',{src:v.src,alt:''}))
 box.append(make('span',{},v.n+' '+v.label,make('br'),make('small',{textContent:v.state==='ok'?v.line:v.state==='wait'?'正在画':v.final?v.why:'没画出来，点这里再试'})))
 box.onclick=()=>v.state==='ok'?pick(v.n):draw(v)
 return box
}
function pick(n){cur=n;wide=[];side=0;msg.value='';show()}
let board='',reel=''
function show(){
 const v=now(),good=looks.filter(x=>x.state==='ok'),busy=looks.filter(x=>x.state==='wait'),bad=looks.find(x=>x.state==='bad'&&!wide.includes(x.n)&&x===looks.at(-1))
 // 内容没变就不重建，免得图片重新淡入、按钮丢焦点。
 const key=JSON.stringify(looks.filter(x=>wide.includes(x.n)).map(x=>[x.n,x.state]))
 if(key!==board){board=key;$('#board').replaceChildren(...looks.filter(x=>wide.includes(x.n)).map(tile))}
 const pic=$('#look'),src=v&&(side?v.ad:v.src)
 pic.hidden=!v||!src
 if(src&&pic.getAttribute('src')!==src){pic.src=src;pic.style.animation='none';pic.offsetWidth;pic.style.animation=''}
 pic.className=side?'ad':'';pic.alt=v?v.label+(side?'介绍图':'试穿图'):''
 $('#bar').hidden=$('#lookActs').hidden=!v
 select('#sides',side)
 const working=v?.making?'正在排介绍图':v&&busy.length?'正在改第 '+busy[0].n+' 版':''
 $('#drawing').hidden=!working;$('#drawing span').textContent=working
 $('#lookName').textContent=v?v.label:busy.length?'正在画 '+busy.length+' 个方向':wide.length?'挑一个接近的，再接着改':'说一句话，先给你四个方向'
 $('#lookLine').textContent=v?[v.line,v.points?.join('、')].filter(Boolean).join('　'):busy.length?'每张通常十几秒，画好一张先看一张':wide.length?'点开看大图，或者直接说喜欢哪个、想怎么改':''
 if(v&&bad){msg.replaceChildren('第 '+bad.n+' 版'+(bad.final?'：'+bad.why:'没画出来。'),...(bad.final?[]:[make('button',{textContent:'再试一次',onclick:()=>{msg.value='';draw(bad,true)}})]))}
 $('#want').textContent=v?.sent?'已登记':'就要这件'
 const strip=JSON.stringify([good.map(x=>x.n),cur,wide])
 if(strip===reel)return
 reel=strip
 $('#reel').replaceChildren(...(good.length<2?[]:[make('button',{className:'all'+(wide.length?' on':''),textContent:'并排看',onclick:()=>{wide=good.slice(-4).map(x=>x.n);cur=0;side=0;show()}})]),
  ...good.map(x=>{const b=make('button',{className:x.n===cur?'on':'',title:x.n+' '+x.label,onclick:()=>pick(x.n)},make('img',{src:x.src,alt:''}),make('b',{textContent:x.n}));b.setAttribute('aria-label','第 '+x.n+' 版 '+x.label);b.setAttribute('aria-pressed',x.n===cur);return b}))
 $('#reel .on')?.scrollIntoView({block:'nearest',inline:'nearest'})
}
// 介绍图：先让服务端出单品图，再在本机排版。同一版只做一次，连点也只有一次。
function intro(v){
 return v.making||=(async()=>{
  try{
   if(!v.flat)v.flat=(await call('render',await call('card',{n:v.n}))).flat
   v.ad=await card(v)
  }finally{v.making=null;show()}
 })()
}
async function turn(i){
 const v=now()
 if(!v)return
 side=i;msg.value=''
 if(!i||v.ad)return show()
 const work=intro(v);show()
 try{await work}catch(e){if(now()===v){side=0;show();msg.value=e.message||'介绍图没排成，请再点一次'}}
}
;[...$('#sides').children].forEach((b,i)=>b.onclick=()=>turn(i))
$('#wear').onclick=()=>{
 const good=looks.filter(v=>v.state==='ok')
 openMirror(good.map(v=>({label:v.label,kind:v.kind,src:v.src,look:true})),good.findIndex(v=>v.n===cur))
}
const link=v=>location.origin+'/look/'+v.id
$('#savePic').onclick=()=>{const v=now();make('a',{href:side&&v.ad||v.src,download:v.label+(side?'-介绍图':'-试穿图')+'.jpg'}).click()}
$('#copyLook').onclick=async()=>{
 const v=now(),url=link(v)
 if(navigator.share)return navigator.share({title:v.label,text:v.line,url}).catch(()=>{})
 // http 页面没有剪贴板接口，退回选中复制。
 let ok=await navigator.clipboard?.writeText(url).then(()=>true,()=>false)
 if(!ok){const a=make('textarea',{value:url});a.style.cssText='position:fixed;opacity:0';document.body.append(a);a.select();ok=document.execCommand('copy');a.remove()}
 msg.value=ok?'链接已复制，发给朋友就能看这款。':url
}
// 弹窗：带 v 是「就要这件」，图跟着一起交；不带是「给设计师留言」。交到组织者台「询单与分配」，手机号只在那里看得到。
let asking=null
function ask(v){
 asking=v||null
 $('#askTitle').textContent=v?'就要这件 · '+v.label:'给设计师留言'
 $('#askPic').hidden=!v;if(v){$('#askPic').src=v.src;$('#askPic').alt=v.label}
 $('#askBody').hidden=false;$('#askMsg').value='';$('#askSend').textContent='提交'
 $('#ask').showModal()
 $(v?'#phone':'#wish').focus()
}
$('#leave').onclick=()=>ask()
$('#askShut').onclick=()=>$('#ask').close()
// 从弹窗里按下、拖到外面松手不算点外面，免得选文字时把弹窗关了。
let outside=false
$('#ask').onpointerdown=e=>outside=e.target===$('#ask')
$('#ask').onclick=e=>{if(outside&&e.target===$('#ask'))$('#ask').close()}
$('#want').onclick=()=>{
 const v=now()
 if(v?.sent)return msg.value='「'+v.label+'」已经登记过了 · '+v.sent+'，不用再点。'
 if(v)ask(v)
}
$('#askForm').onsubmit=async e=>{
 e.preventDefault()
 const out=$('#askMsg'),btn=$('#askSend'),v=asking,said=$('#wish').value.trim()
 if($('#askBody').hidden)return $('#ask').close()
 if(!v&&!said){$('#wish').focus();return out.value='写一句想要什么样的。'}
 if(!mobile()){$('#phone').focus();return out.value='请填 11 位手机号，设计师好联系你。'}
 btn.disabled=true
 try{
  // 备注带看图页地址，工厂点开就是这款的两张图。
  const id=await custom(v?'DIY 新设计，未对应本厂款：'+v.label+'（'+v.kind+'），看图 '+link(v)+(said?' 留言：'+said:''):'给设计师留言：'+said)
  $('#wish').value='';$('#askBody').hidden=true;btn.textContent='完成'
  out.value='已提交 · '+id+'。设计师会打你留的电话联系你。'
  // 登记先落下，介绍图在后台补：没排成也不影响，工厂先看试穿图。
  if(v){v.sent=id;show();if(!v.ad)intro(v).catch(()=>{})}
 }catch{out.value='没有提交上，请稍后再试一次。'}
 finally{btn.disabled=false}
}
const key={padding:'9px 16px',marginRight:'10px',border:'0',borderRadius:'14px',font:'inherit',fontSize:'13px',fontWeight:'500',cursor:'pointer',color:'#303332',background:'linear-gradient(138deg,#f6f5f1,#e4e3df)',boxShadow:'-3px -3px 7px #ffffffed,3px 4px 8px #68645747'}
const config={
 connect:{handler},
 requestBodyLimits:{maxMessages:1},
 images:{files:{maxNumberOfFiles:3,acceptedFormats:'image/png,image/jpeg,image/webp'},button:{position:'inside-start'}},
 dragAndDrop:true,
 errorMessages:{displayServiceErrorMessages:true},
 introMessage:{html:'<div class="diy-intro"><b>想做一件什么样的羊绒？</b><p>说说给谁穿、什么场合、喜欢什么颜色，也可以传一张花纹或喜欢的款式。先出四个方向，挑一个接着改。</p>'
  +['给我妈做件过年穿的开衫，别太红','自己上班穿的高领羊绒衫，想要干净一点','送男朋友的格纹围巾，低调耐看'].map(t=>'<button class="deep-chat-suggestion-button diy-idea">'+t+'</button>').join('')+'</div>'},
 textInput:{characterLimit:600,placeholder:{text:'说想法，或接着说哪里要改'},styles:{container:{width:'calc(100% - 28px)',border:'0',borderRadius:'18px',backgroundColor:'#efeeea',boxShadow:'inset 2px 3px 6px #58554a2e,inset -3px -3px 7px #ffffffda'},text:{padding:'12px 46px 12px 54px',fontSize:'14px'}}},
 // 输入框拉满后，框内的上传和发送按钮跟着贴到两端（组件默认按八成宽度摆）。
 // 待发的图案缩略图浮在输入框上方，给消息列表垫出同样的高度，免得盖住最后一句。
 auxiliaryStyle:'.inside-start,.inside-end{top:50%;bottom:auto;margin:0;transform:translateY(-50%)}.inside-start{inset-inline-start:26px}.inside-end{inset-inline-end:26px}#messages{scrollbar-width:thin}#container:has(#file-attachment-container[style*="block"]) #messages{padding-bottom:3em}',
 chatStyle:{width:'100%',height:'100%',border:'none',backgroundColor:'transparent',fontFamily:'inherit',fontSize:'14px'},
 messageStyles:{
  default:{shared:{bubble:{maxWidth:'82%',padding:'10px 14px',borderRadius:'16px',lineHeight:'1.6',fontSize:'14px'}},
   user:{bubble:{backgroundColor:'#3c3f3d',color:'#fffaf3'}},
   ai:{bubble:{backgroundColor:'#f6f5f1',color:'#303332',boxShadow:'0 1px 4px #5a574c26'}}},
  image:{shared:{bubble:{maxWidth:'min(340px,78%)',padding:'0',borderRadius:'18px',overflow:'hidden',boxShadow:'0 4px 14px #5a574c33'}}},
  html:{shared:{bubble:{backgroundColor:'transparent',padding:'2px 0',maxWidth:'100%',boxShadow:'none'}}},
  intro:{bubble:{backgroundColor:'transparent',maxWidth:'100%',padding:'6px 4px',boxShadow:'none'}}
 },
 htmlClassUtilities:{
  'diy-next':{styles:{default:{...key,margin:'0 8px 8px 0'},hover:{color:'#92552f'}}},
  'diy-idea':{styles:{default:{...key,display:'block',margin:'8px 0 0',textAlign:'left'},hover:{color:'#92552f'}}},
  'diy-intro':{styles:{default:{color:'#303332',lineHeight:'1.6'}}}
 }
}
// 还没开始时，画架上摆一组真实出过的示例，一眼看懂会得到什么。
function sample(){
 if(looks.length)return
 $('#board').replaceChildren(...[['暖酒红开衫','一抹暖酒红，喜气不张扬'],['琥珀金桂','像桂花落在肩头，暖又体面'],['松青长开衫','沉静的松青色，新年也大方'],['雾蓝珍珠开衫','雾蓝配珍珠扣，清爽过新年']].map(([a,b],i)=>make('div',{className:'tile'},make('img',{src:'/fit/catalog/diy-'+(i+1)+'.jpg',alt:''}),make('span',{},'示例　'+a,make('br'),make('small',{textContent:b})))))
}
async function mount(){
 if(mounted)return
 mounted=true
 const state=await call('status').catch(()=>({}))
 locked=!!state.code
 if(state.live)try{
  await import('/fit/vendor/deepChat.bundle.js')
  chat=Object.assign(document.createElement('deep-chat'),config)
  $('#chatHost').append(chat)
  sample()
  return
 }catch{}
 sample()
 $('#chatHost').replaceChildren(make('p',{className:'muted',textContent:'出图服务暂时没有接通，可以先点右上角「给设计师留言」。'}))
}
document.addEventListener('tab',e=>{if(e.detail===2)mount()})
