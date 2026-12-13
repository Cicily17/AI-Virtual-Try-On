app_name = "cashmere_hub"
app_title = "Cashmere Hub"
app_publisher = "Ordos MVP"
app_description = "羊绒款式和版次"
app_email = "demo@example.com"
app_license = "MIT"
doc_events = {
    "Ordos Review": {"on_update": "cashmere_hub.reviews.route"},
    "Work Order": {"before_submit": "cashmere_hub.planning.check_release"},
    "Sales Order": {"before_submit": "cashmere_hub.planning.check_release"},
}
