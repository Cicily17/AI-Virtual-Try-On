// 「让镜子帮我挑」的评测：同一个人换几种灯光，看挑出来的还是不是那几件。人物是 AI 生成的，灯光是程序加的。
// 用法：node evals/skin.mjs 结果.json   （先用 python -m evals.serve 起评测试衣间）
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import fs from 'node:fs'
const base='http://127.0.0.1:'+(process.env.PORT||18775),dir=new URL('./人物/',import.meta.url)
const b=await chromium.launch({channel:'chrome',headless:true}),p=await b.newPage()
await p.goto(base+'/fit/face.js')
const photos=fs.readdirSync(dir).filter(f=>f.endsWith('.jpg')).map(f=>[f.slice(0,-4),'data:image/jpeg;base64,'+fs.readFileSync(new URL(f,dir)).toString('base64')])
// 光的红绿蓝比例，按线性光乘，最亮的一路不超过原来，免得溢出：白炽灯偏黄、阴天偏蓝、暗一半
const LIGHTS={原图:[1,1,1],偏黄:[1,.88,.6],很黄:[1,.8,.42],偏蓝:[.72,.84,1],偏暗:[.5,.5,.5],又黄又暗:[.5,.44,.3]}
const rows=await p.evaluate(async([photos,LIGHTS])=>{
 const {skin}=await import('/fit/face.js'),{shade}=await import('/fit/proof.js')
 const call=async(path,body)=>{const r=await fetch('/api/magic/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});return r.ok?r.json():{error:(await r.json()).error}}
 const load=async(src,w)=>{const i=new Image();i.src=src;await i.decode();const k=Math.min(1,w/Math.max(i.width,i.height)),c=document.createElement('canvas');c.width=i.width*k;c.height=i.height*k;const g=c.getContext('2d',{willReadFrequently:true});g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(i,0,0,c.width,c.height);return c}
 const probe=(await call('status',{})).probe,keys=Object.keys(probe),tints=[]
 for(const k of keys)tints.push(shade(await load(probe[k],240)))
 const on=v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4,off=v=>v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055,out=[]
 for(const [who,src] of photos)for(const [light,gain] of Object.entries(LIGHTS)){
  const c=await load(src,960),g=c.getContext('2d'),im=g.getImageData(0,0,c.width,c.height),d=im.data
  const t=gain.map(k=>Uint8ClampedArray.from({length:256},(_,v)=>Math.round(255*off(Math.min(1,on(v/255)*k)))))
  for(let i=0;i<d.length;i+=4){d[i]=t[0][d[i]];d[i+1]=t[1][d[i+1]];d[i+2]=t[2][d[i+2]]}
  g.putImageData(im,0,0)
  const t0=performance.now(),s=await skin(c,{white:'find',hair:true}),ms=Math.round(performance.now()-t0)
  out.push({who,light,ms,white:s?.white??null,有参照:await call('match',{skin:s&&{...s,checked:true},tints}),没参照:await call('match',{skin:s&&{...s,white:null},tints})})
 }
 return out
},[photos,LIGHTS])
await b.close()
const top=(x,n)=>x.scores?.map((s,i)=>[s,i]).sort((p,q)=>q[0]-p[0]||p[1]-q[1]).slice(0,n).map(x=>x[1])??[]
const sum={}
for(const way of ['有参照','没参照'])for(const light of Object.keys(LIGHTS).slice(1)){
 const pair=rows.filter(r=>r.light===light).map(r=>[r[way],rows.find(o=>o.who===r.who&&o.light==='原图')['有参照']])
 const good=pair.filter(([a,o])=>a.scores&&o.scores)
 ;(sum[way]||={})[light]={量成:good.length+'/'+pair.length,
  前三件重合:(good.reduce((s,[a,o])=>s+top(a,3).filter(i=>top(o,3).includes(i)).length,0)/good.length).toFixed(1)+'/3',
  最衬的没变:good.filter(([a,o])=>o.scores[top(a,1)[0]]>=Math.max(...o.scores)-3).length+'/'+good.length,
  挑的三件按原图打分平均低几分:(good.reduce((s,[a,o])=>{const m=x=>x.reduce((t,i)=>t+o.scores[i],0)/3;return s+m(top(o,3))-m(top(a,3))},0)/good.length).toFixed(1),
  色型没变:good.filter(([a,o])=>a.type===o.type||a.type===o.second||a.second===o.type).length+'/'+good.length,
  分数平均差:(good.reduce((s,[a,o])=>s+a.scores.reduce((t,v,i)=>t+Math.abs(v-o.scores[i]),0)/a.scores.length,0)/good.length).toFixed(1)}
}
const out={说明:'同一张 AI 生成的人像加上不同灯光，和不加灯光时比',找到白色参照:rows.filter(r=>r.white).length+'/'+rows.length,每帧毫秒:Math.round(rows.reduce((s,r)=>s+r.ms,0)/rows.length),汇总:sum,明细:rows.map(r=>({who:r.who,light:r.light,white:r.white,有参照:r.有参照.type||r.有参照.error,没参照:r.没参照.type||r.没参照.error,sure:r.有参照.sure}))}
fs.writeFileSync(process.argv[2],JSON.stringify(out,null,1)+'\n')
console.log(JSON.stringify({...out,明细:undefined},null,1));console.table(out.明细.map(r=>({...r,white:String(r.white)})))
