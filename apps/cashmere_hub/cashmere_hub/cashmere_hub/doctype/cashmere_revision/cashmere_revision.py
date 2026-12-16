import frappe
from frappe.model.document import Document


def _same(value):
    """表单回传的空值和数字写法不一，比较前统一。"""
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)):
        return "" if value == 0 else repr(float(value))
    return str(value)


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
        # 图纸记录和打样实测只能经版次单上的工艺按钮写（那边先核对、再直接写库），表单和接口改不了。
        guarded = (
            "cad_project",
            "cad_revision",
            "cad_hash",
            "cad_record",
            "cad_files",
            "sample_length_mm",
            "sample_width_mm",
            "sample_weight_g",
            "sample_note",
            "sample_cad_hash",
        )
        if (old and any(_same(old.get(k)) != _same(self.get(k)) for k in guarded)) or (
            not old and any(_same(self.get(k)) for k in guarded)
        ):
            frappe.throw("图纸记录和打样实测只能用版次单上的工艺按钮写入")
        if not old and self.previous_revision:
            same = frappe.db.get_value(
                "Cashmere Revision",
                self.previous_revision,
                ["length_mm", "width_mm", "sleeve_mm", "top_mm"],
            )
            if same and tuple(same) == (self.length_mm, self.width_mm, self.sleeve_mm, self.top_mm):
                frappe.throw("尺寸和来源版一样，不用新建版次")

    def before_submit(self):
        # 封样按六关检查：图纸入档且没再改动、每个规格有生效用纱清单、
        # 带当前图纸校验值的工艺审核已通过（版师意见写明单号）、打样实测在允差内。
        from cashmere_hub.craft import seal_check

        seal_check(self)

    def on_update(self):
        # 工艺状态只是六关的快照，保存后重算（不改版本参数）。
        from cashmere_hub.craft import touch

        touch(self)

    def on_submit(self):
        from cashmere_hub.craft import touch

        touch(self)
        self.add_comment("Info", "封样：" + (self.review_note or ""))

    def on_cancel(self):
        from cashmere_hub.craft import touch

        touch(self)
