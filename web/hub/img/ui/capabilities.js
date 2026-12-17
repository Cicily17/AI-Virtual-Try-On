// 模型示例按用途整理。是否可用、账号和额度以赞助方当期目录为准。
const credits='https://credits.next-router.org'
const modelTopics=[
 {id:'text',title:'文案写作',models:'DeepSeek · 通义千问',use:'从工艺记录提炼卖点，写成口播脚本或商品介绍。',
  prompt:'请把下面的工艺记录写成一段门店口播。先回答顾客最关心的一个问题，再用两句短话解释做法。每句末尾标出对应的素材编号，资料里没有的事实请留空。\n工艺记录：[粘贴带编号的素材]'},
 {id:'image',title:'图片生成',models:'GPT Image · 豆包 Seedream',use:'把拍摄想法变成画面，预览新品海报的布景和构图。',
  prompt:'为一款[产品名称]设计竖版海报概念图。暖白色窗光从左侧照进来，近景呈现材质，右上方留出标题空间。背景只保留一件当地手工艺品，不添加文字和商标。'},
 {id:'video',title:'视频生成',models:'可灵 Kling · 豆包 Seedance',use:'为短视频设计镜头，先看运镜和节奏再安排实拍。',
  prompt:'设计一个五秒的竖屏商品镜头。从[产品名称]表面的细节开始，镜头缓慢后拉，露出整个产品和浅木色展台。保持光照与商品颜色一致，一个连续镜头，不加字幕。'}
]
const studioTool=()=>D.tools.find(x=>x.id==='content-factory')
const isStudioExample=w=>w.id==='w-content'&&w.sample&&w.title==='羊绒口播内容工厂'&&!!studioTool()
const external=(href,label,style='btn primary')=>`<a class="${style}" href="${esc(href)}" target="_blank" rel="noopener noreferrer">${label} ${icon('jump')}</a>`

function capabilities(){
 const tool=studioTool()||D.tools[0]
 const studio=tool?.id==='content-factory'
 return `<section class="capabilities" aria-label="AI 工具与大模型"><div class="wrap">
  <article class="cap ${studio?'studio-cover':'tool-cover'}">
   ${studio?'<img class="studio-art" src="img/studio.webp" alt="">':''}
   <div class="cap-heading"><h2><a href="#/tools" aria-label="AI 工具，查看全部工具">${icon('tools')} AI 工具 ${icon('arrow')}</a></h2></div>
   <div class="cap-body">
    <h3>${tool?esc(tool.title):'分享你的 AI 工具'}</h3>
    <p>${studio?'勾选工艺素材，试写一段有出处的口播。':tool?esc(tool.summary):'让更多本地企业用上你的作品。'}</p>
    <a class="cap-action" href="#/${tool?'tool/'+esc(tool.id):'tools'}">${studio?'试写口播':tool?'查看工具':'提交工具'} ${icon('arrow')}</a>
   </div>
  </article>
  <article class="cap model-cover">
   <div class="cap-heading"><h2><a href="#/models">${icon('models')} AI 大模型 ${icon('arrow')}</a></h2></div>
   <div class="cap-body">
    <h3>OpenDev</h3><p>EAD 黑客松鄂尔多斯站模型赞助商。</p>
    <a class="cap-action" href="#/models">按用途选模型 ${icon('arrow')}</a>
   </div>
  </article>
 </div></section>`
}

