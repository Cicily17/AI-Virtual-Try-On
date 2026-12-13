"""Run with demo/garment-cad-mcp/.venv/bin/python. All dimensions in mm."""
from pathlib import Path
import asyncio,json,sys,os
from mcp import StdioServerParameters,ClientSession
from mcp.client.stdio import stdio_client

here=Path(__file__).resolve().parent
repo=here.parent/'garment-cad-mcp'
project=here/'C01-CAD'
path=str(project)
async def run():
    spec=StdioServerParameters(command=str(repo/'.venv/bin/valentina-mcp'),cwd=repo,
        env={**os.environ,'GARMENTCAD_VALENTINA_COMMAND':str(repo/'scripts/valentina-command-host.sh'),'GARMENTCAD_MCP_TOOL_MODE':'eager','QT_QPA_PLATFORM':'offscreen'})
    async with stdio_client(spec) as streams, ClientSession(*streams) as client:
        await client.initialize()
        tools={t.name:t.inputSchema for t in (await client.list_tools()).tools}
        assert {'project_create','changeset_commit','pattern_check','command_preview'} <= tools.keys()
        print('tools',len(tools),flush=True)
        async def call(tool,**kw):
            r=await client.call_tool(tool,kw)
            if r.isError: raise RuntimeError(r.content[0].text[:1200])
            return r.structuredContent or json.loads(r.content[0].text)
        if not project.exists(): await call('project_create',path=path,name='C01 Oatmeal M')
        status=await call('project_status',path=path)
        print('status',str(status)[:350],flush=True)
        if 'init' in sys.argv: return
        await execute(call)

async def execute(call):
    import math,shutil
    from garmentcad.project import Project
    from garmentcad.models import Operation, OperationDomain
    from garmentcad.recipes import _increment,qualification_snapshot
    os.environ['GARMENTCAD_VALENTINA_COMMAND']=str(repo/'scripts/valentina-command-host.sh')
    os.environ['QT_QPA_PLATFORM']='offscreen'
    def batch(label,ops):
        p=Project.open(path)
        preview=p.preview(operations=ops,message=label)
        if not preview.ok: raise RuntimeError(str(preview.summary.issues)[:700])
        p.commit(preview.token)
        print(label,flush=True)
    def panel(label,x0,depth):
        ops=[]
        def op(action,**args):
            ops.append(Operation(domain=OperationDomain.PATTERN,action='pattern.'+action,arguments=args))
        def point(key,start,angle,length):
            alias=label+'.'+key
            op('end_line',alias=alias,base_point={'alias':start},angle_deg=angle,formula_length=str(length))
            return alias
        origin=point('O','A',0,x0)
        def xy(key,x,y):
            xbase=point(key+'X',origin,0,x) if x else origin
            return point(key,xbase,270,y) if y else xbase
        if depth:
            outline=[xy('L',0,2)]
            for i in range(13):
                a=i*math.pi/12
                outline.append(xy('N'+str(i),round(28-9*math.cos(a),5),round(depth*math.sin(a),5)))
            outline += [xy('R',56,2),xy('RA',56,22),xy('RH',56,'#BodyLength'),xy('LH',0,'#BodyLength'),xy('LA',0,22)]
        else:
            outline=[origin,xy('R',40,0),xy('RH',30,48),xy('LH',10,48)]
        op('piece',alias=label,name=label,short_name=label,seam_allowance=False,
           nodes=[{'object':{'alias':a},'type':'point'} for a in outline])
        return ops
    rev=lambda: Project.open(path).current_revision
    if rev()==0: batch('Body length',[_increment('#BodyLength','62','C01 body length cm')])
    for j,(label,x,d) in enumerate([('Front',1,8.5),('Back',65,2.5),('LeftSleeve',130,0),('RightSleeve',180,0)],1):
        if rev()==j:batch(label,panel(label,x,d))
    async def edit(action,**args):
        r=await call('command_preview',project_path=path,action=action,arguments=args)
        if not r.get('preview_token'):raise RuntimeError(str(r)[:800])
        result=await call('changeset_commit',path=path,preview_token=r['preview_token'])
        if not result.get('ok',True):raise RuntimeError(str(result)[:800])
    for length in (620,640):
        if length==620 and rev()>6:continue
        if length==640 and rev()==6:
            await edit('measurement.increment_set',name='#BodyLength',formula='64',description='C01 revision 2')
        snap=qualification_snapshot(path)
        sizes={}
        for p in snap['pieces']:
            w,h=[round(max(k)-min(k),2) for k in ([n[c] for n in p['contour']] for c in ['x_mm','y_mm'])]
            sizes[p['alias']]=[w,h]
        print(length,sizes,flush=True)
        assert len(sizes)==4 and sizes['Front']==sizes['Back']==[560,length] and sizes['LeftSleeve']==sizes['RightSleeve']==[400,480]
        stem='C01-'+str(length)
        shutil.copyfile(project/'pattern/main.val',here/(stem+'.val'))
        (here/(stem+'.json')).write_text(json.dumps(sizes,indent=2))
        if rev()==(5 if length==620 else 7):
            await edit('export.pattern',format='dxf_aama',output_path='artifacts/exports/'+stem+'.dxf',details_only=True)
        print('Revision',rev(),flush=True)
if __name__=='__main__': asyncio.run(run())
