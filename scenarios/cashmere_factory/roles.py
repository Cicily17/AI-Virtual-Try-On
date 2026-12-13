import frappe
assert frappe.local.site=="c01-ordos-7b29.lab.localhost"
for code,title,roles in [
 ("planner","青川计划",["Sales User","Manufacturing User","Stock User"]),
 ("buyer","青川采购",["Purchase User","Stock User","Flow User"]),
 ("sales","青川销售",["Sales User"]),
 ("review","青川复核",["Purchase Manager"])]:
    email=code+"@ordos.example"
    if not frappe.db.exists("User",email):
        frappe.get_doc(dict(doctype="User",email=email,first_name=title,send_welcome_email=0,
                            roles=[dict(role=r) for r in roles])).insert()
    print(email,set(roles)<=set(frappe.get_roles(email)))
