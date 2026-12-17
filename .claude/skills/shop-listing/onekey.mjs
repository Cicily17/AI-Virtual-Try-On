// 一键上架：把抖音分享文字（一次贴几件都行）变成试衣间里的商品。先出草稿看一眼，同一条命令加 --go 就上架。
//   node .claude/skills/shop-listing/onekey.mjs <分享文字.txt> <草稿目录> [--go server|local] [--pick] [--offer "4 折"] [--redo] [--replace]
// 草稿：认链接 → 逐件采公开资料（collect.mjs）→ 认模特图和平铺图、备试穿图（roles.swift）→ 拼资料包 → 拼一张对照图 sheet.png。
// 已经出过草稿的不重采，草稿里的 info.json 改了就按改过的上；--redo 全部重来。
// --go：上架或更新（同一个抖音商品编号或货号认作同一件，不重复上），存资料，标推荐和优惠。server 是线上试衣间，local 是本机。
// 已在售那件的资料比草稿全（人补过颜色、参数）时不覆盖，只补渠道和标记；真要换加 --replace。
// 平台拦下一件就停采后面的，不换花样重试。
import fs from 'node:fs'
import path from 'node:path'
import {execFileSync,spawnSync} from 'node:child_process'
import {fileURLToPath,pathToFileURL} from 'node:url'
const here=path.dirname(fileURLToPath(import.meta.url)),root=path.resolve(here,'../../..')
const args=process.argv.slice(2),flag=k=>{const i=args.indexOf(k);return i<0?undefined:args[i+1]},has=k=>args.includes(k)
const [share,drafts]=args,go=flag('--go'),offer=flag('--offer')
if(!share||!drafts||share.startsWith('--')||drafts.startsWith('--')||(has('--go')&&!['server','local'].includes(go))){console.error('用法：node onekey.mjs <分享文字.txt> <草稿目录> [--go server|local] [--pick] [--offer "4 折"] [--redo] [--replace]');process.exit(1)}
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
// 平台参数换成顾客看得懂的叫法，按最先要看的排；品牌、件数这些没用的不放，没有的不补。
const NAMES=[['面料',/^(面料材质|面料|材质)$/],['版型',/^(服装版型|版型)$/],['衣长',/^衣长$/],['长度',/^长度$/],['尺寸',/^尺寸$/],['领型',/^领型$/],['厚度',/^厚度$/],['图案',/^图案$/],['季节',/^适用季节$/],['产地',/^产地$/],['尺码',/^尺码(大小)?$/]]
const found=goods(['parse'],fs.readFileSync(share,'utf8'),'local')
const rows=[],skipped=[]
let blocked=false
for(const x of found){
 const name=[x.article,x.title].filter(Boolean).join(' ')||x.link||x.text.slice(0,30)
 if(x.home){skipped.push(name+'：这是店铺主页，不是商品。网页上看不到店铺的商品列表，请逐件分享');continue}
 if(x.crowded)skipped.push(name+'：这一行有两条链接，只认了第一条，请分行再贴')
 const key=(x.link.match(/[?&]id=(\d{12,})/)?.[1]||x.article||x.link.split('/').filter(Boolean).pop()||'p'+rows.length).replace(/[^\w-]/g,'').slice(0,40),dir=path.join(drafts,key),pack=path.join(dir,'pack')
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
function tidy(list,t){
 const get=re=>list.find(p=>re.test(p[0]))?.[1],rows=[]
 for(const [name,re] of NAMES){
  let v=get(re);if(!v)continue
  v=v.replace(/\|/g,'、').replace(/\d+\/\d+[A-Z]\//g,'').replace(/（\s+/g,'（').replace(/(\d)-/g,'$1–').replace(/(\d)\s*CM/gi,'$1 cm ').trim()
  if(name==='面料'){const more=get(/^面料成分含量$/);if(more&&!/\d/.test(v))v+=' '+more;v=v.replace(/([^\d.\s、])(\d)/g,'$1 $2')}
  rows.push([name,v])
 }
 if(!rows.some(p=>p[0]==='面料')){const m=t.match(/纯山?羊绒/);if(m)rows.unshift(['面料',m[0]])}
 return rows
}
// 资料包：每件只留一张主图，不翻图、不切颜色。主图挑店铺主图里第一张能裁出衣服的模特图，试穿图就是它裁掉头的那张，
// 顾客看到的和试穿用的是同一件；平铺的围巾上身没有垂感，所以模特图优先。一张模特图都没有才用店铺第一张，对照图上标出来。
// 颜色不做图标，写成参数里的一行字。
function build({dir,pack,x}){
 const c=read(path.join(dir,'collected.json')),t=c.title
 const brand=c.params.find(p=>p[0]==='品牌')?.[1]||x.brand||''
 // 没有「品牌 | 」分隔的标题，开头重复的品牌去掉。
 const title=x.title.replace(new RegExp('^('+(brand||'\\0').replace(/[^\p{L}\p{N}]/gu,'')+'\\s*)+','u'),'').trim()||x.title
 const kind=goods(['parse'],'【抖音商城】https://v.douyin.com/x/ '+t,'local')[0].kind
 fs.mkdirSync(pack,{recursive:true})
 const seen=JSON.parse(execFileSync('swift',[path.join(here,'roles.swift'),kind,pack,...c.gallery.map(f=>path.join(dir,f))],{encoding:'utf8',stdio:['ignore','pipe','ignore']}))
 const at=Object.fromEntries(seen.map(r=>[r.file,r]))
 for(const f of c.gallery)fs.copyFileSync(path.join(dir,f),path.join(pack,f))
 const colors=c.colors||[]
 // 主图：第一张裁得出衣服的模特图；一张都没有就用店铺第一张，平铺图原样能试穿。
 const main=c.gallery.find(f=>at[f].model&&at[f].cut)||c.gallery[0],model=!!at[main].model,tryon=model?at[main].cut:main
 // 抖音把每个颜色的图按颜色顺序排在主图最后：主图和其中一张是同一张时，标签写那个颜色。
 const same=(a,b)=>at[a].sig.reduce((n,v,i)=>n+Math.abs(v-at[b].sig[i]),0)/at[a].sig.length<4
 const tail=colors.length>1&&c.gallery.length>colors.length?c.gallery.slice(-colors.length):[],hit=tail.findIndex(f=>same(f,main))
 const gallery=[{file:main,label:colors.length===1?colors[0]:hit>=0?colors[hit]:model?'上身':'封面',...(model?{model:true}:{})}]
 const params=tidy(c.params,t)
 if(colors.length)params.push(['颜色',(colors.length>1?colors.length+' 色：':'')+colors.join('、')])
 const sex=c.params.find(p=>/适用性别|适用人群/.test(p[0]))?.[1]||''
 for(const f of fs.readdirSync(pack))if(/^[gtv]\d+\./.test(f)&&f!==main&&f!==tryon)fs.rmSync(path.join(pack,f))
 fs.writeFileSync(path.join(pack,'info.json'),JSON.stringify({
  source:x.link,product:c.product||'',collected:c.collected,shop:c.shop,price:c.price||'',
  title,brand,article:x.article||c.params.find(p=>p[0]==='货号')?.[1]||'',kind,
  gender:/儿童|童装|宝宝/.test(t)?'童':/男女|情侣|中性/.test(t+sex)?'男女':/女/.test(t)?'女':/男/.test(t)?'男':/^女/.test(sex)?'女':/^男/.test(sex)?'男':'',
  // 「今天发货」这种话过一天就不对了，不放。
  params,services:[...c.services.filter(s=>s!=='商家资质'),...c.logistics.flatMap(l=>l.split(/[，,]/))].map(s=>s.trim().replace(/^(\d+)(天|小时)/,'$1 $2').replace('免运费','包邮')).filter(s=>s&&!/今天|明天|今日|明日|前下单|预计/.test(s)),
  gallery,variants:[],try:tryon,
  raw:{title:t,price_shown:c.price_shown,sold:c.sold??null,platform_params:c.params,logistics:c.logistics,services:c.services,colors,detail:c.detail},
 },null,1))
}
// 对照图：每件一行，主图和试穿参考图，上架前看一眼选得对不对。
const ready=rows.filter(r=>r.ok)
if(ready.length){
 const {chromium}=await import(pathToFileURL(path.join(root,'demo/xmax/node_modules/playwright-core/index.mjs')))
 const pic=(pack,f,label)=>'<figure><img src="data:image/*;base64,'+fs.readFileSync(path.join(pack,f)).toString('base64')+'"><figcaption>'+label+'</figcaption></figure>'
 const esc=s=>String(s).replace(/[<&]/g,'')
 const body=ready.map(r=>{const i=read(path.join(r.pack,'info.json'));return '<h3>'+esc(i.article+' '+i.title)+'　'+i.kind+' · '+(i.gender||'没认出男女')+' · ¥'+(i.price||'没有价')+'　'+esc(i.params.map(p=>p.join(' ')).join(' / '))+'</h3><div>'+i.gallery.map(g=>pic(r.pack,g.file,'主图 · '+esc(g.label))).join('')+(i.try?pic(r.pack,i.try,'试穿参考图'):'<p>没有试穿图</p>')+(i.gallery.some(g=>g.model)?'':'<p style="color:#c00">店铺主图里没有模特图：去详情页「模特实拍」找一张，有就切出来换上</p>')+'</div>'}).join('')
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{const p=await browser.newPage({viewport:{width:1300,height:800}});await p.setContent('<style>body{font:14px "PingFang SC";margin:16px}div{display:flex;gap:10px;flex-wrap:wrap}figure{margin:0}img{height:220px;max-width:260px;object-fit:contain;background:#eee}figcaption{text-align:center}h3{margin:18px 0 6px}</style>'+body);await p.screenshot({path:path.join(drafts,'sheet.png'),fullPage:true})}finally{await browser.close()}
}
if(go&&ready.length){
 const have=goods(['list'])
 if(have.length&&!('cover' in have[0])){console.error('那边的程序还是旧版，没有封面、推荐和优惠：先更新 services/ 和 web/ 再上架，这次什么都没写');process.exit(1)}
 // 试衣间里后上的排前面，倒着上，先贴的（卖得多的）就在前面。
 for(const r of [...ready].reverse())try{
  const info=read(path.join(r.pack,'info.json'))
  const old=have.find(h=>info.product&&h.product===info.product)||have.find(h=>!h.product&&r.x.article&&h.article===r.x.article)
  r.id=old?old.id:goods(['add'],r.x.text).id
  r.done=old?'已更新':'已上架'
  if(old?.off)r.done+='（这件是下架状态，没有替你重新上架）'
  if(old&&r.x.wechat&&!old.channels.includes('微信小店')){goods(['add','--to',r.id],r.x.wechat);r.done+='，补上了微信小店'}
  const fuller=old&&(old.variants.length>(info.variants||[]).length||old.params.length>(info.params||[]).length||old.gallery.length>(info.gallery||[]).length)
  if(fuller&&!has('--replace'))r.done+='；原来的资料更全，没有覆盖（要换加 --replace）'
  else if(go==='server'){
   const tmp='/tmp/listing-pack-'+r.id+'-'+Date.now()
   try{execFileSync('scp',['-qr',r.pack,HOST+':'+tmp]);goods(['info',r.id,tmp])}finally{spawnSync('ssh',[HOST,'rm -rf '+tmp])}
  }else goods(['info',r.id,path.resolve(r.pack)])
  if(has('--pick')||offer!==undefined)goods(['mark',r.id,...(has('--pick')?['--pick']:[]),...(offer!==undefined?['--offer',offer]:[])])
 }catch(e){r.why=e.message}
}
console.log(JSON.stringify({
 草稿:ready.length?path.resolve(drafts,'sheet.png'):'',
 商品:rows.map(r=>{const i=r.ok?read(path.join(r.pack,'info.json')):null;return {商品:r.name,...(r.id?{编号:r.id}:{}),...(i?{主图:i.gallery.some(g=>g.model)?'模特图':'没有模特图，用的店铺第一张',颜色:i.raw?.colors?.length||0,试穿图:i.try?(/^t/.test(i.try)?'从主图裁的':'就是主图'):'没有',男女:i.gender||'没认出',参数:i.params.length,资料:path.resolve(r.pack,'info.json')}:{}),结果:r.why?'没成：'+r.why:r.done||'草稿好了，看过对照图再加 --go 上架'}}),
 跳过:skipped,
},null,1))
