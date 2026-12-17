// 上身图验真：量一量图上的羊绒画成了什么颜色，和商品图差多少，偏了就地校回来。都在浏览器里做，服务端只收数值和校好的图。
// 位置按脸的大小往下推，不让模型报坐标；判断合不合格、要不要重画在服务端（services/magic.py 的 proof）。
import {find,dab} from './face.js'

// ---------- 颜色换算 ----------
const LIN=Float32Array.from({length:256},(_,v)=>v<=10.31?v/3294.6:((v/255+.055)/1.055)**2.4)
const root=t=>t>.008856?Math.cbrt(t):7.787*t+16/116
export function lab(r,g,b){
 r=LIN[r];g=LIN[g];b=LIN[b]
 const x=root((.4124*r+.3576*g+.1805*b)/.95047),y=root(.2126*r+.7152*g+.0722*b),z=root((.0193*r+.1192*g+.9505*b)/1.08883)
 return [116*y-16,500*(x-y),200*(y-z)]
}
const cube=t=>t**3>.008856?t**3:(t-16/116)/7.787
const gamma=v=>Math.max(0,Math.min(255,Math.round(255*(v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055))))
export function rgb(L,a,b){
 const y=(L+16)/116,X=.95047*cube(y+a/500),Y=cube(y),Z=1.08883*cube(y-b/200)
 return [gamma(3.2406*X-1.5372*Y-.4986*Z),gamma(-.9689*X+1.8758*Y+.0415*Z),gamma(.0557*X-.204*Y+1.057*Z)]
}
const hex=c=>'#'+c.map(v=>v.toString(16).padStart(2,'0')).join('')
const read=h=>lab(...[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)))
// 明暗受褶皱影响大，比颜色时打三折。
const gap=(p,q)=>Math.hypot((p[0]-q[0])*.3,p[1]-q[1],p[2]-q[2])

// ---------- 主要颜色 ----------
// 一堆像素里有哪几种颜色、各占多少。起点从分布里取，不用随机数，同一张图每次结果一样。
export function tones(px,k=4){
 if(px.length<40)return []
 const line=[...px].sort((p,q)=>p[0]-q[0]);let at=Array.from({length:k},(_,i)=>line[Math.floor((i+.5)/k*line.length)].slice())
 let put=[]
 for(let round=0;round<12;round++){
  put=at.map(()=>[])
  for(const p of px){let best=0,d=1e9;at.forEach((c,i)=>{const x=gap(p,c)+Math.abs(p[0]-c[0])*.2;if(x<d){d=x;best=i}});put[best].push(p)}
  at=at.map((c,i)=>put[i].length?[0,1,2].map(j=>put[i].reduce((s,p)=>s+p[j],0)/put[i].length):c)
 }
 // 同一块料子的亮面和暗面会分成两堆，颜色相近的并回一堆。
 const out=at.map((c,i)=>({c,n:put[i].length,px:put[i]})).filter(x=>x.n).sort((p,q)=>q.n-p.n),kept=[]
 for(const x of out){
  const near=kept.find(y=>Math.hypot(x.c[1]-y.c[1],x.c[2]-y.c[2])<6&&Math.abs(x.c[0]-y.c[0])<16)
  if(near){near.px=near.px.concat(x.px);near.n+=x.n}else kept.push(x)
 }
 // 每堆取中间值，躲开高光和褶子里的深影。
 const mid=(list,j)=>{const v=list.map(p=>p[j]).sort((a,b)=>a-b);return v[v.length>>1]}
 return kept.map(x=>({lab:[0,1,2].map(j=>mid(x.px,j)),share:x.n/px.length})).sort((p,q)=>q.share-p.share)
}
function pixels(c,boxes,want=5000){
 const g=c.getContext('2d',{willReadFrequently:true}),out=[]
 const spots=boxes.map(([x0,y0,x1,y1])=>[Math.max(0,x0|0),Math.max(0,y0|0),Math.min(c.width,x1|0),Math.min(c.height,y1|0)]).filter(([x0,y0,x1,y1])=>x1-x0>3&&y1-y0>3)
 const area=spots.reduce((s,[x0,y0,x1,y1])=>s+(x1-x0)*(y1-y0),0),skip=Math.max(1,Math.round(Math.sqrt(area/want)))
 for(const [x0,y0,x1,y1] of spots){
  const w=x1-x0,h=y1-y0,d=g.getImageData(x0,y0,w,h).data
  for(let y=0;y<h;y+=skip)for(let x=0;x<w;x+=skip){const i=4*(y*w+x);out.push(lab(d[i],d[i+1],d[i+2]))}
 }
 return out
}
// 商品图：看中间一块，去掉近白的底，占得最多的那种颜色就是这件的颜色。
export function shade(c){
 const w=c.width,h=c.height,px=pixels(c,[[w*.3,h*.35,w*.65,h*.7]]).filter(p=>!(p[0]>90&&Math.hypot(p[1],p[2])<4))
 const t=tones(px)[0]
 return t?hex(rgb(...t.lab)):null
}

