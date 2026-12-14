from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from ai_tasks.kits import buying_chase

company = "Huanyu Equipment"
warehouse = "仓库 - HYE"
calendar = "青川样厂 26 冬"
supplier = "青川纱线（虚构）"


def make(dt, **fields):
    return frappe.get_doc(dict(doctype=dt, **fields)).insert()


def ensure(dt, key, **fields):
    if frappe.db.exists(dt, key):
        return frappe.get_doc(dt, key)
    return make(dt, **fields)


create_custom_fields(
    {
        "Item": [
            dict(
                fieldname="custom_cashmere_revision",
                label="羊绒款版",
                fieldtype="Link",
                options="Cashmere Revision",
                insert_after="item_name",
            )
        ]
    }
)
ensure(
    "Cashmere Style",
    "C01",
    style_code="C01",
    style_name=spec["name"],
    factory="青川羊绒样厂（虚构）",
    company=company,
)
for rev, length in spec["revisions"].items():
    stem = f"demo/C01/C01-{length}"
    ensure(
        "Cashmere Revision",
        "C01-" + rev,
        revision_code="C01-" + rev,
        style="C01",
        previous_revision=None if rev == "V1" else "C01-V1",
        sample_size=spec["size"],
        length_mm=length,
        width_mm=spec["width"],
        sleeve_mm=spec["sleeve"],
        top_mm=spec["top"],
        cad_path=stem + ".val",
        dxf_path=stem + ".dxf",
        image_path="demo/C01/C01-jimeng.png" if rev == spec["media"] else None,
    )
days = [datetime.date(2026, 12, 1) + datetime.timedelta(days=i) for i in range(121)]
ensure(
    "Holiday List",
    calendar,
    holiday_list_name=calendar,
    from_date=days[0],
    to_date=days[-1],
    holidays=[
        dict(holiday_date=d, description="周日", weekly_off=1)
        for d in days
        if d.weekday() == 6
    ],
)
frappe.db.set_value(
    "Company",
    company,
    {"default_holiday_list": calendar, "default_wip_warehouse": "进行中 - HYE"},
)
frappe.db.set_single_value(
    "Manufacturing Settings", "enable_operations_and_job_cards", 1
)
ops = []
for op, minutes, n in [
    ("织片", 30, 4),
    ("套口", 10, 2),
    ("缩绒", 3, 1),
    ("整烫", 4, 1),
    ("检验", 2, 1),
]:
    ws = "青川-" + op
    ensure(
        "Workstation",
        ws,
        workstation_name=ws,
        production_capacity=n,
        holiday_list=calendar,
        working_hours=[
            dict(start_time=a, end_time=b, enabled=1)
            for a, b in [("08:00:00", "12:00:00"), ("13:00:00", "17:00:00")]
        ],
    )
    ensure("Operation", ws, name=ws, workstation=ws, description=op)
    ops.append(dict(operation=ws, workstation=ws, time_in_mins=minutes))
ensure(
    "Supplier",
    supplier,
    supplier_name=supplier,
    supplier_type="Company",
    supplier_group="Raw Material",
)
stock = []
for color, kg in [("燕麦", 20), ("灰", 15)]:
    yarn = "C01-纱-" + color
    frappe.db.set_value("Item", yarn, "lead_time_days", 5)
    stock.append(dict(item_code=yarn, qty=kg, basic_rate=1100, t_warehouse=warehouse))
    for size in "SML":
        frappe.db.set_value(
            "Item", f"C01-{color}-{size}-V1", "custom_cashmere_revision", "C01-V1"
        )
if not frappe.db.exists("Stock Entry", {"remarks": "C01-OPENING", "docstatus": 1}):
    if frappe.db.count("Stock Entry"):
        frappe.throw("已有其他库存流水，停止重复灌数")
    make(
        "Stock Entry",
        stock_entry_type="Material Receipt",
        remarks="C01-OPENING",
        company=company,
        posting_date="2026-12-11",
        posting_time="09:00:00",
        set_posting_time=1,
        items=stock,
    ).submit()
