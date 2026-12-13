"""Route each competition review to the expert inbox without sending messages."""
import frappe


def route(doc, method=None):
    if frappe.local.site != "c01-ordos-7b29.lab.localhost":
        return
    who = "review@ordos.example"
    filters = dict(
        reference_type="Ordos Review", reference_name=doc.name, allocated_to=who
    )
    todo = frappe.db.get_value("ToDo", filters, ["name", "status"], as_dict=True)
    if doc.workflow_state == "待专家审核" and not todo:
        todo = frappe.get_doc(
            dict(
                doctype="ToDo",
                **filters,
                description=f"{doc.revision} · {doc.stage}待审核 · {doc.name}",
            )
        ).insert()
    elif (
        doc.workflow_state in ("专家通过", "退回修改")
        and todo
        and todo.status == "Open"
    ):
        task = frappe.get_doc("ToDo", todo.name)
        task.status = "Closed"
        task.save()
    return todo.name if todo else None
