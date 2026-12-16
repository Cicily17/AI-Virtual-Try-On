from functools import partial
from cashmere_hub import planning

# 验收固定在 12 月 12 日的基线上复算；业务调用默认跟随站点当天。
preview = partial(planning.preview, today="2026-12-12", need_by="2026-12-26")
from smart_sched import api
from ai_tasks import api as tasks
from ai_tasks.buying import set_expected_date
from frappe.model.workflow import apply_workflow

tests = []


def ok(label, condition):
    if not condition:
        raise AssertionError(label)
    tests.append(label)


def blocked(label, fragment, fn):
    frappe.db.savepoint("probe")
    try:
        fn()
    except frappe.ValidationError as exc:
        if fragment not in str(exc):
            raise
        tests.append(label)
    else:
        raise AssertionError(label)
    finally:
        frappe.db.rollback(save_point="probe")


def counts():
    return {
        t: frappe.db.count(t)
        for t in (
            "Cashmere Style",
            "Cashmere Revision",
            "Customer",
            "Supplier",
            "Item",
            "BOM",
            "Workstation",
            "Operation",
            "Stock Entry",
            "Purchase Order",
            "Quotation",
            "Material Request",
            "Sales Order",
            "Work Order",
            "AI Task Type",
            "Flow Model",
        )
    }


start = counts()
apps = frappe.get_installed_apps()
ok(
    "四个应用已加载",
    set(["smart_sched", "ai_tasks", "ai_guard", "cashmere_hub"]) <= set(apps),
)
ok(
    "样厂工作区和采购工作台",
    # 十一个单据入口，加上专家审核。工艺管理是侧栏里单独的工作区。
    len(frappe.get_doc("Workspace", "绒序样厂").shortcuts) == 12
    and frappe.db.exists("Workspace", "工艺管理")
    and frappe.db.exists("Workspace", "采购工作台"),
)
q = "QUO-26-00001"
mr = "MR-26-00001"
po = "PO-26-00001"
oat = "C01-纱-燕麦"
grey = "C01-纱-灰"


def revision(n):
    return frappe.get_doc("Cashmere Revision", "C01-V" + str(n))


v1, v2 = revision(1), revision(2)
ok(
    "两版尺码和来源",
    v1.length_mm == 620
    and v2.length_mm == 640
    and v2.previous_revision == v1.name
    and not v2.image_path
    and v1.docstatus == v2.docstatus == 0,
)
blocked("原版禁止覆盖", "冻结", lambda: revision(1).update(dict(length_mm=640)).save())
blocked(
    "改版禁用旧商品图",
    "旧版附件",
    lambda: revision(2).update(dict(image_path=v1.image_path)).save(),
)
blocked("无图无意见不可封样", "封样须", lambda: revision(2).submit())
blocked("旧报价不能套新版本", "款版不符", lambda: preview(q, v2.name))
data = api.load()
ok(
    "库存与在途",
    {k: v for k, v in data["库存"].items() if k.startswith("C01-")} == {oat: 20, grey: 15}
    and data["在途"] == {oat: [(po, 5, "2026-12-14")]},
)
ok(
    "六份生效 BOM 含工序",
    len([k for k in data["清单"] if k.startswith("C01-")]) == 6
    and all(len(b["工序"]) == 5 for b in data["清单"].values()),
)
ok(
    "原报价数量与金额",
    sum(i.qty for i in frappe.get_doc("Quotation", q).items) == 240
    and frappe.get_doc("Quotation", q).total == 115200,
)
normal = preview(q, v1.name)
ok(
    "试算带材料、工费和毛利",
    normal["cost"]["material"] == 66000
    and 8200 < normal["cost"]["labor"] < 8300
    and normal["cost"]["margin"] == round(115200 - normal["cost"]["total"], 2),
)
ok(
    "采购草稿与缺口相符",
    {i.item_code: i.qty for i in frappe.get_doc("Material Request", mr).items}
    == normal["kg"],
)
rush = preview(q, v1.name, ("燕麦", "灰"))
partial = preview(q, v1.name, ("燕麦",))
ok(
    "240 件整单算料排产",
    normal["finish"] == "2026-12-30"
    and normal["kg"] == {oat: 15, grey: 5}
    and normal["minutes"] == [7200, 2400, 720, 960, 480]
    and len(normal["orders"]) == 6
    and sum(normal["orders"].values()) == 240
    and not normal["review"],
)
ok("两色加急", rush["finish"] == "2026-12-26" and rush["kg"] == normal["kg"])
ok("仅燕麦加急不能提前交齐", partial["finish"] == normal["finish"])
code = "C01-燕麦-M-V1"
bulk = api.promise(item_code=code, qty=300, today="2026-12-12")
ok(
    "300 件大宗单",
    bulk["最早交齐日"] == "2027-01-04" and bulk["建议采购"][0]["数量"] == 50,
)
ok(
    "跟催任务要求事前批准",
    any(t.name == "chase" and t.approval_mode == "Ask" for t in tasks.types())
    and bool(frappe.db.get_value("Flow Skill", "buying-chase-m", "enabled")),
)
blocked(
    "预计日期不能早于下单",
    "比下单日期",
    lambda: set_expected_date(po, oat, "2026-12-10"),
)
frappe.db.savepoint("changes")
change = set_expected_date(po, oat, "2026-12-16")
ok(
    "跟催回填保留原要求日",
    change["比要求晚几天"] == 2
    and str(frappe.get_doc("Purchase Order", po).items[0].expected_delivery_date)
    == "2026-12-16",
)
ok(
    "在途晚到会推迟加急完工",
    preview(q, v1.name, ("燕麦", "灰"))["finish"] > rush["finish"],
)
frappe.db.rollback(save_point="changes")


