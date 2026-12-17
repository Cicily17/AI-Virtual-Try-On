// 拍成故事片：左边看故事、分镜和成片，右边和编导助手聊。对话、出片走 /api/film*（services/film.py）。
// 和内容工作台共用一个页面：$、root、esc、api、act、notify、v、H、E 都在 content.html 里。
// T：id 正在做的片子，goods 刚选、还没说话的商品，x 服务端给的片子，b 进页面时的清单，asking 等回复的那句话。
const T={id:sessionStorage.getItem('ordos-film')||'',goods:'',x:null,b:null,asking:'',seen:''}
let reelTimer
const usd=n=>n>0&&n<.01?'不到 $0.01':'$'+(+n).toFixed(2),running=x=>['排队','制作中'].includes(x?.state)
const here=()=>v===1&&making==='film'
function pickFilm(id,goods=''){Object.assign(T,{id,goods,x:null,asking:'',seen:'',context:null,brief:null,plan:null,assets:[],screening:false});id?sessionStorage.setItem('ordos-film',id):sessionStorage.removeItem('ordos-film')}
async function studio(){
 clearTimeout(reelTimer);dirty=()=>false
 root.innerHTML='<h1>拍成故事片</h1><p>正在打开…</p>'
 try{
  T.b=await api('films')
  if(T.id)T.x=await api('film',{id:T.id}).catch(()=>{pickFilm('');return null})
 }catch(e){if(here())root.innerHTML='<h1>拍成故事片</h1><article><p>'+esc(e.message)+'</p></article>';return}
 if(!here())return
 if(T.goods&&!T.b.goods.some(g=>g.id===T.goods)){pickFilm('');notify('商品已下架，请重新选择')}
 T.seen=''
 T.x||T.goods?room():lobby()
}
function footageLink(goods='',kind=''){
 const local=['localhost','127.0.0.1'].includes(location.hostname)
 const url=new URL('/footage/',local?location.origin:'https://tryon.palandiyr.com')
 if(goods)url.searchParams.set('goods',goods)
 if(kind)url.searchParams.set('kind',kind)
 return url.href
}
function stockPanel(x,item){
 const assets=x?.assets||T.assets||[]
 return `<div class="stock"><div class="line"><b class="flex">同款素材 · ${assets.length} 份可用</b>
 <a target="_blank" rel="noopener" href="${footageLink(item.id)}">上传 / 管理素材 ↗</a>
 <button class="chip" id="refreshStock">刷新素材</button></div>
 <small>商户授权后，编导写新脚本时按用途选片。${x?.script?'现有稿请在下方分镜换片，原稿不会自动改变。':'实拍直接入片，不生成替代画面。'}</small>
 ${assets.length?`<div class="strip">${assets.map(a=>`<figure><a href="/cutaway/${a.id}/clip.mp4" target="_blank" rel="noopener"><img loading="lazy" src="/cutaway/${a.id}/thumb.jpg" alt="${esc(a.kind)}">放大预览 ↗</a><figcaption>${esc(a.kind)}<br>${a.media} · ${a.id.slice(-6)}</figcaption></figure>`).join('')}</div>`:''}</div>`
}
function shotCard(x,t,i){
 const p=x.shots[i],src=t.source,list=x.assets||[],ok=src&&list.some(a=>a.id===src.id)
 const video=src?(ok?`/cutaway/${src.id}/clip.mp4`:''):p.clip
 const poster=src?(ok?`/cutaway/${src.id}/thumb.jpg`:''):p.frame
 const visual=video?`<video src="${video}" poster="${poster}" muted loop playsinline preload="none" title="点一下放这一镜"></video>`:poster?`<img src="${poster}" alt="">`:`<p>${src?'这份素材已停用，请换片。':esc(t.scene)}</p>`
 const choose=!(running(x)||T.asking||T.screening)&&(src||list.length)
 return `<div class="shot"><div class="pic">${visual}<span>${i+1}${src?' · 商户素材':''}</span></div><b>${esc(t.say)}</b>${tag(t.basis)}
 ${src?`<small class="${ok?'live-asset':'bad'}">${ok?'原画面':'已停用'} · ${esc(src.kind)} · ${src.id.slice(-6)}</small>`:''}
 ${choose?`<select aria-label="第 ${i+1} 镜画面来源" data-attach="${i+1}">${src&&!ok?'<option disabled selected>请换片</option>':''}<option value="">AI 生成画面</option>${list.map(a=>`<option value="${a.id}" ${a.id===src?.id?'selected':''}>${esc(a.kind)} · ${a.id.slice(-6)}</option>`).join('')}</select>`:''}
 ${p.note?`<small class="bad">请看一下：${esc(p.note)}</small>`:''}
 ${!src&&p.clip&&!running(x)&&!T.asking?`<button class="chip" data-redo="${i+1}" data-cost="${p.redo}">重拍 ${usd(p.redo)}</button>`:''}</div>`
}
const top3=extra=>`<div class="line"><h1 class="flex">拍成故事片</h1>${extra}<button id="toDrafts">稿件与审核 · ${H.episodes.length}</button></div>`
function drafts(){$('#toDrafts').onclick=()=>act(async()=>{clearTimeout(reelTimer);await refresh(E?.id);making='edit';draw()})}
// 只读对照两份已保存的脚本。调研和试读跟随各自脚本，不套用当前知识库。
async function compareFilms(value){
 const ids=value.split(',')
 root.innerHTML='<h1>正在读取脚本…</h1>'
 try{
  if(![2,3].includes(ids.length)||new Set(ids).size!==ids.length||!ids.every(id=>/^[a-f0-9]{12}$/.test(id)))throw Error('请选择两份或三份不同的脚本')
  const {rows,reference,checks}=await api('film_compare',{ids})
  if(rows.some(x=>!x.script))throw Error('有一份还在选故事，写好脚本后才能对照')
  const a=rows[0]
  const sameItem=rows.every(x=>x.item.id===a.item.id)
  const sameFacts=sameItem&&rows.every(x=>JSON.stringify(x.facts)===JSON.stringify(a.facts))
  const requests=x=>x.talk.filter(t=>t.me).map(t=>t.text)
  const sameAsk=rows.every(x=>JSON.stringify(requests(a))===JSON.stringify(requests(x)))
  function pane(x,i){
   const r=x.research
   const source=r?.sources.find(s=>s.type==='AI 模拟'&&s.title.includes('Atypica'))
   const guided=x.adoption&&x.adoption.stage!=='历史回看'
   const label=source?(guided?'Atypica · 编导复核':'Atypica'):(r?'行业调研':'无调研')
   return `<div class="pane"><span>0${i+1} / ${label}</span>
    <b>${esc(x.script.title)}</b>${sameItem?'':esc(x.item.title)}
    <small>${r?'研究 '+esc(r.version)+' · '+esc(r.segment.name):'仅商品资料'}</small>
    <a href="/?film=${x.id}">打开第 ${x.version} 版脚本 ↗</a></div>`
  }
  const verse=(title,fn)=>`<div class="verse"><h3>${esc(title)}</h3><div class="pair">${rows.map((x,i)=>`<div data-name="${esc(x.script.title)}">${fn(x,i)}</div>`).join('')}</div></div>`
  const dialogue=motion=>['第一镜','第二镜','第三镜','第四镜','片尾'].map((title,i)=>verse(title,x=>{
   const s=x.script,r=i===4?s.end:s.shots[i]
   const description=r.source?'商户素材 · '+r.source.kind+' · '+r.source.id.slice(-6):i===4?'店铺原图 · '+s.end.product:r.scene+'\n'+r.motion
   return `<strong>${esc(r.say)}</strong>${motion?`<p>${esc(description)}</p>`:''}${tag(r.basis.map(esc))}`
  })).join('')+verse('片尾卖点与引导',x=>esc(x.script.end.selling)+' · '+esc(x.script.end.cta))+verse('发布文案',x=>esc(x.script.caption))
  const evidence=()=>verse('选择的方向',x=>esc(x.research?.topic.title||'未选行业调研'))+
   verse('选题建议',x=>esc(x.research?.topic.idea||'无'))+
   verse('本稿待补的资料',x=>esc(x.research?.missing.join('、')||'未列出'))+
   verse('依据',x=>esc(x.research?.sources.map(s=>s.type+' · '+s.title).join('\n')||'仅商品资料'))+
   verse('制作要求',x=>esc(requests(x).join('\n\n')))
  const screen=()=>Object.entries({hook:'开场',recall:'记住了什么',doubt:'哪里有疑问',barrier:'还缺什么',change:'建议怎么改'}).map(([k,t])=>verse(t,x=>esc(x.screening?.rows[0]?.[k]||'本版暂无试读'))).join('')
  const views=[['口播',()=>dialogue(false)],['分镜',()=>dialogue(true)],['调研输入',evidence],['AI 试读',screen]]
  const audit=()=>checks?checks[0].map((row,n)=>verse(row.name,(_,i)=>checkLine(checks[i][n]))).join('')+
    verse('各稿仍需补充的证据',x=>esc(x.research?.missing.join('、')||'未列出')):
    verse('各自选题的采用情况',x=>x.adoption?.checks.map(checkLine).join('<br>')||'未选择调研')
  if(rows.some(x=>x.adoption))views.push(['采用检查',audit])
  root.innerHTML=`<section class="compare ${rows.length===3?'triple':''}"><div class="line item">${sameItem?`<img alt="" src="${esc(a.item.image)}">`:''}
   <div class="flex"><h1>脚本对照</h1><small>${sameItem?esc(a.item.title):'不同商品'} · ${sameFacts?'商品资料一致':'请分别核对商品资料'} · ${sameAsk?'制作要求一致':'制作要求不同'}</small></div></div>
   <div class="pair">${rows.map(pane).join('')}</div>
   <div class="line views">${views.map(([name],i)=>`<button class="chip" data-compare="${i}">${name}</button>`).join('')}</div>
   <small id="compareNote"></small><div class="verses"></div></section>`
  const buttons=root.querySelectorAll('[data-compare]')
  function showView(i){
   buttons.forEach((btn,n)=>btn.setAttribute('aria-pressed',n===i))
   $('#compareNote').textContent=i===3?'制作模型分别试读两份文字，未展示调研来源。仅供改稿，未测量真实观看行为。':'只读对照当前保存的脚本，查看不消耗制作额度。'
   if(i===4)$('#compareNote').textContent=(reference?'同一标准回看全部稿件 · '+reference:'依据各稿自己的选题核对引用。')+' 只核对脚本表达，未验证实物或留存。'
   $('.compare').classList.toggle('long',i!==0)
   $('.compare .verses').innerHTML=views[i][1]()
  }
  buttons.forEach((btn,i)=>btn.onclick=()=>showView(i))
  showView(0)
 }catch(e){
  root.innerHTML=`<article><h1>暂时无法对照</h1><p>${esc(e.message)}</p><button id="backToStudio">返回制作台</button></article>`
  $('#backToStudio').onclick=()=>{pickFilm('');draw()}
 }
}


