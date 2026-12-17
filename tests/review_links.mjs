// 现有环境只读核验。要求至少一张关联的送审单，不生成单据或修改审核结论。
import assert from 'node:assert/strict'
import { chromium } from '../demo/xmax/node_modules/playwright-core/index.mjs'

const base = process.env.REVIEW_ORIGIN || 'http://127.0.0.1:' + (process.env.ORDOS_DESK_PORT || 18766)
const browser = await chromium.launch({ channel: 'chrome' })
try {
  for (const width of [1360, 390]) {
    const page = await browser.newPage({ viewport: { width, height: 930 } })
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    page.setDefaultTimeout(20000)
    async function fits() {
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    }
    // 手机端故意让汇总数据在按下和松开链接之间返回，不能丢失点击。
    let resume
    if (width === 390) {
      const wait = new Promise((resolve) => { resume = resolve })
      await page.route('**/api/ops_summary', async (route) => {
        const reply = await route.fetch()
        await wait
        await route.fulfill({ response: reply })
      })
    }
    const response = page.waitForResponse((r) => r.url().endsWith('/api/reviews'))
    await page.goto(base + '/operations#reviews')
    const rows = (await (await response).json()).filter((x) => x.episode)
    assert(rows.length > 0)
    assert(rows.every((x) => x.linked && !('brief' in x)))
    const old = rows.find((x) => x.version !== x.currentVersion) || rows[0]
    const panel = page.locator('[data-ticket="' + old.ticket + '"]')
    await panel.locator('summary').click()
    await fits()
    const anchor = panel.locator('a[href*="?review="]')
    if (resume) {
      await anchor.scrollIntoViewIfNeeded()
      const rect = await anchor.boundingBox()
      await page.mouse.move(rect.x + rect.width / 2, rect.y + rect.height / 2)
      await page.mouse.down()
      resume()
      await page.waitForSelector('#refresh:enabled')
      await page.mouse.up()
    } else await anchor.click()
    await page.waitForSelector('#submission h1')
    assert.equal(await page.locator('#submission h1').innerText(), old.title)
    await fits()
    await page.click('.r-edit')
    await page.waitForSelector('#title')
    assert.equal(await page.inputValue('#episode'), old.episode)
    const current = rows.find((x) => x.episode === old.episode && x.version === old.currentVersion)
    if (current) assert.equal(await page.inputValue('#title'), current.title)
    else assert((await page.inputValue('#title')).trim())
    await page.waitForSelector('.review-jump[href="/?review=' + old.ticket + '"]')
    await fits()
    for (const row of rows) {
      await page.goto(base + '/?review=' + encodeURIComponent(row.ticket))
      await page.waitForSelector('#submission .r-line')
      assert.equal(await page.locator('#submission h1').innerText(), row.title)
      assert.equal(await page.locator('.r-tag').innerText(), row.state)
      assert.match(await page.locator('.r-hint').innerText(), new RegExp('第 ' + row.version + ' 版'))
      assert((await page.locator('#submission').innerText()).includes(row.ticket))
      await fits()
    }
    assert.deepEqual(errors, [])
    console.log(
      width,
      'ERP 送审稿逐单核验通过',
      rows.length,
      '张单',
      new Set(rows.map((r) => r.episode)).size,
      '份制作稿',
    )
    await page.close()
  }
} finally {
  await browser.close()
}