def work():
    wo = frappe.get_doc(
        dict(
            doctype="Work Order",
            company="Huanyu Equipment",
            production_item=code,
            bom_no=data["清单"][code]["编号"],
            qty=1,
            planned_start_date="2026-12-17 08:00:00",
            fg_warehouse="成品 - HYE",
            wip_warehouse="进行中 - HYE",
        )
    )
    wo.set_work_order_operations()
    wo.insert()
    wo.submit()


blocked("未封样禁止直接下达工单", "未封样", work)


def request():
    return frappe.get_doc("Material Request", mr)


blocked("ai_guard 拒绝直接提交采购申请", "不能把它直接提交", lambda: request().submit())
apply_workflow(request(), "提交审批")
ok(
    "走审批后停在待审批",
    request().workflow_state == "待审批" and request().docstatus == 0,
)
apply_workflow(request(), "批准")
ok("审批通过后提交", request().docstatus == 1)


def sales():
    return frappe.get_doc(
        dict(
            doctype="Sales Order",
            customer="云杉服饰（虚构）",
            company="Huanyu Equipment",
            transaction_date="2026-12-12",
            delivery_date="2026-12-26",
            currency="CNY",
            selling_price_list="Standard Selling",
            items=[
                dict(
                    item_code=code,
                    qty=300,
                    rate=480,
                    warehouse="成品 - HYE",
                    delivery_date="2026-12-26",
                )
            ],
        )
    ).insert()


blocked("未封样不允许销售订单生效", "未封样", lambda: sales().submit())
blocked("未封样不能接单排产", "未封样", lambda: planning.accept(q, v1.name))
# 封样按工艺台六关检查。回归不依赖本机制版服务：图纸记录在事务里补一份，不连工程核对。
frappe.flags.ordos_cad_offline = True
from cashmere_hub import craft

# 先清掉打样实测：有人在工作台录过数时，下面几条拦截照样测得到。
frappe.db.set_value(
    "Cashmere Revision",
    "C01-V1",
    dict(sample_length_mm=0, sample_width_mm=0, sample_weight_g=0, sample_cad_hash=None),
)
if not v1.cad_hash:
    frappe.db.set_value(
        "Cashmere Revision",
        "C01-V1",
        dict(
            cad_hash="回滚测试图纸",
            cad_revision=1,
            cad_record=json.dumps(
                dict(
                    spec=craft.spec(v1),
                    checks=[dict(name="衣片数", target=4, actual=4, ok=True)],
                ),
                ensure_ascii=False,
            ),
        ),
    )
drawing = frappe.db.get_value("Cashmere Revision", "C01-V1", "cad_hash")
ticket = "RV-" + "0" * 12 + "-1-P"
frappe.get_doc(
    dict(
        doctype="Ordos Review",
        ticket=ticket,
        stage="工艺",
        revision="C01-V1",
        brief="事务回滚测试　图纸校验值 " + drawing + "　" + craft.bom_mark(v1),
    )
).insert()
blocked(
    "工艺审核未通过不能封样",
    "工艺审核单号",
    lambda: revision(1)
    .update(dict(review_note=f"依据 {ticket}，事务回滚测试"))
    .submit(),
)
frappe.db.set_value(
    "Ordos Review",
    ticket,
    {"workflow_state": "专家通过", "docstatus": 1, "opinion": "回滚测试"},
)


