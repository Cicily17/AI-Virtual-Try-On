app_name = "cashmere_hub"
app_title = "Cashmere Hub"
app_publisher = "Ordos MVP"
app_description = "羊绒款式和版次"
app_email = "demo@example.com"
app_license = "MIT"
doc_events = {
    # 工艺审核单、用纱清单一变，版次单上的工艺状态跟着重算（cashmere_hub.craft）。
    "Ordos Review": {"on_update": ["cashmere_hub.reviews.route", "cashmere_hub.craft.on_review"]},
    "BOM": {
        "after_insert": "cashmere_hub.craft.on_bom",
        "on_submit": "cashmere_hub.craft.on_bom",
        "on_cancel": "cashmere_hub.craft.on_bom",
        "after_delete": "cashmere_hub.craft.on_bom",
    },
    "Work Order": {"before_submit": "cashmere_hub.planning.check_release"},
    "Sales Order": {"before_submit": "cashmere_hub.planning.check_release"},
}
# 图纸在 ERP 外被改时，版次列表上的工艺状态最迟一小时跟上。
scheduler_events = {"hourly": ["cashmere_hub.craft.refresh_all_job"]}
