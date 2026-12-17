// AI 魔镜：传一张照片，点「搭女款」或「搭男款」，服务端的智能体（services/magic.py）直接给一套：上身图、店里的哪两件、为什么。
// 中间不提问。不满意说一句就换，分析收在「看分析」里。
// 肤色（face.js 找到脸再取）和商品颜色都在这里量像素，服务端拿数值去算，不靠模型猜颜色。
import {skin,below} from './face.js'
import {shade,worn,tune} from './proof.js'
const seal=$('#seal')||document.createElement('button')
const make=(tag,set={},...kids)=>{const e=Object.assign(document.createElement(tag),set);e.append(...kids);return e}
const LIGHTS=['flat','studio'],LABEL={flat:'正面平光',studio:'摄影光'}
const glass=$('#glass'),you=$('#you'),feed=$('#feed'),msg=$('#magicMsg'),said=$('#beginMsg'),narrow=matchMedia('(max-width:980px)')
// sets 是配出来的每一套，shots 里是两张图的进度；cur 是正在看的那套，light 是正在看的光；kept 是画面上那张上身图，waiting 是先点了女款男款、还没传照片。
let waiting='',kept='',sid=newId(),photo=null,sets=[],cur=null,light='flat',busy=false,ready=null,locked=false,code='',probe={},tints=null
async function call(path,data={}){
 const r=await fetch('/api/magic/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...data,session:sid,src,code:locked?code:undefined})}).catch(()=>{throw Error('连接断了，请检查网络后再试')})
 const x=await r.json().catch(()=>({}))
 if(!r.ok)throw Object.assign(Error(x.error||'魔镜暂时不可用，请稍后再试'),{status:r.status})
 return x
}

// ---------- 取颜色 ----------
async function canvas(source,size){
 const img=await createImageBitmap(source),k=Math.min(1,size/Math.max(img.width,img.height))
 const c=make('canvas',{width:Math.round(img.width*k),height:Math.round(img.height*k)}),g=c.getContext('2d',{willReadFrequently:true})
 g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(img,0,0,c.width,c.height)
 return c
}
// 每件商品量一次就够，取不到的那件当作没量。
const measure=()=>tints||=Promise.all(Object.entries(probe).map(async([k,url])=>[k,await fetch(url).then(r=>r.blob()).then(b=>canvas(b,240)).then(shade).catch(()=>null)])).then(x=>Object.fromEntries(x.filter(([,v])=>v)))

// ---------- 对话和卡片 ----------
// 卡片从头看起，短句滚到底；卡片后面跟的建议不再滚，免得把理由卷走。
function put(el){
 const under=el.className==='chips'&&feed.lastElementChild?.classList.contains('sheet')
 feed.append(el)
 if(!under)feed.scrollTo({top:el.className==='sheet'?el.offsetTop-feed.offsetTop-12:feed.scrollHeight,behavior:'smooth'})
}
const say=(text,who='')=>put(make('div',{className:who,textContent:text}))
function chips(list,run=talk){
 feed.querySelectorAll(':scope>.chips').forEach(x=>x.remove())
 if(list?.length)put(make('div',{className:'chips'},...list.map(t=>make('button',{type:'button',textContent:t,onclick:()=>run(t)}))))
}
// 色彩和身形的分析收起来，想看再点开。
function portrait(p){
 const box=make('details',{},make('summary',{textContent:'看分析'})),c=p.color
 if(c)box.append(
  make('div',{className:'type'},make('b',{textContent:c.name+'型'}),make('span',{textContent:c.feel}),make('small',{textContent:'其次像'+c.second+'型'})),
  make('div',{className:'palette',role:'img',ariaLabel:'适合的颜色'},...c.palette.map(x=>{const i=make('i');i.style.background=x;return i})),
  make('small',{textContent:c.traits.join(' · ')}))
 if(p.body?.goals.length)box.append(make('small',{textContent:'穿衣目标：'+p.body.goals.join('，')+(p.body.facts.length?'（'+p.body.facts.join('，')+'）':'')}))
 box.append(...p.notes.map(x=>make('small',{textContent:x})))
 return box
}
const tell=(name,detail)=>document.dispatchEvent(new CustomEvent(name,{detail}))
// 试穿：一面镜子里排好整套和里面每一件，从点的那个开始，试着试着点小图就换。id 空着是从整套开始；上身图还没好时只排单件。
function wear(v,id=''){
 const f=v.shots.flat
 tell('wear',{goods:v.goods,id,look:f?.ref&&{label:'整套 · '+v.title,short:'整套',look:true,src:f.ref,show:f.src,tip:'整套会连内搭和下装一起换，站远一点效果更完整。',
  say:[...v.goods.map(g=>(g.tone||g.color)+g.kind),...v.partner.map(x=>x.what)].join('、'),
  after:{text:'喜欢这套？看看怎么买',run:()=>v.card.querySelector('.ware').scrollIntoView({behavior:'smooth',block:'center'})}}})
}
function ware(item,v){
 const key=(textContent,onclick)=>make('button',{type:'button',textContent,onclick})
 return make('div',{className:'ware'},make('img',{src:item.src,alt:''}),
  make('div',{},make('b',{textContent:item.name+(item.color?' · '+item.color:'')}),...(item.offer?[make('small',{textContent:'加微信享 '+item.offer})]:[])),
  make('div',{className:'chips'},key('试穿这件',()=>wear(v,item.id)),...(item.listing?[key('购买',()=>tell('goods',{id:item.id,color:item.color,act:'#buy'}))]:[])))
}
// 一套一张卡：结论在最前，然后是理由、店里的羊绒、AI 设计的搭配，分析收在最后。
function sheet(v,text,p){
 const box=make('div',{className:'sheet'},
  make('div',{className:'type'},make('b',{textContent:v.title}),make('button',{type:'button',textContent:'看上身图',onclick:()=>view(v)})),
  make('div',{className:'lead',textContent:text}))
 if(v.why.length)box.append(make('dl',{},...v.why.flatMap(w=>[make('dt',{textContent:w.k}),make('dd',{textContent:w.v})])))
 box.append(...v.goods.map(x=>ware(x,v)));v.card=box
 if(v.partner.length)box.append(make('small',{textContent:'搭配由 AI 设计，店里不卖：'+v.partner.map(x=>x.what).join('、')}))
 box.append(portrait(p))
 put(box)
}

// ---------- 画面 ----------
function scan(text=''){$('#scan').hidden=!text;$('#scan span').textContent=text}
// 第一套出来之前的三步：做完的打实心点，正在做的转圈。-1 收起。
function step(i){$('#steps').hidden=i<0;[...$('#steps').children].forEach((x,j)=>{x.className=j<i?'ok':j===i?'now':'';if(j===i)x.setAttribute('aria-current','step');else x.removeAttribute('aria-current')})}
function view(v,l='flat'){cur=v;light=l;msg.value='';show();if(v.jobs[l]&&!v.shots[l])draw(v,l)}
function show(){
 // 新的一套还在画时，先留着上一张上身图。
 const shot=cur?.shots[light],src=(kept=shot?.src||kept)||photo?.url||''
 you.hidden=!src
 if(src&&you.getAttribute('src')!==src)you.src=src
 you.classList.toggle('raw',!kept)
 if(shot?.src||!kept)you.alt=kept?cur.title+' '+LABEL[light]+'，AI 生成':'你的照片'
 $('#drop').hidden=!!src
 $('#shots').hidden=!cur||!sets.some(v=>v.shots.flat?.src)
 select('#shots',LIGHTS.indexOf(light))
 $('#mine').hidden=!photo;$('#keepPic').hidden=!shot?.src
 $('#wearSet').hidden=!cur?.shots.flat?.ref
 seal.hidden=light!=='flat'||!shot?.src||!cur.seal
 seal.textContent=cur?.seal||''
 glass.classList.toggle('busy',!kept&&(busy||shot?.state==='wait'))
 if(cur){
  $('#setName').textContent=cur.title
  $('#setLine').textContent=cur.goods.map(g=>g.name+(g.color?' '+g.color:'')).join(' + ')
  // 第一张上身图用大进度条，之后的小字提示。
  const opening=cur.n===1&&light==='flat'&&shot?.state==='wait'&&!shot.again
  step(opening?2:-1);scan(shot?.again?'颜色画偏了，正在重画':shot?.state==='wait'&&!opening?'正在画'+LABEL[light]:'')
  if(shot?.note)msg.value=shot.note
  if(shot?.state==='bad')msg.replaceChildren(LABEL[light]+'：'+shot.why+(kept?'，画面上还是上一张。 ':' '),...(shot.final?[]:[make('button',{type:'button',textContent:'再试一次',onclick:()=>{msg.value='';draw(cur,light)}})]))
 }
}
// 图上印「AI 生成」，存到手机里也还在。平光图在印字之前先裁一张只有衣服的，留给整套试穿。
async function stamp(c,flat){
 const g=c.getContext('2d'),u=c.width/40,keep=x=>new Promise(ok=>x.toBlob(b=>ok(URL.createObjectURL(b)),'image/jpeg',.92))
 const cut=flat&&await below(c),ref=cut?await keep(cut):''
 g.font='500 '+u+'px "PingFang SC",sans-serif';g.textAlign='right';g.shadowColor='#0009';g.shadowBlur=u/3;g.fillStyle='#fffffff0'
 g.fillText('帕阑蒂 AI 魔镜 · AI 生成',c.width-u,c.height-u)
 return {src:await keep(c),ref}
}
async function fetched(url){const r=await fetch(url);if(!r.ok)throw Error('图没有取回来');return canvas(await r.blob(),2304)}
// 验真：量图上每件羊绒的颜色，报给服务端算色差。差一些就在这里校回来，差太多返回 redo 重画。量不成不耽误看图。
async function check(v,c){
 const goods=v.goods.filter(g=>g.tint),job=v.jobs.flat
 if(!goods.length)return {}
 try{
  const m=await worn(c,goods)
  if(!m.face)return {}
  const x=await call('proof',{job,seen:m.seen})
  // 衣服和背景分不清的不校，照实写色差，免得校出补丁。
  const keys=(x.keys||[]).filter(k=>m.parts.some(p=>p.key===k&&p.torn<.5))
  if(x.act!=='tune'||!keys.length)return x
  tune(c,m,keys)
  return await call('proof',{job,seen:(await worn(c,goods)).seen,image:c.toDataURL('image/jpeg',.92)})
 }catch(e){console.warn('验色没成',e);return {}}
}
// 验真卡：商品图的颜色和上身图的颜色并排摆，写色差；衣长、领型这些是看图模型核对的。
function verdict(v,x){
 v.card.querySelector('.proof')?.remove()
 if(!x.items?.length)return
 const dot=c=>{const i=make('i');i.style.background=c||'transparent';return i}
 const box=make('div',{className:'proof'},make('b',{textContent:'上身图验真'}),...x.items.map(r=>make('div',{},dot(r.want),dot(r.got),make('span',{textContent:r.name}),
  make('small',{textContent:r.gap===null?'被挡住了，颜色没量':'色差 '+r.gap+(r.before>r.gap?'（校色前 '+r.before+'）':'')+(r.gap<=x.near?' ✓':'，以商品图为准')}))))
 const shape=Object.entries(x.shape||{})
 if(shape.length)box.append(make('small',{textContent:shape.map(([k,ok])=>k+(ok?' ✓':' 有出入')).join('　')}))
 box.append(make('small',{textContent:'左边是商品图的颜色，右边是上身图的颜色。色差越小越接近，'+x.near+' 以内合格。'}))
 v.card.querySelector('details').before(box)
 // 图上盖一句结论，量到的都合格、细节也没出入才说对得上。
 const got=x.items.filter(r=>r.gap!==null)
 v.seal=got.length?got.every(r=>r.gap<=x.near)&&shape.every(([,ok])=>ok)?'和商品图对得上 ✓':'和商品图有出入，看对比':''
}
const drop=s=>[s.src,s.ref].forEach(x=>x&&URL.revokeObjectURL(x))
async function draw(v,l){
 const mine=sid,shot=v.shots[l]={state:'wait'}
 show()
 try{
  // 摄影光要拿平光那张当参考，平光没好就先等它。
  if(l==='studio'&&!v.shots.flat?.src){if(v.shots.flat?.state!=='wait')draw(v,'flat');await v.flat;if(!v.shots.flat?.src)throw Error('要先画好正面平光')}
  const work=(async()=>{
   for(;;){
    const x=await call('render',{job:v.jobs[l]}),c=await fetched(x.src),seen=l==='flat'?await check(v,c):{},redo=seen.act==='redo'
    const s=await stamp(c,l==='flat')
    if(mine!==sid)return drop(s)
    drop(shot)
    // 颜色差太多要重画的，先把这张摆着看，画好再换。
    Object.assign(shot,{state:redo?'wait':'ok',again:redo,...s,note:x.note})
    if(!redo)return l==='flat'&&verdict(v,seen)
    show()
   }
  })()
  if(l==='flat')v.flat=work.catch(()=>{})
  await work
 }catch(e){Object.assign(shot,{state:'bad',again:false,why:e.message||'这张没画好',final:e.status===404||e.status===429})}
 if(mine!==sid)return
 show()
 // 第一套两张都画；之后换的先画平光，点「摄影光」再画，省得等。
 if(l==='flat'&&shot.src&&v.n===1&&!v.shots.studio)draw(v,'studio')
}

// ---------- 流程 ----------
const enter=async()=>{if(locked&&!code)code=prompt('请输入现场试衣码')||''}
function lock(on){busy=on;for(const b of [...$('#begin').querySelectorAll('button'),$('#tell button')])b.disabled=on;feed.querySelectorAll('.chips button').forEach(b=>b.disabled=on&&!b.closest('.ware'));show()}
function answer(x){
 feed.querySelector('.wait')?.remove()
 if(x.look){const v={...x.look,shots:{}};sets.push(v);sheet(v,x.text,x.profile);view(v)}
 else say(x.text)
 chips(x.look?[...x.next.slice(0,3),'换一套']:x.next)
}
// first 是量好的肤色和商品颜色，随第一句带过去；没送到就留着，重试时再带。
let first=null
async function talk(text){
 if(busy)return
 if(text)say(text,'me')
 lock(true);chips();if(cur)scan('正在重新搭')
 const mine=sid
 try{await enter();const x=await call('chat',{text,...first});if(mine===sid){first=null;scan();answer(x)}}
 catch(e){if(mine!==sid)return;scan();step(-1);if(e.status===403)code='';feed.querySelector('.wait')?.remove();say(e.message,'bad');chips([text||'再试一次'],()=>talk(text))}
 finally{if(mine===sid)lock(false)}
}
$('#begin').onsubmit=async e=>{
 e.preventDefault()
 const want=e.submitter?.dataset.want
 if(busy||!want)return
 if(!ready)return said.value='魔镜还没有接通，先看看「AI 试穿」吧。'
 // 还没传照片就点：直接打开选照片，选好自动接着搭。
 if(!photo){waiting=want;return $('#shot').click()}
 waiting='';said.value='';lock(true);step(0)
 if(narrow.matches)$('#magic .stage').scrollIntoView({behavior:'smooth',block:'start'})
 const mine=sid
 try{
  await enter()
  const colors=measure(),got=await call('read',{photo:photo.data,want,consent:true})
  if(mine!==sid)return
  step(1)
  first={skin:await skin(photo.canvas,got.spots),tints:await colors}
  $('#begin').hidden=true;feed.hidden=$('#tell').hidden=false
  put(make('div',{className:'wait',textContent:'正在给你搭一套，上身图大约要一分钟，画好就出现在照片的位置。'}))
  lock(false)
  await talk('')
 }catch(e){
  if(mine!==sid)return
  step(-1);if(e.status===403)code=''
  said.value=e.message;lock(false)
 }
}
$('#tell').onsubmit=e=>{
 e.preventDefault()
 const box=$('#saying'),t=box.value.trim()
 if(!t||busy)return
 box.value='';talk(t)
}
async function take(file){
 if(!file||busy)return
 said.value=''
 try{
  const c=await canvas(file,1536)
  if(Math.min(c.width,c.height)<320)throw Error('照片太小了，换一张清楚的')
  if(photo)URL.revokeObjectURL(photo.url)
  photo={canvas:c,data:c.toDataURL('image/jpeg',.9),url:URL.createObjectURL(await new Promise(ok=>c.toBlob(ok,'image/jpeg',.9)))}
  show()
  if(narrow.matches&&!waiting)$('#begin .acts').scrollIntoView({behavior:'smooth',block:'center'})
  if(waiting)$('#begin [data-want="'+waiting+'"]').click()
 }catch(e){said.value=/太小/.test(e.message)?e.message:'这张图片读不出来，请换一张 JPG 或 PNG。'}
}
$('#shot').onchange=e=>{take(e.target.files[0]);e.target.value=''}
glass.ondragover=e=>{e.preventDefault();glass.classList.add('over')}
glass.ondragleave=()=>glass.classList.remove('over')
glass.ondrop=e=>{e.preventDefault();glass.classList.remove('over');if($('#begin').hidden)return;take(e.dataTransfer.files[0])}
;[...$('#shots').children].forEach((b,i)=>b.onclick=()=>{if(cur)view(cur,LIGHTS[i])})
$('#wearSet').onclick=()=>wear(cur)
seal.onclick=()=>cur.card.querySelector('.proof').scrollIntoView({behavior:'smooth',block:'center'})
$('#keepPic').onclick=()=>{const s=cur?.shots[light];if(s?.src)make('a',{href:s.src,download:'帕阑蒂魔镜-'+cur.title+'-'+LABEL[light]+'.jpg'}).click()}
// 换照片、删除都从头来：服务端的原照片和成图马上删，本机的也清掉。
function reset(){
 call('forget').catch(()=>{})
 sets.forEach(v=>Object.values(v.shots).forEach(drop))
 if(photo)URL.revokeObjectURL(photo.url)
 sid=newId();photo=null;sets=[];cur=null;light='flat';busy=false;first=null;waiting=kept=''
 you.removeAttribute('src');feed.replaceChildren();feed.hidden=$('#tell').hidden=true;$('#begin').hidden=false
 $('#setName').textContent='照一照，直接给你搭一套';$('#setLine').textContent='从店里的羊绒里挑，出你的上身图，告诉你为什么'
 msg.value=said.value='';scan();step(-1);lock(false)
}
$('#again').onclick=reset
$('#wipe').onclick=()=>{reset();msg.value='照片和上身图都删掉了。'}
let mounted=false
async function mount(){
 if(mounted)return
 mounted=true
 const x=await call('status').catch(()=>({}))
 ready=!!x.live;locked=!!x.code;probe=x.probe||{}
 for(const b of $('#begin').querySelectorAll('button'))b.hidden=!!x.wants?.length&&!x.wants.includes(b.dataset.want)
 if(!ready)said.value='魔镜暂时没有接通，先看看「AI 试穿」吧。'
}
document.addEventListener('tab',e=>{if(e.detail===1)mount()})
