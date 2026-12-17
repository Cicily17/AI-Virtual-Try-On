// 拍成故事片的页面：选商品、挑故事、看分镜、确认开做、改一句、重拍一镜、存成稿件。
// 模型接口用 tests/film.py 的假接口：先起 python -m tests.film serve 18799，内容工作台带 ORDOS_DIY_KEY=x ORDOS_DIY_BASE=http://127.0.0.1:18799。
// 隔离数据目录里要有一件带图的在售商品。SHOTS 给目录就顺手存截图。
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:'chrome'})
const base='http://127.0.0.1:'+process.env.ORDOS_DESK_PORT
try{
 for(const width of [1440,390]){
  const p=await browser.newPage({viewport:{width,height:900}})
  p.setDefaultTimeout(60000)
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.on('dialog',d=>d.accept())
  const snap=async n=>{if(process.env.SHOTS){await p.waitForTimeout(250);await p.screenshot({path:process.env.SHOTS+'/film-'+width+'-'+n+'.png',fullPage:width<500})}}
  const fits=async()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'横向溢出')
  await p.goto(base)
  await p.waitForFunction(()=>document.querySelector('[data-view="1"]')?.onclick)
  await p.locator('[data-view="1"]').click()
  await p.locator('[data-goods]').first().waitFor()
  await fits();await snap('1-选商品')
  await p.locator('[data-goods]').nth(1).click()
  await p.locator('#hints button').first().waitFor()
  await snap('2-开始聊')
  await p.locator('#hints button').first().click()
  await p.locator('[data-story]').nth(2).waitFor()
  assert.match(await p.locator('.tales').textContent(),/推荐先拍/)
  await fits();await snap('3-三个故事')
  await p.locator('[data-story="2"]').click()
  await p.locator('#make').waitFor()
  assert.equal(await p.locator('.shot').count(),5)
  assert.match(await p.locator('.make').textContent(),/预计 \$0\.7/)
  await fits();await snap('4-脚本')
  await p.locator('#make').click()
  await p.getByText('关掉页面也会继续做').first().waitFor()
  assert(await p.locator('#saySend').isDisabled())
  await snap('5-正在做')
  // 关掉再打开，还在这条片子上
  await p.reload()
  await p.waitForFunction(()=>document.querySelector('[data-view="1"]')?.onclick)
  await p.locator('[data-view="1"]').click()
  await p.locator('.done video').waitFor()
  assert.equal(await p.locator('.shot video').count(),4)
  await fits();await snap('6-做好了')
  // 只改一句：成片标成旧的，重做只花配音的钱
  await p.locator('#sayText').fill('第三句改短一点')
  await p.locator('#saySend').click()
  await p.getByText('脚本改过了，成片还是旧的').waitFor()
  assert.match(await p.locator('.make').textContent(),/预计 不到 \$0\.01/)
  await p.locator('#make').click()
  await p.locator('#toReview').waitFor()
  await p.locator('[data-redo="4"]').click()
  await p.locator('.spin').waitFor()
  await p.locator('#toReview').waitFor()
  // 存成稿件：依据带过来了，没有工艺送审和本机小样
  await p.locator('#toReview').click()
  await p.getByRole('heading',{name:'稿件与审核'}).waitFor()
  assert.equal(await p.locator('#lines textarea').count(),6)
  assert.equal(await p.locator('[data-send]').count(),1)
  assert(!await p.locator('#pack').isVisible())
  assert(!/未标依据，不能送审/.test(await p.locator('#duration').textContent()))
  await fits();await snap('7-稿件')
  await p.locator('#sources').click()
  await p.locator('.done video').waitFor()
  await p.locator('#leave').click()
  await p.locator('[data-film]').first().waitFor()
  await snap('8-做过的片子')
  assert.deepEqual(errors,[])
  console.log('film',width,'OK')
  await p.close()
 }
}finally{await browser.close()}