if not frappe.db.exists("Purchase Order", {"supplier": supplier, "docstatus": 1}):
    make(
        "Purchase Order",
        supplier=supplier,
        company=company,
        transaction_date="2026-12-11",
        schedule_date="2026-12-14",
        currency="CNY",
        buying_price_list="Standard Buying",
        set_warehouse=warehouse,
        items=[
            dict(
                item_code="C01-纱-燕麦",
                qty=5,
                rate=1100,
                schedule_date="2026-12-14",
                warehouse=warehouse,
            )
        ],
    ).submit()
for color in ("燕麦", "灰"):
    for size, g in zip("SML", (230, 250, 270)):
        code = f"C01-{color}-{size}-V1"
        if not frappe.db.exists("BOM", dict(item=code, docstatus=1, is_active=1)):
            make(
                "BOM",
                item=code,
                quantity=1,
                company=company,
                currency="CNY",
                is_active=1,
                is_default=1,
                rm_cost_as_per="Valuation Rate",
                with_operations=1,
                transfer_material_against="Work Order",
                items=[dict(item_code="C01-纱-" + color, qty=g / 1000)],
                operations=[dict(x) for x in ops],
            ).submit()
frappe.db.commit()
for state in ("草稿", "待审批", "已批准"):
    ensure("Workflow State", state, workflow_state_name=state)
for action in ("提交审批", "批准"):
    ensure("Workflow Action Master", action, workflow_action_name=action)
ensure(
    "Workflow",
    "青川采购申请审批",
    workflow_name="青川采购申请审批",
    document_type="Material Request",
    is_active=1,
    send_email_alert=0,
    workflow_state_field="workflow_state",
    states=[
        dict(state=s, doc_status=d, allow_edit=r)
        for s, d, r in [
            ("草稿", "0", "Purchase User"),
            ("待审批", "0", "Purchase Manager"),
            ("已批准", "1", "Purchase Manager"),
        ]
    ],
    transitions=[
        dict(
            state="草稿",
            action="提交审批",
            next_state="待审批",
            allowed="Purchase User",
        ),
        dict(
            state="待审批",
            action="批准",
            next_state="已批准",
            allowed="Purchase Manager",
        ),
    ],
)
frappe.db.commit()
if not frappe.db.exists("AI Task Type", "chase"):
    buying_chase.install(company)
shortcuts = [
    ("羊绒工艺台", "cashmere-studio"),
    ("专家审核", "Ordos Review"),
    ("款式", "Cashmere Style"),
    ("版次与封样", "Cashmere Revision"),
    ("成衣与纱线", "Item"),
    ("分码用纱", "BOM"),
    ("产能", "Workstation"),
    ("报价", "Quotation"),
    ("在途采购", "Purchase Order"),
    ("采购申请", "Material Request"),
    ("销售订单", "Sales Order"),
    ("生产工单", "Work Order"),
    ("任务看板", "AI Task"),
]
ensure(
    "Workspace",
    "绒序样厂",
    name="绒序样厂",
    label="绒序样厂",
    title="绒序样厂",
    module="Cashmere Hub",
    public=1,
    is_hidden=0,
    icon="manufacturing",
    content=json.dumps(
        [
            dict(type="shortcut", data=dict(shortcut_name=k, col=3))
            for k, v in shortcuts
        ],
        ensure_ascii=False,
    ),
    shortcuts=[dict(label=k, type="Page" if v=="cashmere-studio" else "DocType", link_to=v) for k, v in shortcuts],
    roles=[
        dict(role=r)
        for r in (
            "System Manager",
            "Manufacturing Manager",
            "Manufacturing User",
            "Purchase User",
            "Sales User",
        )
    ],
)
frappe.db.commit()