function toolByline(t){
 const p=person(t.person_id)
 if(!p)return ''
 return `<a class="tool-by" href="#/person/${esc(p.id)}">${avatar(p,28)} ${esc(p.name)} ${icon('arrow')}</a>`
}
function toolTags(t){
 return `<div class="tags">${t.tags.map(tag=>`<span class="chip">${esc(tag)}</span>`).join('')}</div>`
}
function toolsPage(){
 const studio=studioTool()
 const tools=studio?[studio,...D.tools.filter(t=>t!==studio)]:D.tools
 return `<section class="directory wrap">
  <div class="directory-head"><div><h1>AI 工具</h1><p>试用贡献者发布的工具，或邀请作者为企业定制。</p></div>
   <button class="btn primary" data-open="tool">${icon('tools')} 提交工具</button></div>
  <div class="tool-directory">${tools.map(t=>`<article class="card tool-entry">
   ${t===studio?'<img src="img/studio.webp" alt="">':`<div class="tool-cover">${icon('tools')}</div>`}
   <div class="tool-info">
    ${toolTags(t)}
    <h2><a href="#/tool/${esc(t.id)}">${esc(t.title)}</a></h2><p>${esc(t.summary)}</p>
    <div class="tool-choices">${toolByline(t)}<a class="btn primary" href="#/tool/${esc(t.id)}">${t===studio?'试写口播':'查看工具'} ${icon('arrow')}</a></div>
   </div></article>`).join('')||'<p class="empty">暂时没有公开的工具，欢迎提交你的作品。</p>'}</div>
  <div class="directory-note">没有找到合适的工具？<button class="submit-link" data-open="need">发布企业需求 ${icon('arrow')}</button></div>
 </section>`
}

function toolPage(id){
 const t=D.tools.find(x=>x.id===id)
 if(!t)return missing()
 // 只有在本机打开官网时才指向本机工作台。公网部署可由运营配置独立的公开体验链接。
 const studio=t===studioTool()
 const local=studio&&['127.0.0.1','localhost'].includes(location.hostname)&&location.protocol==='http:'
 const launch=t.link?external(t.link,'打开工具'):local?external('http://127.0.0.1:18766/','打开本机商户台'):''
 return `<section class="directory wrap tool-detail">
  <div class="crumb"><a href="#/">首页</a> / <a href="#/tools">AI 工具</a> / ${esc(t.title)}</div>
  <div class="directory-head"><div><h1>${esc(t.title)}</h1><p>${esc(t.summary)}</p>
   <div class="byline">${toolByline(t)} ${toolTags(t)}</div></div>
   <div class="tool-choices">${launch}<button class="btn ${launch||studio?'ghost':'primary'}" data-invite="${esc(t.person_id)}" data-tool="${esc(t.id)}">邀请对接 ${icon('arrow')}</button></div>
  </div>
  ${studio?studioDemo():''}
  <div class="directory-note"><a class="submit-link" href="#/tools">浏览全部工具 ${icon('arrow')}</a></div>
 </section>`
}

// 仅用样例演示逐句标注，不访问商户库、生成服务或审核队列。
const scenes=[
 ['织片','核对针密和衣片长度','织机先把纱线织成一片片衣料，师傅再量一量片长，核对针密。'],
 ['套口','对齐线圈，检查漏针','把两片衣料凑近看，边上的线圈要一个个对齐，连好后还得检查有没有漏针。'],
 ['缩绒','记录下水前后的尺寸','缩绒前后都要量尺寸，把两次记录放在一起，才能看出变化。'],
 ['整烫','理顺肩线，复量衣长和胸宽','整烫时先把肩线理顺，再量一次衣长和胸宽。'],
 ['检验','检查色差与缝合质量','最后翻到衣服里面，看看缝合处，再对着光检查有没有色差。']
]
function studioDemo(){
 return `<div class="studio-demo card">
  <div class="materials"><h2>选取工艺素材</h2><p>勾选示例工序，用预写文案组合口播。</p>
   ${scenes.map(([title,fact],i)=>`<label><input type="checkbox" value="${i}" ${i<3?'checked':''}><b>${title}</b>${fact}</label>`).join('')}
  </div>
  <div class="script-panel">
   <div class="script-head"><h2>口播草稿</h2><button class="submit-link" data-copy="script-copy">${icon('copy')} 复制草稿</button></div>
   <div id="script-copy" aria-live="polite"></div>
   <a class="submit-link" id="to-models">带着所选素材准备提示词 ${icon('arrow')}</a>
   <p class="faint">本页演示不调用模型，也不提交审核。正式出片前请由专家核对原始资料。</p>
  </div>
 </div>`
}
function wireStudio(selection){
 const block=$('.studio-demo')
 if(!block)return
 if(sceneIds(selection)){
  for(const input of block.querySelectorAll('input'))input.checked=selection.includes(input.value)
 }
 function update(){
  const ids=[...block.querySelectorAll('input:checked')].map(x=>x.value)
  const lines=ids.map(i=>scenes[i]).map(([title,,line])=>`<p>${line}<span>〔${title}〕</span></p>`)
  $('#script-copy').innerHTML=lines.join('')||'<p class="muted">请至少选择一项工艺素材。</p>'
  block.querySelector('[data-copy]').disabled=!lines.length
  $('#to-models').hidden=!lines.length
  $('#to-models').href='#/models/text/'+ids.join('')
  return ids.join('')
 }
 block.onchange=()=>{
  // 从模型页返回时恢复勾选，只记示例工序序号。
  const selection=update()
  history.replaceState(null,'','#/tool/content-factory'+(selection?'/'+selection:''))
 }
 update()
}

