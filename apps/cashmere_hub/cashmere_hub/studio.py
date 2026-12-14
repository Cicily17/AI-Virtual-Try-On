"""Read submitted BOM routes in the user's Frappe permission context."""
import frappe


@frappe.whitelist()
def routes(revision="C01-V1"):
    frappe.only_for(["Manufacturing User", "Manufacturing Manager", "System Manager"])
    doc = frappe.get_doc("Cashmere Revision", revision)
    doc.check_permission("read")
    items = frappe.get_list(
        "Item",
        filters={"custom_cashmere_revision": revision},
        pluck="name",
        limit_page_length=0,
    )
    rows = []
    for name in (
        frappe.get_list(
            "BOM",
            filters=dict(item=["in", items], docstatus=1, is_active=1, is_default=1),
            pluck="name",
            order_by="item",
            limit_page_length=0,
        )
        if items
        else []
    ):
        bom = frappe.get_doc("BOM", name)
        bom.check_permission("read")
        steps = []
        for op in bom.operations:
            station = frappe.get_doc("Workstation", op.workstation)
            station.check_permission("read")
            steps.append(
                dict(
                    name=op.operation,
                    station=station.name,
                    minutes=op.time_in_mins / bom.quantity,
                    capacity=station.production_capacity,
                )
            )
        rows.append(
            dict(
                item=bom.item,
                bom=name,
                steps=steps,
                yarn=[
                    dict(code=r.item_code, qty=r.qty / bom.quantity, unit=r.uom)
                    for r in bom.items
                ],
            )
        )
    return dict(
        revision=revision, sealed=doc.docstatus == 1, length=doc.length_mm, rows=rows
    )
