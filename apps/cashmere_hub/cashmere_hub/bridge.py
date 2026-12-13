"""固定比赛站的 Frappe 业务入口，不开放任意方法调用。"""
import frappe
from cashmere_hub.planning import preview
from ai_tasks import api
from ai_tasks.buying import set_expected_date


def execute(action, revision="C01-V1", early=None, request=None):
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
        if frappe.session.user != "sales@ordos.example":
            frappe.throw("仅销售岗")
        import re

        if not re.fullmatch("[a-f0-9]{32}", request["id"]):
            frappe.throw("无效请求")
        key = "C01-V1 / " + request["id"]
        with frappe.cache.lock("ordos-" + request["id"], timeout=30):
            existing = frappe.db.exists("ToDo", {"description": ["like", key + "%"]})
            if existing:
                return {"todo": existing}
            text = key + " / " + frappe.utils.escape_html(request["summary"])
            doc = frappe.get_doc(
                dict(
                    doctype="ToDo",
                    description=text,
                    allocated_to=frappe.session.user,
                    status="Open",
                    reference_type="Cashmere Revision",
                    reference_name="C01-V1",
                )
            ).insert()
            frappe.db.commit()
            return {"todo": doc.name}
    frappe.only_for("Manufacturing User")
    if revision not in ("C01-V1", "C01-V2"):
        frappe.throw("未知款版")
    doc = frappe.get_doc("Cashmere Revision", revision)
    doc.check_permission("read")
    base = dict(
        source=frappe.local.site,
        revision=revision,
        sealed=doc.docstatus == 1,
        length_mm=doc.length_mm,
        image=doc.image_path,
        cad=doc.cad_path,
        as_of="2026-12-12",
        demo=True,
    )
    if action == "expert":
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
    if action == "revision":
        return base
    if action == "capacity":
        if not set(early or []) <= {"燕麦", "灰"}:
            frappe.throw("未知颜色")
        return dict(
            base, **preview("QUO-26-00001", revision, early or [], matrix=request)
        )
    frappe.throw("未知动作")
