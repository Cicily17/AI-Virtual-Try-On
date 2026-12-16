// 批发询价：颜色、尺码来自服务端的款式配置（services/scenario.json），取不到时用默认款。
// all 是全部本厂款；shape 是询价表当前登记的款，可在下拉里换，也跟着试穿页里选中的本厂款走。
let shape={style:'C01',style_name:'燕麦圆领',colors:['燕麦','灰'],pictured:['燕麦'],sizes:['S','M','L']}
let all=[shape],main=shape
// 同一份内容重复点登记只记一次；内容改过就算一张新询单。
// 32 位十六进制编号。不用 crypto.randomUUID：服务器走 http 时浏览器不给它，整个脚本会停。
const newId=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')
let id=newId()
const renew=()=>{id=newId();$('#quoteMsg').value=''}
function grid(){
 const box=$('#matrix'),cell=(tag,text)=>{const el=document.createElement(tag);el.textContent=text;box.append(el);return el}
 box.replaceChildren();box.style.gridTemplateColumns='repeat('+(shape.sizes.length+1)+',1fr)'
 cell('span','件数');shape.sizes.forEach(s=>cell('span',s))
 for(const c of shape.colors){
  const name=c.length<2?c+'色':c,head=cell('span',name)
  if(!shape.pictured.includes(c)){head.append(document.createElement('br'));const tip=document.createElement('small');tip.textContent='暂无实拍图';head.append(tip)}
  for(const s of shape.sizes){const input=cell('input','');Object.assign(input,{type:'number',min:0,max:9999,value:0});input.setAttribute('aria-label',name+s)}
 }
 $('#quoteNote').textContent='本单登记的是本厂款 '+shape.style+' '+shape.style_name+'。本机演示，请勿填写真实联系方式。记录意向，不会自动成交。'
}
function shelf(){
 const box=$('#quoteStyle')
 box.replaceChildren(...all.map(s=>new Option(s.style+' '+s.style_name,s.style)))
 box.value=shape.style
}
function pick(code){
 const s=all.find(x=>x.style===code)
 if(!s||s===shape)return
 shape=s;$('#quoteStyle').value=s.style;grid();renew()
}
document.addEventListener('style',e=>pick(e.detail))
$('#quoteStyle').onchange=e=>pick(e.target.value)
$('#request').oninput=renew
// 从商户链接进来的，等服务端给出这家选的款再摆表；取不到就照实说，不拿默认款顶上。
const lost=()=>{if(src.m)$('#quoteNote').textContent='款式没有取到，请刷新页面再试。'}
if(!src.m){grid();shelf()}
post('catalog').then(x=>{
 if(x.contact)reach(x.contact)
 if(!x.colors||!x.sizes)return lost()
 all=x.styles?.length?x.styles:[x];main=x
 shape=all.find(s=>s.style===$('#styleName').dataset.code)||all[0]
 $('#due').value=x.need_by||''
 grid();shelf()
}).catch(lost)
$('#request').onsubmit=async e=>{
 e.preventDefault()
 const msg=$('#quoteMsg'),counts=[...document.querySelectorAll('#matrix input')].map(x=>+x.value)
 if(!counts.some(Boolean))return msg.value='请至少填写一件'
 try{
  const x=await post('inquiry',{kind:'批发',counts,note:$('#note').value,id,need_by:$('#due').value,style:shape.style_name,code:shape.style})
  msg.value='已登记 · '+x.id.slice(0,8)+'，待销售复核。'
 }catch{msg.value='请检查件数、交期和需求说明后再登记。'}
}
// DIY 定制页的联系人：配了二维码就摆图，没配只留位置。
function reach(c){
 $('#contactName').textContent=c.name||'定制顾问'
 if(!c.qr)return
 const img=document.createElement('img');img.src=c.qr;img.alt=(c.name||'定制顾问')+'的二维码'
 $('#contact .slot').replaceWith(img)
}
// 定制要留手机号，版师回电确认尺寸和工艺。填得不像手机号就当没填。
function mobile(){const v=$('#phone').value.replace(/\s|-/g,'');return /^1[3-9]\d{9}$/.test(v)?v:''}
// 定制意向（DIY 定制页用）：一段文字交给版师复核，件数留空。手机号单独一个字段，不写进备注。
// about 为真是对询价表当前这款本厂款的改动，记在这一款名下；否则是 DIY 新设计，系统里挂在主款名下，备注要写明没有对应本厂款。
async function custom(note,about){
 const s=about?shape:main
 const x=await post('inquiry',{kind:'定制',counts:Array(s.colors.length*s.sizes.length).fill(0),note,phone:mobile(),id:newId(),...(about?{style:s.style_name,code:s.style}:{})})
 return x.id.slice(0,8)
}
const chosen=()=>shape.style+' '+shape.style_name
