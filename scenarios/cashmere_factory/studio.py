"""工艺管理装进 ERP：版次单的表单和列表、「工艺管理」工作区，保留样厂工作区的其他定制。"""
import json
import frappe

assert frappe.local.site == "c01-ordos-7b29.lab.localhost"
# 原「羊绒工艺台」自造页面撤掉，工艺管理改用 ERP 标准界面（工作区、列表、版次单）。
# 标准页面只有开发模式能走 delete_doc 删，这里直接删记录和它的角色行（代码目录由 craft.sh 清掉）。
if frappe.db.exists("Page", "cashmere-studio"):
    frappe.db.delete("Has Role", {"parenttype": "Page", "parent": "cashmere-studio"})
    frappe.db.delete("Page", {"name": "cashmere-studio"})
# 工艺台：版次单加图纸、横机、打样字段；版师可建新版次，专家可读款版。
frappe.reload_doc("cashmere_hub", "doctype", "cashmere_revision", force=True)
# 专家从审核单打开款版时要看到工位（工时、工位数）。
if frappe.db.exists("Role", "Ordos Expert") and not frappe.db.exists(
    "Custom DocPerm", {"parent": "Workstation", "role": "Ordos Expert"}
):
    from frappe.permissions import add_permission

    add_permission("Workstation", "Ordos Expert", 0)
if frappe.db.exists("Workspace", "绒序样厂"):
    workspace = frappe.get_doc("Workspace", "绒序样厂")
    blocks = json.loads(workspace.content)
    # 工艺管理是侧栏里单独的工作区，样厂工作区不再放旧页面的快捷方式。
    old = [s.label for s in workspace.shortcuts if s.link_to == "cashmere-studio"]
    workspace.set("shortcuts", [s for s in workspace.shortcuts if s.link_to != "cashmere-studio"])
    blocks = [b for b in blocks if not (b.get("type") == "shortcut" and b["data"].get("shortcut_name") in old)]
    for label, kind, link in [
        ("专家审核", "DocType", "Ordos Review"),
    ]:
        if not any(s.link_to == link for s in workspace.shortcuts):
            workspace.append("shortcuts", dict(label=label, type=kind, link_to=link))
            blocks.insert(
                0, dict(type="shortcut", data=dict(shortcut_name=label, col=3))
            )
    # 没变化就不重存：服务器上 frappe 程序比数据库旧，工作区一存就报错。
    if old or blocks != json.loads(workspace.content):
        workspace.content = json.dumps(blocks, ensure_ascii=False)
        workspace.save()
frappe.db.commit()

# 工艺管理工作区：按岗位数谁在等什么，下面是在开发的版次和相关单据。版次单本身是干活的地方。
VIEW = ["System Manager", "Manufacturing Manager", "Manufacturing User", "Cashmere Patternmaker", "Ordos Expert"]
RV = "Cashmere Revision"
cards = [
    ("版师待办", [[RV, "craft_owner", "like", "%版师%", False], [RV, "docstatus", "=", 0, False]], "#E8590C"),
    ("计划员待办", [[RV, "craft_owner", "like", "%计划员%", False], [RV, "docstatus", "=", 0, False]], "#E8590C"),
    ("待专家审核", [[RV, "craft_status", "=", "待专家审核", False]], "#2490EF"),
    ("车间打样", [[RV, "craft_status", "in", ["待打样", "打样不合格"], False]], "#E8590C"),
    ("待封样", [[RV, "craft_status", "=", "待封样", False]], "#7C3AED"),
    ("已封样", [[RV, "craft_status", "=", "已封样", False]], "#29CD42"),
]
for label, filters, color in cards:
    values = dict(
        type="Document Type",
        document_type=RV,
        function="Count",
        filters_json=json.dumps(filters, ensure_ascii=False),
        color=color,
        is_public=1,
        module="Cashmere Hub",
        show_percentage_stats=0,
    )
    if frappe.db.exists("Number Card", label):
        frappe.get_doc("Number Card", label).update(values).save(ignore_permissions=True)
    else:
        frappe.get_doc(dict(doctype="Number Card", name=label, label=label, **values)).insert(ignore_permissions=True)

shortcuts = [
    ("版次单", RV, '{"docstatus": 0}', "{} 个在开发"),
    ("工艺审核单", "Ordos Review", '{"stage": "工艺", "workflow_state": "待专家审核"}', "{} 张待审"),
    ("用纱清单", "BOM", '{"docstatus": 0}', "{} 张草稿"),
    ("成品料号", "Item", None, None),
    ("款式", "Cashmere Style", None, None),
]
head = lambda text: dict(type="header", data=dict(text=f'<span class="h4"><b>{text}</b></span>', col=12))
content = (
    [head("谁在等什么")]
    + [dict(type="number_card", data=dict(number_card_name=label, col=2)) for label, _, _ in cards]
    + [dict(type="spacer", data=dict(col=12)), head("在开发的版次")]
    + [dict(type="quick_list", data=dict(quick_list_name="在开发的版次", col=12))]
    + [dict(type="spacer", data=dict(col=12)), head("单据")]
    + [dict(type="shortcut", data=dict(shortcut_name=label, col=3)) for label, *_ in shortcuts]
)
values = dict(
    label="工艺管理",
    title="工艺管理",
    module="Cashmere Hub",
    public=1,
    is_hidden=0,
    icon="tool",
    content=json.dumps(content, ensure_ascii=False),
)
ws = frappe.get_doc("Workspace", "工艺管理") if frappe.db.exists("Workspace", "工艺管理") else frappe.new_doc("Workspace")
same = json.loads(ws.content or "[]") == content and [x.label for x in ws.shortcuts] == [x[0] for x in shortcuts]
ws.update(values)
ws.set("number_cards", [dict(number_card_name=label, label=label) for label, _, _ in cards])
ws.set(
    "shortcuts",
    [dict(type="DocType", link_to=dt, label=label, stats_filter=f, format=fmt, doc_view="List") for label, dt, f, fmt in shortcuts],
)
ws.set(
    "quick_lists",
    [dict(document_type=RV, label="在开发的版次", quick_list_filter=json.dumps([[RV, "docstatus", "=", 0, False]]))],
)
ws.set("roles", [dict(role=r) for r in VIEW])
if not same:
    ws.save(ignore_permissions=True) if not ws.is_new() else ws.insert(ignore_permissions=True)

# 侧栏和标题里的单据名用中文。
for source, target in [("Cashmere Revision", "版次单"), ("Cashmere Style", "款式")]:
    if not frappe.db.exists("Translation", dict(language="zh", source_text=source)):
        frappe.get_doc(dict(doctype="Translation", language="zh", source_text=source, translated_text=target)).insert(ignore_permissions=True)

# 新加的工艺状态按现有单据算一遍（连不上制版服务时只按 ERP 记录算）。
from cashmere_hub import craft

print(craft._refresh_all())
frappe.db.commit()
