"""比赛站岗位账号。可重复执行：缺什么补什么，不改已有口令。"""
import frappe

assert frappe.local.site == "c01-ordos-7b29.lab.localhost"
SEAL = "Cashmere Patternmaker"
if not frappe.db.exists("Role", SEAL):
    frappe.get_doc(dict(doctype="Role", role_name=SEAL, desk_access=1)).insert()
# 版师是唯一能封样的岗位；封样权限来自款版单据定义，重载后生效。
frappe.reload_doc("cashmere_hub", "doctype", "cashmere_revision", force=True)
users = [
    ("planner", "青川计划", ["Sales User", "Manufacturing User", "Stock User"]),
    ("buyer", "青川采购", ["Purchase User", "Stock User", "Flow User"]),
    ("sales", "青川销售", ["Sales User"]),
    ("review", "青川复核", ["Purchase Manager"]),
    ("designer", "青川版师", ["Manufacturing User", SEAL]),
]
for code, title, roles in users:
    email = code + "@ordos.example"
    if not frappe.db.exists("User", email):
        frappe.get_doc(
            dict(
                doctype="User",
                email=email,
                first_name=title,
                send_welcome_email=0,
                roles=[dict(role=r) for r in roles],
            )
        ).insert()
    else:
        frappe.get_doc("User", email).add_roles(*roles)
    print(email, set(roles) <= set(frappe.get_roles(email)))
# 没有网页口令的岗位沿用采购岗已有的实验室口令（只复制口令摘要，不读明文）。
source = frappe.db.sql(
    "select password, encrypted from `__Auth` where doctype='User' and name=%s and fieldname='password'",
    "buyer@ordos.example",
)
for code, _, _ in users:
    email = code + "@ordos.example"
    if source and not frappe.db.sql(
        "select 1 from `__Auth` where doctype='User' and name=%s and fieldname='password'",
        email,
    ):
        frappe.db.sql(
            "insert into `__Auth` (doctype, name, fieldname, password, encrypted) values ('User', %s, 'password', %s, %s)",
            (email, *source[0]),
        )
        print(email, "已可登录，口令同采购岗")
print(
    "版师可封样",
    bool(frappe.has_permission("Cashmere Revision", "submit", user="designer@ordos.example")),
)
