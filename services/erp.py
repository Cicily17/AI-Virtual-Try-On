import json, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = "/home/frappe/frappe-bench"
SITE = "c01-ordos-7b29.lab.localhost"


def call(action, role=None, **params):
    role = role or ("buyer" if action in ("chase", "board", "change") else "planner")
    if role not in {"buyer", "planner", "sales", "review"}:
        raise ValueError("未知岗位")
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
