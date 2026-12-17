// 试衣镜弹窗：商品页和 DIY 定制共用。openMirror(衣服列表, 先试哪一件) 打开，关掉弹窗即关摄像头、结束会话。
// 每件衣服是 {label, src, kind, preset}：src 是给 Xmax 的参考图，preset 是 Xmax 示范款（直接用平台上的图）。
// 可选：short 是换装小图下的短名，show 是给顾客看的图（参考图是裁过的就摆封面），rough 表示只有小图，after 是 {text, run}，试完想买时点的键。
import * as sdk from '/sdk/index.js'
const dialog=$('#mirror'),label=$('#state'),status=$('#status'),clock=$('#clock'),local=$('#local'),remote=$('#remote'),badge=$('#mbadge')
let items=[],current=0,room,config={},busy=false,down=false,film=true,tried=false
// 有没有和货对得上的录制示例；没有就不摆「看录制示例」。
export const example=on=>{film=on;controls()}
const text=(s,n='')=>{label.textContent=s;status.textContent=n}
// 等 AI 首帧时盖在镜头画面上的转圈，首帧一出就撤。
const loading=(s='')=>{$('#loading').hidden=!s;$('#loading span').textContent=s}
const idle=()=>down?text('服务未就绪','请稍后再试'):config.live?text('可以开始试穿','开镜后约 20 秒出画面，每轮 '+config.seconds+' 秒。'+(items.length>1?'试穿中点小图就能换。':'')+(items[current]?.rough?'这个颜色只有小图，上身细节会粗一些。':'')):text('实时试穿暂未接通',film?'可预览镜头或查看录制示例。':'可以先预览镜头。')
// 围巾是往身上加一件，衣服不换；其余品类替换上衣。DIY 的试穿图带整套搭配（look），整套一起换。
const ask=g=>g.kind==='羊绒围巾'
 ?'给视频中人物围上参考图中的'+g.label+'，还原参考图的颜色、花纹和材质，保持脸部、发型、身上的衣服、动作和背景不变。'
 :g.look?'将视频中人物的穿着整套替换成参考图中的搭配，主角是'+g.label+'，还原参考图里每件衣服的颜色、领型、材质、剪裁和层次，保持脸部、发型、动作和背景不变。'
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
 row.replaceChildren()
 items.forEach((item,i)=>{
  const btn=document.createElement('button'),img=document.createElement('img')
  img.alt='';img.src=item.show||item.src
  btn.append(img,item.short||item.label)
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
 if(current===i)return
 current=i;picks();next()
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
function controls(){
 const running=!!room
 $('#open').hidden=running
 // 开启试穿本来就先出镜头原画，接通时不再单摆「仅预览」。
 $('#preview').hidden=running||!!config.live
 $('#open').disabled=!config.live||busy
 $('#preview').disabled=busy
 $('#stop').hidden=!running
 $('#replay').hidden=running||!film
 $('#compare').hidden=true
 local.hidden=!running
 if(!running){remote.hidden=true;local.className='';clock.textContent='';$('#dot').className='dot'+(config.live?' green':'');loading()}
 else{$('#dot').className='dot';$('#film').pause();$('#film').hidden=$('#garment').hidden=true}
}
async function stop(reason='已关闭摄像头',hint=''){
 const r=room
 if(!r)return
 room=null;busy=true;clearInterval(r.timer);clearTimeout(r.watchdog)
 const end=r.session?post('end',{session:r.session}).catch(()=>({ended:false})):Promise.resolve({ended:true})
 for(const v of [r.raw,r.ai])if(v){v.track=undefined;v.detach()}
 if(r.player){r.player.srcObject=null;r.player.remove()}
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
function bindVideo(track,node){
 const v=new sdk.XmaxRealtimeVideoView({isInteractionEnabled:false})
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
function nativeTrack(r,track){
 if(!r.ai||!track||room!==r)return
 if(!r.player){
 const v=r.player=document.createElement('video')
 v.autoplay=true;v.muted=true;v.playsInline=true
 v.style='position:absolute;inset:0;object-fit:contain;width:100%;height:100%;z-index:1'
 remote.append(v)
 }
 const v=r.player
 v.srcObject=new MediaStream([track])
 v.onplaying=()=>{if(room===r&&v.videoWidth){r.frame=true;r.check?.()}}
 v.play().catch(()=>{})
}
function ready(r,i){
 if(room!==r)return
 r.shown=i;r.waiting=false;tried=true;next();clearTimeout(r.watchdog);loading()
 // 一分钟从 AI 画面出来算起，到点自动断开，要再试得重新开启。
 if(!r.timer){const deadline=Date.now()+r.seconds*1000;r.timer=setInterval(()=>{const s=Math.ceil((deadline-Date.now())/1000);clock.textContent=Math.max(0,s)+' 秒';if(s<=0&&room===r)stop('一分钟到了，本轮试穿已结束','如需继续，请重新点「开启摄像头试穿」。')},250)}
 local.className='mini';remote.hidden=false;$('#compare').hidden=false
 badge.textContent='AI 实时 · 仅供看款 · '+items[i].label
 $('#dot').className='dot green'
 text('试穿中 · '+items[i].label,items.length>1?'点选其他款式可直接换装，按住画面左下角对照原画。':'按住画面左下角对照原画。')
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
 if(r.borrowed)nativeTrack(r,r.borrowed)
 const check=()=>{if(room===r&&r.waiting&&r.frame)ready(r,i)}
 r.ai.videoElement.requestVideoFrameCallback?.(()=>{r.frame=true;check()})
 r.check=check;r.ai.frameDisplayHandler=()=>{r.frame=true;check()}
 if(r.ai.videoElement.readyState>=2)r.frame=true
 check()
 }else{
 if(r.ai.track!==stream.videoTrack)r.ai.track=stream.videoTrack
 r.shown=i;badge.textContent='AI 实时 · 仅供看款 · '+items[i].label
 text('已选 · '+items[i].label,'新款已提交，画面更新需要几秒。按住左下角可看原画。')
 }
 }
 }catch(error){if(room===r)await stop('换装中断 · '+(error.code||'请检查网络后再试'))}
 finally{r.pending=false;if(room===r&&!r.waiting&&r.desired!==r.shown)queueMicrotask(()=>apply(r))}
}
async function start(ai){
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
 if(!ai){
 text('本机预览',config.live?'画面只留在本机。关闭预览后可开启实时试穿。':'画面只留在本机。实时试穿暂未接通，关闭预览后可以看录制示例。');return
 }
 if(room!==r)return
 text('正在连接试衣镜','摄像头已开启。')
 const ticket=await post('open',{consent:true,code:config.code?prompt('请输入现场试衣码')||'':undefined}).catch(e=>{throw Object.assign(e,{say:e.message})})
 if(room!==r){await post('end',{session:ticket.session});return}
 r.session=ticket.session;r.desired=current;r.seconds=ticket.seconds
 const client=new sdk.XmaxClient(new sdk.XmaxConfiguration({apiKey:ticket.key,environment:sdk.XmaxEnvironment.china}))
 r.storage=client.createStorageService()
 const rt=r.rt=client.createRealtimeManager(new sdk.RealtimeConfiguration({model:sdk.RealtimeModel.x2_2_flash,provider:sdk.RtcProvider.trtc}))
 rt.setRemoteMediaTracksListener(tracks=>{r.borrowed=tracks?.videoTrack;nativeTrack(r,r.borrowed)})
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
 r.watchdog=setTimeout(()=>{if(room===r)stop('未收到实时画面，请检查连接')},34000)
 await apply(r)
 }catch(e){if(room===r)await stop(e.say||(e.name==='NotAllowedError'?'摄像头未获授权':e.name==='NotFoundError'?'未找到摄像头':e.name==='NotReadableError'?'摄像头被占用，请关闭其他视频应用':e.code?'摄像头或连接不可用 · '+e.code:'无法开启试穿，请检查浏览器权限和网络'))}
}
$('#open').onclick=()=>start(true)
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
compare.onlostpointercapture=()=>{if(room?.ai){local.className='mini';badge.textContent='AI 实时 · 仅供看款 · '+items[room.shown].label}}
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
export function openMirror(list,index=0){
 if(!list?.length||room)return
 tried=false;items=list;current=Math.min(Math.max(0,index),list.length-1)
 picks();next();controls();still();idle()
 if(!dialog.open)dialog.showModal()
 // 选中的颜色排在后面时滚进来。
 $('#picks .on')?.scrollIntoView({block:'nearest',inline:'center'})
}
