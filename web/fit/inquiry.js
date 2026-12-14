// 颜色、尺码来自服务端的款式配置（services/scenario.json），取不到时用默认款。
// all 是全部本厂款；shape 是询单当前登记的款，跟着衣柜里选中的本厂款走，选示范款时退回主款。
let shape={style:'C01',style_name:'燕麦圆领',colors:['燕麦','灰'],pictured:['燕麦'],sizes:['S','M','L']}
let all=[shape],due=''
let type=0,id=crypto.randomUUID().replaceAll('-','')
function grid(){
 const box=$('#matrix'),cell=(tag,text)=>{const el=document.createElement(tag);el.textContent=text;box.append(el);return el}
 box.replaceChildren();box.style.gridTemplateColumns='repeat('+(shape.sizes.length+1)+',1fr)'
 cell('span','件数');shape.sizes.forEach(s=>cell('span',s))
 for(const c of shape.colors){
  const name=c.length<2?c+'色':c,head=cell('span',name)
  if(!shape.pictured.includes(c)){head.append(document.createElement('br'));const tip=document.createElement('small');tip.textContent='暂无实拍图';head.append(tip)}
  for(const s of shape.sizes){const input=cell('input','');Object.assign(input,{type:'number',min:0,max:9999,value:0});input.setAttribute('aria-label',name+s)}
 }
 $('#request>small').textContent='本单登记的是本厂款 '+shape.style+' '+shape.style_name+'。试穿示范款仅供看效果，不接单。本机演示，请勿填写真实联系方式。记录意向，不会自动成交。'
}
function pick(code){const s=all.find(x=>x.style===code)||all[0];if(s!==shape){shape=s;grid()}}
document.addEventListener('style',e=>pick(e.detail))
grid();post('catalog').then(x=>{if(x.colors&&x.sizes){all=x.styles?.length?x.styles:[x];due=x.need_by||'';shape=null;pick($('#styleName').dataset.code)}}).catch(()=>{})
;[...$('#types').children].forEach((b,i)=>b.onclick=()=>{type=i;select('#types',i);$('#request').hidden=!i;$('#matrix').hidden=$('#dueRow').hidden=i!==1;$('#due').value=i===1?due:'';$('#hint').textContent=i===1?'收货城市与其他要求':'希望调整的尺寸、领型或颜色';msg.value='';$('#note').value='';id=crypto.randomUUID().replaceAll('-','')})
$('#request').onsubmit=async e=>{e.preventDefault();let counts=[...document.querySelectorAll('#matrix input')].map(x=>+x.value);if(type===1&&!counts.some(Boolean))return msg.value='请至少填写一件';try{const x=await post('inquiry',{kind:type===1?'批发':'定制',counts,note:$('#note').value,id,need_by:type===1?$('#due').value:'',style:$('#styleName').textContent,code:shape.style});msg.value='已登记 · '+x.id.slice(0,8)+(type===1?'，待销售复核。':'，待版师复核。')}catch{msg.value='请检查需求，修改后请重新选择需求类型。'}}
