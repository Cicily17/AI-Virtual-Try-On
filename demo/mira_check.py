"""Mira 工作区配置与经营问答验收。--test 会消耗一次当前模型额度。"""
import json,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
cli=Path.home()/".mirasim/bin/mirasim"
def call(*args):
    return json.loads(subprocess.check_output([cli,"ui-cli","--port","4970",*args],cwd=root,text=True))
scope=["--name","ordos-mock","--scope","workspace","--cwd",str(root)]
python=root/"demo/garment-cad-mcp/.venv/bin/python"
server=root/"demo/ordos_mcp.py"
if not python.is_file():sys.exit("缺少项目虚拟环境")
if not any(w["path"]==str(root) for w in call("workspaces")):
    call("workspace","add","--path",str(root),"--name","绒序 · 鄂尔多斯","--agent","codex")
matches=[s for s in call("mcp","list","--cwd",str(root))["servers"] if s["name"]=="ordos-mock"]
if not matches:
    call("mcp","add",*scope,"--command",str(python),"--arg",str(server))
elif len(matches)!=1 or matches[0]["scope"]!="workspace" or matches[0]["command"]!=str(python) or matches[0]["args"]!=[str(server)]:
    sys.exit("已有同名配置不匹配，请核对，未覆盖")
elif not matches[0]["enabled"]:
    sys.exit("该工具已被关闭，请先确认是否重新启用")
health=call("mcp","health",*scope)
print(health,flush=True)
if health["status"]!="ready" or "media_evidence" not in health["detail"]:sys.exit("工具未就绪")
if "--test" not in sys.argv:sys.exit()
question="我是羊绒厂的负责人。帮我分析一下最近适合推广什么产品，结合我们工厂现有的款式和生产能力，给我一份经营建议。另外有客户询价240件羊绒衫，要求12月26日交货，帮我判断能不能接，给出解决方案。"
r=call("prompt","--agent","codex","--cwd",str(root),"--text",question,"--timeout","150000")
if r["phase"]!="done":sys.exit(r["phase"])
calls=call("history","--session",r["sessionKey"],"--limit","1")["turns"][0]["toolCalls"]
names=[c["name"] for c in calls]
plans=[str(c["input"]).lower() for c in calls if c["name"]=="preview_capacity"]
# 真实样本优先：必须查媒体库和款版，再看调研记录或（缺样本时）模拟选题，二者至少其一。
passed=set(["media_evidence","pattern_status"])<=set(names) and bool(set(names)&{"content_history","content_study","discover_topics"}) and not (set(names)&{"web_search","shell"}) and all(any("rfq-01" in p and flag in p for p in plans) for flag in ["true","false"])
report=dict(question=question,session=r["sessionKey"],calls=names,plans=plans,route_pass=passed,answer=r["text"])
(root/"demo/mira-result.json").write_text(json.dumps(report,indent=2,ensure_ascii=False))
print(names,passed,r["text"][:220])
if not passed:sys.exit(1)