// ---------- 上身图 ----------
// 每类衣服该在哪儿，按脸宽算：[左, 上, 右, 下]，原点在脸中心。大衣看两侧衣身和袖子，围巾看脖子那一圈，羊绒衫看胸前；外面有大衣时只看敞开的那一条，围着围巾时看两边。
const PLACE={
 羊绒外套:()=>[[-1.4,1.6,-.8,3],[.8,1.6,1.4,3]],
 羊绒衫:(coat,scarf)=>coat?[[-.32,1.15,.32,2.4]]:scarf?[[-1.3,1.6,-.7,2.9],[.7,1.6,1.3,2.9]]:[[-.75,1.25,.75,2.8]],
 羊绒围巾:()=>[[-.5,.66,.5,1.02]],
}
// 头歪着时脸是转正了才找到的，中心要转回原图的位置；身子不跟着头歪，框不转。
async function face(c){
 const f=await find(c).catch(()=>null)
 if(!f)return null
 const t=-f.deg*Math.PI/180,x=(f.x-.5)*c.width,y=(f.y-.5)*c.height
 return {s:f.s,x:.5+(x*Math.cos(t)-y*Math.sin(t))/c.width,y:.5+(x*Math.sin(t)+y*Math.cos(t))/c.height}
}
const boxes=(f,c,kind,...along)=>{const s=f.s*c.width,x=f.x*c.width,y=f.y*c.height;return PLACE[kind](...along).map(b=>[x+b[0]*s,y+b[1]*s,x+b[2]*s,y+b[3]*s])}
// 哪种颜色是哪件：每件在自己该在的地方有几种候选，合起来挑最说得通的一组。占得多的、像商品的优先；
// 几件不能认成同一种颜色，除非商品本来就差不多。画错颜色的也要认出来，所以像不像商品最多只扣 20 分。
// 一个像素归哪件：这时明暗要多算一些，不然奶白毛衣的影子和驼色围巾分不开。
const vie=(p,q)=>Math.hypot((p[0]-q[0])*.7,p[1]-q[1],p[2]-q[2])
const alike=(p,q)=>Math.hypot(p[1]-q[1],p[2]-q[2])<8&&Math.abs(p[0]-q[0])<18
function settle(lists,aim){
 let best=null
 const walk=(i,got,cost)=>{
  if(best&&cost>=best.cost)return
  if(i===lists.length){best={got,cost};return}
  if(!lists[i])return walk(i+1,[...got,null],cost)
  for(const t of lists[i])if(!got.some((o,j)=>o&&alike(o,t.lab)&&!alike(aim[i],aim[j])))walk(i+1,[...got,t.lab],cost+Math.min(20,gap(t.lab,aim[i]))+30*(1-t.share))
  walk(i+1,[...got,null],cost+42)
 }
 walk(0,[],0)
 return best.got
}
// 背景：从画面左右两边和顶上往里走，冷暖和墙一样的才算。奶白毛衣的亮处和墙一样亮，差别只在冷暖上。
function outside(cell,w,r,wall){
 const back=new Uint8Array(w*r),line=[]
 const add=j=>{const p=cell[j];if(!back[j]&&wall.some(v=>Math.abs(p[0]-v[0])<12&&Math.hypot(p[1]-v[1],p[2]-v[2])<2.2)){back[j]=1;line.push(j)}}
 for(let y=0;y<r;y++){add(y*w);add(y*w+w-1)}
 while(line.length){const k=line.pop(),x=k%w;if(x)add(k-1);if(x<w-1)add(k+1);if(k>=w)add(k-w);if(k+w<back.length)add(k+w)}
 return back
}
// 每格和周围八格抹匀，粗花和噪点不误事。
const even=(cell,w,r)=>cell.map((_,j)=>{const x=j%w,y=j/w|0,t=[0,0,0];let n=0;for(let v=-1;v<2;v++)for(let u=-1;u<2;u++)if(x+u>=0&&x+u<w&&y+v>=0&&y+v<r){const p=cell[j+v*w+u];t[0]+=p[0];t[1]+=p[1];t[2]+=p[2];n++}return t.map(v=>v/n)})
// 几件同时往外铺：总从颜色变化最小的地方走，走到两件交界那道坎就碰头，坎太高的不跨。奶白毛衣背光的一半和驼色围巾颜色很近，光比颜色会归错，坎不会。
// from 是每件的起点，can(格, 哪件) 说这格能不能是那件。返回每格归哪件，-1 是都不归。
function spread(cell,w,r,from,can){
 const whose=new Int8Array(w*r).fill(-1),wait=Array.from({length:8},()=>[])
 from.forEach((list,i)=>{for(const j of list)wait[0].push([j,i])})
 for(let level=0;level<wait.length;level++)for(let n=0;n<wait[level].length;n++){
  const [j,i]=wait[level][n];if(whose[j]>=0)continue
  whose[j]=i
  const x=j%w,p=cell[j]
  for(const k of [x?j-1:-1,x<w-1?j+1:-1,j-w,j+w])if(k>=0&&k<whose.length&&whose[k]<0&&can(k,i)){const q=cell[k],s=Math.max(level,Math.hypot(p[0]-q[0],p[1]-q[1],p[2]-q[2])*2|0);if(s<wait.length)wait[s].push([k,i])}
 }
 return whose
}
// 认出来的范围有没有从料子中间切过去：边界两侧本该差很多，差不多说明切在同一块料子上，校完会留补丁。返回这种边界占几成。
function torn(cell,on,w,r){
 let all=0,bad=0
 for(let y=3;y<r-3;y++)for(let x=3;x<w-3;x++){
  const k=y*w+x;if(!on[k])continue
  for(const d of [3,-3,3*w,-3*w])if(!on[k+d/3]&&!on[k+d]){all++;const p=cell[k],q=cell[k+d];if(Math.hypot(p[0]-q[0],p[1]-q[1],p[2]-q[2])<4)bad++}
 }
 return all?bad/all:0
}
// 认出每件羊绒在图上的范围和颜色。goods 是 [{key, kind, tint}]，tint 是商品图上量到的；没量到的不比。
// 先定每件是哪种颜色，再顺着同色、相连的像素铺开，整件取中间值：只看脖子那一圈会把下巴的影子算进去。
// 被挡住、露得太少的 seen 是 null。
export async function worn(c,goods){
 const f=await face(c),seen={},parts=[]
 if(!f)return {face:null,seen,parts}
 const coat=goods.some(g=>g.kind==='羊绒外套'),scarf=goods.some(g=>g.kind==='羊绒围巾'),aim=goods.map(g=>g.tint&&read(g.tint)),spot=(x,y,r)=>lab(...dab(c,x*c.width,y*c.height,r))
 // 背景看图的两边，皮肤看脸颊：它们更像谁就归谁，不算衣服。
 const wall=[[.03,.2],[.97,.2],[.03,.45],[.97,.45]].map(([x,y])=>spot(x,y,6)),cheek=[-.2,.2].map(d=>spot(f.x+d*f.s,f.y+.14*f.s*c.width/c.height,Math.max(2,Math.round(.04*f.s*c.width))))
 const far=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1],p[2]-q[2])
 // 缩成小格子认范围，省时间；从下巴往下看。
 const W=c.width,top=Math.max(0,Math.round(f.y*c.height+.25*f.s*W)),h=c.height-top,q=Math.max(1,Math.round(W/432)),w=Math.ceil(W/q),r=Math.ceil(h/q)
 const d=c.getContext('2d',{willReadFrequently:true}).getImageData(0,top,W,h).data,cell=even(Array.from({length:w*r},(_,i)=>{const k=4*(Math.min(h-1,(i/w|0)*q)*W+Math.min(W-1,i%w*q));return lab(d[k],d[k+1],d[k+2])}),w,r)
 const back=outside(cell,w,r,wall)
 // 顾客的脸一个像素都不动：脸这一圈整个划开；脖子上、袖口往下的手那里，冷暖更像脸颊的也算皮肤。
 const hue=(p,q)=>Math.hypot(p[1]-q[1],p[2]-q[2])
 const bare=(j,a)=>{const x=((j%w)*q/W-f.x)/f.s,y=((j/w|0)*q+top-f.y*c.height)/(f.s*W);return (x/.55)**2+(y/.58)**2<1||(Math.abs(x)<.45&&y<1.1||Math.abs(x)>.7&&y>3.9)&&cheek.some(v=>hue(cell[j],v)<hue(cell[j],a)*(y>3?1.3:1))}
 const seeds=settle(goods.map((g,i)=>aim[i]&&PLACE[g.kind]&&tones(pixels(c,boxes(f,c,g.kind,coat,scarf)).filter(p=>!wall.some(v=>far(p,v)<4))).filter(t=>t.share>=.2&&!cheek.some(v=>far(t.lab,v)<8))),aim)
 // 裤子不是店里的货，颜色又常和深色外套差不多：看画面最下面一条是什么颜色，和哪件都不像就让它也占一份，免得跟着被校。
 const low=tones(pixels(c,[[(f.x-.6*f.s)*W,c.height*.955,(f.x+.6*f.s)*W,c.height*.995]]))[0]?.lab,rest=low&&!wall.some(v=>far(low,v)<9)&&!seeds.some(a=>a&&vie(low,a)<5)
 if(rest)seeds.push(low)
 const can=(j,i)=>{const p=cell[j],a=seeds[i],n=gap(p,a);return !back[j]&&n<Math.max(13,.7*Math.hypot(a[1],a[2]))&&!bare(j,a)&&!seeds.some((o,k)=>k!==i&&o&&vie(p,o)<vie(p,a)*(k<goods.length?.3:.6))}
 const whose=spread(cell,w,r,seeds.map((a,i)=>{
  const out=[],at=i<goods.length?boxes(f,c,goods[i].kind,coat,scarf):[[0,c.height*.95,W,c.height]]
  if(a)for(const [x0,y0,x1,y1] of at)for(let y=Math.max(0,(y0-top)/q|0);y<Math.min(r,(y1-top)/q);y++)for(let x=Math.max(0,x0/q|0);x<Math.min(w,x1/q);x++){const j=y*w+x;if(can(j,i)&&!seeds.some((o,k)=>k!==i&&o&&vie(cell[j],o)<vie(cell[j],a)))out.push(j)}
  return out
 }),can)
 goods.forEach((g,i)=>{
  if(!aim[i]||!PLACE[g.kind])return
  seen[g.key]=null
  const a=seeds[i]
  if(!a)return
  const on=Uint8Array.from(whose,v=>v===i),got=cell.filter((_,j)=>on[j])
  if(got.length<w*r*.008)return
  // 褶子深处颜色发灰，会漏成一个个洞：四周大半都是这件的，就补进来，免得校完留下补丁。
  for(let round=0;round<8;round++){
   const more=[]
   for(let y=2;y<r-2;y++)for(let x=2;x<w-2;x++){const k=y*w+x;if(on[k]||back[k]||whose[k]>=0||bare(k,a))continue;let n=0;for(let v=-2;v<3;v++)for(let u=-2;u<3;u++)n+=on[k+v*w+u];if(n>13)more.push(k)}
   if(!more.length)break
   for(const k of more){on[k]=1;whose[k]=i}
  }
  const mid=j=>{const v=got.map(p=>p[j]).sort((a,b)=>a-b);return v[v.length>>1]}
  const at=[mid(0),mid(1),mid(2)]
  seen[g.key]=hex(rgb(...at));parts.push({key:g.key,on,at,aim:aim[i],torn:torn(cell,on,w,r)})
 })
 return {face:f,seen,parts,top,q,w,r}
}

