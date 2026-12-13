"""运行固定比赛站，写入模拟数据；测试单据在数据库事务中回滚。"""
from pathlib import Path
import json
import subprocess
import sys

here = Path(__file__).resolve().parent
root = here.parents[1]
site = "c01-ordos-7b29.lab.localhost"
bench = "/home/frappe/frappe-bench"
spec = json.loads((root / "demo/studio/design.json").read_text())


def run(name):
    body = (here / (name + ".py")).read_text()
    source = f"""import frappe,json,datetime
frappe.init("{site}")
frappe.connect()
frappe.set_user("Administrator")
spec={spec!r}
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
        print(out)
    return out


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
out = run("verify")
result = json.loads(out.split("RESULT=")[-1])
print(f"通过 {len(result['passed'])} 项验收，普通 {result['normal']['finish']}，两色加急 {result['rush']}")
(here / "results.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + "\n"
)
