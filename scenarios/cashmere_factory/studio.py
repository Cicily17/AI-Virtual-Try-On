"""Install the native page and keep existing workspace customizations."""
import json
import frappe

assert frappe.local.site == "c01-ordos-7b29.lab.localhost"
frappe.reload_doc("cashmere_hub", "page", "cashmere_studio", force=True)
if frappe.db.exists("Workspace", "绒序样厂"):
    workspace = frappe.get_doc("Workspace", "绒序样厂")
    blocks = json.loads(workspace.content)
    for label, kind, link in [
        ("羊绒工艺台", "Page", "cashmere-studio"),
        ("专家审核", "DocType", "Ordos Review"),
    ]:
        if not any(s.link_to == link for s in workspace.shortcuts):
            workspace.append("shortcuts", dict(label=label, type=kind, link_to=link))
            blocks.insert(
                0, dict(type="shortcut", data=dict(shortcut_name=label, col=3))
            )
    workspace.content = json.dumps(blocks, ensure_ascii=False)
    workspace.save()
frappe.db.commit()
