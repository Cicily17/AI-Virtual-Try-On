// 拍成故事片：左边看故事、分镜和成片，右边和编导助手聊。对话、出片走 /api/film*（services/film.py）。
// 和内容工作台共用一个页面：$、root、esc、api、act、notify、v、H、E 都在 content.html 里。
// T：id 正在做的片子，goods 刚选、还没说话的商品，x 服务端给的片子，b 进页面时的清单，asking 等回复的那句话。
const T={id:sessionStorage.getItem('ordos-film')||'',goods:'',x:null,b:null,asking:'',seen:''}
let reelTimer
const usd=n=>n>0&&n<.01?'不到 $0.01':'$'+(+n).toFixed(2),running=x=>['排队','制作中'].includes(x?.state)
const here=()=>v===1&&making==='film'
function pickFilm(id,goods=''){Object.assign(T,{id,goods,x:null,asking:'',seen:'',context:null,brief:null,screening:false});id?sessionStorage.setItem('ordos-film',id):sessionStorage.removeItem('ordos-film')}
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
const top3=extra=>`<div class="line"><h1 class="flex">拍成故事片</h1>${extra}<button id="toDrafts">稿件与审核 · ${H.episodes.length}</button></div>`
function drafts(){$('#toDrafts').onclick=()=>act(async()=>{clearTimeout(reelTimer);await refresh(E?.id);making='edit';draw()})}
// 只读对照两份已保存的脚本。调研和试读跟随各自脚本，不套用当前知识库。
async function compareFilms(value){
 const ids=value.split(',')
 root.innerHTML='<h1>正在读取两份脚本…</h1>'
 try{
  if(ids.length!==2||ids[0]===ids[1]||!ids.every(id=>/^[a-f0-9]{12}$/.test(id)))throw Error('请选两份不同的脚本')
  const rows=await Promise.all(ids.map(id=>api('film',{id})))
  if(rows.some(x=>!x.script))throw Error('有一份还在选故事，写好脚本后才能对照')
  const [a,b]=rows
  const sameItem=a.item.id===b.item.id
  const sameFacts=sameItem&&JSON.stringify(a.facts)===JSON.stringify(b.facts)
  const requests=x=>x.talk.filter(t=>t.me).map(t=>t.text)
  const sameAsk=JSON.stringify(requests(a))===JSON.stringify(requests(b))
  function pane(x,i){
   const r=x.research
   const source=r?.sources.find(s=>s.type==='AI 模拟'&&s.title.includes('Atypica'))
   const label=source?'含 Atypica 模拟':r?'行业调研':'未选行业调研'
   return `<div class="pane"><span>${i?'右稿':'左稿'}　/　${label}</span>
    <b>${esc(x.script.title)}</b>${sameItem?'':esc(x.item.title)}
    <small>${r?'研究 '+esc(r.version)+' · '+esc(r.segment.name):'仅商品资料'}</small>
    <a href="/?film=${x.id}">打开第 ${x.version} 版脚本 ↗</a></div>`
  }
  const verse=(title,fn)=>`<div class="verse"><h3>${esc(title)}</h3><div class="pair">${rows.map(x=>`<div>${fn(x)}</div>`).join('')}</div></div>`
  const dialogue=motion=>['第一镜','第二镜','第三镜','第四镜','片尾'].map((title,i)=>verse(title,x=>{
   const s=x.script,r=i===4?s.end:s.shots[i]
   const description=i===4?'店铺原图 · '+s.end.product:r.scene+'\n'+r.motion
   return `<strong>${esc(r.say)}</strong>${motion?`<p>${esc(description)}</p>`:''}${tag(r.basis.map(esc))}`
  })).join('')+verse('片尾卖点与引导',x=>esc(x.script.end.selling)+' · '+esc(x.script.end.cta))+verse('发布文案',x=>esc(x.script.caption))
  const evidence=()=>verse('选择的方向',x=>esc(x.research?.topic.title||'未选行业调研'))+
   verse('选题建议',x=>esc(x.research?.topic.idea||'无'))+
   verse('本稿待补的资料',x=>esc(x.research?.missing.join('、')||'未列出'))+
   verse('依据',x=>esc(x.research?.sources.map(s=>s.type+' · '+s.title).join('\n')||'仅商品资料'))+
   verse('制作要求',x=>esc(requests(x).join('\n\n')))
  const screen=()=>Object.entries({hook:'开场',recall:'记住了什么',doubt:'哪里有疑问',barrier:'还缺什么',change:'建议怎么改'}).map(([k,t])=>verse(t,x=>esc(x.screening?.rows[0]?.[k]||'本版暂无试读'))).join('')
  const views=[['口播',()=>dialogue(false)],['分镜',()=>dialogue(true)],['调研输入',evidence],['AI 试读',screen]]
  root.innerHTML=`<section class="compare"><div class="line item">${sameItem?`<img alt="" src="${esc(a.item.image)}">`:''}
   <div class="flex"><h1>脚本对照</h1><small>${sameItem?esc(a.item.title):'不同商品'} · ${sameFacts?'商品资料一致':'请分别核对商品资料'} · ${sameAsk?'制作要求一致':'制作要求不同'}</small></div></div>
   <div class="pair">${rows.map(pane).join('')}</div>
   <div class="line views">${views.map(([name],i)=>`<button class="chip" data-compare="${i}">${name}</button>`).join('')}</div>
   <small id="compareNote"></small><div class="verses"></div></section>`
  const buttons=root.querySelectorAll('[data-compare]')
  function showView(i){
   buttons.forEach((btn,n)=>btn.setAttribute('aria-pressed',n===i))
   $('#compareNote').textContent=i===3?'制作模型分别试读两份文字，未展示调研来源。仅供改稿，未测量真实观看行为。':'只读对照当前保存的脚本，查看不消耗制作额度。'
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
 root.innerHTML=top3('<button id="explore">从行业调研选方向</button>')+`<small>挑一件在售商品，助手先给三个故事。脚本和花费你确认了才开始做，做好约 15 秒的竖屏片。${b.live?`今天还能做 ${b.left} 条。`:'出图服务还没有接通，现在只能看做过的片子。'}</small>
 ${b.films.length?`<div class="line gap"><h2>做过的片子</h2>${b.films.length>1?'<button id="choosePair">对照两份脚本</button>':''}<small id="pairHint"></small></div><div class="picks">${b.films.map(f=>tile(f.id,'data-film',f.image,f.title,({聊:'还没开拍'}[f.state]||f.state)+' · '+f.item)).join('')}</div>`:''}
 <h2 class="gap">在售商品</h2><div class="picks">${b.goods.map(g=>tile(g.id,'data-goods',g.image,g.title,g.kind+(g.ready?'':' · 缺参数，能说的不多'))).join('')||'<p>还没有上架带图的商品，先在组织者台上架。</p>'}</div>`
 drafts()
 $('#explore').onclick=()=>Industry.browse()
 let choosing=false,left=''
 if($('#choosePair'))$('#choosePair').onclick=()=>{
  choosing=!choosing;left=''
  $('#choosePair').textContent=choosing?'取消对照':'对照两份脚本'
  $('#pairHint').textContent=choosing?'先选左稿，再选右稿。':''
  root.querySelectorAll('[data-film]').forEach(t=>t.disabled=false)
 }
 root.querySelectorAll('[data-film]').forEach(t=>t.onclick=()=>{
  if(!choosing){pickFilm(t.dataset.film);studio();return}
  if(left){location.assign('/?compare='+left+','+t.dataset.film);return}
  left=t.dataset.film;t.disabled=true
  $('#pairHint').textContent='左稿已选《'+t.querySelector('b').textContent+'》，请选择右稿。'
 })
 root.querySelectorAll('[data-goods]').forEach(t=>{t.disabled=!b.live;t.onclick=()=>{pickFilm('',t.dataset.goods);window.scrollTo(0,0);room()}})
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
 const key=JSON.stringify([x,T.asking,item?.id]);if(key===T.seen)return
 T.seen=key
 $('#stage').innerHTML=`<div class="line item"><img src="${esc(item.image)}" alt=""><div class="flex"><b>${esc(item.title)}</b><small>${x?.script?'《'+esc(x.script.title)+'》第 '+x.version+' 版脚本':'还没定故事'}${x?`　已花约 ${usd(x.cost)}`:''}</small></div></div>`+(T.asking?`<div class="make"><b class="flex">${wait}</b><i class="spin"></i></div>`:'')+researchBrief(x)+(x?.film?done(x):'')+screenPanel(x)+(x?.script?sheetOf(x):'')+(x?.stories?.length?tales(x):x?'':blank())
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
 const bar=T.asking?'':busyNow?`<div class="make"><span class="flex"><b>${x.state==='排队'?'排队中，前面的片子做完就开始':esc(x.step||'正在做')}</b><small>通常 5 到 10 分钟，关掉页面也会继续做。</small></span><i class="spin"></i></div>`
  :x.state==='没做完'?`<div class="make warning"><span class="flex"><b>${esc(x.error)}</b><small>做好的部分都留着，只补没做成的，预计 ${usd(x.need)}。</small></span><button class="solid" id="make">接着做</button></div>`
  :!x.film||x.film.stale?`<div class="make"><span class="flex"><b>${fresh?'脚本看好了就开始做':'脚本改过了，成片还是旧的'}</b><small>预计 ${usd(x.need)}${fresh?'，通常 5 到 10 分钟':'，只重做改过的部分'}。</small></span><button class="solid" id="make">${fresh?'确认，开始做':'按新脚本重做'}</button></div>`:''
 return bar+`<div class="shots">${s.shots.map((t,i)=>{const p=x.shots[i];return `<div class="shot"><div class="pic">${p.clip?`<video src="${p.clip}" poster="${p.frame}" muted loop playsinline preload="none" title="点一下放这一镜"></video>`:p.frame?`<img src="${p.frame}" alt="">`:`<p>${esc(t.scene)}</p>`}<span>${i+1}</span></div><b>${esc(t.say)}</b>${tag(t.basis)}${p.note?`<small class="bad">请看一下：${esc(p.note)}</small>`:''}${p.clip&&!busyNow&&!T.asking?`<button class="chip" data-redo="${i+1}" data-cost="${p.redo}">重拍 ${usd(p.redo)}</button>`:''}</div>`}).join('')}
 <div class="shot"><div class="pic"><img src="/film/${x.id}/shop.jpg" alt=""><span>片尾 · 店铺原图</span></div><b>${esc(s.end.say)}</b><small>${esc(s.end.selling)}</small><small>${esc(s.end.cta)}</small>${tag(s.end.selling_basis)}</div></div>
 <details><summary>每一镜的画面和动作</summary>${s.shots.map((t,i)=>`<p><b>第 ${i+1} 镜</b>　${esc(t.scene)}<br>动作：${esc(t.motion)}</p>`).join('')}<small>人物：${esc(s.cast)}　场景：${esc(s.place)}　配音：${esc(s.voice)}</small></details>
 <details><summary>商品事实 · ${x.facts.length} 条</summary>${x.facts.map(f=>`<p><b>〔${esc(f.id)}〕</b>　${esc(f.fact)}　<span class="muted">${esc(f.source)}</span></p>`).join('')}</details>`
}
function done(x){
 const f=x.film
 return `<article class="done"><video controls playsinline preload="metadata" src="${f.src}" poster="${f.poster}"></video><div><h2>${esc(x.script.title)}</h2><small>${Math.round(f.seconds)} 秒 · 第 ${f.version} 版脚本${f.stale?' · 脚本已经改过':''}</small>
 <p>发布文案</p><div class="original">${esc(x.script.caption)}</div>
 <small>前四镜是 AI 生成的画面，片尾是店铺原图，配音是合成声音。成分这类说法取自商品页，发布前请对一下质检报告。</small>
 <div class="line"><a class="key" href="${f.src}" download="${esc(x.script.title)}.mp4">下载</a>${f.stale||running(x)?'':`<button class="solid" id="toReview">${x.episode?'去送审':'存成稿件，去送审'}</button>`}</div></div></article>`
}
function researchBrief(x){
 const c=x?.research||(!x&&T.brief)
 if(!c)return x?'':'<div class="kb-use"><button id="browse">先看这类商品的调研 →</button><small>选人群、查依据、核对待补资料。也可直接与编导对话。</small></div>'
 return `<div class="kb-use"><div class="line"><b class="flex">${esc(c.name)} · ${esc(c.segment.name)}　/　${esc(c.topic.level)}</b>${!x?'<button id="browse">换方向</button>':''}</div>
 <h3>${esc(c.topic.title)}</h3><p>${esc(c.topic.idea)}</p><small>研究版本 ${esc(c.version)}　·　${esc(c.topic.risk)}</small>
 ${c.missing.length?`<small class="kb-missing">待补 ${esc(c.missing.join('、'))}。不据此承诺效果。</small>`:''}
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
function wire(x){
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
