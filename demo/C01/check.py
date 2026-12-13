"""Read both exported AAMA files independently. Coordinates in mm by project convention."""
from pathlib import Path
import ezdxf,json,math,shutil
here=Path(__file__).resolve().parent
report={}
for length in [620,640]:
    name=f'C01-{length}.dxf'
    sources=list((here/'C01-CAD').rglob(name))
    if len(sources)==1:shutil.copyfile(sources[0],here/name)
    doc=ezdxf.readfile(here/name)
    assert len(doc.modelspace().query('INSERT'))==4
    panels={b.name:list(p.points()) for b in doc.blocks for p in b.query('POLYLINE')}
    assert set(panels)=={'FRONT','BACK','LEFTSLEEVE','RIGHTSLEEVE'}
    measurements={}
    def check(v,target):
        assert abs(v-target)<0.05,(v,target)
        return round(v,3)
    for key,pts in panels.items():
        check(math.dist(pts[0],pts[-1]),0)
        body=key in ('FRONT','BACK')
        dims=[check(max(xs)-min(xs),target) for xs,target in zip(zip(*pts),[560,length] if body else [400,480])]
        edges=[math.dist(a,b) for a,b in zip(pts,pts[1:])]
        if body:
            side=[check(edges[i],length-220) for i in (-2,-4)]
            arm=[check(edges[i],200) for i in (-1,-5)]
            measurements[key]=dict(dimensions=dims,side=side,arm=arm)
        else:
            measurements[key]=dict(dimensions=dims,sleeve_top=check(edges[0],400),cuff=check(edges[2],200))
    report[name]=dict(units_header=doc.units,assumed='mm',pieces=measurements)
(here/'check.json').write_text(json.dumps(report,indent=2))
print('Two revisions, eight closed outlines, side seams, armscyes, sleeve tops and cuffs passed.')
