import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:'chrome'})
const base='http://127.0.0.1:'+process.env.ORDOS_DESK_PORT
try{
 for(const width of [1440,390]){
  const p=await browser.newPage({viewport:{width,height:900}})
  p.setDefaultTimeout(10000)
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  await p.goto(base)
  // 进门是内容库，调研在「选题」页签。页签要等页面初始化完才能点，不依赖内容库读没读出来。
  await p.waitForFunction(()=>document.querySelector('[data-view="0"]')?.onclick)
  await p.locator('[data-view="0"]').click()
  await p.locator('#toStudy').click()
  await p.locator('#q').fill('通勤叠穿')
  await p.locator('#go').click()
  await p.locator('[data-kind="卖货"]').click()
  await p.locator('#pool summary').first().click()
  await p.locator('[data-source]').first().click()
  await p.locator("#lines textarea").first().waitFor()
  assert(await p.locator('#lines textarea').count()>=6)
  assert.match(await p.locator('#notes').inputValue(),/样本 #/)
  await p.locator('#add').click()
  await p.locator('#lines textarea').last().fill('工艺检查。'.repeat(29))
  await p.locator('#split').click()
  assert((await p.locator('#lines textarea').count())>=9)
  await p.locator('#save').click()
  await p.getByText(/第 1 版　·　草稿已保存/).waitFor()
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await p.goto(base+'/operations#craft')
  await p.locator('#steps button').first().waitFor()
  assert.equal(await p.locator('#sku option').count(),6)
  await p.locator('#steps button').nth(2).click()
  assert.match(await p.locator('#focus').textContent(),/缩水/)
  await p.locator('#sku').selectOption({index:0})
  assert.match(await p.locator('#yarn').textContent(),/270 g/)
  assert.deepEqual(errors,[])
  console.log('studio',width,'OK')
 }
}finally{await browser.close()}
