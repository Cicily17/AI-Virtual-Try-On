// DIY 定制：对话界面是开源组件 Deep Chat（/fit/vendor，MIT），对话和出图走 /api/diy（services/diy.py）。
// 出的效果图可以直接进试衣镜，也可以交给版师打样。不想出图、或出图服务没接通时，用留言表把改动要求交给版师。
import {openMirror} from '/fit/mirror.js'
// 不用 crypto.randomUUID：服务器走 http 时浏览器不给它
const sid=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join(''),designs=[],failed={}
let chat,mounted=false,locked=false,code=''
const esc=s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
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
  const x=await call('chat',{text,images,code:locked?code:undefined})
  await signals.onResponse({text:x.text})
  if(x.job)draw(x)
 }catch(e){
  if(e.status===403)code=''
  signals.onResponse({error:e.message||'定制服务暂时不可用，请稍后再试'})
 }
}
const actions=d=>'<div class="diy-actions"><button class="diy-try" data-design="'+d.id+'">立即试穿</button><button class="diy-order" data-design="'+d.id+'">交给版师打样</button></div>'
// 对话模型先回话，图随后到。出图期间不收新消息，免得两张图串在一起。
async function draw(x){
 chat.disableSubmitButton(true)
 chat.addMessage({role:'ai',html:'<div class="deep-chat-temporary-message diy-wait">正在出图「'+esc(x.title)+'」，通常 20 到 90 秒，出完再接着说…</div>'})
 try{
  const d=await call('render',{job:x.job})
  designs.push(d)
  chat.addMessage({role:'ai',files:[{src:d.src,type:'image',name:d.label+'.jpg'}]})
  chat.addMessage({role:'ai',html:actions(d)})
 }catch(e){
  // 上游偶尔超时、连接中途断开：这张图的请求服务端还留着，给一个原样再试的按钮，已经出好的不会重画。
  // 额度用完或请求失效（4 开头的状态）就不给了。
  if(e.status&&e.status<500)return chat.addMessage({error:e.message})
  failed[x.job]=x
  chat.addMessage({role:'ai',html:'<div class="deep-chat-temporary-message diy-wait">'+esc(e.message||'这张图没出成')+'<br><button class="diy-again" data-job="'+esc(x.job)+'">再试一次</button></div>'})
 }finally{chat.disableSubmitButton(false)}
}
function again(job){
 const x=failed[job]
 if(x){delete failed[job];draw(x)}
}
function wear(id){
 const i=designs.findIndex(d=>d.id===id)
 if(i>=0)openMirror(designs.map(d=>({label:d.label,kind:d.kind,src:d.src})),i)
}
async function order(id){
 const d=designs.find(x=>x.id===id)
 if(!d||d.sent===true)return
 if(d.sent)return chat.addMessage({role:'ai',text:'「'+d.label+'」已经登记过了 · '+d.sent+'，不用再点。'})
 if(!mobile()){$('#phone').focus();return chat.addMessage({role:'ai',text:'先在对话框下面留一个手机号，版师确认尺寸和工艺时好联系你，再点一次「交给版师打样」。'})}
 d.sent=true
 try{
  // 备注最多 140 字：效果图地址要完整，放不下时截款名。
  const link='，效果图 '+location.origin+d.src
  const n=await custom(('DIY 新设计，未对应本厂款：'+d.label+'（'+d.kind+'）').slice(0,140-link.length)+link)
  d.sent=n
  chat.addMessage({role:'ai',text:'「'+d.label+'」已登记 · '+n+'，待版师复核。效果图只作沟通参考，尺寸和工艺以版师答复为准。'})
 }catch{d.sent=false;chat.addMessage({error:'没有登记上，请稍后再点一次'})}
}
const key={padding:'9px 16px',marginRight:'10px',border:'0',borderRadius:'14px',font:'inherit',fontSize:'13px',fontWeight:'500',cursor:'pointer',color:'#303332',background:'linear-gradient(138deg,#f6f5f1,#e4e3df)',boxShadow:'-3px -3px 7px #ffffffed,3px 4px 8px #68645747'}
const dark={...key,color:'#fffaf3',background:'linear-gradient(155deg,#494c49,#292c2b)',boxShadow:'-3px -3px 7px #fff,4px 5px 9px #3c3a334a'}
const config={
 connect:{handler},
 requestBodyLimits:{maxMessages:1},
 images:{files:{maxNumberOfFiles:3,acceptedFormats:'image/png,image/jpeg,image/webp'},button:{position:'inside-start'}},
 dragAndDrop:true,
 errorMessages:{displayServiceErrorMessages:true},
 introMessage:{html:'<div class="diy-intro"><b>想做一件什么样的羊绒单品？</b><p>说说品类、颜色、领型，或者上传一张图案花纹。出图后可以直接上身试穿。</p>'
  +['驼色高领羊绒衫，袖口加一圈白色条纹','燕麦色双面羊绒大衣，戗驳领，及膝','藏青和酒红的格纹羊绒围巾，带流苏'].map(t=>'<button class="deep-chat-suggestion-button diy-idea">'+t+'</button>').join('')+'</div>'},
 textInput:{characterLimit:600,placeholder:{text:'描述款式，或点左侧图标传图案'},styles:{container:{width:'calc(100% - 28px)',border:'0',borderRadius:'18px',backgroundColor:'#efeeea',boxShadow:'inset 2px 3px 6px #58554a2e,inset -3px -3px 7px #ffffffda'},text:{padding:'12px 46px 12px 54px',fontSize:'14px'}}},
 // 输入框拉满后，框内的上传和发送按钮跟着贴到两端（组件默认按八成宽度摆）。
 // 待发的图案缩略图浮在输入框上方，给消息列表垫出同样的高度，免得盖住最后一句。
 auxiliaryStyle:'.inside-start{inset-inline-start:26px}.inside-end{inset-inline-end:26px}#messages{scrollbar-width:thin}#container:has(#file-attachment-container[style*="block"]) #messages{padding-bottom:3em}',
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
  'diy-try':{events:{click:e=>wear(e.target.dataset.design)},styles:{default:dark,hover:{filter:'brightness(1.15)'}}},
  'diy-order':{events:{click:e=>order(e.target.dataset.design)},styles:{default:key,hover:{color:'#92552f'}}},
  'diy-again':{events:{click:e=>again(e.target.dataset.job)},styles:{default:{...key,marginTop:'8px'},hover:{color:'#92552f'}}},
  'diy-idea':{styles:{default:{...key,display:'block',margin:'8px 0 0',textAlign:'left'},hover:{color:'#92552f'}}},
  'diy-wait':{styles:{default:{color:'#636661',fontSize:'13px',padding:'4px 2px'}}},
  'diy-intro':{styles:{default:{color:'#303332',lineHeight:'1.6'}}}
 }
}
// 留言表：不出图，直接写对某一款本厂款的改动要求。款跟着「AI 试穿」「批发询价」里选中的本厂款走。
// 手机号那一行跟着走：留言时挪进留言表、放在提交键上面，对话时放回对话框下面。
function leave(on,why){
 $('#chatHost').hidden=on;$('#leave').hidden=!on
 if(on)$('#leave').insertBefore($('.reach'),$('#leave button.cta'));else $('#chatHost').after($('.reach'))
 $('#leaveSwitch').textContent=on?'回到对话出图':'不出图，直接留言给版师'
 if(on)$('#leaveWhy').textContent=(why||'不需要效果图时，写下想改的尺寸、领型或颜色，交给版师复核。')+'这条留言记在本厂款 '+chosen()+' 名下。'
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
  $('#leaveSwitch').hidden=false
  return
 }catch{}
 leave(true,'出图服务暂时没有接通，可以先把定制要求留给版师。')
}
document.addEventListener('tab',e=>{if(e.detail===2)mount()})
$('#leaveSwitch').onclick=()=>leave($('#leave').hidden)
document.addEventListener('style',()=>{if(!$('#leave').hidden)leave(true,chat?'':'出图服务暂时没有接通，可以先把定制要求留给版师。')})
$('#leave').onsubmit=async e=>{
 e.preventDefault()
 const out=$('#leaveMsg'),btn=$('#leave button.cta')
 if(!mobile()){$('#phone').focus();return out.value='请先留一个 11 位手机号，版师好联系你。'}
 btn.disabled=true
 try{out.value='已登记 · '+await custom($('#wish').value,true)+'，待版师复核。';$('#wish').value=''}
 catch{out.value='请检查需求说明后再提交。'}
 finally{btn.disabled=false}
}
