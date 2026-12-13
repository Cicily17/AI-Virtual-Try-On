// 已授权的模特视频 + C01 商品图。默认只做本地检查。
import {XmaxClient,XmaxConfiguration,XmaxEnvironment,NonRealtimeQuality} from '@xmaxai/web-sdk'
import {readFileSync,existsSync,writeFileSync,renameSync,mkdirSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {resolve} from 'node:path'
import {execFileSync} from 'node:child_process'
const [id,src,flag]=process.argv.slice(2)
if(!/^[a-f0-9]{12}$/.test(id)||!src)throw Error('需要内容编号与授权 MP4')
const root=fileURLToPath(new URL('../../',import.meta.url))
const dir=resolve(process.env.ORDOS_DATA||root+'var/store','episodes',id)
const task=dir+'/task.json',dest=dir+'/xmax.mp4'
const probe=file=>execFileSync('ffprobe',['-v','error','-select_streams','v:0','-show_entries','stream=codec_name','-of','csv=p=0',resolve(file)],{encoding:'utf8'}).trim()
if(!probe(src)||!src.toLowerCase().endsWith('.mp4'))throw Error('请使用 MP4')
const image=root+'demo/C01/C01-jimeng.png'
if(!probe(image))throw Error('缺少商品图')
const client=new XmaxClient(new XmaxConfiguration({apiKey:process.env.XMAX_API_KEY||'dry-run',environment:XmaxEnvironment.china}))
const media=client.createStorageService(),manager=client.createNonRealtimeManager()
if(flag!=='--authorized-paid'){console.log('素材与 SDK 可用，未上传，未提交任务');process.exit(0)}
if(!process.env.XMAX_API_KEY)throw Error('未配置 XMAX_API_KEY')
mkdirSync(dir,{recursive:true})
if(existsSync(dest))throw Error('素材已生成')
let uid
if(existsSync(task)){
 uid=JSON.parse(readFileSync(task)).uid
 if(!uid)throw Error('上次任务状态不明，请先核对平台任务')
}else{
 const opts=(p,fileName,contentType)=>({data:new Blob([readFileSync(p)],{type:contentType}),fileName,contentType})
 const video=await media.uploadVideo(opts(src,'model.mp4','video/mp4'))
 const ref=await media.uploadImage(opts(image,'C01.png','image/png'))
 writeFileSync(task,'{}',{flag:'wx'})
 const result=await manager.submitTask({model:'x2.2',quality:NonRealtimeQuality.hd,videoPath:video.url,referencePath:ref.url,prompt:'仅替换上衣为参考图的燕麦色圆领毛衫，保留模特动作和背景。'})
 uid=result.uid
 writeFileSync(task,JSON.stringify({uid}))
}
const done=await manager.waitForCompletion(uid)
if(!done.result?.url)throw Error('任务没有可下载的成片')
const r=await fetch(done.result.url)
if(!r.ok)throw Error('下载失败')
writeFileSync(dest+'.tmp',new Uint8Array(await r.arrayBuffer()))
if(!probe(dest+'.tmp'))throw Error('视频验证失败')
renameSync(dest+'.tmp',dest)
console.log(dest)
