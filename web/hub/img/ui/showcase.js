// Keep uploaded covers and the original product screenshot on detail pages.
function coverArt(w){
 if(w.id==='w-tryon' && w.cover==='img/work-tryon.jpg') return 'img/tryon.webp'
 if(w.id==='w-content' && !w.cover) return 'img/studio.webp'
 return w.cover
}
function buddies(){
 return `<button class="buddies" data-guide aria-label="牛多多和羊暖暖，帮我找 AI 方案">
  <img src="${pairArt}" alt="牛多多和羊暖暖概念形象"><span>${icon('spark')} 找 AI 方案</span></button>`
}
function hero(works){
 const feature=works[0]
 const apply=`<button class="btn primary" data-open="org">企业申请入驻 ${icon('arrow')}</button>`
 const guide=`<button class="btn ghost" data-guide>${icon('spark')} 找 AI 方案</button>`
 const lead='<p class="lead">试用 AI 工具，看看本地企业的成果。<br>有新需求，找贡献者一起做。</p>'
 if(design()==='night')return `<section class="hero galaxy"><div class="stars" aria-hidden="true"></div><div class="wrap">
  <div class="eyebrow">${icon('spark')} 暖城多味 · 鄂尔多斯</div>
  <h1>企业的下一步，<em>与 AI 共创</em></h1>
  <p class="lead">试用贡献者的 AI 工具，探索大模型与本地企业的 AI 成果。</p>
  <form id="quick-match">${icon('spark')}<input aria-label="输入业务需求" maxlength="120" placeholder="想用 AI 解决什么问题？"><button class="btn primary" aria-label="匹配方案">${icon('arrow')}</button></form>
  <div class="suggestions">${examples()}</div>
  <div class="acts">${apply}<a href="#/community">进入贡献者社区 ${icon('jump')}</a></div>
  </div>${buddies()}</section>`
 if(design()==='field') return `<section class="hero editorial"><div class="wrap">
  <div class="copy"><div class="eyebrow">ORDOS 　/　 鄂尔多斯</div>
  <h1>生于暖城，<br><em>与 AI 共创。</em></h1>${lead}
  <div class="acts">${apply}${guide}</div></div>
  <div class="folio"><div id="story" aria-live="polite"></div>
  <div class="turn"><button aria-label="上一张" data-turn="-1">${icon('arrow')}</button><button aria-label="下一张" data-turn="1">${icon('arrow')}</button></div>
  ${buddies()}</div></div></section>`
 return `<section class="hero island">
  <div class="scenery"><div class="city">
   ${feature?`<a class="pin product" href="#/work/${esc(feature.id)}">${icon('box')}<b>${esc(feature.title)}</b>${sample(feature)}${icon('jump')}</a>`:''}
   <a class="pin co" href="#/community">${icon('people')}贡献者社区${icon('jump')}</a>
   ${buddies()}
  </div></div>
  <div class="wrap"><div class="copy">
   <div class="eyebrow"><i></i> 鄂尔多斯 · 企业 AI 能力平台</div>
   <h1>让 <em>AI</em> 走进<br>暖城的企业</h1>${lead}
   <div class="acts">${apply}${guide}</div>
  </div></div></section>`
}
function wireHero(){
 const block=$('.hero')
 if(!block) return
 if($('#quick-match')) $('#quick-match').onsubmit=e=>{
  e.preventDefault()
  openGuide(e.target.querySelector('input').value)
 }
 if($('#story')){
  const stories=[['img/field.webp','暖城风物 · 鄂尔多斯','orgs'],...D.works.filter(w=>!isStudioExample(w)&&coverArt(w)).map(w=>[coverArt(w),w.title,'work/'+w.id,w])]
  let index=0
  function show(){
   const [image,title,url,w]=stories[index]
   $('#story').innerHTML=`<a href="#/${esc(url)}"><img src="${esc(image)}" alt=""><div><small>${String(index+1).padStart(2,'0')} / ${String(stories.length).padStart(2,'0')}</small>${esc(title)} ${w?sample(w):''} ${icon('jump')}</div></a>`
  }
  show()
  block.querySelectorAll('[data-turn]').forEach(b=>{
   b.hidden=stories.length<2
   b.onclick=()=>{index=(index+Number(b.dataset.turn)+stories.length)%stories.length;show()}
  })
 }
 if(!matchMedia('(pointer:fine) and (prefers-reduced-motion:no-preference)').matches) return
 const stars=block.querySelector('.stars')
 if(stars){
  // Scattered highlights on the outer edges of the fiber landscape.
  for(let i=0;i<56;i++){
   const dot=document.createElement('i')
   dot.style.left=(i%2?100-(i*23%33):i*19%33)+'%'
   dot.style.top=(i*67%83+4)+'%'
   dot.style.animationDelay=-(i%17)*.26+'s'
   stars.append(dot)
  }
 }
 block.onpointermove=e=>{
  const rect=block.getBoundingClientRect()
  block.style.setProperty('--dx',((e.clientX-rect.left)/rect.width-.5)*16+'px')
  block.style.setProperty('--dy',((e.clientY-rect.top)/rect.height-.5)*12+'px')
 }
 block.onpointerleave=()=>{block.style.removeProperty('--dx');block.style.removeProperty('--dy')}
}

