// 验真评测，不出图、不花钱：evals/出图 里是魔镜真出过的图，用现在的代码从头量一遍、校一遍。
// 用法：先 python -m evals.serve 数据目录 --free --port 18777，再 PORT=18777 node evals/proof.mjs 输出.json 放校色图的目录
// 1. 量颜色、校色、再量，记下前后色差。
// 2. 换个量法复核：在 evals/换装标注.json 里人工框好的衣身上取中间色，不经过程序认范围那一步。
// 3. 故意认错：把商品换成店里同类、颜色不同的另一件，看验真报不报。
// 4. 脸动没动：校色前后，脸那一圈有多少像素变了。
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import {execFileSync} from 'node:child_process'
import fs from 'node:fs'
import {join} from 'node:path'
const [out,keep]=process.argv.slice(2),runs=decodeURIComponent(new URL('./出图/',import.meta.url).pathname),base='http://127.0.0.1:'+(process.env.PORT||18775),file=new URL('./换装标注.json',import.meta.url)
const marks=fs.existsSync(file)?JSON.parse(fs.readFileSync(file)):{}
// 色差和要不要校，用服务端那套算法。
const gaps=list=>JSON.parse(execFileSync('demo/garment-cad-mcp/.venv/bin/python',['-c','import json,sys\nfrom services import magic as m\nprint(json.dumps([round(m.apart(m.parts(a),m.parts(b)),1) if a and b else None for a,b in json.load(sys.stdin)]))'],{input:JSON.stringify(list)}))
const NEAR=5,FAR=18
fs.mkdirSync(keep,{recursive:true})
const b=await chromium.launch({channel:'chrome',headless:true}),p=await b.newPage();await p.goto(base+'/fit/face.js')
await p.evaluate(async()=>{
 const M=await import('/fit/proof.js'),{find}=await import('/fit/face.js')
 globalThis.load=async u=>{const i=new Image();i.src=u;await i.decode();const c=document.createElement('canvas');c.width=i.width;c.height=i.height;c.getContext('2d',{willReadFrequently:true}).drawImage(i,0,0);return c}
 const hex=c=>'#'+M.rgb(...c).map(v=>v.toString(16).padStart(2,'0')).join('')
 // 人工框的小块：千分比坐标，取中间值，不做任何筛选。
 globalThis.hand=(c,[x0,y0,x1,y1])=>{const d=c.getContext('2d').getImageData(x0/1000*c.width|0,y0/1000*c.height|0,(x1-x0)/1000*c.width|0,(y1-y0)/1000*c.height|0).data,px=[];for(let i=0;i<d.length;i+=4)px.push(M.lab(d[i],d[i+1],d[i+2]));return hex([0,1,2].map(j=>px.map(q=>q[j]).sort((a,b)=>a-b)[px.length>>1]))}
 globalThis.M=M;globalThis.find=find
})
const tints=await p.evaluate(async()=>{
 const x=await (await fetch('/api/magic/status',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})).json(),out={}
 for(const [k,u] of Object.entries(x.probe)){const i=new Image();i.src=u;await i.decode();const s=Math.min(1,240/Math.max(i.width,i.height)),c=document.createElement('canvas');c.width=i.width*s;c.height=i.height*s;const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(i,0,0,c.width,c.height);out[k]=M.shade(c)}
 return out
})
const logs=fs.readdirSync(runs).filter(f=>f.endsWith('.json')).map(f=>JSON.parse(fs.readFileSync(join(runs,f)))),kinds=Object.fromEntries(logs.flatMap(x=>x.goods.map(g=>[g.key,g.kind]))),rows=[]
for(const x of logs){
 const last=join(runs,x.id+'.jpg'),goods=x.goods.filter(g=>g.tint)
 const one=await p.evaluate(async([u,goods,marks])=>{
  const c=globalThis.pic=await load(u),t=performance.now(),m=globalThis.seen=await M.worn(c,goods)
  return {ms:Math.round(performance.now()-t),face:!!m.face,seen:m.seen,torn:Object.fromEntries(m.parts.map(q=>[q.key,+q.torn.toFixed(2)])),hand:Object.fromEntries(goods.filter(g=>marks?.[g.key]).map(g=>[g.key,hand(c,marks[g.key])]))}
 },['data:image/jpeg;base64,'+fs.readFileSync(last).toString('base64'),goods,marks[x.id]])
 const before=gaps(goods.map(g=>[g.tint,one.seen[g.key]])),keys=goods.filter((g,i)=>before[i]>NEAR&&before[i]<=FAR&&one.torn[g.key]<.5).map(g=>g.key)
 const two=await p.evaluate(async([goods,keys,others,marks])=>{
  const c=pic,g=c.getContext('2d'),old=g.getImageData(0,0,c.width,c.height).data
  if(keys.length)M.tune(c,seen,keys)
  const f=seen.face,now=g.getImageData(0,0,c.width,c.height).data;let all=0,moved=0
  if(f)for(let y=0;y<c.height;y++)for(let x=0;x<c.width;x++)if(((x/c.width-f.x)/f.s/.5)**2+((y-f.y*c.height)/(f.s*c.width)/.54)**2<1){all++;const i=4*(y*c.width+x);moved+=Math.max(Math.abs(old[i]-now[i]),Math.abs(old[i+1]-now[i+1]),Math.abs(old[i+2]-now[i+2]))>2}
  const r={seen:(await M.worn(c,goods)).seen,wrong:{},face:[moved,all],hand:Object.fromEntries(goods.filter(g=>marks?.[g.key]).map(g=>[g.key,hand(c,marks[g.key])])),url:keys.length?c.toDataURL('image/jpeg',.92):''}
  for(const g of goods){r.wrong[g.key]={};for(const [k,t] of Object.entries(others[g.key]))r.wrong[g.key][k]=(await M.worn(c,goods.map(o=>o.key===g.key?{...o,tint:t}:o))).seen[g.key]??null}
  return r
 },[goods,keys,Object.fromEntries(goods.map(g=>[g.key,Object.fromEntries(Object.entries(tints).filter(([k,t])=>k!==g.key&&t&&kinds[k]===g.kind))])),marks[x.id]])
 if(two.url)fs.writeFileSync(join(keep,x.id+'-校色.jpg'),Buffer.from(two.url.split(',')[1],'base64'))
 const after=gaps(goods.map(g=>[g.tint,two.seen[g.key]]))
 rows.push({id:x.id,秒:x.seconds,量一次毫秒:one.ms,脸上变了的像素:two.face,件:goods.map((g,i)=>({key:g.key,kind:g.kind,商品:g.tint,出图:one.seen[g.key]??null,色差:before[i],校色:keys.includes(g.key),交付:two.seen[g.key]??null,交付色差:after[i],框:one.hand[g.key]?[one.hand[g.key],two.hand[g.key]]:null,认错:two.wrong[g.key]}))})
 console.log(x.id,before.join('/'),'→',after.join('/'),keys.length?'校了 '+keys.length+' 件':'',two.face.join('/'))
}
await b.close()
fs.writeFileSync(out,JSON.stringify({tints,rows},null,1)+'\n')
