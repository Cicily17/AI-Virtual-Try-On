// 换装评测：在真实页面里走一遍魔镜，每组记下第一版出图的色差、校色后的色差、有没有重画，图都留着。
// 用法：node evals/magic.mjs 数据目录 用例.json 输出目录   （先用 python -m evals.serve 起评测试衣间）
// 用例：[{id, photo: 人物照片路径, want: 女|男, keys: [商品 key]}]。已经有结果的不再跑，中断了接着来。
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import fs from 'node:fs'
import {join} from 'node:path'
const [home,plan,out]=process.argv.slice(2),port=process.env.PORT||18775,base='http://127.0.0.1:'+port
fs.mkdirSync(out,{recursive:true})
const b=await chromium.launch({channel:'chrome',headless:true})
for(const one of JSON.parse(fs.readFileSync(plan))){
 const file=join(out,one.id+'.json')
 if(fs.existsSync(file))continue
 fs.writeFileSync(join(home,'plan.json'),JSON.stringify({keys:one.keys}))
 const p=await b.newPage({viewport:{width:1280,height:1000}}),log={id:one.id,keys:one.keys,renders:[],proofs:[],errors:[]},t=Date.now()
 p.on('pageerror',e=>log.errors.push(e.message));p.on('console',m=>m.type()==='warning'&&log.errors.push(m.text().slice(0,120)))
 let studio=''
 // 摄影光不在评测范围，拦掉不花额度。
 await p.route('**/api/magic/render',async r=>r.request().postDataJSON().job===studio?r.fulfill({status:429,json:{error:'评测不出这张'}}):r.continue())
 p.on('response',async r=>{
  const path=new URL(r.url()).pathname
  try{
   if(path.endsWith('/chat')){const x=await r.json();studio=x.look?.jobs.studio;log.goods=x.look?.goods.map(g=>({key:g.key,kind:g.kind,tint:g.tint}))}
   if(path.endsWith('/render')&&r.ok()){
    const x=await r.json(),n=log.renders.length;log.renders.push({checked:x.checked,note:x.note,s:Math.round((Date.now()-t)/1000)})
    fs.writeFileSync(join(out,one.id+'-raw'+n+'.jpg'),await (await p.request.get(base+x.src)).body())
   }
   if(path.endsWith('/proof')){
    const q=r.request().postDataJSON();log.proofs.push({seen:q.seen,...await r.json()})
    if(q.image)fs.writeFileSync(join(out,one.id+'-fixed.jpg'),Buffer.from(q.image.split(',')[1],'base64'))
   }
  }catch(e){log.errors.push(path+' '+e.message)}
 })
 try{
  await p.goto(base+'/#magic');await p.evaluate(()=>{const h=document.querySelector('#hello');if(h)h.hidden=true})
  await p.locator('#shot').setInputFiles(one.photo)
  await p.locator('#begin [data-want="'+one.want+'"]').click()
  await p.waitForFunction(()=>document.querySelector('.proof')||document.querySelector('#magicMsg button')||document.querySelector('#magicMsg')?.textContent.includes('用完')||document.querySelector('#beginMsg').value,null,{timeout:420000})
  await p.waitForTimeout(800)
  log.card=await p.locator('.proof').innerText().catch(()=>'')
  log.msg=await p.locator('#magicMsg').innerText().catch(()=>'')+await p.locator('#beginMsg').innerText().catch(()=>'')
  await p.screenshot({path:join(out,one.id+'-page.png')})
 }catch(e){log.errors.push(e.message.slice(0,200))}
 log.seconds=Math.round((Date.now()-t)/1000)
 fs.writeFileSync(file,JSON.stringify(log,null,1))
 console.log(one.id,log.seconds+'s',log.proofs.map(x=>x.act+':'+x.items.map(i=>i.gap).join('/')).join(' → '),log.errors.join(' | '))
 await p.close()
}
await b.close()
