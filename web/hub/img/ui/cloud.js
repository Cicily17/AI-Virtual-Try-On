// The cloud landing page keeps its own editorial layout. Lists and details still
// use the shared cards and the same public data in every theme.
function cloudHeading(kicker,title,path,label){
 return `<div class="cloud-heading"><div><span class="chapter" lang="en">${kicker}</span>
  <h2>${title}</h2></div><a class="see-all" href="#/${path}">${label} ${icon('arrow')}</a></div>`
}

function projectPoster(w,i){
 const art=coverArt(w),live=w.state==='已上线'
 const look=art==='img/tryon.webp'?'ice':art==='img/studio.webp'?'apricot':'custom'
 const description=look==='ice'?'手机实时试穿羊绒单品，<br>一句话定制新款。':
  look==='apricot'?'从工艺单到口播稿，<br>每句话都能查到出处。':esc(w.summary)
 const action=w.link&&live
 return `<article class="work poster ${look}${i===0?' frame':''}">
  <img class="poster-art" src="${esc(art||'img/cloud.webp')}" alt="">
  <div class="poster-copy">
   <div class="poster-label"><span class="${live?'online':'offline'}">${esc(w.state)}</span><i></i>${esc(w.kind)}${sample(w)}</div>
   <h3>${esc(w.title)}</h3>
   <p>${description}</p>
   <div class="poster-links">
    ${action?`<a class="launch" href="${esc(w.link)}" target="_blank" rel="noopener" aria-label="立即体验${esc(w.title)}">立即体验 ${icon('jump')}</a>`:''}
    <a class="${action?'story-link':'launch story-link'}" href="#/work/${esc(w.id)}" aria-label="查看${esc(w.title)}详情">项目详情 ${icon('arrow')}</a>
   </div>
  </div></article>`
}

function companyScene(o){
 if(o.id==='palandi')return 'knit-isle'
 if(o.id==='qingchuan')return 'mill-isle'
 if(o.industry==='文旅')return 'steppe-isle'
 if(o.industry==='羊绒纺织')return 'knit-isle'
 return 'cloud'
}
function companyRow(o,i,companies){
 const heading=companies.length===1?`<h3 class="sole-brand">${esc(o.name)} ${sample(o)}</h3>`:
  `<h3><button type="button" aria-expanded="${i===0}" aria-controls="company-${i}" data-show="${i}">
    <span class="company-index">0${i+1}</span><span>${esc(o.name)}</span>${sample(o)}
    <span class="toggle-sign" aria-hidden="true"></span>
   </button></h3>`
 return `<div class="showroom-row">
  ${heading}
  <div class="company-body" id="company-${i}" ${i?'hidden':''}>
   <p>${esc(o.intro)}</p>
   <a href="#/org/${esc(o.id)}">${o.logo?logo(o):''}进入企业主页 ${icon('arrow')}</a>
  </div>
 </div>`
}
function companyArt(o,i){
 const scene=companyScene(o),src=esc(new URL('img/'+scene+'.webp',document.baseURI).href)
 return `<a class="company-scene" style="--art:url('${src}')" href="#/org/${esc(o.id)}" aria-label="查看${esc(o.name)}" ${i?'hidden':''}>
  <img class="scene-${scene}" src="${src}" alt="${esc(o.industry)}产业概念图" fetchpriority="low" loading="${i?'lazy':'eager'}"></a>`
}
function cloudCall(n){
 return `<a class="call-row" href="#/need/${esc(n.id)}">
   <div class="call-main">
    <div class="call-kind">${esc(n.kind)}${sample(n)}</div>
    <h3>${esc(n.title)}</h3>
    <div class="call-info"><span>${esc(n.org_name)}</span>${n.due?`<span>期望交付　${esc(n.due)}</span>`:''}</div>
   </div>
   <div class="call-price"><small>项目预算</small><b>${esc(n.budget||'面议')}</b></div>
   <span class="go">${icon('jump')}</span></a>`
}
function cloudPartner(p){
 return `<a class="call-row partner" href="#/person/${esc(p.id)}">
  <div class="call-main">
   <div class="call-kind">${esc(p.role)}${sample(p)}</div>
   <h3>${esc(p.name)}</h3>
   <div class="call-info">${esc((p.skills||[]).join('　/　'))}</div>
   <p>${esc(p.intro)}</p>
  </div>
  <span class="go">${icon('jump')}</span></a>`
}
function cloudHome(works,orgs,open){
 const companies=orgs.slice(0,6)
 const community=open.length?open.slice(0,3).map(cloudCall):D.people.slice(0,2).map(cloudPartner)
 return `<div class="cloud-story">
  <section class="posters" ${works.length?'':'hidden'}><div class="wrap">
   ${cloudHeading('AI SHOWCASE','精选 AI 成果','works','全部成果')}
   <div class="poster-grid">${works.slice(0,2).map(projectPoster).join('')}</div>
  </div></section>

  <section class="showroom" ${companies.length?'':'hidden'}><div class="wrap">
   ${cloudHeading('LOCAL BRANDS','入驻企业','orgs','全部企业')}
   <div class="stage">${companies.map(companyArt).join('')}</div>
   <div class="company-list">${companies.map(companyRow).join('')}</div>
  </div></section>

  <section class="open-calls" ${community.length?'':'hidden'}><div class="wrap">
   <div class="call-intro">${open.length?cloudHeading('OPEN CALLS','需求征集','community','进入需求大厅'):cloudHeading('COMMUNITY','贡献者社区','people','全部贡献者')}
    <img class="flight" src="img/flight.webp" fetchpriority="low" alt="">
   </div>
   <div class="call-list">${community.join('')}</div>
  </div></section>
  <section class="horizon">
   <img src="img/horizon.webp" fetchpriority="low" alt="">
   <div class="wrap">
    <h2>一起做下一个 AI 项目</h2>
    <div class="acts"><button class="btn primary" data-open="need">发布企业需求 ${icon('arrow')}</button>
     <button class="btn ghost" data-open="person">成为贡献者 ${icon('people')}</button></div>
    <a class="flow-link" href="#/flow">了解协作流程 ${icon('jump')}</a>
   </div>
  </section>
 </div>`
}

function wireCloud(){
 const stage=$('.showroom .stage')
 if(!stage)return
 const buttons=[...document.querySelectorAll('[data-show]')]
 const show=(i,expanded=true)=>{
  buttons.forEach((btn,j)=>{
   btn.setAttribute('aria-expanded',String(expanded&&j===i))
   document.getElementById(btn.getAttribute('aria-controls')).hidden=!expanded||j!==i
   stage.children[j].hidden=j!==i
  })
 }
 buttons.forEach((btn,i)=>{
  btn.onclick=()=>show(i,btn.getAttribute('aria-expanded')!=='true')
  btn.onkeydown=e=>{
   if(!['ArrowDown','ArrowUp'].includes(e.key))return
   e.preventDefault()
   const next=(i+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length
   buttons[next].focus()
   show(next)
  }
 })
 if(buttons.length<2)return
 let origin
 stage.addEventListener('touchstart',e=>{origin=e.touches.length===1?e.touches[0]:null},{passive:true})
 stage.addEventListener('touchend',e=>{
  if(!origin||e.touches.length)return
  const dx=e.changedTouches[0].clientX-origin.clientX
  const dy=e.changedTouches[0].clientY-origin.clientY
  if(Math.abs(dx)<50||Math.abs(dx)<1.5*Math.abs(dy))return
  const active=[...stage.children].findIndex(el=>!el.hidden)
  show((active+(dx<0?1:-1)+buttons.length)%buttons.length)
 },{passive:true})
}
