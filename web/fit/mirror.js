// 试衣镜弹窗：商品页、AI 魔镜和 DIY 定制共用。openMirror(衣服列表, 先试哪一件) 打开，关掉弹窗即关摄像头、结束会话。
// 每件衣服是 {label, src, kind, preset}：src 是给 Xmax 的参考图，preset 是 Xmax 示范款（直接用平台上的图）。
// 可选：look 是整套搭配的图，say 是这一套里有什么（写给 Xmax 看），tip 是开镜前多提醒的一句。short 是换装小图下的短名，show 是给顾客看的图（参考图是裁过的就摆封面），rough 表示只有小图，after 是 {text, run}，试完想买时点的键。
// who 是男款女款。openMirror 的第三个参数是店里其余的衣服，平时不摆，点「让镜子帮我挑」才一起比。
// 第四个参数为真是从首页的「让镜子帮我挑」进来的：先问挑女款还是男款，点了就开镜。
import * as sdk from '/sdk/index.js'
import {skin} from './face.js'
import {shade} from './proof.js'
// 全屏键在 index.html；手机缓存着旧页面时没有它，就用一个不上页面的空键顶上，免得整面镜子报错。
const dialog=$('#mirror'),label=$('#state'),status=$('#status'),clock=$('#clock'),local=$('#local'),remote=$('#remote'),badge=$('#mbadge'),full=$('#full')||document.createElement('button'),auto=$('#auto')||document.createElement('button'),why=$('#why')||document.createElement('span'),whom=$('#whom')||document.createElement('div')
let items=[],more=[],current=0,room,config={},busy=false,down=false,film=true,tried=false
// asking：从首页直接点「让镜子帮我挑」进来，还没说挑女款还是男款。want 是选好的那个。
let asking=false,want=''
// 有没有和货对得上的录制示例；没有就不摆「看录制示例」。
export const example=on=>{film=on;controls()}
const costume=()=>items[current]?.kind==='蒙古服饰'
const canReplay=()=>film&&!costume()
const liveBadge=i=>'AI 实时 · '+(items[i].kind==='蒙古服饰'?'非卖品':'仅供看款')+' · '+items[i].label
const text=(s,n='')=>{label.textContent=s;status.textContent=n}
// 等 AI 首帧时盖在镜头画面上的转圈，首帧一出就撤。
const loading=(s='')=>{$('#loading').hidden=!s;$('#loading span').textContent=s}
const idle=()=>down?text('服务未就绪','请稍后再试'):asking?text('让镜子帮我挑','照一下镜子，量你的肤色，从店里 '+items.length+' 件里挑最衬你的，先换上，再依次换两件。开镜后约 20 秒出画面，每轮 '+config.seconds+' 秒。'):config.live?text('可以开始试穿','开镜后约 20 秒出画面，每轮 '+config.seconds+' 秒。'+(items.length>1?'试穿中点小图就能换。':'')+(items[current]?.rough?'这个颜色只有小图，上身细节会粗一些。':'')+(items[current]?.tip||'')):text('实时试穿暂未接通',canReplay()?'可预览镜头或查看录制示例。':'可以先预览镜头。')
// 蒙古服饰把头饰一起戴上。围巾只加不换，整套搭配（look）一起换，其余只换上衣。
const ask=g=>g.kind==='蒙古服饰'
 ?'给视频中的人物换上参考图中的整套蒙古服饰，包括'+g.say+'。按镜头内可见的部位穿戴，保留织纹、配色和头饰细节，头饰随头部自然移动，不遮挡五官。保持本人面容、表情、身形、动作、构图和背景不变。'
 :g.kind==='羊绒围巾'
 ?'给视频中人物围上参考图中的'+g.label+'，还原参考图的颜色、花纹和材质，保持脸部、发型、身上的衣服、动作和背景不变。'
 :g.look?'将视频中人物的穿着整套替换成参考图中的搭配'+(g.say?'：'+g.say:'，主角是'+g.label)+'，还原参考图里每件衣服的颜色、领型、材质、剪裁和层次，保持脸部、发型、动作和背景不变。'
 :'仅将视频中人物的上衣替换成参考图中的'+g.label+'，还原参考图颜色、领型、材质和剪裁，保持脸部、发型、动作和背景不变。'
