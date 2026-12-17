"""固定比赛站的 Frappe 业务入口，不开放任意方法调用。"""
import re

import frappe
from cashmere_hub.planning import preview, accept, find
from ai_tasks import api
from ai_tasks.buying import set_expected_date

SALES = "sales@ordos.example"
DESIGNER = "designer@ordos.example"
PLANNER = "planner@ordos.example"
QA = "【回归测试】"


def execute(
    action,
    revision="C01-V1",
    early=None,
    request=None,
    quotation="QUO-26-00001",
    today=None,
    need_by=None,
):
    if frappe.local.site != "c01-ordos-7b29.lab.localhost":
        frappe.throw("只支持比赛站")
    if action in ("board", "chase", "change"):
        if frappe.session.user != "buyer@ordos.example":
            frappe.throw("仅采购岗")
        if action == "board":
            from frappe.flow.api.api import sync_session

            for item in api.board():
                if item["status"] == "进行中" and item["session"]:
                    sync_session(item["session"])
            rows = api.board()
            for row in rows:
                row["report"] = (
                    frappe.db.get_value("AI Task", row["task"], "answer") or ""
                )
            return rows
        if action == "change":
            return set_expected_date("PO-26-00001", "C01-纱-燕麦", request)
        return api.start("chase")
    if action == "lead":
        return lead(revision, quotation, request)
    if action == "tickets":
        # 只读清单，供本机预检核对审核单与本地制作记录是否对得上。
        frappe.only_for("Ordos Expert")
        if not frappe.db.exists("DocType", "Ordos Review"):
            return []
        return [
            dict(
                ticket=r.name,
                stage=r.stage,
                state=r.workflow_state,
                revision=r.revision,
                test=(r.brief or "").startswith(QA),
            )
            for r in frappe.get_all(
                "Ordos Review",
                fields=["name", "stage", "workflow_state", "revision", "brief"],
                order_by="creation",
            )
        ]
    frappe.only_for("Manufacturing User")
    # 上架商品的故事片只审内容。商品名用于展示，与工厂款版和封样无关。
    if action == "expert" and request.get("film"):
        stage = {"脚本": "S", "成片": "V"}.get(request.get("stage"))
        if (
            not stage
            or not re.fullmatch(r"[a-f0-9]{12}", str(request["film"]))
            or not re.fullmatch(r"RV-[a-f0-9]{12}-[1-9]\d{0,8}-" + stage, request["ticket"])
            or not (revision and len(revision) <= 60)
            or frappe.db.exists("Cashmere Revision", revision)
        ):
            frappe.throw("店铺故事片只能送审本片的脚本或成片，不关联工厂款版")
        return _expert(revision, request)
    if not frappe.db.exists("Cashmere Revision", revision):
        frappe.throw("未知款版")
    doc = frappe.get_doc("Cashmere Revision", revision)
    doc.check_permission("read")
    sealed = doc.docstatus == 1
    # 工艺台六关：只认写着当前图纸校验值的专家通过单；下一步按卡住的那一关说。
    from cashmere_hub import craft as steps

    craft = steps.approved(doc) if frappe.db.exists("DocType", "Ordos Review") else []
    base = dict(
        source=frappe.local.site,
        revision=revision,
        sealed=sealed,
        craft=craft,
        next=steps.next_step(doc),
        length_mm=doc.length_mm,
        image=doc.image_path,
        cad=doc.cad_path,
        as_of=str(today or frappe.utils.today()),
        demo=True,
    )
    if action == "expert":
        return _expert(revision, request)
    if action == "order":
        # 接单排产只给计划岗：报价生效、销售订单、工单草稿、采购申请草稿一次落齐。
        if frappe.session.user != PLANNER:
            frappe.throw("仅计划岗接单排产")
        if not re.fullmatch("[a-f0-9]{32}", request["id"]):
            frappe.throw("无效请求")
        draft = frappe.db.get_value(
            "Quotation", {"title": "询单 " + request["id"][:8] + " / " + revision}, "name"
        )
        if not draft:
            frappe.throw("这条询单还没有报价草稿，先交给销售")
        with frappe.cache.lock("ordos-order-" + request["id"], timeout=50):
            return dict(
                accept(
                    draft,
                    revision,
                    early or [],
                    today=today,
                    need_by=request.get("need_by") or None,
                ),
                quotation=draft,
            )
    if action == "studio":
        from cashmere_hub.studio import routes

        return dict(routes(revision), next=base["next"])
    if action == "revision":
        return base
    if action == "cad_preview":
        # 版师助理（AI）提请改版：只排预览，版师在工艺台确认后才提交。
        return steps.ai_preview(revision)
    if action == "capacity":
        return dict(
            base,
            **preview(
                quotation,
                revision,
                early or [],
                matrix=request,
                today=today,
                need_by=need_by,
            ),
        )
    frappe.throw("未知动作")