function sceneIds(selection){
 return studioTool()&&/^[0-4]{1,5}$/.test(selection)?selection:''
}
function modelsPage(arg,selection=''){
 const topic=modelTopics.find(x=>x.id===arg)||modelTopics[0]
 // 链接只携带预设工序序号，切换用途再返回时保留选择。
 const ids=sceneIds(selection)
 const facts=scenes.filter((_,i)=>ids.includes(i)).map(([name,fact])=>`〔${name}〕${fact}`)
 const prompt=topic.id==='text'&&ids?topic.prompt.replace('[粘贴带编号的素材]','\n'+facts.join('\n')):topic.prompt
 return `<section class="directory wrap model-directory">
  <div class="directory-head"><div><h1>AI 大模型</h1><p>按任务了解模型，带着示例提示词到服务平台试用。</p></div></div>
  <div class="model-cover sponsor">
   <div class="sponsor-copy"><div class="sponsor-title"><h2>OpenDev</h2><span>赛事模型赞助商</span></div>
    <p>OpenDev 为 2026 EAD 黑客松鄂尔多斯站的参赛团队提供模型调用额度。开发者可以在 NextRouter Credits 查看模型和接入方式。</p>
   </div>
   <div class="sponsor-links">${external(credits+'/guide/resources','官方模型目录')}${external(credits+'/guide/quickstart','接入指南','plain-link')}</div>
  </div>
  <nav class="model-tabs" aria-label="按用途选择模型">${modelTopics.map(x=>`<a href="#/models/${x.id}${ids?'/'+ids:''}" ${x===topic?'aria-current="page"':''}>${x.title}</a>`).join('')}</nav>
  <div class="model-example card">
   <div><span class="faint">可选模型系列</span><h2>${topic.models}</h2><p>${topic.use}</p>
    ${external(credits+'/guide/'+(topic.id==='text'?'quickstart':'media'),topic.id==='text'?'查看调用示例':'查看图像与视频指南','submit-link')}</div>
   <div class="prompt"><div class="script-head"><h3>${topic.id==='text'&&ids?'内容工厂 · 示例提示词':'示例提示词'}</h3><button class="submit-link" data-copy="prompt-copy">${icon('copy')} 复制提示词</button></div>
   <p id="prompt-copy">${esc(prompt)}</p></div>
  </div>
  <p class="directory-note">实际可用模型、权限及费用以服务方为准。${external(credits+'/boost','了解 OpenDev 赞助计划','submit-link')}</p>
 </section>`
}

document.addEventListener('click',async e=>{
 const btn=e.target.closest('[data-copy]')
 if(!btn)return
 const el=document.getElementById(btn.dataset.copy)
 const original=btn.innerHTML
 const value=el.innerText.replace(/\n+/g,'\n')
 btn.disabled=true
 try{
  await navigator.clipboard.writeText(value)
  btn.innerHTML=icon('check')+' 已复制'
 }catch{
  // HTTP 部署时可能没有 Clipboard API，选中文案方便手动复制。
  const range=document.createRange(), selection=getSelection()
  range.selectNodeContents(el)
  selection.removeAllRanges()
  selection.addRange(range)
  btn.textContent='已选中，请手动复制'
 }
 setTimeout(()=>{btn.innerHTML=original;btn.disabled=el.id==='script-copy'&&!el.querySelector('span')},1800)
})
