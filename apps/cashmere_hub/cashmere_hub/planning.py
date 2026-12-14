"""比赛单站点。按报价行汇总，只做试算，不建立临时物料或工单。"""
import frappe
from smart_sched import api, calc


FG, WIP, STORE = "成品 - HYE", "进行中 - HYE", "仓库 - HYE"


def revision_for(code):
    """成衣料号形如 款号-颜色-尺码-V版次，必须挂在同款同版次的款版上。"""
    rev = frappe.db.get_value("Item", code, "custom_cashmere_revision")
    style = code.split("-", 1)[0]
    if (
        "-V" in code
        and frappe.db.exists("Cashmere Style", style)
        and rev != style + "-" + code.rsplit("-", 1)[1]
    ):
        frappe.throw("缺少款版关联")
    return rev


def find(quotation):
    """报价模板按单号或标题找：新导入的款只知道标题。"""
    name = (
        quotation
        if frappe.db.exists("Quotation", quotation)
        else frappe.db.get_value("Quotation", {"title": quotation}, "name")
    )
    if not name:
        frappe.throw("找不到报价模板 " + str(quotation))
    return name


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
    q = frappe.get_doc("Quotation", find(quotation))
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
    # 成本取物料清单上的材料成本和工序成本；工位小时费率为零时工费就是零。
    material = labor = 0.0
    for code, qty, _ in lines:
        rm, op = frappe.db.get_value(
            "BOM", data["清单"][code]["编号"], ["raw_material_cost", "operating_cost"]
        )
        material += qty * (rm or 0)
        labor += qty * (op or 0)
    amount = round(sum(qty * (rate or 0) for _, qty, rate in lines), 2)
    total = round(material + labor, 2)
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
        "amount": amount,
        "amount_note": "按报价模板单价估算，非正式报价",
        "cost": {
            "material": round(material, 2),
            "labor": round(labor, 2),
            "total": total,
            "margin": round(amount - total, 2),
            "rate": round((amount - total) / amount * 100, 1) if amount else None,
            "note": "纱线按库存计价，工费按工位小时费率乘标准工时，不含管理费、损耗和运费",
        },
    }


def orders_of(sales_order):
    """一张销售订单名下已有的工单和补纱申请。"""
    return dict(
        work_orders=[
            dict(工单=w.name, 物料=w.production_item, 数量=w.qty, 状态=w.status)
            for w in frappe.get_all(
                "Work Order",
                filters={"sales_order": sales_order, "docstatus": ["<", 2]},
                fields=["name", "production_item", "qty", "status"],
                order_by="creation",
            )
        ],
        material_request=frappe.db.get_value(
            "Material Request", {"title": sales_order + " 补纱"}, "name"
        ),
    )


def accept(quotation, revision, early=(), today=None, need_by=None):
    """接单排产：询单报价草稿生效，转销售订单，每个规格一张工单草稿，缺的纱建采购申请草稿。

    未封样不接。工单和采购申请留草稿，下达和审批仍由计划、采购在 ERP 里做。
    同一张报价重复调用返回已有单据。本函数不提交事务，由调用方决定。
    """
    q = frappe.get_doc("Quotation", find(quotation))
    q.check_permission("read")
    made = frappe.get_all(
        "Sales Order Item",
        filters={"prevdoc_docname": q.name, "docstatus": 1},
        pluck="parent",
    )
    if made:
        so = frappe.get_doc("Sales Order", made[0])
        return dict(
            sales_order=so.name,
            customer=so.customer,
            delivery=str(so.delivery_date),
            amount=so.grand_total,
            existing=True,
            **orders_of(so.name),
        )
    if frappe.db.get_value("Cashmere Revision", revision, "docstatus") != 1:
        frappe.throw(f"{revision} 未封样，不能接单排产")
    plan = preview(q.name, revision, early, today=today, need_by=need_by)
    day = plan["as_of"]
    if q.docstatus == 0:
        q.submit()
    if q.quotation_to == "Lead" and not frappe.db.get_value(
        "Customer", {"lead_name": q.party_name}
    ):
        # 询单客户没有档案：照现有客户的分组和区域建一个，名字沿用线索名。
        like = frappe.db.get_value(
            "Customer", {}, ["customer_group", "territory"], as_dict=True
        )
        frappe.get_doc(
            dict(
                doctype="Customer",
                customer_name=frappe.db.get_value("Lead", q.party_name, "lead_name"),
                customer_type="Company",
                customer_group=like.customer_group,
                territory=like.territory,
                lead_name=q.party_name,
            )
        ).insert(ignore_permissions=True)
    from erpnext.selling.doctype.quotation.quotation import _make_sales_order

    deliver = max(plan["finish"], need_by) if need_by else plan["finish"]
    so = _make_sales_order(q.name, ignore_permissions=True)
    so.transaction_date = day
    so.delivery_date = deliver
    for r in so.items:
        r.delivery_date = deliver
    so.insert()
    so.submit()
    start, finish = plan["排期"][0][2], plan["排期"][-1][3]
    work = []
    for r in so.items:
        wo = frappe.get_doc(
            dict(
                doctype="Work Order",
                company=so.company,
                production_item=r.item_code,
                bom_no=frappe.db.get_value(
                    "BOM",
                    dict(item=r.item_code, is_default=1, is_active=1, docstatus=1),
                ),
                qty=r.qty,
                use_multi_level_bom=0,
                planned_start_date=f"{start} 08:00:00",
                expected_delivery_date=finish,
                fg_warehouse=FG,
                wip_warehouse=WIP,
                sales_order=so.name,
                sales_order_item=r.name,
            )
        )
        wo.set_work_order_operations()
        wo.insert()
        work.append(
            dict(工单=wo.name, 物料=r.item_code, 数量=r.qty, 工序=len(wo.operations))
        )
    request = None
    if plan["kg"]:
        rows = []
        for yarn, kg in plan["kg"].items():
            lead = (
                2
                if yarn.split("-纱-")[-1] in early
                else frappe.db.get_value("Item", yarn, "lead_time_days") or 0
            )
            rows.append(
                dict(
                    item_code=yarn,
                    qty=kg,
                    schedule_date=frappe.utils.add_days(day, lead),
                    warehouse=STORE,
                )
            )
        request = (
            frappe.get_doc(
                dict(
                    doctype="Material Request",
                    material_request_type="Purchase",
                    company=so.company,
                    title=so.name + " 补纱",
                    transaction_date=day,
                    schedule_date=max(r["schedule_date"] for r in rows),
                    items=rows,
                )
            )
            .insert()
            .name
        )
    return dict(
        sales_order=so.name,
        customer=so.customer,
        delivery=str(deliver),
        finish=plan["finish"],
        start=start,
        amount=so.grand_total,
        cost=plan["cost"],
        kg=plan["kg"],
        work_orders=work,
        material_request=request,
        existing=False,
    )
