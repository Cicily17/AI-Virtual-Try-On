import uuid
from unittest.mock import patch
import frappe
from cashmere_hub.bridge import execute
from frappe.model.workflow import apply_workflow, get_transitions

assert frappe.local.site == "c01-ordos-7b29.lab.localhost"
for action, target in [("审核通过", "专家通过"), ("退回修改", "退回修改")]:
    try:
        frappe.set_user("planner@ordos.example")
        t = frappe.get_doc(
            dict(
                doctype="Ordos Review",
                ticket="TEST-" + frappe.generate_hash(length=10),
                stage="工艺",
                revision="C01-V1",
                brief="测试",
            )
        ).insert()
        assert t.workflow_state == "待专家审核"
        assert not get_transitions(t)
        frappe.set_user("review@ordos.example")
        d = frappe.get_doc("Ordos Review", t.name)
        assert not get_transitions(d)
        d.opinion = "仅回滚测试"
        d.save()
        apply_workflow(d, action)
        assert d.reload().workflow_state == target
        print(target, "OK")
    finally:
        frappe.db.rollback()

# 走真实的 Frappe 文档、权限和待办逻辑，禁止业务入口在测试中提交。
for stage, suffix, film in (
    ("脚本", "S", True),
    ("成片", "V", True),
    ("工艺", "P", False),
    ("工艺", "P", True),
):
    ticket = f"RV-{uuid.uuid4().hex[:12]}-1-{suffix}"
    req = dict(ticket=ticket, stage=stage, brief="【回归测试】送审事务回滚")
    revision = "C01-V1"
    if film:
        req["film"] = uuid.uuid4().hex[:12]
        revision = "店铺商品 · 围巾"
    try:
        frappe.set_user("planner@ordos.example")
        with patch.object(frappe.db, "commit"):
            if film and stage == "工艺":
                try:
                    execute("expert", revision=revision, request=req)
                except frappe.ValidationError as exc:
                    assert "店铺故事片" in str(exc)
                else:
                    raise AssertionError("故事片不能送工艺审核")
            else:
                saved = execute("expert", revision=revision, request=req)
                assert saved["todo"] and saved["state"] == "待专家审核"
                assert execute("expert", revision=revision, request=req) == saved
                frappe.set_user("review@ordos.example")
                row, = [r for r in execute("tickets") if r["ticket"] == ticket]
                assert row["test"] and row["revision"] == revision and row["stage"] == stage
                d = frappe.get_doc("Ordos Review", ticket)
                d.opinion = "仅测试，回滚"
                d.save()
                apply_workflow(d, "退回修改")
                assert frappe.db.get_value("ToDo", saved["todo"], "status") == "Closed"
    finally:
        frappe.db.rollback()
    assert not frappe.db.exists("Ordos Review", ticket)
    print(revision, stage, "验证后回滚 OK")
