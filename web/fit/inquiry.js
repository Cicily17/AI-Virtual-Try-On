// 留言和线索共用的几个函数：编号、定制弹窗里的联系人和手机号、登记定制意向。商品页、魔镜、AI 定制都用。
// 32 位十六进制编号。不用 crypto.randomUUID：服务器走 http 时浏览器不给它，整个脚本会停。
const newId=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')
// 主款的颜色尺码来自服务端的款式配置（services/scenario.json），取不到时用默认款；定制意向在系统里挂在它名下。
let main={colors:['燕麦','灰'],sizes:['S','M','L']}
post('catalog').then(x=>{
 if(x.contact)reach(x.contact)
 if(x.colors&&x.sizes)main=x
}).catch(()=>{})
// 定制弹窗里的联系人：配了二维码就摆图，没配只留位置。
function reach(c){
 $('#contactName').textContent=c.name||'定制顾问'
 if(!c.qr)return
 const img=document.createElement('img');img.src=c.qr;img.alt=(c.name||'定制顾问')+'的二维码'
 $('#contact .slot').replaceWith(img)
}
// 定制要留手机号，版师回电确认尺寸和工艺。填得不像手机号就当没填。
function mobile(){const v=$('#phone').value.replace(/\s|-/g,'');return /^1[3-9]\d{9}$/.test(v)?v:''}
// 定制意向（DIY 定制的弹窗用）：一段文字交给版师复核，件数留空，系统里挂在主款名下。手机号单独一个字段，不写进备注。
async function custom(note){
 const x=await post('inquiry',{kind:'定制',counts:Array(main.colors.length*main.sizes.length).fill(0),note,phone:mobile(),id:newId()})
 return x.id.slice(0,8)
}
