// 只读验收。调研管理口令只在受信 HTTPS 站点使用，不发起任务。
import { chromium } from '../demo/xmax/node_modules/playwright-core/index.mjs'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
const origin='https://tryon.palandiyr.com'
const admin=origin+'/atypica/'
const pwd=readFileSync('var/private/Atypica调研管理.txt','utf8').split('\n')[7]
const desk='http://139.155.152.223:8096'
const browser=await chromium.launch({channel:'chrome'})
try{
  for(const width of [1360,390]){
    for(const [mode,url] of [['public',desk+'/industry-admin.html#study'],['local','http://127.0.0.1:18766/industry-admin.html#study'],['admin',admin+'#study']]){
      const ctx=await browser.newContext({viewport:{width,height:910},...(mode==='admin'?{httpCredentials:{origin,username:'research',password:pwd}}:{})})
      const page=await ctx.newPage(), errors=[]
      page.setDefaultTimeout(20000)
      page.on('pageerror',e=>errors.push(e.message))
      page.on('response',r=>{if(r.status()>=400 && !r.url().includes('favicon') && r.status()!==401)errors.push(r.status()+' '+new URL(r.url()).pathname)})
      const result=page.waitForResponse(r=>r.url().endsWith('/api/industry_study')&&r.status()===200)
      await page.goto(url)
      const data=await (await result).json()
      assert(data.verified)
      await page.waitForFunction(()=>document.querySelector('#connected').textContent.includes('已验证'))
      if(mode==='public'){
        assert.equal(data.tasks.length,0)
        assert(await page.locator('#start').isHidden())
        assert.equal(await page.locator('#privateResearch').getAttribute('href'),admin+'#study')
      }else{
        assert(await page.locator('#start').isEnabled())
        assert(await page.locator('#bindAccount').isHidden())
        if(mode==='admin')assert((await page.locator('#tasks').innerText()).includes('羊绒衫首次洗护顾虑'))
      }
      if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+'/'+mode+width+'.png',fullPage:true})
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'横向溢出 '+mode+' '+width)
      assert.deepEqual(errors,[])
      console.log(width,mode,'已验证 · 任务',data.count,'可见',data.tasks.length)
      await ctx.close()
    }
  }
}finally{await browser.close()}