def seal(**sample):
    if sample:
        sample["sample_cad_hash"] = frappe.db.get_value("Cashmere Revision", "C01-V1", "cad_hash")
        frappe.db.set_value("Cashmere Revision", "C01-V1", sample)
    frappe.set_user("designer@ordos.example")
    try:
        revision(1).update(dict(review_note=f"依据 {ticket}。事务回滚测试，仅模拟封样")).submit()
    finally:
        frappe.set_user("Administrator")


blocked("没录打样实测不能封样", "打样实测", seal)
blocked(
    "打样超出允差不能封样",
    "打样超出允差",
    lambda: seal(sample_length_mm=650, sample_width_mm=560, sample_weight_g=252),
)


def redrawn():
    frappe.db.set_value("Cashmere Revision", "C01-V1", "cad_hash", "审核后又改过的图纸")
    seal(sample_length_mm=622, sample_width_mm=558, sample_weight_g=252)


blocked("审核后图纸改动不能封样", "工艺审核单号", redrawn)
seal(sample_length_mm=622, sample_width_mm=558, sample_weight_g=252)
ok("版师凭已通过的工艺审核和打样实测封样", revision(1).docstatus == 1)
so = sales().submit()
parts = api.make_orders(so.name, today="2026-12-12")
ok(
    "模拟封样后单款拆单",
    len(parts["工单（草稿）"]) == 1 and parts["采购申请（草稿）"]["行"][0][1] == 50,
)
wo = frappe.get_doc("Work Order", parts["工单（草稿）"][0]["工单"])
ok(
    "已建工单仍为草稿且带五道工序",
    wo.docstatus == 0 and wo.qty == 300 and len(wo.operations) == 5,
)
blocked(
    "同一订单不能重复拆单",
    "已经落过单",
    lambda: api.make_orders(so.name, today="2026-12-12"),
)
# 试衣间询单的真实路径：线索客户的报价草稿，经固定入口由计划岗接单。
from cashmere_hub.bridge import execute

lead_id = "0" * 32
party = frappe.get_doc(dict(doctype="Lead", lead_name="回滚测试询单")).insert().name
frappe.set_user("planner@ordos.example")
draft = frappe.copy_doc(frappe.get_doc("Quotation", q))
draft.update(
    dict(
        title="询单 " + lead_id[:8] + " / " + v1.name,
        quotation_to="Lead",
        party_name=party,
        payment_schedule=[],
        payment_terms_template=None,
    )
)
draft.insert()
order = dict(
    revision=v1.name,
    early=["燕麦", "灰"],
    request={"id": lead_id, "need_by": "2026-12-26"},
    today="2026-12-12",
)
got = execute("order", **order)
first = frappe.get_doc("Work Order", got["work_orders"][0]["工单"])
ok(
    "询单接单后落成销售订单、六张工单草稿和补纱申请",
    frappe.db.get_value("Sales Order", got["sales_order"], "docstatus") == 1
    and frappe.db.get_value("Customer", got["customer"], "lead_name") == party
    and got["delivery"] == "2026-12-26"
    and len(got["work_orders"]) == 6
    and sum(w["数量"] for w in got["work_orders"]) == 240
    and first.docstatus == 0
    and len(first.operations) == 5
    and frappe.db.get_value("Material Request", got["material_request"], "docstatus")
    == 0,
)
ok(
    "重复接单返回原单",
    execute("order", **order)["sales_order"] == got["sales_order"],
)
frappe.set_user("sales@ordos.example")
try:
    execute("order", **order)
except frappe.PermissionError:
    tests.append("销售岗不能接单排产")
else:
    raise AssertionError("销售岗不能接单排产")
frappe.set_user("Administrator")
frappe.db.rollback()
ok(
    "回滚后无测试单据残留",
    counts() == start
    and revision(1).docstatus == 0
    and request().docstatus == 0
    and request().workflow_state == "草稿"
    and frappe.get_doc("Quotation", q).docstatus == 0
    and preview(q, v1.name) == normal,
)
print(
    "RESULT="
    + json.dumps(
        dict(
            site=frappe.local.site,
            as_of="2026-12-12",
            apps=apps,
            counts=start,
            passed=tests,
            normal=normal,
            rush=rush["finish"],
            partial=partial["finish"],
            bulk=bulk["最早交齐日"],
        ),
        ensure_ascii=False,
    )
)
