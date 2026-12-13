"""比赛单站点。按报价行汇总，只做试算，不建立临时物料或工单。"""
import frappe
from smart_sched import api, calc


def revision_for(code):
    rev = frappe.db.get_value("Item", code, "custom_cashmere_revision")
    if (
        code.startswith("C01-")
        and "-V" in code
        and rev != "C01-" + code.rsplit("-", 1)[1]
    ):
        frappe.throw("缺少款版关联")
    return rev


def check_release(doc, method=None):
    codes = (
        [doc.production_item]
        if doc.doctype == "Work Order"
        else [r.item_code for r in doc.items]
    )
    for code in codes:
        rev = revision_for(code)
        if rev and frappe.db.get_value("Cashmere Revision", rev, "docstatus") != 1:
            frappe.throw(f"{rev} 未封样，禁止提交")


def preview(quotation, revision, early=(), matrix=None):
    q = frappe.get_doc("Quotation", quotation)
    q.check_permission("read")
    if matrix is not None:
        if (
            len(matrix) != 6
            or any(type(n) != int or n < 0 or n > 9999 for n in matrix)
            or not sum(matrix)
        ):
            frappe.throw("询单数量无效")
        mapping = {
            f"C01-{color}-{size}-V1": matrix[i * 3 + j]
            for i, color in enumerate(("燕麦", "灰"))
            for j, size in enumerate("SML")
        }
        if {r.item_code for r in q.items} != set(mapping):
            frappe.throw("基础款配比不匹配")
        for r in q.items:
            r.qty = mapping[r.item_code]
    data = api.load()
    # 跟催只写预计日期；若已知延期，不再按采购单的原要求日期乐观排产。
    for code, rows in data["在途"].items():
        for i, (name, qty, due) in enumerate(rows):
            if not code.startswith("C01-纱-"):
                continue
            dates = frappe.get_all(
                "Purchase Order Item",
                filters={"parent": name, "item_code": code},
                pluck="expected_delivery_date",
            )
            rows[i] = (name, qty, max([due] + [str(d) for d in dates if d]))
    key = "__C01_PREVIEW__"
    lines = []
    for r in q.items:
        code = r.item_code
        if revision_for(code) != revision or code not in data["清单"]:
            frappe.throw("款版不符或缺少物料清单")
        if matrix is not None and not r.qty:
            continue
        if r.qty <= 0 or r.uom != "Nos":
            frappe.throw("仅支持按件报价")
        lines.append((code, r.qty))
        data["库存"][code] = max(
            0, data["库存"].get(code, 0) - data["订单占用"].get(code, 0)
        )
    data["清单"][key] = {"行": lines}
    for color in early:
        data["物料"]["C01-纱-" + color]["提前期"] = 2
    p = calc.promise(data, key, 1, "2026-12-12", need_by="2026-12-26")
    return {
        "finish": p["最早交齐日"],
        "排期": [
            [stage[k] for k in ("工位", "负荷分钟", "开工", "完工")]
            for stage in p["工段"]
        ],
        "需求kg": {
            yarn.removeprefix("C01-纱-"): round(
                sum(
                    qty * per
                    for code, qty in lines
                    for child, per in data["清单"][code]["行"]
                    if child == yarn
                ),
                3,
            )
            for yarn in ("C01-纱-燕麦", "C01-纱-灰")
        },
        "kg": {x["物料"]: round(x["数量"], 3) for x in p["建议采购"]},
        "minutes": [x["负荷分钟"] for x in p["工段"]],
        "orders": {x["物料"]: x["数量"] for x in p["建议工单"] if x["物料"] != key},
        "review": [x for x in p["要人定的"] if not x.startswith(key)],
    }
