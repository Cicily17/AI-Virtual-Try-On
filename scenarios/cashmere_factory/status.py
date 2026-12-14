"""看演示走到哪一步：封样、报价、销售订单、工单、采购申请。只读。"""
import frappe

assert frappe.local.site == "c01-ordos-7b29.lab.localhost"
for r in frappe.get_all("Cashmere Revision", fields=["name", "docstatus"], order_by="name"):
    print("款版", r.name, "已封样" if r.docstatus == 1 else "未封样")
print(
    "工艺审核",
    {
        r.name: r.workflow_state
        for r in frappe.get_all(
            "Ordos Review", filters={"stage": "工艺"}, fields=["name", "workflow_state"]
        )
    },
)
for dt in ("Lead", "Quotation", "Sales Order", "Work Order", "Material Request"):
    rows = frappe.get_all(dt, fields=["name", "docstatus"], order_by="creation")
    print(dt, len(rows), "张", " ".join(f"{r.name}({'草稿' if r.docstatus == 0 else '已生效'})" for r in rows))
print("在途到货", frappe.get_all("Purchase Order Item", fields=["parent", "schedule_date"], as_list=True))
frappe.db.rollback()
