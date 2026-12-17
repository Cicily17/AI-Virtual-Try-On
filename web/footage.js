const $=id=>document.getElementById(id)
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const initial=new URLSearchParams(location.search)
const tip={
 '店铺商品图':'已公开的同款商品图可以补充外观镜头，不能用作洗标或尺量证据。',
 '洗标原图':'整件与缝标连续拍摄，确保图案和文字清晰。洗法仍需单独核对。',
 '同款洗前洗后实测':'上传同件、同起点的尺量对照片或连贯视频，不用两件相似衣物代替。',
 '洗护费用依据':'仅上传已遮挡个人信息的明细。请保留日期、项目和金额，不展示支付码或单号。',
 '成分标':'对焦纤维名称和含量，拍清楚本款的成分信息。',
 '商品尺量':'平铺衣物，拍清尺码、测量起点和读数。洗前洗后对照请选同款洗前洗后实测。',
 '检测报告':'只选可公开且匹配本款的报告画面，先遮住个人信息和联系方式。',
 '产地与批次':'请确认资料对应本款，上传前遮住个人信息、内部编号和商业敏感信息。',
 '上身展示':'经本人同意后拍摄，避免露出正脸。',
 '整件外观':'拍清正面轮廓和领型。建议竖拍，衣服完整入画。'
}
let data,filter='all',working=false,active
const url=(path,params)=>'./'+path+'?'+new URLSearchParams(params)
$('back').href=location.hostname==='127.0.0.1'||location.hostname==='localhost'?'/':'http://139.155.152.223:8096/'
function message(s,error=false){
 $('message').textContent=s
 $('message').classList.toggle('error',error)
}
async function post(name,params,body){
 const r=await fetch(url(name,params),{method:'POST',body})
 if(r.status===401)throw Error('请重新登录商户素材库。')
 if(r.status===413)throw Error('文件太大，请压缩到 40 MB 以内。')
 if(!r.headers.get('content-type')?.includes('application/json'))throw Error('上传或读取失败，请检查网络后重试。')
 const x=await r.json()
 if(!r.ok)throw Error(x.error)
 return x
}
async function task(fn){
 if(working)return
 working=true
 const controls=[...document.querySelectorAll('form input,form select,button,#goods')]
 controls.forEach(el=>el.disabled=true)
 try{await fn()}catch(e){
  message(e.message,true)
  if(data)$('goods').value=data.goods
  if($('inspect').open)$('inspect').close()
  $('message').scrollIntoView({block:'center'})
 }finally{controls.forEach(el=>el.disabled=false);working=false}
}
function render(){
 const yes=data.rows.filter(x=>x.enabled).length
 $('count').textContent='已授权 '+yes+' / 共 '+data.rows.length+' 份'
 document.querySelectorAll('[data-filter]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.filter===filter))
 const shown=data.rows.filter(x=>filter==='all'||x.enabled===(filter==='yes'))
 $('list').innerHTML=shown.map(x=>`<button class="tile" data-id="${x.id}">
 <img alt="" loading="lazy" src="${url('preview',{id:x.id,file:'thumb.jpg'})}">
 <span class="state ${x.enabled?'ok':''}">${x.enabled?'可用于制作':'仅商户可见'}</span><b>${esc(x.kind)}</b>
 <small>${esc(x.media)} · ${x.id.slice(-6)} · ${(x.size/1048576).toFixed(2)} MB</small>
 <small>${esc(x.created.slice(0,10))}　预览与授权 →</small></button>`).join('')||'<div class="empty">'+(data.rows.length?'这个筛选条件下没有素材。':'这款还没有素材。上传后可先查看入片画面，再决定是否授权。')+'</div>'
}
function category(){
 $('tip').textContent=tip[$('kind').value]||'只上传这件商品的真实画面，保持光线稳定、细节清晰。'
}
function clearFile(){
 $('file').value=''
 $('filename').textContent='选择文件或用手机拍摄'
 $('range').hidden=true
 $('start').value=0
}
async function load(goods){
 const last=$('kind').value||initial.get('kind')
 const fresh=await post('list',{goods})
 if(data?.goods!==fresh.goods){clearFile();filter='all'}
 data=fresh
 $('product').hidden=$('desk').hidden=false
 $('goods').innerHTML=data.items.map(x=>`<option value="${esc(x.id)}">${esc(x.title)}</option>`).join('')
 $('goods').value=data.goods
 $('picture').src=url('cover',{goods:data.goods})
 const item=data.items.find(x=>x.id===data.goods)
 $('sku').textContent=(item.shop||'在售商品')+'　·　商品编号 '+data.goods
 $('kind').replaceChildren(...data.kinds.map(k=>new Option(k,k)))
 if(data.kinds.includes(last))$('kind').value=last
 history.replaceState(null,'','./?'+new URLSearchParams({goods:data.goods,kind:$('kind').value}))
 category();render();message('')
}
function inspect(id){
 active=data.rows.find(x=>x.id===id)
 if(!active)return
 $('title').textContent=active.kind+' · '+active.id.slice(-6)
 $('preview').src=url('preview',{id,file:'clip.mp4'})
 $('access').textContent=active.enabled?'停用这份素材':'确认同款并授权制作'
 $('consent').textContent=active.enabled?'停用后新稿不再调用。使用本素材的旧稿需换片后再制作。已导出的成片不会自动撤回。':'授权后，公开内容台可以查看这段静音画面，编导可将其剪入本商品的后续分镜。确认同款、已脱敏且有权使用后再授权。原始文件不公开。'
 $('inspect').showModal()
}
$('kind').onchange=category
$('file').onchange=()=>{
 const file=$('file').files[0]
 if(!file){clearFile();return}
 $('filename').textContent=file.name
 $('range').hidden=!(file.type.startsWith('video/')||/\.(mov|mp4|webm)$/i.test(file.name))
 $('start').value=0
}
$('goods').onchange=()=>task(()=>load($('goods').value))
$('refresh').onclick=()=>task(()=>load(data?.goods||''))
$('filters').onclick=e=>{if(e.target.dataset.filter){filter=e.target.dataset.filter;render()}}
$('upload').onsubmit=e=>{
 e.preventDefault()
 task(async()=>{
  const file=$('file').files[0]
  if(!file||file.size>40*1024*1024)throw Error('请选一份不超过 40 MB 的素材。')
  message('正在上传并准备入片预览，请保持页面打开…')
  const got=await post('upload',{goods:data.goods,kind:$('kind').value,start:$('range').hidden?'0':$('start').value},file)
  filter='all';clearFile()
  await load(data.goods)
  message(got.duplicate?'同款已有这份素材，已打开原记录。':'已私存。预览确认后可用于制作。')
  inspect(got.id)
 })
}
$('access').onclick=()=>task(async()=>{
 const use=!active.enabled
 await post('access',{id:active.id,use:use?'yes':'no',goods:data.goods})
 $('inspect').close()
 filter='all'
 await load(data.goods)
 message(use?'已授权。返回制作台刷新素材即可选用，新写脚本时编导会按镜头匹配。':'已停用。原件仍为私存。')
 $('message').scrollIntoView({block:'center'})
})
$('list').onclick=e=>{const t=e.target.closest('[data-id]');if(t&&!working)inspect(t.dataset.id)}
$('close').onclick=()=>$('inspect').close()
$('inspect').onclose=()=>{$('preview').pause();$('preview').removeAttribute('src');$('preview').load()}
task(()=>load(initial.get('goods')||''))

