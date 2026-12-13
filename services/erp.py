import json, os, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = "/home/frappe/frappe-bench"
SITE = "c01-ordos-7b29.lab.localhost"
# 换款只改这一份：款号、版次、颜色、尺码、报价模板、基准日。
CFG = json.loads((ROOT / "services/scenario.json").read_text())
QA = "【回归测试】"


def asof():
    """固定基准日用于复测；返回 None 时由 ERP 站点按当天计算。"""
    value = os.getenv("ORDOS_ASOF") or CFG["asof"]
    return None if value == "today" else value


def skus():
    version = CFG["revision"].rsplit("-", 1)[1]
    return [
        CFG["sku"].format(style=CFG["style"], color=c, size=s, version=version)
        for c in CFG["colors"]
        for s in CFG["sizes"]
    ]


def matrix(counts):
    """把 颜色×尺码 的件数列表或 {颜色:{尺码:件数}} 换成 {成品料号: 件数}。已是料号的原样返回。"""
    if isinstance(counts, dict) and not all(isinstance(v, dict) for v in counts.values()):
        return dict(counts)
    if isinstance(counts, dict):
        counts = [
            int(counts.get(c, {}).get(s, 0)) for c in CFG["colors"] for s in CFG["sizes"]
        ]
    codes = skus()
    if len(counts) != len(codes):
        raise ValueError("数量矩阵与当前款式的颜色、尺码不符")
    return dict(zip(codes, counts))


def plan(counts=None, early=(), need_by=None, revision=None):
    """按当前款式配置试算。counts 为空时用报价模板原数量。"""
    return call(
        "capacity",
        revision=revision or CFG["revision"],
        quotation=CFG["quotation"],
        early=list(early),
        request=matrix(counts) if counts else None,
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
        if action in ("lead", "chase", "change") or (
            action == "expert" and brief is not None and not brief.startswith(QA)
        ):
            raise ValueError("隔离数据目录只能向 ERP 写带" + QA + "标记的审核单")
    source = f"""import frappe,json
frappe.init({SITE!r})
frappe.connect()
try:
    frappe.set_user({(role+"@ordos.example")!r})
    from cashmere_hub.bridge import execute
    result=execute({action!r},**{params!r})
    if {action in ("chase","change","board")!r}:frappe.db.commit()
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
