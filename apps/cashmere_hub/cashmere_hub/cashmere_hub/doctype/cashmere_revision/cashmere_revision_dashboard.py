"""版次单的「关联」页签：本版的成品料号、工艺审核单，以及从它改出去的新版次。"""


def get_data():
    return {
        "fieldname": "revision",
        "non_standard_fieldnames": {
            "Item": "custom_cashmere_revision",
            "Cashmere Revision": "previous_revision",
        },
        "transactions": [
            {"label": "成品与审核", "items": ["Item", "Ordos Review"]},
            {"label": "改款", "items": ["Cashmere Revision"]},
        ],
    }