// ---------- 选商品 ----------
function lobby(){
 const b=T.b,tile=(id,attr,img,name,sub)=>`<button class="pickone" ${attr}="${id}"><img src="${esc(img)}" alt="" loading="lazy"><b>${esc(name)}</b><small>${esc(sub)}</small></button>`
 root.innerHTML=top3('<a target="_blank" rel="noopener" class="stock-link" href="'+footageLink()+'">商品素材库 ↗</a><button id="explore">从行业调研选方向</button>')+`<small>挑一件在售商品，助手先给三个故事。脚本和花费你确认了才开始做，做好约 15 秒的竖屏片。${b.live?`今天还能做 ${b.left} 条。`:'出图服务还没有接通，现在只能看做过的片子。'}</small>
 ${b.films.length?`<div class="line gap"><h2>做过的片子</h2>${b.films.length>1?'<button id="choosePair">对照两份脚本</button>':''}${b.films.length>2?'<button id="chooseThree">对照三份脚本</button>':''}<small id="pairHint"></small></div><div class="picks">${b.films.map(f=>tile(f.id,'data-film',f.image,f.title,({聊:'还没开拍'}[f.state]||f.state)+' · '+f.item)).join('')}</div>`:''}
 <h2 class="gap">在售商品</h2><div class="picks">${b.goods.map(g=>tile(g.id,'data-goods',g.image,g.title,g.kind+(g.ready?'':' · 缺参数，能说的不多'))).join('')||'<p>还没有上架带图的商品，先在组织者台上架。</p>'}</div>`
 drafts()
 $('#explore').onclick=()=>Industry.browse()
 let choosing=0,selected=[]
 for(const [id,count] of [['#choosePair',2],['#chooseThree',3]])if($(id))$(id).onclick=()=>{
  choosing=choosing===count?0:count;selected=[]
  $('#choosePair').textContent=choosing===2?'取消对照':'对照两份脚本'
  if($('#chooseThree'))$('#chooseThree').textContent=choosing===3?'取消对照':'对照三份脚本'
  $('#pairHint').textContent=choosing?'依次选择 '+count+' 份已写好的脚本。':''
  root.querySelectorAll('[data-film]').forEach(t=>t.disabled=false)
 }
 root.querySelectorAll('[data-film]').forEach(t=>t.onclick=()=>{
  if(!choosing){pickFilm(t.dataset.film);studio();return}
  selected.push(t.dataset.film);t.disabled=true
  if(selected.length===choosing){location.assign('/?compare='+selected.join(','));return}
  $('#pairHint').textContent='已选 '+selected.length+' 份，请选第 '+(selected.length+1)+' 份。'
 })
 root.querySelectorAll('[data-goods]').forEach(t=>{t.disabled=!b.live;t.onclick=()=>{pickFilm('',t.dataset.goods);window.scrollTo(0,0);room();refreshStock()}})
}
// ---------- 聊和做 ----------
function room(){
 root.innerHTML=top3('<button id="leave">换一件商品</button>')+`<section class="studio"><div id="stage"></div>
 <article id="talk"><div id="says" aria-live="polite"></div><div id="hints"></div><form id="sayForm"><textarea id="sayText" rows="2" maxlength="600" placeholder="说想法，或接着说哪里要改" aria-label="对编导说"></textarea><button class="solid" id="saySend">发送</button></form></article></section>`
 drafts()
 $('#leave').onclick=()=>{pickFilm('');studio()}
 $('#sayForm').onsubmit=e=>{e.preventDefault();tell($('#sayText').value)}
 $('#sayText').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();tell($('#sayText').value)}}
 show()
}
async function director(key,payload){
 let result=await api(key,{...payload,background:true})
 while(result.pending){
  await new Promise(resolve=>setTimeout(resolve,600))
  result=await api('film_wait',{token:result.pending})
 }
 return result
}
async function tell(text){
 text=text.trim()
 if(!text||T.asking||T.screening||running(T.x))return
 const id=T.id,goods=T.goods
 T.asking=text;$('#sayText').value='';show()
 let x,wrong
 try{x=await director('film_chat',{id,goods,text,research:id?null:T.context})}catch(e){wrong=e.message}
 // 等回复时换到了别的片子：这句已经存在那条片子里，不动现在这页。
 if(T.asking!==text||T.id!==id||T.goods!==goods)return
 T.asking=''
 if(x){T.x=x;T.id=x.id;T.goods='';sessionStorage.setItem('ordos-film',x.id)}
 if(!here())return
 if(wrong){notify(wrong);$('#sayText').value=text}
 show()
}
const step=(k,more={})=>act(async()=>{T.x=await api(k,{id:T.id,...more});show()})
function show(){
 if(!here()||!$('#stage'))return
 const x=T.x,item=x?.item||T.b.goods.find(g=>g.id===T.goods),busyNow=running(x)
 const wait=x?.stories?.length?'正在写，通常要半分钟到一分钟…':'正在想三个故事…'
 const talk=[...(x?.talk||[]),...(T.asking?[{me:true,text:T.asking},{wait:true,text:wait}]:[])]
 $('#says').innerHTML=(talk.length?'':'<div class="say ai">先说说顾客最常犹豫什么，或者直接让我给三个故事。</div>')+talk.map(t=>`<div class="say ${t.me?'me':'ai'} ${t.wait?'wait':''}">${esc(t.text)}</div>`).join('')
 $('#says').scrollTop=1e6
 const hints=T.asking||busyNow?[]:!x?T.brief?['按这个调研方向给我三个故事']:['直接给我三个故事',...T.b.leads.slice(0,3).map(p=>'顾客犹豫：'+p)]:!x.script?[...x.stories.map((s,i)=>'就拍第 '+(i+1)+' 个'),'换三个故事']:['第一句更抓人一点','换一个结尾']
 $('#hints').innerHTML=hints.map(h=>`<button class="chip">${esc(h)}</button>`).join('')
 $('#hints').querySelectorAll('button').forEach(b=>b.onclick=()=>tell(b.textContent))
 $('#saySend').disabled=$('#sayText').disabled=!!T.asking||busyNow||!T.b.live
 $('#sayText').placeholder=busyNow?'片子正在做，做完再改':'说想法，或接着说哪里要改'
 clearTimeout(reelTimer)
 if(busyNow)reelTimer=setTimeout(poll,4000)
 // 内容没变就不重建，免得正在放的视频断掉。
 const key=JSON.stringify([x,T.asking,item?.id,T.assets]);if(key===T.seen)return
 T.seen=key
 $('#stage').innerHTML=`<div class="line item"><img src="${esc(item.image)}" alt=""><div class="flex"><b>${esc(item.title)}</b><small>${x?.script?'《'+esc(x.script.title)+'》第 '+x.version+' 版脚本':'还没定故事'}${x?`　已花约 ${usd(x.cost)}`:''}</small></div></div>`+(T.asking?`<div class="make"><b class="flex">${wait}</b><i class="spin"></i></div>`:'')+stockPanel(x,item)+researchBrief(x)+(x?.film?done(x):'')+screenPanel(x)+(x?.script?sheetOf(x):'')+(x?.stories?.length?tales(x):x?'':blank())
 wire(x)
 if(T.asking||!T.b.live)root.querySelectorAll('#stage button:not(#browse)').forEach(b=>b.disabled=true)
}
const blank=()=>`<article><h2>怎么做</h2><p>一、助手按这件商品的参数给三个故事，你挑一个。</p><p>二、看四个镜头的口播和画面，哪里不对直接说。</p><p>三、确认花费，自动出画面、视频、配音和成片，通常 5 到 10 分钟。关掉页面也会继续做。</p></article>`
function tales(x){
 const list=`<div class="tales">${x.stories.map((s,i)=>`<article><small>${i+1===x.best?'推荐先拍':'故事 '+(i+1)}</small><h3>${esc(s.title)}</h3><div class="original">${esc(s.hook)}</div><p>${esc(s.plot)}</p><small>${esc(s.why)}</small><button class="${!x.script&&i+1===x.best?'solid':''}" data-story="${i+1}">${x.script?'改拍这个':'就拍这个'}</button></article>`).join('')}</div>`
 return x.script?`<details><summary>另外几个故事</summary>${list}</details>`:`<h2 class="gap">${x.hesitation?'回答顾客的犹豫：'+esc(x.hesitation):'三个故事'}</h2>${list}`
}
const tag=ids=>ids.join('、')==='过渡'?'':`<small>依据：${esc(ids.join('、'))}</small>`
function sheetOf(x){
 const s=x.script,busyNow=running(x),fresh=!x.film&&x.state==='聊'
 const missing=s.shots.flatMap((t,i)=>t.source&&!x.assets.some(a=>a.id===t.source.id)?[i+1]:[])
 const bar=T.asking?'':busyNow?`<div class="make"><span class="flex"><b>${x.state==='排队'?'排队中，前面的片子做完就开始':esc(x.step||'正在做')}</b><small>通常 5 到 10 分钟，关掉页面也会继续做。</small></span><i class="spin"></i></div>`
  :x.state==='没做完'?`<div class="make warning"><span class="flex"><b>${esc(x.error)}</b><small>做好的部分都留着，只补没做成的，预计 ${usd(x.need)}。</small></span><button class="solid" id="make">接着做</button></div>`
  :!x.film||x.film.stale?`<div class="make"><span class="flex"><b>${fresh?'脚本看好了就开始做':'脚本改过了，成片还是旧的'}</b><small>预计 ${usd(x.need)}${fresh?'，通常 5 到 10 分钟':'，只重做改过的部分'}。</small></span><button class="solid" id="make">${fresh?'确认，开始做':'按新脚本重做'}</button></div>`:''
 const notice=missing.length&&!busyNow?`<div class="make warning">第 ${missing.join('、')} 镜的素材已停用，请先在分镜下方换片。</div>`:bar
 return notice+`<div class="shots">${s.shots.map((t,i)=>shotCard(x,t,i)).join('')}
 <div class="shot"><div class="pic"><img src="/film/${x.id}/shop.jpg" alt=""><span>片尾 · 店铺原图</span></div><b>${esc(s.end.say)}</b><small>${esc(s.end.selling)}</small><small>${esc(s.end.cta)}</small>${tag(s.end.selling_basis)}</div></div>
 <details><summary>每一镜的画面和动作</summary>${s.shots.map((t,i)=>`<p><b>第 ${i+1} 镜</b>　${t.source?'直接剪入商户素材 · '+esc(t.source.kind)+' · '+t.source.id.slice(-6):esc(t.scene)+'<br>动作：'+esc(t.motion)}</p>`).join('')}<small>人物：${esc(s.cast)}　场景：${esc(s.place)}　配音：${esc(s.voice)}</small></details>
 <details><summary>商品事实 · ${x.facts.length} 条</summary>${x.facts.map(f=>`<p><b>〔${esc(f.id)}〕</b>　${esc(f.fact)}　<span class="muted">${esc(f.source)}</span></p>`).join('')}</details>`
}
function done(x){
 const f=x.film
 const blocked=x.script.shots.some(t=>t.source&&!x.assets.some(a=>a.id===t.source.id))
 return `<article class="done"><video controls playsinline preload="metadata" src="${f.src}" poster="${f.poster}"></video><div><h2>${esc(x.script.title)}</h2><small>${Math.round(f.seconds)} 秒 · 第 ${f.version} 版脚本${f.stale?' · 脚本已经改过':''}</small>
 <p>发布文案</p><div class="original">${esc(x.script.caption)}</div>
 <small>${f.sources?.length?'已剪入商户素材 · '+f.sources.map(a=>'第'+a.n+'镜 '+esc(a.kind)+' '+a.id.slice(-6)).join('、')+'。'+(f.sources.length<4?'其余分镜为 AI 生成。':''):'前四镜为 AI 生成。'}片尾是店铺原图，配音是合成声音。成分这类说法取自商品页，发布前请对一下质检报告。</small>
 <div class="line"><a class="key" href="${f.src}" download="${esc(x.script.title)}.mp4">下载</a>${f.stale||running(x)||blocked?'':`<button class="solid" id="toReview">${x.episode?'去送审':'存成稿件，去送审'}</button>`}</div></div></article>`
}
function checkLine(row){
 return `<span class="use-status${row.used?' met':''}">${row.used?'已采用':'未检出'}</span>${esc(row.detail)}`
}
function researchPanel(plan,report,goods,assets){
 const has=t=>assets.some(a=>a.kind===t.footageKind)
 const selected=t=>report?.sources?.filter(a=>a.kind===t.footageKind&&assets.some(r=>r.id===a.id))||[]
 if(!plan)return ''
 const tasks=plan.tasks.map(t=>`<li><b>${has(t)?'已备画面，待核对':esc(t.kind)} · ${esc(t.name)}</b>
 ${selected(t).length?'已选入 '+selected(t).map(a=>'第'+a.n+'镜').join('、'):has(t)?'可选用':''}
 <p>${esc(t.how)} <a href="${footageLink(goods,t.footageKind)}" target="_blank" rel="noopener">${has(t)?'管理':'上传'}${esc(t.footageKind)} ↗</a></p></li>`).join('')
 const todo=tasks?`<details class="needs" ${report?'':'open'}><summary>待补拍与核对 · ${plan.tasks.length} 项</summary><ul>${tasks}</ul></details>`:''
 if(!report)return `<div class="adoption"><b>本次怎么拍</b><p>${esc(plan.why)}</p>${todo}<details><summary>编导要求</summary>${plan.rules.map(t=>`<p>${esc(t)}</p>`).join('')}</details></div>`
 const absent=report.checks.filter(q=>!q.used)
 return `<div class="adoption">
 <div class="line"><b class="flex">调研采用检查 · ${esc(report.stage)} · 第 ${report.version} 版</b><b>${report.used} / ${report.total}</b></div>
 <small>${plan.care?'核对口播与片尾行动':'核对选题需要的商品字段引用'}。实拍证据另核，不按提问判定已补拍。${report.stage==='成片'?'本次检查使用合成时的脚本，仍需人工看片。':''}</small>
 ${report.risks.map(t=>`<p class="kb-missing">${esc(t)}</p>`).join('')}
 ${report.checks.map(q=>`<div class="check"><b>${esc(q.name)}</b><div>${checkLine(q)}</div></div>`).join('')}
 ${plan.care&&tasks?`<p class="kb-missing">仍需核实 · ${report.tasks.map(t=>esc(t.name)).join('、')}。上传画面不会自动确认商品参数。</p>`:''}
 ${absent.length&&plan.care?'<button id="applyChecks">把未采用项带入改稿</button>':''}
 ${todo}</div>`
}
function researchBrief(x){
 const c=x?.research||(!x&&T.brief)
 if(!c)return x?'':'<div class="kb-use"><button id="browse">先看这类商品的调研 →</button><small>选人群、查依据、核对待补资料。也可直接与编导对话。</small></div>'
 const plan=x?.plan||T.plan
 return `<div class="kb-use"><div class="line"><b class="flex">${esc(c.name)} · ${esc(c.segment.name)}　/　${esc(c.topic.level)}</b>${!x?'<button id="browse">换方向</button>':''}</div>
 <h3>${esc(c.topic.title)}</h3><small>研究版本 ${esc(c.version)}${plan?.sources.length?' · '+esc(plan.sources.map(s=>s.title).join('、')):''}</small>
 ${researchPanel(plan,x?.adoption,x?.item.id||T.goods,x?.assets||T.assets||[])}
 <details><summary>拍摄建议与注意事项</summary><p>${esc(c.topic.idea)}</p><small>${esc(c.topic.risk)}</small></details>
 ${x?`<details><summary>本稿调研依据 · ${c.sources.length} 项</summary>${c.sources.map(r=>`<p>${esc(r.title)} · ${esc(r.date)}<br>${esc(r.summary)}</p>`).join('')}</details>`:'<small>点击右侧建议或发送想法后，编导将按这个方向创作并消耗对话额度。</small>'}</div>`
}
function screenPanel(x){
 if(!x||T.asking||running(x)||(!x.script&&!x.stories?.length))return ''
 const r=x.screening
 const label=x.script?'第 '+x.version+' 版分镜':'故事提案'
 return `<div class="kb-screen"><div class="line"><b class="flex">AI 模拟试映 · ${label}</b>${r?'':'<button id="screen">试映本版 · 约 $0.03</button>'}</div>
 <small>${esc(r?.audience||x.research?.segment.name||'潜在顾客')} · 文字模拟，仅供修改创意。非真人意见或销量预测。${r?'已保存本版结果。':'使用制作模型额度。'}</small>
 ${r?r.rows.map((a,i)=>`<details ${i?'':'open'}><summary>${esc(r.titles[i])}</summary>
 ${Object.entries({hook:'开头',recall:'记住了什么',doubt:'哪里有疑问',barrier:'还缺什么',change:'修改建议'}).map(([k,t])=>`<p><b>${t}</b>　${esc(a[k])}</p>`).join('')}
 <button data-suggestion="${i}">带入对话，先看再发</button></details>`).join(''):''}</div>`
}
async function refreshStock(){
 const x=T.x,id=x?.item.id||T.goods
 try{
  const list=await api('film_assets',{goods:id})
  if(x!==T.x||!here()||(!x&&id!==T.goods))return
  if(x)x.assets=list
  else T.assets=list
  T.seen='';show()
 }catch(e){notify(e.message)}
}
function wire(x){
 if($('#refreshStock'))$('#refreshStock').onclick=refreshStock
 root.querySelectorAll('[data-attach]').forEach(el=>el.onchange=()=>act(async()=>{
  const n=+el.dataset.attach,asset=el.value
  el.value=x.script.shots[n-1].source?.id||''
  T.x=await api('film_attach',{id:x.id,n,asset,expected:x.screenKey})
  show()
 }))

 if($('#applyChecks'))$('#applyChecks').onclick=()=>{
  const box=$('#sayText')
  if(box.value.trim()&&!confirm('替换还未发送的文字？'))return
  box.value='按本版调研检查修改脚本，保留其余镜头，不补编实证。'+x.adoption.checks.filter(q=>!q.used).map(q=>q.detail).join('')
  box.focus()
 }
 if($('#browse'))$('#browse').onclick=()=>Industry.browse(T.b.goods.find(g=>g.id===T.goods))
 if($('#screen'))$('#screen').onclick=()=>act(async()=>{
  T.screening=true
  $('#screen').textContent='正在模拟试读…'
  try{T.x=await director('film_screen',{id:x.id,expected:x.screenKey})}
  finally{T.screening=false;T.seen='';show()}
 })
 root.querySelectorAll('[data-suggestion]').forEach(b=>b.onclick=()=>{
  const i=+b.dataset.suggestion,a=x.screening.rows[i]
  const prompt=(x.script?'修改这版脚本':'就拍第 '+(i+1)+' 个')+'。参考模拟建议，先核对商品事实，资料不够就换角度。'+a.change
  const box=$('#sayText')
  if(box.value.trim()&&!confirm('替换还未发送的文字？'))return
  box.value=prompt;box.focus()
 })

 root.querySelectorAll('[data-story]').forEach(b=>b.onclick=()=>tell('就拍第 '+b.dataset.story+' 个'))
 if($('#make'))$('#make').onclick=()=>step('film_make')
 root.querySelectorAll('[data-redo]').forEach(b=>b.onclick=()=>confirm(`重拍第 ${b.dataset.redo} 镜，画面和视频都会重新生成，预计花 $${b.dataset.cost}。继续吗？`)&&step('film_redo',{n:+b.dataset.redo}))
 root.querySelectorAll('.shot video').forEach(m=>m.onclick=()=>m.paused?m.play():m.pause())
 if($('#toReview'))$('#toReview').onclick=()=>act(async()=>{const r=await api('film_send',{id:x.id});await refresh();E=H.episodes.find(e=>e.id===r.episode)||E;making='edit';draw()})
}
async function poll(){
 const id=T.id
 try{const x=await api('film',{id});if(T.id!==id||!here())return;T.x=x;if(!running(x))notify(x.state==='做好了'?'片子做好了':x.error)}catch{}
 if(T.id===id&&here())show()
}
