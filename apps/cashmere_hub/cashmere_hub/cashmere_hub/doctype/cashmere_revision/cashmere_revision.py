import re

import frappe
from frappe.model.document import Document


class CashmereRevision(Document):
    def validate(self):
        prefix = self.style + "-V"
        if (
            not self.revision_code.startswith(prefix)
            or not self.revision_code[len(prefix) :].isdigit()
        ):
            frappe.throw("款版格式应为款号-V数字")
        if min(self.length_mm, self.width_mm, self.sleeve_mm, self.top_mm) <= 0:
            frappe.throw("尺寸必须大于零")
        if self.previous_revision:
            prev = frappe.get_doc("Cashmere Revision", self.previous_revision)
            if prev.style != self.style or prev.name == self.revision_code:
                frappe.throw("来源版必须属于同一款且不能指向自己")
            for field in ("cad_path", "dxf_path", "image_path"):
                if self.get(field) and self.get(field) == prev.get(field):
                    frappe.throw("新版本不能直接沿用旧版附件")
        old = self.get_doc_before_save()
        if old and any(
            old.get(k) != self.get(k)
            for k in (
                "style",
                "revision_code",
                "previous_revision",
                "sample_size",
                "length_mm",
                "width_mm",
                "sleeve_mm",
                "top_mm",
                "cad_path",
                "dxf_path",
            )
        ):
            frappe.throw("版本参数已冻结，请建立新版本")

    def before_submit(self):
        if not self.review_note or not self.image_path:
            frappe.throw("封样须有版师意见及商品图")
        # 工艺专家通过后才能封样：版师意见里要写明依据的工艺审核单号。
        if frappe.db.exists("DocType", "Ordos Review"):
            for ticket in re.findall(r"RV-[a-f0-9]{12}-\d+-P", self.review_note):
                row = frappe.db.get_value(
                    "Ordos Review",
                    ticket,
                    ["stage", "workflow_state", "revision", "brief"],
                    as_dict=True,
                )
                if (
                    row
                    and (row.stage, row.workflow_state, row.revision)
                    == ("工艺", "专家通过", self.name)
                    and not (row.brief or "").startswith("【回归测试】")
                ):
                    return
            frappe.throw("封样须在版师意见中写明本款版已通过的工艺审核单号（RV-…-P）")