// 没开镜头时，左边放所选衣服的参考图，或者录制示例。
function still(film=false){
 $('#film').pause()
 $('#garment').hidden=film;$('#film').hidden=!film
 if(film){$('#film').src='/example';$('#film').play().catch(()=>{});post('play').catch(()=>{})}
 else if(items[current])$('#garment').src=items[current].show||items[current].src
 badge.textContent=film?'录制示例　左原片 / 右换装':items[current]?.label||''
 $('#replay').textContent=film?'回到所选衣服':'看录制示例'
}
function picks(){
 const row=$('#picks'),held=row.contains(document.activeElement)
 if(costume()){
  $('#costumeDetail').textContent=items[current].detail
  dialog.style.setProperty('--portrait','url("'+items[current].show+'")')
 }
 row.replaceChildren()
 items.forEach((item,i)=>{
  const btn=document.createElement('button'),img=document.createElement('img')
  img.alt='';img.src=item.show||item.src
  btn.append(img,item.short||item.label)
  if(item.score)btn.append(Object.assign(document.createElement('small'),{textContent:item.score+' 分'}))
  btn.title=item.label
  btn.setAttribute('aria-pressed',i===current)
  btn.classList.toggle('on',i===current)
  btn.onclick=()=>choose(i)
  row.append(btn)
 })
 row.hidden=items.length<2
 if(held)row.querySelector('.on')?.focus()
}
function choose(i){
 // 自己点了小图，镜子就不再自动往下换。
 if(room?.tour){room.tour=null;clearInterval(room.turn)}
 turn(i)
}
function turn(i){
 if(current===i)return
 current=i;picks();next();praise()
 if(!room){still();idle()}
 else if(room.session){room.desired=i;apply(room)}
}
// 看到上身效果以后才问要不要：关镜，去加微信或去店铺。
function next(){
 const x=items[current]?.after
 $('#after').hidden=!x||!tried
 $('#after').textContent=x?.text||''
}
$('#after').onclick=()=>{const x=items[current].after;dialog.close();x.run()}
// ---------- 让镜子帮我挑 ----------
// 开镜到 AI 首帧要等二十秒左右，正好在本机量一下肤色，给镜子里的衣服打分：先上最衬的，再依次换第二、第三件，最后回到第一件。
// 量肤色的画面不离开本机，交给服务端（services/magic.py 的 match）的只是几个颜色数值。
const TOUR=3,STAY=14000,tints=new Map()
const sleep=ms=>new Promise(ok=>setTimeout(ok,ms))
// 整套搭配的图里不止一件衣服，量不出一个颜色，不参加。从女款进来的不挑男款；从男女都能戴的围巾进来的，只在围巾这类里挑，不猜顾客是男是女。
const fits=x=>!x.look&&(want?!x.who||x.who==='男女'||x.who===want:!items[current].who||!x.who||x.who==='男女'||x.who===items[current].who)
// 没量成肤色时怎么说：从首页进来的还没选过哪一件。
const plain=()=>want?'，先从第一件试起，点小图能换。':'，这次先照你选的试。'
const able=()=>items.map((x,i)=>({x,i})).filter(({x})=>fits(x))
async function tone(url){
 if(!tints.has(url)){
  const img=new Image();img.src=url;await img.decode()
  const k=Math.min(1,240/Math.max(img.width,img.height)),c=document.createElement('canvas'),g=c.getContext('2d',{willReadFrequently:true})
  c.width=img.width*k;c.height=img.height*k;g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(img,0,0,c.width,c.height)
  tints.set(url,shade(c))
 }
 return tints.get(url)
}
// 量五帧取中间值，躲开眨眼、转头和自动曝光的跳动。镜头流中途会换一次，每次现找。
async function portrait(r){
 const got=[],mid=list=>{const v=list.filter(Boolean);return v.length>2?[0,1,2].map(k=>v.map(c=>c[k]).sort((a,b)=>a-b)[v.length>>1]):null}
 for(let n=0;n<40&&got.length<5&&room===r&&!r.late;n++){
  const v=local.querySelector('video')
  if(v?.videoWidth){
   const k=Math.min(1,960/Math.max(v.videoWidth,v.videoHeight)),c=document.createElement('canvas');c.width=v.videoWidth*k;c.height=v.videoHeight*k
   c.getContext('2d',{willReadFrequently:true}).drawImage(v,0,0,c.width,c.height)
   const s=await skin(c,{white:'find',hair:true});if(s)got.push(s)
  }
  if(n===8&&!got.length)status.textContent='没看清脸：正对镜头，别背着光。'
  await sleep(200)
 }
 return got.length<3?null:{cheeks:[0,1].map(i=>mid(got.map(s=>s.cheeks[i]))),forehead:mid(got.map(s=>s.forehead)),hair:mid(got.map(s=>s.hair)),white:mid(got.map(s=>s.white))}
}
async function advise(r){
 const list=able(),look=portrait(r),colors=await Promise.all(list.map(({x})=>tone(x.src).catch(()=>null))),seen=await look
 if(room!==r)return
 try{
  if(!seen)throw Error('没看清脸')
  const a=await fetch('/api/magic/match',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({skin:{...seen,checked:true},tints:colors})}),x=await a.json()
  if(!a.ok)throw Error(x.error)
  if(room!==r||r.late)return
  list.forEach(({x:item},j)=>item.score=x.scores[j])
  // 小图按分数重排，最衬的排头一个。这时一件都还没上传，换位置不会串。
  items.sort((p,q)=>(q.score||0)-(p.score||0))
  const best=items.filter(x=>x.score).slice(0,TOUR)
  if(!best.length)throw Error('衣服的颜色没量到')
  r.type=x;r.best=best.map(x=>x.label);r.tour=best.map((_,i)=>i)
  current=-1;turn(0);$('#picks').scrollTo({left:0})
 }catch(e){if(room===r)r.miss=(e.message||'没有量成')+plain()}
}
// 画面上那一行：像哪一型，这件排第几。光线不准时照实说。
function praise(){
 const r=room,x=items[current],n=r?.best?.indexOf(x.label)??-1
 why.hidden=!r?.type||!x.score
 if(!why.hidden)why.textContent='你像'+r.type.type+'型 · '+(n>=0?['最衬你','第二衬你','第三衬你'][n]+' · ':'')+x.score+' 分'+(r.type.sure?'':'（光线不够准，供参考）')
}
function controls(){
 const running=!!room
 whom.hidden=!asking||running
 badge.hidden=asking&&!running
 auto.hidden=running||!config.live||!items.length||able().length+more.filter(fits).length<2
 auto.disabled=busy
 $('#open').hidden=running
 // 开启试穿本来就先出镜头原画，接通时不再单摆「仅预览」。
 $('#preview').hidden=running||!!config.live
 $('#open').disabled=!config.live||busy
 $('#preview').disabled=busy
 $('#stop').hidden=!running
 $('#replay').hidden=running||!canReplay()
 $('#compare').hidden=true
 local.hidden=!running
 full.hidden=!running
 if(!running){fullscreen(false);why.hidden=true;remote.hidden=true;local.className='';clock.textContent='';$('#dot').className='dot'+(config.live?' green':'');loading()
  // 先问挑女款还是男款时，别的键都收起来。
  if(asking)for(const el of [$('#picks'),$('#open'),$('#preview'),$('#replay'),$('#after'),auto])el.hidden=true}
 else{$('#dot').className='dot';$('#film').pause();$('#film').hidden=$('#garment').hidden=true}
}
async function stop(reason='已关闭摄像头',hint=''){
 const r=room
 if(!r)return
 room=null;busy=true;clearInterval(r.timer);clearInterval(r.turn);clearTimeout(r.watchdog)
 if(r.best)hint='最衬你的是：'+r.best.join('、')+'。'+hint
 const end=r.session?post('end',{session:r.session}).catch(()=>({ended:false})):Promise.resolve({ended:true})
 for(const v of [r.raw,r.ai])if(v){v.track=undefined;v.detach()}
 r.stream?.getTracks().forEach(track=>track.stop())
 r.input?.videoTrack?.mediaStreamTrack?.stop()
 controls();still();text(reason,'正在释放会话…')
 try{await r.rt?.close()}catch{}
 const result=await end
 busy=false;controls()
 // 平台记的积分是我们的成本，不给顾客看，留在元素上方便排查。
 status.dataset.spent=result.spent??''
 text(reason,(result.ended?'已停止传输。':'连接会自动断开。')+hint)
}
// AI 画面直接放进 SDK 自己的 video。别再注册 setRemoteMediaTracksListener：那是给录制用的，一注册 SDK 就改走隐藏 video 加 canvas 的中转，iPhone 上整块黑。
// SDK 的画面框不带尺寸，这里铺满容器，按完整显示排，和镜头原画一致。
function bindVideo(track,node){
 const v=new sdk.XmaxRealtimeVideoView({isInteractionEnabled:false,videoContentMode:sdk.VideoContentMode.fit})
 Object.assign(v.element.style,{position:'absolute',inset:'0',width:'100%',height:'100%',backgroundColor:'transparent'})
 v.attach(node);v.track=track;return v
}
async function upload(r,i){
 if(items[i].preset)return 'https://cdn.22duck.cn/images/playground/clothx/clothx_'+items[i].src.split('/').pop()+'?v=32&presetVersion=20261030'
 if(!r.refs[i]){
 const img=new Image(); img.src=items[i].src; await img.decode()
 const canvas=document.createElement('canvas')
 const ratio=Math.min(1,1024/Math.max(img.width,img.height))
 canvas.width=img.width*ratio;canvas.height=img.height*ratio
 const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0,canvas.width,canvas.height)
 const data=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',.93))
 if(room!==r)return
 r.refs[i]=(await r.storage.uploadImage({data,fileName:'garment-'+i+'.jpg',contentType:'image/jpeg'})).url
 }
 return r.refs[i]
}
function ready(r,i){
 if(room!==r)return
 r.shown=i;r.waiting=false;tried=true;next();clearTimeout(r.watchdog);loading()
 // 一分钟从 AI 画面出来算起，到点自动断开，要再试得重新开启。
 if(!r.timer){const deadline=Date.now()+r.seconds*1000;r.timer=setInterval(()=>{const s=Math.ceil((deadline-Date.now())/1000);clock.textContent=Math.max(0,s)+' 秒';if(s<=0&&room===r)stop('一分钟到了，本轮试穿已结束','如需继续，请重新点「开启摄像头试穿」。')},250)}
 local.className='mini';remote.hidden=false;$('#compare').hidden=false
 badge.textContent=liveBadge(i)
 $('#dot').className='dot green'
 text('试穿中 · '+items[i].label,items.length>1?'点选其他款式可直接换装，按住画面左下角对照原画。':'按住画面左下角对照原画。')
 praise()
 if(r.miss)status.textContent=r.miss
 if(r.tour&&!r.turn){let n=0;r.turn=setInterval(()=>{n++;turn(r.tour[n%r.tour.length]);if(n>=r.tour.length)clearInterval(r.turn)},STAY)}
 if(r.desired!==i)queueMicrotask(()=>apply(r))
}
async function apply(r){
 if(room!==r||!r.input||r.pending||r.waiting||r.shown===r.desired)return
 r.pending=true
 try{
 while(room===r&&r.desired!==r.shown&&!r.waiting){
 const i=r.desired
 text(r.ai?'正在切换至 '+items[i].label:'正在连接试衣镜','摄像头已开启，首次连接需要等待。')
 if(!r.ai)loading('AI 正在为你换上 '+items[i].label)
 const ref=await upload(r,i)
 if(room!==r)return
 if(i!==r.desired)continue
 const context=new sdk.RealtimeContext({referencePath:ref,prompt:ask(items[i])})
 // SDK 2.2 updates change_condition on an active generation; keep the same local stream.
 const stream=await r.rt.startGeneration({localStream:r.input,context})
 if(room!==r)return
 if(!r.ai){
 r.waiting=true
 remote.hidden=false
 badge.textContent='摄像头原画 · 等待实时画面'
 r.ai=bindVideo(stream.videoTrack,remote)
 r.ai.videoElement.muted=true
 r.ai.videoElement.play().catch(()=>{})
 const check=()=>{if(room===r&&r.waiting&&r.frame)ready(r,i)}
 r.ai.videoElement.requestVideoFrameCallback?.(()=>{r.frame=true;check()})
 r.check=check;r.ai.frameDisplayHandler=()=>{r.frame=true;check()}
 if(r.ai.videoElement.readyState>=2)r.frame=true
 check()
 }else{
 if(r.ai.track!==stream.videoTrack)r.ai.track=stream.videoTrack
 r.shown=i;badge.textContent=liveBadge(i)
 text('已选 · '+items[i].label,'新款已提交，画面更新需要几秒。按住左下角可看原画。')
 }
 }
 }catch(error){if(room===r)await stop('换装中断 · '+(error.code||'请检查网络后再试'))}
 finally{r.pending=false;if(room===r&&!r.waiting&&r.desired!==r.shown)queueMicrotask(()=>apply(r))}
}
async function start(ai,pick){
 if(room||busy)return
 const r=room={desired:current,shown:-1,refs:[]}
 controls();badge.textContent='摄像头原画'
 text('请允许使用摄像头','只开启视频，不请求麦克风。')
 try{
 // 两种都先开镜头：试穿时顾客先看到自己，再去领凭证、连云端；SDK 的镜头流好了再换上。
 r.stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'user'},audio:false})
 if(room!==r){r.stream.getTracks().forEach(t=>t.stop());return}
 const v=document.createElement('video');v.muted=true;v.playsInline=true;v.srcObject=r.stream;v.style='width:100%;height:100%;object-fit:contain;'+(ai?'display:block':'transform:scaleX(-1)')
 if(ai){v.className='warm';loading('正在连接试衣镜')}
 local.replaceChildren(v);r.raw={detach:()=>v.remove()};await v.play()
 if(pick){text('正在看你适合什么颜色','正对镜头，别背着光。');r.advice=advise(r)}
 if(!ai){
 text('本机预览','画面只留在本机。'+(config.live?'关闭预览后可开启实时试穿。':canReplay()?'实时试穿暂未接通，关闭预览后可以看录制示例。':'实时试穿暂未接通。'));return
 }
 if(room!==r)return
 if(!pick)text('正在连接试衣镜','摄像头已开启。')
 const ticket=await post('open',{consent:true,code:config.code?prompt('请输入现场试衣码')||'':undefined}).catch(e=>{throw Object.assign(e,{say:e.message})})
 if(room!==r){await post('end',{session:ticket.session});return}
 r.session=ticket.session;r.desired=current;r.seconds=ticket.seconds
 const client=new sdk.XmaxClient(new sdk.XmaxConfiguration({apiKey:ticket.key,environment:sdk.XmaxEnvironment.china}))
 r.storage=client.createStorageService()
 const rt=r.rt=client.createRealtimeManager(new sdk.RealtimeConfiguration({model:sdk.RealtimeModel.x2_2_flash,provider:sdk.RtcProvider.trtc}))
 await rt.setUplinkVideoStatisticsListener(s=>{if(s&&room===r)local.dataset.fps=[s.captureFrameRate,s.encodeFrameRate,s.sendFrameRate,s.bitrateKbps].join('/')})
 await rt.setDownlinkVideoStatisticsListener(s=>{if(s&&room===r)remote.dataset.fps=s.decodeFrameRate})
 await rt.setStateListener(state=>{
 if(room!==r)return
 label.dataset.connection=state.connectionState
 if(state.connectionState==='Connecting')text('正在建立实时连接','已准备好参考图，等待视频通道。')
 if(state.connectionState==='Starting'&&r.shown<0)text('等待第一帧','连接已建立，暂时显示摄像头原画。')
 if(state.connectionState==='Generating'){r.generated=true;r.check?.()}
 if(r.generated&&['Ready','Idle'].includes(state.connectionState))stop('连接已结束')
 })
 if(room!==r)return
 const camera=()=>rt.createLocalCameraStream({camera:sdk.RealtimeCamera.position(sdk.CameraPosition.front),videoFormat:new sdk.RealtimeVideoFormat({width:768,height:1024,fps:20})})
 // 有的设备不让同一个摄像头开两路：先放掉预热的那路再试一次。
 r.input=await camera().catch(e=>{if(!r.stream||room!==r)throw e;r.stream.getTracks().forEach(t=>t.stop());r.stream=null;return camera()})
 if(room!==r){r.input?.videoTrack?.mediaStreamTrack?.stop();await rt.close();return}
 const original=document.createElement('video')
 original.autoplay=true;original.playsInline=true;original.muted=true
 original.srcObject=new MediaStream([r.input.videoTrack.mediaStreamTrack])
 original.style='width:100%;height:100%;object-fit:contain;display:block'
 local.replaceChildren(original)
 r.raw={detach:()=>{original.srcObject=null;original.remove()}}
 await original.play()
 r.stream?.getTracks().forEach(t=>t.stop());r.stream=null
 if(room!==r)return
 // 还没量完就再等几秒，赶上第一件直接换最衬的；实在量不到，照原来选的试。
 if(r.advice){await Promise.race([r.advice,sleep(5000)]);r.late=!r.tour;if(r.late)r.miss||='没看清脸'+plain();if(room!==r)return}
 r.watchdog=setTimeout(()=>{if(room===r)stop('未收到实时画面，请检查连接')},34000)
 await apply(r)
 }catch(e){if(room===r)await stop(e.say||(e.name==='NotAllowedError'?'摄像头未获授权':e.name==='NotFoundError'?'未找到摄像头':e.name==='NotReadableError'?'摄像头被占用，请关闭其他视频应用':e.code?'摄像头或连接不可用 · '+e.code:'无法开启试穿，请检查浏览器权限和网络'))}
}
$('#open').onclick=()=>start(true)
auto.onclick=()=>{
 if(room||busy)return
 items.push(...more.filter(fits));more=[];picks()
 start(true,true)
}
whom.onclick=e=>{
 const who=e.target.dataset.who
 if(!who||room||busy)return
 want=who;asking=false;items=items.filter(fits);current=0;picks()
 start(true,true)
}
$('#preview').onclick=()=>start(false)
// 结束按钮和开启按钮在同一个位置：双击开启时第二下不算结束。
$('#stop').onclick=e=>{if(e.detail<2)stop()}
$('#replay').onclick=()=>still($('#film').hidden)
const compare=$('#compare')
function originalView(){
 if(!room?.ai||room.shown<0)return
 local.className='';badge.textContent='原画 · 按住对照'
}
compare.onpointerdown=e=>{compare.setPointerCapture(e.pointerId);originalView()}
compare.onkeydown=e=>{if(e.code==='Space'||e.code==='Enter'){e.preventDefault();originalView()}}
compare.onkeyup=compare.onblur=()=>compare.onlostpointercapture()
compare.onlostpointercapture=()=>{if(room?.ai){local.className='mini';badge.textContent=liveBadge(room.shown)}}
// 全屏：只留镜头画面，换装小图贴底，按钮在画面右上角，进出同一个位置。
// iPhone 的 Safari 不让网页元素全屏，靠样式铺满；支持的浏览器再真全屏一次，把地址栏也收起来。
function fullscreen(on){
 if(dialog.classList.contains('full')===on)return
 dialog.classList.toggle('full',on)
 full.ariaLabel=full.title=on?'退出全屏':'全屏'
 if(on)dialog.querySelector('.mirror').requestFullscreen?.().catch(()=>{})
 else if(document.fullscreenElement)document.exitFullscreen().catch(()=>{})
 $('#picks .on')?.scrollIntoView({block:'nearest',inline:'center'})
}
full.onclick=()=>fullscreen(!dialog.classList.contains('full'))
document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement)fullscreen(false)})
// 关弹窗（右上角、点空白处、Esc）都先收摄像头和会话。
$('#shut').onclick=()=>dialog.close()
let pressed
dialog.onpointerdown=e=>{pressed=e.target}
dialog.onclick=e=>{if(e.target===dialog&&pressed===dialog)dialog.close()}
dialog.onclose=()=>{$('#film').pause();stop()}
window.addEventListener('pagehide',()=>stop())
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop('页面离开，已关闭试穿')})
// 试衣服务的状态：商品页的入口卡片也用它。
export const service=post('start').then(x=>{config=x;controls();if(!room)idle();return x})
service.catch(()=>{down=true;idle()})
export function openMirror(list,index=0,rest=[],pick=false){
 if(!list?.length||room)return
 want=''
 // 只有一种款、或者商品没标男女时不用问，直接照老样子开。
 asking=pick&&!!config.live&&['女','男'].every(w=>list.some(x=>x.who===w))
 tried=false;items=list.map(x=>({...x}));more=rest.map(x=>({...x}));current=Math.min(Math.max(0,index),list.length-1)
 dialog.classList.toggle('costume',costume())
 picks();next();controls();still();idle()
 if(!dialog.open)dialog.showModal()
 // 选中的颜色排在后面时滚进来。
 $('#picks .on')?.scrollIntoView({block:'nearest',inline:'center'})
}
