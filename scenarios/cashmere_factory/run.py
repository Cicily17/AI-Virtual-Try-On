"""运行固定比赛站，写入模拟数据；测试单据在数据库事务中回滚。

  run.py            把演示日期拨到 12 月 12 日基线，跑验收，再拨回当天
  run.py --seed     灌样厂起点数据后验收
  run.py --styles   按 services/scenario.json 建款、更新工位费率和清单成本
  run.py --roll [YYYY-MM-DD]   把在途采购、报价模板、采购申请的日期拨到这一天（缺省为站点当天）
"""
from pathlib import Path
import json
import os
import subprocess
import sys

here = Path(__file__).resolve().parent
root = here.parents[1]
site = "c01-ordos-7b29.lab.localhost"
bench = "/home/frappe/frappe-bench"
spec = json.loads((root / "demo/studio/design.json").read_text())
cfg = json.loads((root / "services/scenario.json").read_text())
BASELINE = "2026-12-12"
# 演示数据里只有这三张单带日期：在途纱后天到，报价十四天有效，采购申请五天后要货。
ROLL = """
day = frappe.utils.getdate(DAY or frappe.utils.today())
add = frappe.utils.add_days
po, q, mr = "PO-26-00001", "QUO-26-00001", "MR-26-00001"
frappe.db.set_value("Purchase Order", po, {"transaction_date": add(day, -1), "schedule_date": add(day, 2)}, update_modified=False)
frappe.db.sql("update `tabPurchase Order Item` set schedule_date=%s where parent=%s", (add(day, 2), po))
frappe.db.set_value("Quotation", q, {"transaction_date": day, "valid_till": add(day, 14)}, update_modified=False)
frappe.db.set_value("Material Request", mr, {"transaction_date": day, "schedule_date": add(day, 5)}, update_modified=False)
frappe.db.sql("update `tabMaterial Request Item` set schedule_date=%s where parent=%s", (add(day, 5), mr))
frappe.db.commit()
print("ROLLED=" + str(day))
"""


def run(name, body=None, day=None):
    body = body or (here / (name + ".py")).read_text()
    source = f"""import frappe,json,datetime
frappe.init("{site}")
frappe.connect()
frappe.set_user("Administrator")
spec={spec!r}
cfg={cfg!r}
DAY={day!r}
try:
    exec(compile({body!r}, "{name}.py", "exec"))
finally:
    frappe.db.rollback()
    frappe.destroy()
"""
    out = subprocess.check_output(
        [
            "docker",
            "exec",
            "-i",
            "-w",
            bench + "/sites",
            "erpnext-lab-erp-1",
            bench + "/env/bin/python",
            "-",
        ],
        input=source,
        text=True,
    )
    if name != "verify":
        print(out.strip())
    return out


def roll(day=None):
    return run("roll", ROLL, day)


if "--roll" in sys.argv:
    day = sys.argv[sys.argv.index("--roll") + 1 :]
    roll(day[0] if day else None)
    sys.exit()
if "--styles" in sys.argv:
    run("styles")
    sys.exit()


if "--seed" in sys.argv:
    sys.path.insert(0, str(root / "demo"))
    from cashmere import simulate

    payload = simulate("RFQ-01")
    if payload["款版"] != "C01-V1":
        sys.exit("非本次基线")
    init = "payload=" + repr(payload) + "\n" + (root / "demo/studio/erp.py").read_text()
    subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            "-w",
            bench + "/sites",
            "erpnext-lab-erp-1",
            bench + "/env/bin/python",
            "-",
        ],
        input=init,
        text=True,
        check=True,
    )
    run("seed")
    run("styles")
# 验收断言写死在 12 月 12 日基线上；跑完把演示日期拨回当天。
# 外层脚本要连着跑别的固定日期测试时设 ORDOS_KEEP_BASELINE=1，由它自己拨回。
roll(BASELINE)
try:
    out = run("verify")
finally:
    if os.getenv("ORDOS_KEEP_BASELINE") != "1":
        roll()
result = json.loads(out.split("RESULT=")[-1])
print(f"通过 {len(result['passed'])} 项验收，普通 {result['normal']['finish']}，两色加急 {result['rush']}")
(here / "results.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + "\n"
)
