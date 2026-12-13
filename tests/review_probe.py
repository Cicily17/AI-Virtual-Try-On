import frappe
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