def _expert(revision, request):
    name = request["ticket"]
    if not frappe.db.exists("Ordos Review", name):
        doc = frappe.get_doc(
            dict(
                doctype="Ordos Review",
                ticket=name,
                revision=revision,
                stage=request["stage"],
                brief=request["brief"],
            )
        ).insert()
        frappe.db.commit()
    else:
        doc = frappe.get_doc("Ordos Review", name)
    doc.check_permission("read")
    return dict(
        ticket=name,
        todo=frappe.db.get_value(
            "ToDo",
            {
                "reference_type": "Ordos Review",
                "reference_name": doc.name,
                "allocated_to": "review@ordos.example",
            },
            "name",
        ),
        stage=doc.stage,
        state=doc.workflow_state,
        opinion=doc.opinion or "",
        by=doc.modified_by,
    )


def lead(revision, quotation, request):
    """批发询单交销售并建报价草稿；定制意向交版师。重复转交返回原记录；定制的待办还开着就换成最新的草稿。"""
    user = frappe.session.user
    kind = (request or {}).get("kind")
    if user not in (SALES, DESIGNER) or (kind == "定制") != (user == DESIGNER):
        frappe.throw("仅销售岗接批发询单，仅版师接定制意向")
    if not re.fullmatch("[a-f0-9]{32}", request["id"]):
        frappe.throw("无效请求")
    if not frappe.db.exists("Cashmere Revision", revision):
        frappe.throw("未知款版")
    key = revision + " / " + request["id"]
    title = "询单 " + request["id"][:8] + " / " + revision
    text = key + " / " + frappe.utils.escape_html(request["summary"])
    tail = " / 如需改版，新建版次并把来源版选为 " + revision if kind == "定制" else ""
    with frappe.cache.lock("ordos-" + request["id"], timeout=30):
        existing = frappe.db.exists("ToDo", {"description": ["like", key + "%"]})
        if existing:
            # 实物尺寸常在转交之后才量到，重算过的草稿要跟到版师手上。
            todo = frappe.get_doc("ToDo", existing)
            if tail and todo.status == "Open" and todo.description != text + tail:
                todo.description = text + tail
                todo.save()
                frappe.db.commit()
            return {
                "todo": existing,
                "quotation": frappe.db.get_value("Quotation", {"title": title}, "name"),
            }
        draft = None
        matrix = request.get("matrix")
        if matrix:
            party = "试衣间询单 " + request["id"][:8]
            lead_name = frappe.db.get_value("Lead", {"lead_name": party}, "name")
            if not lead_name:
                lead_name = (
                    frappe.get_doc(dict(doctype="Lead", lead_name=party)).insert().name
                )
            day = frappe.utils.today()
            q = frappe.copy_doc(frappe.get_doc("Quotation", find(quotation)))
            q.update(
                dict(
                    quotation_to="Lead",
                    party_name=lead_name,
                    title=title,
                    transaction_date=day,
                    valid_till=frappe.utils.add_days(day, 14),
                    payment_schedule=[],
                    payment_terms_template=None,
                    terms="试衣间询单草稿，单价沿用模板假设价。未封样不得对外报价或投产。"
                    + ("客户期望交期 " + request["need_by"] if request.get("need_by") else ""),
                )
            )
            if not set(matrix) <= {r.item_code for r in q.items}:
                frappe.throw("基础款配比不匹配")
            q.items = [r for r in q.items if matrix.get(r.item_code)]
            for r in q.items:
                r.qty = matrix[r.item_code]
            draft = q.insert().name
        if draft:
            text += " / 报价草稿 " + draft
        doc = frappe.get_doc(
            dict(
                doctype="ToDo",
                description=text + tail,
                allocated_to=user,
                status="Open",
                reference_type="Cashmere Revision",
                reference_name=revision,
            )
        ).insert()
        frappe.db.commit()
        return {"todo": doc.name, "quotation": draft}
