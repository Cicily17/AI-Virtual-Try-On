// Diagram plates for C01. Only the corresponding workshop script calls these shots.
import {chromium} from '../demo/xmax/node_modules/playwright-core/index.mjs'
import {join} from 'node:path'
const browser=await chromium.launch({channel:'chrome'})
try{
 const page=await browser.newPage({viewport:{width:832,height:1120}})
 const outline='M-69 -190 Q0 -115 69 -190 L155 -154 263 103 198 130 125 -20 129 196 H-129 L-125 -20 -198 130 -263 103 -155 -154Z'
 const shirt=`<path d="${outline}" fill="url(#wool)" stroke="#dfc098"/><path d="M-69 -190 Q0 -88 69 -190 M-128 167 H128 M-215 84 l-59 26 M215 84 l59 26" fill="none" stroke="#e4c9a6" stroke-width="6"/>`
 const loops=Array.from({length:9},(_,i)=>`<path d="M${i*60-253} 0 q-32 -64 14 -64 q46 0 14 64 t14 64 q46 0 14 -64" fill="none" stroke-width="8" stroke="#ddba8f"/>`).join('')
 const panels=[
 ['织片','把一件衣服拆成四片','前片   /   后片   /   左袖   /   右袖',`<path fill="url(#wool)" d="M-292 -145l64 -24q38 85 76 0l64 24v287h-204zM-60 -145l64 -24q38 24 76 0l64 24v287H-60zM171 -145h62l-9 287h-44zM254 -145h62l-9 287h-44z"/>`],
 ['套口','接缝藏在线圈之间','翻看内侧   /   检查对位与漏针',`<g transform="translate(-23 0)">${loops}</g><path d="M-315 0H315" stroke="#f7ede0" stroke-width="5" stroke-dasharray="28 8"/>`],
 ['缩绒','比较处理前后的尺寸','外轮廓仅作示意   /   缩率须实测',`<path d="${outline}" fill="none" stroke-dasharray="8 8" stroke="#f7ede0" transform="scale(1.13)"/><g transform="scale(.88)">${shirt}</g>`],
 ['整烫','对齐肩线和下摆','左右对称   /   依照样版定型',shirt+'<path d="M-308 -154H308M-308 196H308M0 -236V225" stroke="#fff" stroke-dasharray="12 8"/>'],
 ['检验','回到样版核对衣长','C01-V1   /   M 码目标值 62 cm',shirt+'<path d="M295 -190V196M277 -190h36M277 196h36" stroke="#fff"/><text x="316" y="30" font-size="24" fill="white" transform="rotate(-90 316 30)">62 cm</text>']
 ]
 for(const [i,[name,title,caption,svg]] of panels.entries()){
 await page.setContent(`<style>body{margin:0;background:#123b34;color:#f5ecd9;font:28px system-ui;padding:60px}h1{font:700 76px Songti SC;margin:64px 0 6px}small{letter-spacing:5px;color:#ddba8f}footer{font-size:25px;border-top:1px solid #ffffff55;padding-top:18px}</style>
 <small>绒 序　 /　 工 艺 示 意</small><h1>0${i+1}　${name}</h1>${title}
 <svg width="712" height="526" viewBox="-356 -263 712 526" stroke-width="3"><defs><pattern id="wool" width="10" height="12" patternUnits="userSpaceOnUse"><rect width="10" height="12" fill="#c6a67f"/><path stroke="#e8d5b6" fill="none" stroke-width="1.6" d="M0 0L5 11 10 0"/></pattern></defs>${svg}</svg><footer>${caption}</footer>`)
 await page.screenshot({path:join(process.argv[2],name+'.png')})
 }
}finally{await browser.close()}