// Local, deterministic directory search. Nothing leaves the page until a form is submitted.
const topics=[
 ['AI 试穿选品','试穿 试衣 上身 搭配 换装 选品 试戴 虚拟穿搭','让顾客在手机上试穿','先选几款主打商品，准备正面图和尺码表，约定要支持的手机机型与试穿效果。'],
 ['品牌数字人','数字人 数字员工 虚拟人 景区 导览 讲解 主播 配音','做一位数字讲解员','先确定使用场景、形象授权和讲解范围，选一段内容制作演示。'],
 ['视频运营包','视频 拍摄 剪辑 短片 抖音 快手 视频号','制作一批短视频','先明确发布平台、视频数量和时长，用一条样片确认节奏与风格。'],
 ['内容营销包','脚本 口播 文案 图文 小红书 营销 推广 内容生成 内容工厂','把工艺资料写成口播','准备可核实的产品资料与素材，先写一条能追溯出处的样稿。'],
 ['工厂 ERP 包','erp 工厂 交期 生产 库存 询单 排产 订单 产能 报价','根据库存测算交期','先用一笔脱敏订单，核对库存、产能和交期计算规则。'],
 ['定制化项目','定制 智能体 软件 客服 系统 网站 小程序','定制业务工具','描述使用者、现有流程和最费时的一步，再选一个可以验收的场景。']
]
function examples(){
 return topics.slice(0,3).map(([label],i)=>`<button type="button" data-example="${i}">${label.replace('包','')}</button>`).join('')
}
function openGuide(initial=''){
 const dlg=$('#guide')
 dlg.innerHTML=`<div class="guide-inner">
  <button class="x" aria-label="关闭">×</button>
  <img src="${pairArt}" alt="牛多多和羊暖暖概念形象">
  <h2 id="guide-title">找 AI 方案</h2><p class="muted">查找工具、大模型、项目、企业和贡献者。</p>
  <form class="lookup">${icon('search')}<input type="search" autocomplete="off" maxlength="120" aria-label="查找工具、大模型、项目、企业与贡献者" placeholder="如，顾客能在手机上试穿吗？"></form>
  <div class="suggestions">${examples()}</div>
  <div id="matches" aria-live="polite"></div></div>`
 const input=dlg.querySelector('input')
 dlg.querySelector('.x').onclick=()=>dlg.close()
 dlg.querySelector('form').onsubmit=e=>{e.preventDefault();dlg.querySelector('#matches a, #matches button')?.click()}
 input.oninput=()=>matchGuide(input.value)
 input.value=initial
 matchGuide(initial)
 if(!dlg.open)dlg.showModal()
 input.focus()
}
function matchGuide(input){
 const q=input.trim().toLowerCase()
 const topic=topics.map(t=>({t,hits:t[1].split(' ').filter(k=>q.includes(k)).length})).filter(x=>x.hits).sort((a,b)=>b.hits-a.hits)[0]?.t
 const terms=q.split(/\s+/).filter(Boolean)
 const sponsor={id:'text',title:'OpenDev · 赛事模型赞助商'}
 const entries=[
  ...D.tools.map(x=>[x,'tool','AI 工具',[x.summary,...x.tags,person(x.person_id)?.name,'AI 工具',x.id==='content-factory'?'写口播 文案 内容工厂':''].join(' ')]),
  [sponsor,'models','AI 大模型','算力 接入 额度 API AI 大模型'],
  ...modelTopics.map(x=>[{...x,title:x.title+' · '+x.models},'models','AI 大模型',x.use]),
  ...D.works.filter(x=>!isStudioExample(x)).map(x=>[x,'work','成果',x.summary]),
  ...D.orgs.map(x=>[x,'org','企业',[x.industry,...x.tags||[]].join(' ')]),
  ...D.people.map(x=>[x,'person','贡献者',(x.skills||[]).join(' ')]),
  ...D.needs.map(x=>[x,'need',x.status,x.background])
 ]
 const matches=[]
 for(const [x,path,label,info] of entries){
  const name=x.title||x.name, text=[name,x.kind,info].join(' ').toLowerCase()
  const direct=terms.some(k=>text.includes(k))
  if(q && !direct && !(topic && (x.kind===topic[0]||topic[1].split(' ').some(k=>text.includes(k)))))continue
  if(!q&&!['tool','work'].includes(path)&&label!=='征集中'&&x!==sponsor)continue
  const weight=q&&name.toLowerCase().includes(q)?4:direct?3:(topic && x.kind===topic[0])?2:1
  matches.push({weight,item:`<a class="mini" href="#/${path}/${esc(x.id)}"><span>${esc(label)}</span><b>${esc(name)}</b>${sample(x)}${icon('arrow')}</a>`})
 }
 $('#matches').innerHTML=`${topic?`<div class="proposal"><b>${icon('spark')} ${topic[0]}</b><p>${topic[3]}</p></div>`:''}
  <div class="list">${matches.sort((a,b)=>b.weight-a.weight).slice(0,5).map(m=>m.item).join('')||'<p class="muted">暂时没有匹配的项目，可以提交需求请运营协助。</p>'}</div>
  <button class="btn primary" id="brief">${q?'带入需求表单':'填写企业需求'}${icon('arrow')}</button>`
 $('#brief').onclick=()=>{
  $('#guide').close()
  openForm('need')
  $('#dlg [name="background"]').value=input.trim()
  if(topic&&D.kinds.includes(topic[0])) $('#dlg [name="kind"]').value=topic[0]
 }
}
document.addEventListener('click',e=>{
 if(!D)return
 const example=e.target.closest('[data-example]')
 if(example)openGuide(topics[+example.dataset.example][2])
 if(e.target.closest('[data-guide]'))openGuide()
 if(e.target.closest('#guide a')||e.target===$('#guide'))$('#guide').close()
})
document.addEventListener('keydown',e=>{
 if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k' && D && !$('#dlg').open){
  e.preventDefault()
  if($('#guide').open)$('#guide').close()
  else openGuide()
 }
})
