// 组织者台里的工艺草稿：打开、按实物尺寸重算、填错、打印。先跑 tests.craft（同一个 ORDOS_DATA），用它最后留下的那条询单，不调模型。
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
const b=await chromium.launch({channel:'chrome',headless:true})
try{
 for(const width of [1366,390]){
  const c=await b.newContext({viewport:{width,height:900}}),p=await c.newPage(),errors=[];p.setDefaultTimeout(15000)
  c.on('weberror',e=>errors.push(e.error().message))
  await c.addInitScript(()=>{window.print=()=>{window.printed=true}})
  await p.goto('http://127.0.0.1:'+(process.env.ORDOS_DESK_PORT||18766)+'/operations#leads')
  const row=p.locator('#list article',{hasText:'回归款'}).first()
  await row.locator('.ahead',{hasText:'工艺草稿'}).click()
  const sheet=row.locator('.sheet');await sheet.locator('.needles').waitFor()
  assert.match(await sheet.locator('.needles').innerText(),/落肩圆领套头[\s\S]*后片 ×1[\s\S]*起针（含缝耗）\s*338 针/)
  assert(!/衣片|制版软件/.test(await sheet.innerText()))
  // 按实物尺寸重算：针数跟着变，填的数留在框里
  await sheet.locator('[name="胸围"]').fill('120');await sheet.locator('[name="腰围"]').fill('108')
  await sheet.getByRole('button',{name:'按实物尺寸重算'}).click()
  await sheet.locator('td',{hasText:'362 针'}).first().waitFor()
  assert.match(await sheet.innerText(),/胸围按实物量 120 cm（底款 112）/);assert.match(await sheet.locator('.needles').innerText(),/收腰（两边各）/)
  assert.equal(await sheet.locator('[name="胸围"]').inputValue(),'120')
  // 填错一个数：说清楚，草稿不丢
  await sheet.locator('[name="衣长"]').fill('660');await sheet.getByRole('button',{name:'按实物尺寸重算'}).click()
  await sheet.locator('.no',{hasText:'请核对单位'}).waitFor();assert.equal(await sheet.locator('.pieces table').count(),3)
  // 打印的纸上没有填写框和按钮
  const [w]=await Promise.all([c.waitForEvent('page'),sheet.getByRole('button',{name:'打印给小工艺师傅'}).click()])
  await w.waitForFunction(()=>document.querySelectorAll('.pieces table').length===3)
  assert.equal(await w.locator('input,button,select').count(),0);assert.match(await w.locator('body').innerText(),/回归款[\s\S]*配纱[\s\S]*袖片 ×2/)
  assert(await w.evaluate(()=>window.printed));await w.close()
  // 还原，下一种宽度从头来
  for(const k of ['胸围','腰围'])await sheet.locator(`[name="${k}"]`).fill('')
  await sheet.locator('[name="衣长"]').fill('66');await sheet.getByRole('button',{name:'按实物尺寸重算'}).click();await sheet.locator('td',{hasText:'338 针'}).first().waitFor()
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  assert.deepEqual(errors,[]);console.log('工艺草稿页',width,'OK');await c.close()
 }
}finally{await b.close()}
