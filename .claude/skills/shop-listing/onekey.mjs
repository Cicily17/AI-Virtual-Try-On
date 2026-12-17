// 一键上架：把抖音分享文字（一次贴几件都行）变成试衣间里的商品。先出草稿看一眼，同一条命令加 --go 就上架。
//   node .claude/skills/shop-listing/onekey.mjs <分享文字.txt> <草稿目录> [--go server|local] [--pick] [--offer "4 折"] [--redo]
// 草稿：认链接 → 逐件采公开资料（collect.mjs）→ 认模特图和平铺图、备试穿图（roles.swift）→ 拼资料包 → 拼一张对照图 sheet.png。
// 已经出过草稿的不重采，草稿里的 info.json 改了就按改过的上；--redo 全部重来。
// --go：上架或更新（同一个抖音商品编号认作同一件，不重复上），存资料，标推荐和优惠。server 是线上试衣间，local 是本机。
// 平台拦下一件就停采后面的，不换花样重试。
import fs from 'node:fs'
import path from 'node:path'
import {execFileSync,spawnSync} from 'node:child_process'
import {fileURLToPath,pathToFileURL} from 'node:url'
const here=path.dirname(fileURLToPath(import.meta.url)),root=path.resolve(here,'../../..')
const args=process.argv.slice(2),flag=k=>{const i=args.indexOf(k);return i<0?undefined:args[i+1]},has=k=>args.includes(k)
const [share,drafts]=args,go=flag('--go'),offer=flag('--offer')
if(!share||!drafts||share.startsWith('--')||drafts.startsWith('--')||(has('--go')&&!['server','local'].includes(go))){console.error('用法：node onekey.mjs <分享文字.txt> <草稿目录> [--go server|local] [--pick] [--offer "4 折"] [--redo]');process.exit(1)}
const HOST='workflow-new',APP='/opt/rongxu/app'
const read=f=>JSON.parse(fs.readFileSync(f,'utf8'))
const quote=s=>"'"+String(s).replaceAll("'","'\\''")+"'"
// 跑 services.goods：本机直接跑，线上经 ssh；分享文字走标准输入。
function goods(words,input='',where=go){
 const run=where==='server'
  ?spawnSync('ssh',[HOST,'cd '+APP+' && python3 -m services.goods '+words.map(quote).join(' ')],{input,encoding:'utf8'})
  :spawnSync('python3',['-B','-m','services.goods',...words],{input,encoding:'utf8',cwd:root})
 let x;try{x=JSON.parse(run.stdout.trim().split('\n').pop())}catch{throw Error((run.stderr||'命令没有返回结果').trim().split('\n').pop())}
 if(x.error)throw Error(x.error)
 return x
}
const found=goods(['parse'],fs.readFileSync(share,'utf8'),'local')
const rows=[],skipped=[]
let blocked=false
for(const x of found){
 const name=[x.article,x.title].filter(Boolean).join(' ')||x.link||x.text.slice(0,30)
 if(x.home){skipped.push(name+'：这是店铺主页，不是商品。网页上看不到店铺的商品列表，请逐件分享');continue}
 if(x.crowded)skipped.push(name+'：这一行有两条链接，只认了第一条，请分行再贴')
 const key=(x.article||x.link.split('/').filter(Boolean).pop()||'p'+rows.length).replace(/[^\w-]/g,'').slice(0,40),dir=path.join(drafts,key),pack=path.join(dir,'pack')
 const row={name,dir,pack,x,ok:false};rows.push(row)
 if(!x.link){row.why='只有口令、没有链接，采不了图：请在抖音商品页点「分享 → 复制链接」';continue}
 if(has('--redo')&&fs.existsSync(dir))fs.renameSync(dir,dir+'-old-'+Date.now())
 if(!fs.existsSync(path.join(pack,'info.json'))){
  if(blocked){row.why='前面一件被平台拦了，这件没有再采，过一阵再跑';continue}
  if(!fs.existsSync(path.join(dir,'collected.json'))){
   if(rows.length>1)await new Promise(r=>setTimeout(r,5000))
   const run=spawnSync('node',[path.join(here,'collect.mjs'),x.link,dir],{encoding:'utf8'})
   if(run.status){row.why=(run.stderr||'').trim().split('\n').find(l=>/[一-龥]/.test(l))||'没采到';blocked=/拦下/.test(row.why);continue}
  }
  build(row)
 }
 row.ok=true
}
// 资料包：封面永远是店铺里的第一张主图，顾客扫码进店看到的是同一张。
function build({dir,pack,x}){
 const c=read(path.join(dir,'collected.json')),info=goods(['parse'],'【抖音商城】https://v.douyin.com/x/ '+c.title,'local')[0],kind=info.kind
 fs.mkdirSync(pack,{recursive:true})
 const seen=JSON.parse(execFileSync('swift',[path.join(here,'roles.swift'),kind,path.join(pack,'try.jpg'),...c.gallery.map(f=>path.join(dir,f))],{encoding:'utf8',stdio:['ignore','pipe','ignore']}))
 const model=Object.fromEntries(seen.roles.map(r=>[r.file,r.model]))
 for(const f of c.gallery)fs.copyFileSync(path.join(dir,f),path.join(pack,f))
 if(seen.try!=='cut')fs.rmSync(path.join(pack,'try.jpg'),{force:true})
 const t=c.title,params=[...c.params]
 // 平台参数没给时，只写商品名里明说的，不猜。
 if(!params.some(p=>/面料|材质|成分/.test(p[0]))){const m=t.match(/纯山?羊绒/);if(m)params.unshift(['面料',m[0]])}
 fs.writeFileSync(path.join(pack,'info.json'),JSON.stringify({
  source:x.link,product:c.product||'',collected:c.collected,shop:c.shop,price:'',
  gender:/儿童|童装|宝宝/.test(t)?'童':/男女|情侣|中性/.test(t)?'男女':/女/.test(t)?'女':/男/.test(t)?'男':'',
  params,services:[...c.services.filter(s=>s!=='商家资质'),...c.logistics.flatMap(l=>l.split(/[，,]/))].map(s=>s.trim().replace(/^(\d+)(天|小时)/,'$1 $2')).filter(Boolean),
  gallery:c.gallery.map((f,i)=>({file:f,label:model[f]?'上身 '+(i+1):'平铺 '+(i+1),...(model[f]?{model:true}:{})})),
  variants:[],try:seen.try==='cut'?'try.jpg':seen.try,
  raw:{title:c.title,price_shown:c.price_shown,platform_params:c.params,logistics:c.logistics,services:c.services,detail:c.detail},
 },null,1))
}
// 对照图：每件一行，封面、其余主图、试穿参考图，上架前看一眼角色对不对。
const ready=rows.filter(r=>r.ok)
if(ready.length){
 const {chromium}=await import(pathToFileURL(path.join(root,'demo/xmax/node_modules/playwright-core/index.mjs')))
 const pic=(pack,f,label)=>'<figure><img src="data:image/*;base64,'+fs.readFileSync(path.join(pack,f)).toString('base64')+'"><figcaption>'+label+'</figcaption></figure>'
 const esc=s=>String(s).replace(/[<&]/g,'')
 const body=ready.map(r=>{const i=read(path.join(r.pack,'info.json'));return '<h3>'+esc(r.name)+'　'+(i.gender||'没认出男女')+'</h3><div>'+i.gallery.map((g,k)=>pic(r.pack,g.file,(k?'':'封面 · ')+esc(g.label))).join('')+(i.try?pic(r.pack,i.try,'试穿参考图'):'<p>没有试穿图</p>')+'</div>'}).join('')
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{const p=await browser.newPage({viewport:{width:1300,height:800}});await p.setContent('<style>body{font:14px "PingFang SC";margin:16px}div{display:flex;gap:10px;flex-wrap:wrap}figure{margin:0}img{height:220px;max-width:260px;object-fit:contain;background:#eee}figcaption{text-align:center}h3{margin:18px 0 6px}</style>'+body);await p.screenshot({path:path.join(drafts,'sheet.png'),fullPage:true})}finally{await browser.close()}
}
if(go){
 const have=goods(['list'])
 for(const r of ready)try{
  const info=read(path.join(r.pack,'info.json')),old=have.find(h=>info.product&&h.product===info.product)
  r.id=old?old.id:goods(['add'],r.x.text).id
  r.done=old?'已更新':'已上架'
  if(old?.off)r.done+='（这件是下架状态，没有替你重新上架）'
  if(go==='server'){
   const tmp='/tmp/listing-pack-'+r.id
   execFileSync('scp',['-qr',r.pack,HOST+':'+tmp]);goods(['info',r.id,tmp]);execFileSync('ssh',[HOST,'rm -rf '+tmp])
  }else goods(['info',r.id,path.resolve(r.pack)])
  if(has('--pick')||offer!==undefined)goods(['mark',r.id,...(has('--pick')?['--pick']:[]),...(offer!==undefined?['--offer',offer]:[])])
 }catch(e){r.why=e.message}
}
console.log(JSON.stringify({
 草稿:ready.length?path.resolve(drafts,'sheet.png'):'',
 商品:rows.map(r=>{const i=r.ok?read(path.join(r.pack,'info.json')):null;return {商品:r.name,...(r.id?{编号:r.id}:{}),...(i?{主图:i.gallery.length,模特图:i.gallery.filter(g=>g.model).length,试穿图:i.try?(i.try==='try.jpg'?'从模特图裁的':'平铺图'):'没有',男女:i.gender||'没认出',参数:i.params.length,资料:path.resolve(r.pack,'info.json')}:{}),结果:r.why?'没成：'+r.why:r.done||'草稿好了，看过对照图再加 --go 上架'}}),
 跳过:skipped,
},null,1))
