from pathlib import Path
import subprocess as sp,json,sys,os,hashlib, tempfile,shutil
from xml.etree import ElementTree as ET
base=Path(__file__).resolve().parent
demo=base.parent
cad=demo/"C01"
os.chdir(base)
def run(*args):
    return sp.check_output(args,text=True).strip()
def py(file,*args):
    return run(sys.executable,'-B',file,*args)

def erp(p):
    if p.get("款版")!="C01-V1":raise ValueError("需重新确认工艺、图像及报价")
    script="payload="+repr(p)+"\n"+Path("erp.py").read_text()
    return json.loads(sp.check_output(["docker","exec","-i","-w","/home/frappe/frappe-bench/sites","erpnext-lab-erp-1","/home/frappe/frappe-bench/env/bin/python","-"],input=script,text=True).splitlines()[-1])

def build():
    spec=json.loads(Path('design.json').read_text())
    result=json.loads(py(demo/'check_mcp.py'))
    order=result['补货']
    assert order["询单"]==spec['rfq'] and result['内容']['款版']==order['款版']
    assert 'tools 115' in py(cad/'mcp_test.py','init')
    with tempfile.TemporaryDirectory() as td:
        for name in ('check.py','C01-620.dxf','C01-640.dxf'):
            shutil.copy(cad/name,td)
        print(py(Path(td)/'check.py'))
        dims=json.loads((Path(td)/'check.json').read_text())
    print(run("node",demo/'xmax/test.mjs'))
    media=['C01/C01-jimeng.png','C01/C01-model.png','xmax/C01-compare.mp4','xmax/result.webm']
    for f in media:
        run('ffprobe','-v','error','-show_streams',demo/f)
    revs={}
    for rev,length in spec['revisions'].items():
        stem=f"{spec['style']}-{length}"
        val=ET.parse(cad/(stem+'.val'))
        assert float(val.find(".//increment[@name='#BodyLength']").get("formula"))*10==length
        pieces=dims[stem+'.dxf']['pieces']
        for k,v in pieces.items():
            assert v['dimensions']==([spec['width'],length] if k in ['FRONT','BACK'] else [spec['top'],spec['sleeve']])
        version=spec['style']+'-'+rev
        ready=spec['media']==spec['bom']==rev and version==order["款版"]
        tech=dict(款版=version,尺码=spec['size'],衣长mm=length,半胸宽mm=spec["width"],袖长mm=spec["sleeve"],
                  袖顶宽mm=spec['top'],裁片=list(pieces),封样=False,生产许可=False,
                  即梦提示草稿=f"{spec['prompt']}，{spec['size']} 码，衣长 {length/10:g} cm，半胸宽 {spec['width']/10:g} cm，袖长 {spec['sleeve']/10:g} cm",
                  CAD参数={"#BodyLength":str(length//10)},可试算=ready)
        if ready:tech["ERP"]=erp(order)
        else:
            try:erp({**order,"款版":version})
            except ValueError:pass
            else:raise AssertionError("旧报价被复用")
        revs[rev]=tech
        Path(rev+'.json').write_text(json.dumps(tech,ensure_ascii=False,indent=2))
        media.extend(['C01/'+stem+ext for ext in ('.val','.dxf')])
    assert revs['V1']['可试算'] and not revs['V2']['可试算']
    assert erp(order)==revs['V1']['ERP']
    matrix=json.loads((demo/'cashmere.json').read_text())['inquiries'][spec['rfq']]
    assert sum(sum(x.values()) for x in matrix.values())==240
    assert order["新购kg"]=={"燕麦":15,"灰":5} and sum(order["需求kg"].values())==60
    out=dict(matrix=matrix,spec=spec,records=revs,tests=result,sha256={f:hashlib.sha256((demo/f).read_bytes()).hexdigest() for f in media})
    Path('run.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
    Path('index.html').write_text(Path('template.html').read_text().replace('/*RUN*/',json.dumps(out,ensure_ascii=False).replace('</','<\\/')))
    print(revs['V1']['ERP'],'重复运行一致，V2 拦截')
if __name__=='__main__':build()