// ---------- 校色 ----------
// 把画偏的那件挪回商品的颜色：整件平移同样的量，绒面、褶皱和明暗层次都留着，别的地方不动。
// 明暗随光线变，差 5 以内算正常，只补超出的部分；冷暖和鲜灰全补。画得太艳的，深浅差别跟着一起收，不然流苏的浅处会校成反色。keys 是要校的那几件。
const SLACK=5
export function tune(c,m,keys){
 const W=c.width,h=c.height-m.top,{q,w,r}=m,g=c.getContext('2d',{willReadFrequently:true}),img=g.getImageData(0,m.top,W,h),d=img.data
 const todo=m.parts.filter(p=>keys.includes(p.key)).map(p=>{
  const l=p.aim[0]-p.at[0]
  // 边上糊一圈，过渡不露痕。
  const soft=new Float32Array(w*r)
  for(let y=0;y<r;y++)for(let x=0;x<w;x++){let n=0,t=0;for(let v=-1;v<2;v++)for(let u=-1;u<2;u++){const X=x+u,Y=y+v;if(X>=0&&Y>=0&&X<w&&Y<r){n++;t+=p.on[Y*w+X]}}soft[y*w+x]=t/n}
  return {soft,move:[Math.sign(l)*Math.max(0,Math.abs(l)-SLACK),p.aim[1]-p.at[1],p.aim[2]-p.at[2]],at:p.at,thin:Math.min(1,(Math.hypot(p.aim[1],p.aim[2])+4)/(Math.hypot(p.at[1],p.at[2])+4))-1,dark:Math.max(8,p.at[0]*.6)}
 })
 const at=(k,x,y)=>{const u=Math.min(w-1.001,x/q),v=Math.min(r-1.001,y/q),i=u|0,j=v|0,a=u-i,b=v-j,n=j*w+i;return (k[n]*(1-a)+k[n+1]*a)*(1-b)+(k[n+w]*(1-a)+k[n+w+1]*a)*b}
 for(let y=0;y<h;y++)for(let x=0;x<W;x++){
  let p=null;const i=4*(y*W+x)
  for(const t of todo){
   const k=at(t.soft,x,y);if(k<.02)continue
   p||=lab(d[i],d[i+1],d[i+2])
   // 很深的影子少提亮，免得发灰。
   p=[p[0]+t.move[0]*k*Math.min(1,p[0]/t.dark),p[1]+(t.move[1]+(p[1]-t.at[1])*t.thin)*k,p[2]+(t.move[2]+(p[2]-t.at[2])*t.thin)*k]
  }
  if(p){const v=rgb(...p);d[i]=v[0];d[i+1]=v[1];d[i+2]=v[2]}
 }
 g.putImageData(img,0,m.top)
 return c
}
