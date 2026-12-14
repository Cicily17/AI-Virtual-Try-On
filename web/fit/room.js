import * as sdk from '/sdk/index.js'
// 本厂款由服务端的款式配置（services/scenario.json）给出，取不到时用下面这份；preset 是 Xmax 示范款。
let catalog=[
 {label:'燕麦圆领',src:'/goods',desc:'C01-V1 · M 码样版　衣长 62 cm　半胸宽 56 cm　袖长 48 cm',code:'C01',group:'女装'},
 {label:'雾蓝开衫',src:'/fit/catalog/image6.png',desc:'Xmax 示范款 · 雾蓝渐变开衫与浅色衬衣',preset:1,group:'女装 男装'},
 {label:'珍珠白衫',src:'/fit/catalog/image7.png',desc:'Xmax 示范款 · 高领系带衬衫',preset:1,group:'女装'},
 {label:'可可大衣',src:'/fit/catalog/real_image4.png',desc:'Xmax 示范款 · 棕色外套配浅色内搭',preset:1,group:'女装'},
 {label:'岩灰半拉链',src:'/fit/catalog/graphite.svg',desc:'男装设计示意 · 立领与罗纹袖口，仅供试穿',group:'男装'}
]
let current=0,room,config={},busy=false
const label=$('#state'),status=$('#status'),clock=$('#clock'),local=$('#local'),remote=$('#remote'),badge=$('#badge')
const text=(s,n='')=>{label.textContent=s;status.textContent=n}
function still(i){
 $('#film').pause()
 $('#hero').hidden=i===2;$('#film').hidden=i!==2
 if(i===2){$('#film').src='/example';$('#film').play().catch(()=>{});post('play')}
 else $('#hero').src=i===0?'/model':catalog[current].src
 badge.textContent=['AI 模特展示 · C01','所选参考图','录制示例 · C01　左原片 / 右换装'][i]
 $('#hero').classList.toggle('flat',i===1)
 select('#views',i)
}
$('#model').onclick=()=>{group=0;choose(0);still(0)}
$('#flat').onclick=()=>still(1)
$('#play').onclick=()=>still(2)
let collections=[[0,1,2,3],[4,1]]
let group=0
function wardrobe(styles){
 const own=styles.map(s=>({label:s.style_name,src:s.image,desc:s.revision+' · '+(s.desc||'')+(s.demo?'（演示数据，待换真款）':''),code:s.style,group:s.group||'女装'}))
 catalog=[...own,...catalog.filter(x=>x.preset)]
 collections=['女装','男装'].map(g=>catalog.flatMap((x,i)=>x.group.includes(g)?[i]:[]))
 current=0;group=0;rack()
}
function rack(){
 const row=$('#rack')
 row.replaceChildren()
 for(const i of collections[group]){
  const item=catalog[i],btn=document.createElement('button')
  btn.setAttribute('aria-pressed',i===current)
  btn.classList.toggle('on',i===current)
  btn.innerHTML='<img alt="" src="'+item.src+'">'+item.label
  btn.onclick=()=>choose(i)
  row.append(btn)
 }
 select('#collections',group)
 $('#styleName').textContent=catalog[current].label
 $('#caption').textContent=catalog[current].desc
 // 询单表跟着选中的本厂款换颜色和尺码；选的是示范款时款号为空。
 $('#styleName').dataset.code=catalog[current].code||''
 document.dispatchEvent(new CustomEvent('style',{detail:catalog[current].code||''}))
}
;[...$('#collections').children].forEach((b,j)=>b.onclick=()=>{
 if(group===j)return
 group=j;choose(collections[j][0])
 if(!room&&!current)still(0)
})
function choose(i){
 if(current===i)return
 current=i;rack()
 if(!room)still(1)
 else if(room.session){room.desired=i;apply(room)}
}
function controls(){
 const running=!!room
 $('#open').hidden=running
 $('#preview').hidden=running
 $('#open').disabled=!config.live||busy
 $('#preview').disabled=busy
 $('#stop').hidden=!running
 $('#views').hidden=running
 $('#compare').hidden=true
 local.hidden=!running
 if(!running){remote.hidden=true;local.className='';clock.textContent='';$('#dot').className=''}
 else{$('#film').pause();$('#film').hidden=$('#hero').hidden=true}
}
async function stop(reason='已关闭摄像头'){
 const r=room
 if(!r)return
 room=null;busy=true;clearInterval(r.timer);clearTimeout(r.watchdog)
 const end=r.session?post('end',{session:r.session}).catch(()=>({ended:false})):Promise.resolve({ended:true})
 for(const v of [r.raw,r.ai])if(v){v.track=undefined;v.detach()}
 if(r.player){r.player.srcObject=null;r.player.remove()}
 r.stream?.getTracks().forEach(track=>track.stop())
 r.input?.videoTrack?.mediaStreamTrack?.stop()
 controls();still(current?1:0);text(reason,'正在释放会话…')
 try{await r.rt?.close()}catch{}
 const result=await end
 busy=false;controls()
 text(reason,!result.ended?'临时凭证将在有效期结束后失效。':result.spent!=null?'本次平台记录 '+result.spent+' 积分。':'已停止传输。')
}
function bindVideo(track,node){
 const v=new sdk.XmaxRealtimeVideoView({isInteractionEnabled:false})
 v.attach(node);v.track=track;return v
}
async function upload(r,i){
 if(catalog[i].preset)return 'https://cdn.22duck.cn/images/playground/clothx/clothx_'+catalog[i].src.split('/').pop()+'?v=32&presetVersion=20261030'
 if(!r.refs[i]){
 const img=new Image(); img.src=catalog[i].src; await img.decode()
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
 r.shown=i;r.waiting=false;clearTimeout(r.watchdog)
 local.className='mini';remote.hidden=false;$('#compare').hidden=false
 badge.textContent='AI 实时 · 仅供看款 · '+catalog[i].label
 $('#dot').className='green'
 text('试穿中 · '+catalog[i].label,'点选其他款式可直接换装，按住画面左下角对照原画。')
 if(r.desired!==i)queueMicrotask(()=>apply(r))
}
async function apply(r){
 if(room!==r||!r.input||r.pending||r.waiting||r.shown===r.desired)return
 r.pending=true
 try{
 while(room===r&&r.desired!==r.shown&&!r.waiting){
 const i=r.desired
 text(r.ai?'正在切换至 '+catalog[i].label:'正在连接试衣镜','摄像头已开启，首次连接需要等待。')
 const ref=await upload(r,i)
 if(room!==r)return
 if(i!==r.desired)continue
 const context=new sdk.RealtimeContext({referencePath:ref,prompt:'仅将视频中人物的上衣替换成参考图中的'+catalog[i].label+'，还原参考图颜色、领型、材质和剪裁，保持脸部、发型、动作和背景不变。'})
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
 r.shown=i;badge.textContent='AI 实时 · 仅供看款 · '+catalog[i].label
 text('已选 · '+catalog[i].label,'新款已提交，画面更新需要几秒。按住左下角可看原画。')
 }
 }
 }catch(error){if(room===r)await stop('换装中断 · '+(error.code||'请检查网络或账户积分'))}
 finally{r.pending=false;if(room===r&&!r.waiting&&r.desired!==r.shown)queueMicrotask(()=>apply(r))}
}
async function start(ai){
 if(room||busy)return
 const r=room={desired:current,shown:-1,refs:[]}
 controls();badge.textContent='摄像头原画'
 text('请允许使用摄像头','只开启视频，不请求麦克风。')
 try{
 if(!ai){
 r.stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'user'},audio:false})
 if(room!==r){r.stream.getTracks().forEach(t=>t.stop());return}
 const v=document.createElement('video');v.muted=true;v.playsInline=true;v.srcObject=r.stream;v.style='width:100%;height:100%;object-fit:contain;transform:scaleX(-1)'
 local.replaceChildren(v);r.raw={detach:()=>v.remove()};await v.play()
 text('本机预览','当前未连接 Xmax。关闭预览后可开启实时试穿。');return
 }
 const ticket=await post('open',{consent:true,code:config.code?prompt('请输入现场试衣码')||'':undefined}).catch(e=>{throw Object.assign(e,{say:e.message})})
 if(room!==r){await post('end',{session:ticket.session});return}
 r.session=ticket.session;r.desired=current
 const client=new sdk.XmaxClient(new sdk.XmaxConfiguration({apiKey:ticket.key,environment:sdk.XmaxEnvironment.china}))
 r.storage=client.createStorageService()
 const rt=r.rt=client.createRealtimeManager(new sdk.RealtimeConfiguration({model:sdk.RealtimeModel.x2_2_flash,provider:sdk.RtcProvider.trtc}))
 const deadline=Date.now()+ticket.seconds*1000
 r.timer=setInterval(()=>{const seconds=Math.ceil((deadline-Date.now())/1000);clock.textContent=seconds+' 秒';if(seconds<=0&&room===r)stop('本轮试穿已结束')},250)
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
 r.input=await rt.createLocalCameraStream({camera:sdk.RealtimeCamera.position(sdk.CameraPosition.front),videoFormat:new sdk.RealtimeVideoFormat({width:768,height:1024,fps:20})})
 if(room!==r){r.input?.videoTrack?.mediaStreamTrack?.stop();await rt.close();return}
 const original=document.createElement('video')
 original.autoplay=true;original.playsInline=true;original.muted=true
 original.srcObject=new MediaStream([r.input.videoTrack.mediaStreamTrack])
 original.style='width:100%;height:100%;object-fit:contain;display:block'
 local.replaceChildren(original)
 r.raw={detach:()=>{original.srcObject=null;original.remove()}}
 await original.play()
 if(room!==r)return
 r.watchdog=setTimeout(()=>{if(room===r)stop('未收到实时画面，请检查连接')},34000)
 await apply(r)
 }catch(e){if(room===r)await stop(e.say||(e.name==='NotAllowedError'?'摄像头未获授权':e.name==='NotFoundError'?'未找到摄像头':e.name==='NotReadableError'?'摄像头被占用，请关闭其他视频应用':e.code?'摄像头或连接不可用 · '+e.code:'无法开启试穿，请检查浏览器权限、网络及剩余积分'))}
}
$('#open').onclick=()=>start(true)
$('#preview').onclick=()=>start(false)
$('#stop').onclick=()=>stop()
const compare=$('#compare')
function originalView(){
 if(!room?.ai||room.shown<0)return
 local.className='';badge.textContent='原画 · 按住对照'
}
compare.onpointerdown=e=>{compare.setPointerCapture(e.pointerId);originalView()}
compare.onkeydown=e=>{if(e.code==='Space'||e.code==='Enter'){e.preventDefault();originalView()}}
compare.onkeyup=compare.onblur=()=>compare.onlostpointercapture()
compare.onlostpointercapture=()=>{if(room?.ai){local.className='mini';badge.textContent='AI 实时 · 仅供看款 · '+catalog[room.shown].label}}
window.addEventListener('pagehide',()=>stop())
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop('页面离开，已关闭试穿')})
rack()
post('catalog').then(x=>{
 if(x.merchant)$('#brand').textContent=x.merchant+'　 /　 绒都商户'
 if(!x.styles?.length||room)return
 wardrobe(x.styles)
 // 商户没选主款时，首屏不摆主款模特图，直接看他选的第一款。
 if(x.styles[0].style!==x.style)still(1)
}).catch(()=>{})
post('start').then(x=>{
 config=x;controls()
 text(x.live?'可以开始试穿':'Xmax 暂未连接',x.live?'首次出画实测约 20 秒。本轮最多 '+x.seconds+' 秒，临时额度 '+x.points+' 积分。切到后台自动关闭。':'可预览镜头或查看录制示例。')
}).catch(()=>text('服务未就绪','请检查本机服务'))
