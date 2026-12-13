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


def preview(quotation, revision, early=(), matrix=None, today=None, need_by=None):
    """matrix 为 {成品料号: 件数}，料号须在报价模板内。today 不给就是站点当天。"""
    q = frappe.get_doc("Quotation", quotation)
    q.check_permission("read")
    if isinstance(matrix, (list, tuple)):
        # 旧调用方按 燕麦/灰 × S/M/L 传六个数。
        codes = [f"C01-{c}-{s}-V1" for c in ("燕麦", "灰") for s in "SML"]
        if len(matrix) != len(codes):
            frappe.throw("询单数量无效")
        matrix = dict(zip(codes, matrix))
    if matrix is not None:
        if (
            not isinstance(matrix, dict)
            or any(type(n) != int or not 0 <= n <= 999999 for n in matrix.values())
            or not sum(matrix.values())
        ):
            frappe.throw("询单数量无效")
        if not set(matrix) <= {r.item_code for r in q.items}:
            frappe.throw("基础款配比不匹配")
        for r in q.items:
            r.qty = matrix.get(r.item_code, 0)
    today = str(today or frappe.utils.today())
    data = api.load()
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
        lines.append((code, r.qty, r.rate))
        data["库存"][code] = max(
            0, data["库存"].get(code, 0) - data["订单占用"].get(code, 0)
        )
    yarns = list(
        dict.fromkeys(
            child for code, _, _ in lines for child, _ in data["清单"][code]["行"]
        )
    )
    # 跟催只写预计日期；若已知延期，不再按采购单的原要求日期乐观排产。
    for code in yarns:
        rows = data["在途"].get(code, [])
        for i, (name, qty, due) in enumerate(rows):
            dates = frappe.get_all(
                "Purchase Order Item",
                filters={"parent": name, "item_code": code},
                pluck="expected_delivery_date",
            )
            rows[i] = (name, qty, max([str(due)] + [str(d) for d in dates if d]))
    data["清单"][key] = {"行": [(code, qty) for code, qty, _ in lines]}
    # 加急颜色只要是这个报价模板里的纱就认，本单没用到的颜色不影响结果。
    known = {
        child
        for r in q.items
        for child, _ in data["清单"][r.item_code]["行"]
    }
    for color in early:
        yarn = next((y for y in known if y.endswith("-纱-" + color)), None)
        if not yarn:
            frappe.throw("未知颜色")
        data["物料"][yarn]["提前期"] = 2
    p = calc.promise(data, key, 1, today, need_by=need_by or None)
    finish = p["最早交齐日"]
    return {
        "finish": finish,
        "as_of": today,
        "need_by": need_by,
        "on_time": finish <= need_by if need_by else None,
        "排期": [
            [stage[k] for k in ("工位", "负荷分钟", "开工", "完工")]
            for stage in p["工段"]
        ],
        "需求kg": {
            yarn.split("-纱-")[-1]: round(
                sum(
                    qty * per
                    for code, qty, _ in lines
                    for child, per in data["清单"][code]["行"]
                    if child == yarn
                ),
                3,
            )
            for yarn in yarns
        },
        "kg": {x["物料"]: round(x["数量"], 3) for x in p["建议采购"]},
        "minutes": [x["负荷分钟"] for x in p["工段"]],
        "orders": {x["物料"]: x["数量"] for x in p["建议工单"] if x["物料"] != key},
        "review": [x for x in p["要人定的"] if not x.startswith(key)],
        "amount": round(sum(qty * (rate or 0) for _, qty, rate in lines), 2),
        "amount_note": "按报价模板单价估算，非正式报价",
    }
