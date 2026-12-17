// 只查看已有的两份脚本。FILM_URL 指向内容台，FILM_PAIR 为左、右稿编号（逗号分隔）。
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
import path from 'node:path'
const base=new URL(process.env.FILM_URL||'http://127.0.0.1:18766').origin
const pair=process.env.FILM_PAIR||''
assert.match(pair,/^[a-f0-9]{12}(,[a-f0-9]{12}){1,2}$/)
const ids=pair.split(',')
const browser=await chromium.launch({channel:'chrome'})
try{
 for(const width of [1360,390]){
  const p=await browser.newPage({viewport:{width,height:960}})
  const errors=[],scripts=new Map()
  p.on('pageerror',e=>errors.push(e.message))
  p.setDefaultTimeout(18000)
  // 上线前用本地页面文件预览，接口仍然只读。
  if(process.env.FILM_PREVIEW==='1'){
   await p.route(url=>url.origin===base&&['/','/film.js'].includes(url.pathname),route=>{
    const file=new URL(route.request().url()).pathname==='/'?'content.html':'film.js'
    return route.fulfill({path:path.resolve('web',file)})
   })
  }
  await p.route('**/api/**',async route=>{
   const key=new URL(route.request().url()).pathname.split('/').pop()
   if(!['history','films','film','film_compare'].includes(key)){
    errors.push(key)
    return route.abort()
   }
   if(key!=='film_compare')return route.continue()
   const response=await route.fetch()
   const x=await response.json()
   for(const row of x.rows)scripts.set(row.id,row)
   return route.fulfill({response})
  })
  async function check(view){
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),view+' 页面溢出')
   if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+'/pair-'+width+'-'+view+'.png'})
  }
  await p.goto(base+'/?compare='+pair)
  await p.locator('.compare .verses').waitFor()
  await p.locator('.compare img').evaluateAll(images=>Promise.all(images.map(img=>img.decode())))
  const rows=ids.map(id=>scripts.get(id))
  assert(rows.every(x=>x.script))
  assert.equal(await p.locator('.compare .verse strong').count(),5*ids.length)
  const content=()=>p.locator('.compare .verse .pair').evaluateAll(all=>all.map(e=>[...e.children].map(c=>c.innerText)))
  const spoken=await content()
  for(const [i,x] of rows.entries()){
   assert((await p.locator('.compare .pane').nth(i).innerText()).includes(x.script.title))
   for(const [j,r] of [...x.script.shots,x.script.end].entries())assert(spoken[j][i].startsWith(r.say))
   assert(spoken[6][i].includes(x.script.caption))
  }
  await check('lines')
  for(const [n,kind] of [[1,'motion'],[2,'research'],[3,'screen']]){
   await p.click('[data-compare="'+n+'"]')
   const data=await content()
   for(const [i,x] of rows.entries()){
    if(n===1)assert(data[0][i].includes(x.script.shots[0].motion))
    if(n===2&&x.research)assert(data[0][i].includes(x.research.topic.title))
    if(n===3&&x.screening)assert(data[0][i].includes(x.screening.rows[0].hook))
   }
   await check(kind)
  }
  if(rows.some(x=>x.adoption)){
   await p.click('[data-compare="4"]')
   await p.locator('.compare .use-status').first().waitFor()
   await check('adoption')
  }
  await p.locator('.compare .pane a').last().click()
  await p.waitForSelector('#stage .shots')
  assert((await p.innerText('#stage')).includes(rows.at(-1).script.title))
  if(rows.at(-1).adoption)assert.equal(await p.locator('.adoption .check').count(),rows.at(-1).adoption.total)
  await p.click('#leave')
  await p.locator('[data-film]').first().waitFor()
  const recent=await p.locator('[data-film]').evaluateAll(tiles=>tiles.map(t=>t.dataset.film))
  if(ids.every(id=>recent.includes(id))){
   await p.click(ids.length===3?'#chooseThree':'#choosePair')
   for(const id of ids)await p.click('[data-film="'+id+'"]')
   await p.waitForSelector('.compare .verses')
   assert.equal(new URL(p.url()).searchParams.get('compare'),pair)
  }
  for(const bad of [ids[0]+','+ids[0],'oops']){
   await p.goto(base+'/?compare='+bad)
   await p.waitForSelector('#backToStudio')
  }
  assert.deepEqual(errors,[])
  console.log(width,'对照页、逐镜核对、试读、打开原稿、重选、错误处理 OK')
  await p.close()
 }
}finally{await browser.close()}
