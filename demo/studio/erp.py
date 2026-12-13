"""由 run.py 在比赛站执行。只允许 C01-V1 模拟草稿。"""
import frappe,json
frappe.init("c01-ordos-7b29.lab.localhost")
frappe.connect()
frappe.set_user("Administrator")
def save(dt,**kw):
    return frappe.get_doc(dict(doctype=dt,**kw)).insert()
def draft(dt,key,value,lines,**kw):
    old=frappe.get_all(dt,filters={key:value},pluck='name')
    assert len(old)<=1
    doc=frappe.get_doc(dt,old[0]) if old else save(dt,items=lines,**{key:value},**kw)
    assert doc.docstatus==0
    assert sorted((r.item_code,r.qty) for r in doc.items)==sorted((r['item_code'],r['qty']) for r in lines)
    return doc.name

def sync(data):
    assert data["款版"]=="C01-V1" and data["询单"]=="RFQ-01" and data["模拟"]
    company=frappe.db.get_value("Company",{},"name")
    wh=frappe.db.get_value("Warehouse",dict(company=company,is_group=0),"name")
    customer="云杉服饰（虚构）"
    if not frappe.db.exists("Customer",customer):
        save("Customer",customer_name=customer,customer_type="Company",
             customer_group=frappe.db.get_value("Customer Group",{"is_group":0},"name"),
             territory=frappe.db.get_value("Territory",{"is_group":0},"name"))
    def item(code,unit):
        if not frappe.db.exists("Item",code):
            save("Item",item_code=code,item_name=code,item_group="Products",stock_uom=unit,
                 item_defaults=[dict(company=company,default_warehouse=wh)])
        return code
    sales=[dict(item_code=item(r["物料"]+"-V1","Nos"),qty=r["数量"],rate=480) for r in data["建议工单"]]
    buy=[dict(item_code=item("C01-纱-"+k,"Kg"),qty=v,warehouse=wh,schedule_date="2026-12-17") for k,v in data["新购kg"].items()]
    tag="RFQ-01 / C01-V1 / 620 mm / 未封样 / 模拟"
    q=draft("Quotation","title",tag,sales,company=company,quotation_to="Customer",party_name=customer,
            transaction_date="2026-12-12",valid_till="2026-12-26",terms="仅作测算，每件480元为假设价。不得对外发送或投产。")
    m=draft("Material Request","title",tag,buy,company=company,material_request_type="Purchase",
            transaction_date="2026-12-12",schedule_date="2026-12-17")
    return dict(company=company,quotation=q,request=m)
try:
    output=sync(payload)
    frappe.db.commit()
    print(json.dumps(output,ensure_ascii=False))
except Exception:
    frappe.db.rollback()
    raise
finally:
    frappe.destroy()
