"""Blender -b --factory-startup -P sample.py. C01 proxy, 1 unit = 10 cm."""
import bpy as b, math as m, runpy
from pathlib import Path
from mathutils import Vector
base=Path(__file__).parent
spec=runpy.run_path(str(base/'pattern.py'))
b.ops.wm.read_factory_settings(use_empty=True)
s=b.context.scene
s.unit_settings.scale_length=.1
V,F,pins=[],[],[]
def vertex(x,y,z,pin=False):
    if pin:pins.append(len(V))
    V.append((x/100,y/100,z/100))
    return len(V)-1
def rowjoin(a,c,closed=False):
    for i in range(0 if closed else 1,len(a)):
        F.append((a[i-1],a[i],c[i],c[i-1]))
panels=[]
for side,pattern in [(-1,spec['front']),(1,spec['back'])]:
    depth=620-min(z for x,z in pattern[4:29])
    grid=[]
    for j in range(31):
        row=[]
        for i in range(41):
            u=(i-20)/20
            x=280*u
            neck=m.sqrt(max(0,1-(x/90)**2))
            if side==1 and ((abs(u)==1 and j<=20) or (j==30 and not neck)):
                row.append(panels[0][j][i]);continue
            if j<=20:
                X=208*m.sin(u*m.pi/2)+6*m.sin(u*10)*((20-j)/20)
                y=127*m.cos(u*m.pi/2)
                z=j*20
            else:
                t=(j-20)/10
                X=208*m.sin(u*m.pi/2)*(1-t)+x*t+28*m.sin(t*m.pi/2)*abs(u)**4*(-1 if u>0 else 1)
                y=127*m.cos(u*m.pi/2)*(1-t)+64*m.sin(t*m.pi)*abs(u)**2+neck*depth*.82*t
                z=400+t*(220-20*abs(u)**2-depth*.58*neck)-70*abs(u)**6*t
            row.append(vertex(X,side*y,z,j==30 and abs(x)<210))
        if j:rowjoin(grid[-1],row)
        grid.append(row)
    panels.append(grid)
for sign,col in [(-1,0),(1,-1)]:
    ring=[panels[0][j][col] for j in range(20,31)]+[panels[1][j][col] for j in range(29,20,-1)]
    for k in range(1,26):
        t=k/25
        r=(400-200*t)/(2*m.pi)
        new=[]
        for i in range(20):
            a=i*m.pi/10
            new.append(vertex(sign*(230+355*t-44*m.cos(a)*(1-t/2)),-r*m.sin(a),465-322*t-0.8*r*m.cos(a),k==25))
        rowjoin(ring,new,True)
        ring=new
mesh=b.data.meshes.new('C01');mesh.from_pydata(V,[],F);mesh.update()
o=b.data.objects.new('C01 | M | assembled',mesh);s.collection.objects.link(o)
b.context.view_layer.objects.active=o;o.select_set(True)
b.ops.object.mode_set(mode='EDIT');b.ops.mesh.select_all(action='SELECT');b.ops.mesh.normals_make_consistent(inside=False);b.ops.object.mode_set(mode='OBJECT')
b.ops.object.shade_smooth()
g=o.vertex_groups.new(name='shoulders and cuffs');g.add(pins,1,'REPLACE')
cloth=o.modifiers.new('Gravity test','CLOTH');cloth.settings.vertex_group_mass=g.name
cloth.settings.quality=6;cloth.settings.bending_stiffness=1.2
for f in range(1,17):
    s.frame_set(f); b.context.view_layer.update()
ev=o.evaluated_get(b.context.evaluated_depsgraph_get())
print('points, max displacement',len(V),max((v.co-Vector(V[v.index])).length for v in ev.data.vertices))
b.ops.object.modifier_apply(modifier=cloth.name)
o.modifiers.new('Finish','SUBSURF').levels=1
o.modifiers.new('Thickness','SOLIDIFY').thickness=.025
mat=b.data.materials.new('Oat');mat.diffuse_color=(.76,.58,.38,1);o.data.materials.append(mat)
mat.use_nodes=True
nodes=mat.node_tree.nodes
bs=nodes.get('Principled BSDF')
bs.inputs['Base Color'].default_value=(.69,.49,.31,1)
bs.inputs['Roughness'].default_value=.91
bs.inputs['Sheen Weight'].default_value=.35
noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=245
bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.38;bump.inputs['Distance'].default_value=.018
mat.node_tree.links.new(noise.outputs['Fac'],bump.inputs['Height'])
mat.node_tree.links.new(bump.outputs['Normal'],bs.inputs['Normal'])
b.context.preferences.filepaths.save_version=0
s.render.engine='CYCLES';s.cycles.samples=12;s.cycles.use_denoising=True
s.world=b.data.worlds.new('Studio');s.world.color=(.27,.26,.25)
def aim(obj):
    obj.rotation_euler=(Vector((0,0,3))-obj.location).to_track_quat('-Z','Y').to_euler()
for loc,power in [((-5,-6,10),1100),((4,3,7),850)]:
    b.ops.object.light_add(type='AREA',location=loc);l=b.context.object;l.data.energy=power;l.data.shape='DISK';l.data.size=5;aim(l)
b.ops.object.camera_add(location=(5,-22,8));s.camera=b.context.object;aim(s.camera)
s.camera.data.type='ORTHO';s.camera.data.ortho_scale=14
s.render.resolution_x=900;s.render.resolution_y=560;s.render.resolution_percentage=100
s.render.filepath=str(base/'C01-preview.png')
b.ops.wm.save_as_mainfile(filepath=str(base/'C01.blend'))
b.ops.render.render(write_still=True)
