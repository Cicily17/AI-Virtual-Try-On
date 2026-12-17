import datetime, json, os, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = "/home/frappe/frappe-bench"
SITE = "c01-ordos-7b29.lab.localhost"
# 换款只改这一份：styles 里每款的款号、版次、图、颜色、尺码、用纱、单价，以及基准日和成本假设。
# 改完跑 python3 scenarios/cashmere_factory/run.py --styles 把新款建进 ERP。
CFG = json.loads((ROOT / "services/scenario.json").read_text())
STYLES = CFG["styles"]
# 第一款是主款：没指明款号的旧询单、AI 工具和内容制作都按它算。
CFG.update(
    {
        k: STYLES[0][k]
        for k in ("style", "style_name", "revision", "colors", "pictured", "sizes", "quotation")
    }
)
QA = "【回归测试】"


def asof():
    """固定基准日用于复测；返回 None 时由 ERP 站点按当天计算。"""
    value = os.getenv("ORDOS_ASOF") or CFG["asof"]
    return None if value == "today" else value


def clock():
    """样厂所在时区的真实日期，不跟本机时区走。"""
    zone = datetime.timezone(datetime.timedelta(hours=8))
    return datetime.datetime.now(zone).date().isoformat()


def need_by():
    """模拟订单的要货日。配置写 +15 表示基准日后第 15 天，演示数据不会过期。"""
    value = str(CFG["need_by"])
    if not value.startswith("+"):
        return value
    base = datetime.date.fromisoformat(asof() or clock())
    return (base + datetime.timedelta(days=int(value))).isoformat()


def style(code=None):
    """按款号取款式配置，不给就是主款。"""
    for s in STYLES:
        if not code or s["style"] == code:
            return s
    raise ValueError("没有这个款")


def skus(code=None):
    s = style(code)
    version = s["revision"].rsplit("-", 1)[1]
    return [
        CFG["sku"].format(style=s["style"], color=c, size=z, version=version)
        for c in s["colors"]
        for z in s["sizes"]
    ]


def matrix(counts, code=None):
    """把 颜色×尺码 的件数列表或 {颜色:{尺码:件数}} 换成 {成品料号: 件数}。已是料号的原样返回。"""
    if isinstance(counts, dict) and not all(isinstance(v, dict) for v in counts.values()):
        return dict(counts)
    s = style(code)
    if isinstance(counts, dict):
        counts = [
            int(counts.get(c, {}).get(z, 0)) for c in s["colors"] for z in s["sizes"]
        ]
    codes = skus(code)
    if len(counts) != len(codes):
        raise ValueError("数量矩阵与当前款式的颜色、尺码不符")
    return dict(zip(codes, counts))


def plan(counts=None, early=(), need_by=None, revision=None, code=None):
    """按款式配置试算。counts 为空时用报价模板原数量。"""
    s = style(code)
    return call(
        "capacity",
        revision=revision or s["revision"],
        quotation=s["quotation"],
        early=list(early),
        request=matrix(counts, code) if counts else None,
        today=asof(),
        need_by=need_by,
    )


def call(action, role=None, **params):
    role = role or ("buyer" if action in ("chase", "board", "change") else "planner")
    if role not in {"buyer", "planner", "sales", "review", "designer"}:
        raise ValueError("未知岗位")
    # 隔离数据目录（测试）不向正式 ERP 写未标记的单据，也不发起消耗额度的跟催。
    # ORDOS_ERP_WRITE=1 可显式放开。
    if os.getenv("ORDOS_DATA") and os.getenv("ORDOS_ERP_WRITE") != "1":
        req = params.get("request")
        brief = req.get("brief") if isinstance(req, dict) else None
        if action in ("lead", "order", "chase", "change", "cad_preview") or (
            action == "expert" and brief is not None and not brief.startswith(QA)
        ):
            raise ValueError("隔离数据目录只能向 ERP 写带" + QA + "标记的审核单")
    source = f"""import frappe,json
frappe.init({SITE!r})
frappe.connect()
try:
    frappe.set_user({(role+"@ordos.example")!r})
    from cashmere_hub.bridge import execute
    if {action!r}=="ops_tickets":
        rows=execute("tickets")
        # 原始送审内容只供本机核对版本，不能下发到管理端接口。
        result=[]
        for r in rows:
            if r["test"] and not {bool(params.get("include_test") and os.getenv("ORDOS_DATA"))!r}:continue
            doc=frappe.get_doc("Ordos Review",r["ticket"])
            if not doc.has_permission("read"):continue
            lines=(doc.brief or "").splitlines()
            result.append(dict(r,submitted=lines[0][:120] if lines else "",opinion=doc.opinion or "",
                brief=doc.brief or "",by=doc.modified_by,created=str(doc.creation)[:16]))
    elif {action!r}=="ops_purchase":
        import importlib.util
        if frappe.session.user!="buyer@ordos.example": frappe.throw("仅采购岗")
        live=importlib.util.find_spec("frappe.flow") is not None
        rows=frappe.get_all("AI Task",filters=dict(owner=frappe.session.user),
            fields=["name","title","status","answer","tool_errors","modified"],order_by="creation desc",limit=30)
        result=dict(live=live,rows=[dict(task=x.name,title=x.title,status=x.status,report=x.answer or "",
            tool_errors=x.tool_errors,modified=str(x.modified)[:16]) for x in rows])
    elif {action!r}=="expert":
        params={params!r}
        request=params["request"]
        if frappe.db.exists("Ordos Review",request["ticket"]):
            doc=frappe.get_doc("Ordos Review",request["ticket"])
            doc.check_permission("read")
            if "brief" in request and (doc.revision != params["revision"] or doc.stage != request["stage"] or
                    (doc.brief or "").splitlines()[-1:] != request["brief"].splitlines()[-1:]):
                frappe.throw("审核编号与 ERP 已存版本冲突，请核对原稿")
        elif "brief" not in request:
            frappe.throw("ERP 中没有此审核单，请核对审核编号")
        result=execute("expert",**params)
    else:
        result=execute({action!r},**{params!r})
    if {action in ("chase","change","board","order")!r}:frappe.db.commit()
    print("REPLY="+json.dumps(result,default=str,ensure_ascii=False))
finally:
    frappe.db.rollback()
    frappe.destroy()
"""
    r = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            "-w",
            BENCH + "/sites",
            "erpnext-lab-erp-1",
            BENCH + "/env/bin/python",
            "-",
        ],
        input=source,
        text=True,
        capture_output=True,
        timeout=55,
    )
    if r.returncode:
        raise RuntimeError(r.stderr.strip().splitlines()[-1][:360])
    return json.loads(r.stdout.split("REPLY=")[-1])
