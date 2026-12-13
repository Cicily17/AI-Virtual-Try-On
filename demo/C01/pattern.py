"""C01 M, millimetres. Flat drop shoulder test, no trims or seam allowance."""
from math import pi,cos,sin,dist
from pathlib import Path
root=Path(__file__).parent
def body(depth):
    neck=[(round(280+90*cos(i*pi/24),3),round(620-depth*sin(i*pi/24),3)) for i in range(25)]
    return [(0,0),(560,0),(560,400),(560,600),*neck,(0,600),(0,400)]
sleeve=[(100,0),(300,0),(400,480),(200,480),(0,480)]
pieces=[('FRONT',0,body(85)),('BACK',630,body(25)),('LEFT',1260,sleeve),('RIGHT',1730,sleeve)]
front,back=body(85),body(25)
assert dist(*front[2:4])+dist(*back[2:4])==dist(sleeve[2],sleeve[4])==400
assert dist(*front[3:5])==dist(*back[3:5])
assert dist(sleeve[1],sleeve[2])==dist(sleeve[0],sleeve[-1])
dxf=[]
def put(*items):
    dxf.extend(map(str,items))
put(0,'SECTION',2,'HEADER',9,'$ACADVER',1,'AC1009',0,'ENDSEC',0,'SECTION',2,'ENTITIES')
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="-60 -140 2250 900" font-family="Helvetica, sans-serif" fill="#3d342e">',
'<rect x="-60" y="-140" width="2250" height="900" fill="#faf8f4"/>',
'<text y="-55" font-size="44">C01   /   Oatmeal crewneck     ·     M     /     2D fit test</text>',
'<text x="2130" y="-55" text-anchor="end" font-size="28">mm    /    no seam allowance</text>']
for name,x,pts in pieces:
    put(0,'POLYLINE',8,1,66,1,10,0,20,0,30,0,70,1)
    for a,b in pts:
        put(0,'VERTEX',8,1,10,x+a,20,b,30,0)
    put(0,'SEQEND',8,1)
    path=' '.join(f'{x+a},{620-b}' for a,b in pts)
    svg.append(f'<polygon points="{path}" fill="#e4d5bf" stroke="#665543" stroke-width="3"/>')
    for a,b in pts:
        if b in (400,480):
            svg.append(f'<circle cx="{x+a}" cy="{620-b}" r="6" fill="#ab502b"/>')
    w=max(a for a,b in pts)
    h=max(b for a,b in pts)
    svg.append(f'<text x="{x+w/2}" y="365" text-anchor="middle" font-size="32">{name}</text><text x="{x+w/2}" y="682" text-anchor="middle" font-size="27">{w} × {h}</text>')
put(0,'ENDSEC',0,'EOF')
(root/'C01-M.dxf').write_text('\n'.join(dxf)+'\n')
(root/'C01-M.svg').write_text('\n'.join(svg+['</svg>']))
