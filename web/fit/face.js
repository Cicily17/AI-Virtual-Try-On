// 在浏览器里找脸、取肤色、把上身图裁成只有衣服，照片不为这一步离开本机。找脸用开源的 pico（MIT，web/fit/vendor）。
// 不让看图模型报脸颊的位置：12 月 17 日它把脸颊点到了毛衣上，量出来的是衣服的颜色。
import {lab} from './proof.js'
const make=(tag,set)=>Object.assign(document.createElement(tag),set)
let loading=null
const load=()=>loading||=Promise.all([
 new Promise((ok,no)=>document.head.append(make('script',{src:'/fit/vendor/pico.js',onload:ok,onerror:no}))),
 fetch('/fit/vendor/facefinder.bin').then(r=>{if(!r.ok)throw Error('找脸的模型没有取到');return r.arrayBuffer()}),
]).then(([,b])=>pico.unpack_cascade(new Int8Array(b))).catch(e=>{loading=null;throw e})

// 绕中心转一下再缩小。头歪着的要转正才认得出。
function turned(c,deg,size){
 const k=Math.min(1,size/Math.max(c.width,c.height)),t=make('canvas',{width:Math.round(c.width*k),height:Math.round(c.height*k)}),g=t.getContext('2d',{willReadFrequently:true})
 g.translate(t.width/2,t.height/2);g.rotate(deg*Math.PI/180);g.drawImage(c,-t.width/2,-t.height/2,t.width,t.height)
 return t
}
// 最像脸的那一块：x、y 是中心，s 是脸的大小，都按宽高的比例记；deg 是转了多少度。没有就给 null。
export async function find(c){
 const run=await load();let best=null
 for(const deg of [0,-18,18]){
  const t=turned(c,deg,560),w=t.width,h=t.height,d=t.getContext('2d').getImageData(0,0,w,h).data
  const pixels=new Uint8Array(w*h);for(let i=0;i<pixels.length;i++)pixels[i]=(2*d[4*i]+7*d[4*i+1]+d[4*i+2])/10
  const seen=pico.run_cascade({pixels,nrows:h,ncols:w,ldim:w},run,{shiftfactor:.08,minsize:Math.max(24,Math.min(w,h)*.06),maxsize:Math.min(w,h)*.95,scalefactor:1.1})
  for(const [r,x,s,q] of pico.cluster_detections(seen,.2))if(q>(best?.q||15))best={q,deg,x:x/w,y:r/h,s:s/w}
 }
 return best
}
// 整套试穿的参考图：上身图裁到下巴以下，只留衣服，脸不交给试衣镜。没找到脸就给 null。
export async function below(c){
 const f=await find(c).catch(()=>null)
 if(!f)return null
 const top=Math.round(f.y*c.height+.56*f.s*c.width),t=make('canvas',{width:c.width,height:c.height-top})
 if(t.height<c.height*.4)return null
 t.getContext('2d').drawImage(c,0,-top)
 return t
}
const middle=list=>list.sort((a,b)=>a-b)[list.length>>1]
// 一个位置周围一小块的中间色，躲开痣、发丝和反光。x、y、r 是像素。
export function dab(c,x,y,r){
 x=Math.round(Math.max(0,Math.min(c.width-2*r-1,x-r)));y=Math.round(Math.max(0,Math.min(c.height-2*r-1,y-r)))
 const d=c.getContext('2d').getImageData(x,y,2*r+1,2*r+1).data
 return [0,1,2].map(k=>middle(Array.from({length:d.length/4},(_,i)=>d[i*4+k])))
}
// 镜头画面里没有看图模型指白色参照，自己找一块：平整、不过曝、比脸亮的，从最亮的试起。
// 拿脸来印证：按它校完，脸要落在常见肤色的冷暖里才算数。灯光发黄时真的白墙也发黄，校完脸色正常；灯光正常时米色的墙校完脸会发青，就不认。
function blank(t,f,face){
 const w=64,h=Math.max(8,Math.round(w*t.height/t.width)),s=make('canvas',{width:w,height:h}),g=s.getContext('2d',{willReadFrequently:true})
 g.imageSmoothingQuality='high';g.drawImage(t,0,0,w,h)
 const d=g.getImageData(0,0,w,h).data,at=(x,y)=>[...d.subarray(4*(y*w+x),4*(y*w+x)+3)],light=c=>.3*c[0]+.6*c[1]+.1*c[2],list=[]
 for(let y=1;y<h-1;y++)for(let x=1;x<w-1;x++){
  const c=at(x,y)
  if(Math.min(...c)<90||Math.max(...c)>252||Math.max(...c)-Math.min(...c)>69||light(c)<light(face)*1.05)continue
  if(Math.hypot((x/w-f.x)/f.s,(y/h-f.y)*h/w/f.s)<.9||[at(x-1,y),at(x+1,y),at(x,y-1),at(x,y+1)].some(n=>n.some((v,k)=>Math.abs(v-c[k])>7)))continue
  list.push(c)
 }
 return list.sort((p,q)=>light(q)-light(p)).find(c=>{
  const [,a,b]=lab(...face.map((v,k)=>Math.min(255,Math.round(v*238/c[k])))),hue=Math.atan2(b,a)*180/Math.PI
  return hue>44&&hue<68
 })||null
}
// 脸颊、额头、头发按脸框的固定位置取；white 是看图模型指的白色参照（千分比），填 'find' 就自己找；hair 说照片里有没有露出头发。
export async function skin(c,{white,hair}){
 const f=await find(c).catch(()=>null)
 if(!f)return null
 const t=turned(c,f.deg,1536),s=f.s*t.width,at=(dx,dy,r=.045)=>dab(t,f.x*t.width+dx*s,f.y*t.height+dy*s,Math.max(2,Math.round(r*s)))
 const dark=(a,b)=>a[0]+a[1]+a[2]-b[0]-b[1]-b[2],cheeks=[at(-.2,.14),at(.2,.14)],forehead=at(0,-.3)
 return {
  cheeks,forehead,
  hair:hair?[at(-.22,-.62),at(0,-.66),at(.22,-.62)].sort(dark)[1]:null,
  white:white==='find'?blank(t,f,[...cheeks,forehead].sort(dark)[1]):white?dab(c,white[0]/1000*c.width,white[1]/1000*c.height,Math.max(3,Math.round(c.width*.009))):null,
 }
}
