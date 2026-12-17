// 商品介绍图：把单品图、款名、文案、设计点和颜色排成一张 3:4 的图。文字由这里写，不让模型画，所以不会有错字。
// 试衣间和看图页（look.html）共用，排好后是一张普通图片，可以长按保存。
const W=1080,H=1440,M=72
const SERIF='"Songti SC","Noto Serif SC","Noto Serif CJK SC","Source Han Serif SC",STSong,SimSun,serif',SANS='-apple-system,"PingFang SC","Noto Sans SC","Microsoft YaHei",system-ui,sans-serif'
const load=async src=>{const i=new Image();i.src=src;await i.decode();return i}
const hex=c=>'#'+c.map(v=>Math.round(v).toString(16).padStart(2,'0')).join('')
const mix=(a,b,k)=>a.map((v,i)=>v*(1-k)+b[i]*k)
// 在缩小的图上找出衣服占的范围和它的主色：和四角背景差得多的就是衣服。
function measure(img){
 const w=180,h=Math.round(w*img.height/img.width),c=document.createElement('canvas')
 c.width=w;c.height=h
 const x=c.getContext('2d',{willReadFrequently:true});x.drawImage(img,0,0,w,h)
 const d=x.getImageData(0,0,w,h).data,at=(i,j)=>[0,1,2].map(k=>d[(j*w+i)*4+k])
 const bg=[at(3,3),at(w-4,3),at(3,h-4),at(w-4,h-4)].reduce((a,b)=>a.map((v,i)=>v+b[i]/4),[0,0,0])
 const cols=Array(w).fill(0),rows=Array(h).fill(0),body=[]
 for(let j=0;j<h;j++)for(let i=0;i<w;i++){
  const p=at(i,j)
  if(Math.hypot(...p.map((v,k)=>v-bg[k]))<46)continue
  cols[i]++;rows[j]++;body.push(p)
 }
 const edge=(a,n)=>{const lo=a.findIndex(v=>v>n),hi=a.findLastIndex(v=>v>n);return lo<0?[0,a.length]:[lo,hi+1]}
 const [l,r]=edge(cols,2),[t,b]=edge(rows,2),mid=k=>body.map(p=>p[k]).sort((m,n)=>m-n)[body.length>>1]
 const k=img.width/w
 return {x:l*k,y:t*k,w:(r-l)*k,h:(b-t)*k,color:body.length>200?[0,1,2].map(mid):null,bg}
}
// 两格细节裁哪里（占衣服宽高的比例）：衣服看领口和下摆，围巾看花纹和流苏。
const CUTS={
 羊绒围巾:[[.5,.3],[.5,.9]],
 其他:[[.5,.17],[.5,.74]]
}
function wrap(x,text,width){
 const rows=['']
 for(const ch of text)x.measureText(rows.at(-1)+ch).width>width?rows.push(ch):rows[rows.length-1]+=ch
 return rows
}
// 近白背景提到纯白，正片叠底后和底色接得上，看不到图的边。逐像素算，不用 ctx.filter（Safari 没有）。
function whiten(img,bg){
 const c=document.createElement('canvas');c.width=img.width;c.height=img.height
 const x=c.getContext('2d',{willReadFrequently:true});x.drawImage(img,0,0)
 const all=x.getImageData(0,0,c.width,c.height),d=all.data,gain=255/Math.max(200,Math.min(...bg))*1.02
 for(let i=0;i<d.length;i++)if(i%4!==3)d[i]*=gain
 x.putImageData(all,0,0)
 return c
}
export async function card(look){
 const img=await load(look.flat),box=measure(img),lit=whiten(img,box.bg),c=document.createElement('canvas')
 c.width=W;c.height=H
 const x=c.getContext('2d'),tone=box.color||[150,130,115],ink=hex(mix(tone,[28,27,26],.82)),soft=hex(mix(tone,[112,108,103],.8))
 // 底色从衣服的主色里调一点出来，每一款的底都不一样。
 const paper=mix([248,246,243],tone,.07)
 x.fillStyle=hex(paper);x.fillRect(0,0,W,H)
 const lift=(...at)=>{x.save();x.globalCompositeOperation='multiply';x.drawImage(lit,...at);x.restore()}
 x.textBaseline='alphabetic';x.fillStyle=ink
 let size=96;do x.font='600 '+size+'px '+SERIF;while(x.measureText(look.label).width>W-M*2&&(size-=4)>48)
 x.fillText(look.label,M-4,164)
 x.font='400 31px '+SANS;x.fillStyle=soft
 if(look.line)x.fillText(look.line,M,222)
 // 主图：按衣服实际范围放大，宽和高都不越界。
 const top=262,room=726,k=Math.min((W-M*2+40)/box.w,room/box.h),pad=Math.min(box.x,box.y,40/k)
 const sx=box.x-pad,sy=box.y-pad,sw=Math.min(box.w+pad*2,img.width-sx),sh=Math.min(box.h+pad*2,img.height-sy)
 lift(sx,sy,sw,sh,(W-box.w*k)/2-pad*k,top+(room-box.h*k)/2-pad*k,sw*k,sh*k)
 // 两格细节：从同一张图上裁，裁哪里按衣服的范围算。
 const y=1034,s=286,cut=Math.min(box.w,box.h)*(look.kind==='羊绒围巾'?.7:.31)
 ;(CUTS[look.kind]||CUTS.其他).forEach(([u,v],i)=>{
  const dx=M+i*(s+20),cx=Math.min(Math.max(box.x+box.w*u-cut/2,0),img.width-cut),cy=Math.min(Math.max(box.y+box.h*v-cut/2,0),img.height-cut)
  x.save();x.beginPath();x.roundRect(dx,y,s,s,6);x.clip();x.fillStyle=hex(mix(paper,tone,.07));x.fillRect(dx,y,s,s);lift(cx,cy,cut,cut,dx,y,s,s);x.restore()
 })
 // 右边一列：设计点和颜色。
 const left=M+s*2+20+44,wide=W-M-left
 x.font='500 29px '+SANS
 let line=y+30
 for(const p of look.points||[]){
  x.fillStyle=ink
  for(const row of wrap(x,p,wide)){x.fillText(row,left,line);line+=40}
  x.fillStyle=hex(mix(paper,tone,.28));x.fillRect(left,line-14,wide,1.5);line+=34
 }
 const colors=(look.colors||[]).slice(0,3),cy=y+s-24
 let dx=left
 x.font='400 22px '+SANS
 colors.forEach((c,i)=>{
  const w=56+x.measureText(c.name).width+18
  if(dx+w>W-M+18)return
  // 第一个颜色用图上量到的，别和模型报的色值对不上。
  x.beginPath();x.arc(dx+18,cy,18,0,7);x.fillStyle=i===0&&box.color?hex(box.color):c.hex;x.fill()
  x.strokeStyle='#0000001f';x.lineWidth=1.5;x.stroke()
  x.fillStyle=soft;x.fillText(c.name,dx+46,cy+8);dx+=w
 })
 x.font='400 21px '+SANS;x.fillStyle=soft
 x.fillText('帕阑蒂 · '+look.kind+'定制',M,H-50)
 x.textAlign='right';x.fillText('AI 效果图，以实物为准',W-M,H-50)
 const blob=await new Promise(done=>c.toBlob(done,'image/jpeg',.92))
 return URL.createObjectURL(blob)
}
