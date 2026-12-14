"""按 services/scenario.json 建款：款式、版次、成衣与纱线料号、分码用纱、报价模板、工位费率。

由 run.py --styles 在比赛站执行，cfg 是那份配置。可重复执行：已有的款版、料号和清单不动，
只补缺的；工位小时费率和清单成本每次按配置重算。
"""
company = "Huanyu Equipment"
warehouse = "仓库 - HYE"
customer = "云杉服饰（虚构）"
costs = cfg.get("costs", {})
made = []


def make(dt, **fields):
    doc = frappe.get_doc(dict(doctype=dt, **fields)).insert()
    made.append(dt + " " + doc.name)
    return doc


def item(code, unit, **fields):
    if not frappe.db.exists("Item", code):
        make(
            "Item",
            item_code=code,
            item_name=code,
            item_group="Products",
            stock_uom=unit,
            item_defaults=[dict(company=company, default_warehouse=warehouse)],
            **fields,
        )
    return code


# 默认工艺路线沿用已有清单的五道工序，单款可用 minutes 覆盖工时。
first = frappe.get_all(
    "BOM", filters=dict(docstatus=1, is_active=1), pluck="name", order_by="creation", limit=1
)
route = [
    (r.operation, r.workstation, r.time_in_mins)
    for r in frappe.get_doc("BOM", first[0]).operations
]
today = frappe.utils.today()
for s in cfg["styles"]:
    code, rev = s["style"], s["revision"]
    if not frappe.db.exists("Cashmere Style", code):
        make(
            "Cashmere Style",
            style_code=code,
            style_name=s["style_name"],
            factory=cfg["factory"],
            company=company,
        )
    if not frappe.db.exists("Cashmere Revision", rev):
        m = s["measure"]
        make(
            "Cashmere Revision",
            revision_code=rev,
            style=code,
            sample_size=m["size"],
            length_mm=m["length"],
            width_mm=m["width"],
            sleeve_mm=m["sleeve"],
            top_mm=m["top"],
            # 纸样还没有时写明待补，拿到文件后在 ERP 新建版次。
            cad_path=s.get("cad") or "待补纸样",
            dxf_path=s.get("dxf") or "待补纸样",
            image_path=s.get("image_file"),
        )
    version = rev.rsplit("-", 1)[1]
    lines = []
    for color in s["colors"]:
        yarn = item(
            f"{code}-纱-{color}",
            "Kg",
            lead_time_days=5,
            valuation_rate=costs.get("yarn_per_kg", 0),
        )
        for size in s["sizes"]:
            sku = item(
                cfg["sku"].format(style=code, color=color, size=size, version=version),
                "Nos",
                custom_cashmere_revision=rev,
            )
            if not frappe.db.exists("BOM", dict(item=sku, docstatus=1, is_active=1)):
                minutes = s.get("minutes", {})
                make(
                    "BOM",
                    item=sku,
                    quantity=1,
                    company=company,
                    currency="CNY",
                    is_active=1,
                    is_default=1,
                    rm_cost_as_per="Valuation Rate",
                    with_operations=1,
                    transfer_material_against="Work Order",
                    items=[dict(item_code=yarn, qty=s["grams"][size] / 1000)],
                    operations=[
                        dict(
                            operation=op,
                            workstation=ws,
                            time_in_mins=minutes.get(op.split("-")[-1], mins),
                        )
                        for op, ws, mins in route
                    ],
                ).submit()
            lines.append(
                dict(
                    item_code=sku,
                    qty=(s.get("template") or {}).get(color, {}).get(size, 20),
                    rate=s["price"],
                )
            )
    title = s["quotation"]
    if not frappe.db.exists("Quotation", title) and not frappe.db.exists(
        "Quotation", {"title": title}
    ):
        make(
            "Quotation",
            title=title,
            company=company,
            quotation_to="Customer",
            party_name=customer,
            transaction_date=today,
            valid_till=frappe.utils.add_days(today, 14),
            terms="仅作测算，单价为假设价。不得对外发送或投产。",
            items=lines,
        )
    stock = [
        dict(
            item_code=f"{code}-纱-{color}",
            qty=kg,
            basic_rate=costs.get("yarn_per_kg", 0),
            t_warehouse=warehouse,
        )
        for color, kg in (s.get("stock_kg") or {}).items()
    ]
    mark = code + "-OPENING"
    if stock and not frappe.db.exists("Stock Entry", {"remarks": mark, "docstatus": 1}):
        make(
            "Stock Entry",
            stock_entry_type="Material Receipt",
            remarks=mark,
            company=company,
            items=stock,
        ).submit()
# 工位小时费率：人工和设备分摊合成一个数，记在一项成本构成上。
part = "人工与制造费用"
if costs.get("rates") and not frappe.db.exists("Workstation Operating Component", part):
    make("Workstation Operating Component", component_name=part)
for op, rate in (costs.get("rates") or {}).items():
    name = "青川-" + op
    if frappe.db.exists("Workstation", name) and frappe.db.get_value(
        "Workstation", name, "hour_rate"
    ) != rate:
        ws = frappe.get_doc("Workstation", name)
        ws.set("workstation_costs", [dict(operating_component=part, operating_cost=rate)])
        ws.save()
        made.append(f"工位费率 {name} {rate}")
for name in frappe.get_all("BOM", filters=dict(docstatus=1, is_active=1), pluck="name"):
    bom = frappe.get_doc("BOM", name)
    before = bom.total_cost
    bom.update_cost(update_parent=False, update_hour_rate=True, save=True)
    if frappe.db.get_value("BOM", name, "total_cost") != before:
        made.append("清单成本 " + name)
frappe.db.commit()
print("STYLES=" + json.dumps(made, ensure_ascii=False))
