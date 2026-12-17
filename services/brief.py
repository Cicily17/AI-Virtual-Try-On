"""组织者内部简报，直接输出 WordprocessingML，兼容 Linux 和 macOS。"""

import io
import re
import zipfile
from xml.sax.saxutils import escape

TYPES = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
RELS = """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


def paragraph(text, size=22, color="263E36", bold=False, before=0):
    clean = escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(text)))
    weight = "<w:b/>" if bold else ""
    return (
        f'<w:p><w:pPr><w:spacing w:before="{before}" w:after="95" w:line="340" w:lineRule="auto"/></w:pPr>'
        f'<w:r><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="Microsoft YaHei"/>{weight}'
        f'<w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr>'
        f'<w:t xml:space="preserve">{clean}</w:t></w:r></w:p>'
    )


def describe(row):
    return "　".join(f"{k} {v}" for k, v in row.items()) or "暂无记录"


def render(m, base, fast, factory, deadline):
    def heading(text):
        return paragraph(text, 27, "1C5A4A", True, 180)

    def plan(name, data):
        need = "、".join(f"{k} {v} kg" for k, v in data["kg"].items()) or "无"
        return paragraph(f"{name}　预计完工 {data['finish']}　补纱 {need}")

    approved = "已封样" if base["sealed"] else "未封样，禁止放行"
    lines = [
        paragraph("绒序  /  经营与交期复核", 36, "15463B", True),
        paragraph(
            f"{m['款版']}　·　{factory}模拟订单　·　基准日 {base['as_of']}　·　内部草稿",
            20,
            "687972",
        ),
        heading("一　销售复核　RFQ-01"),
        paragraph(
            f"模拟数量 {sum(base['orders'].values()):g} 件　客户期望 {deadline}　{approved}"
        ),
        plan("普通方案", base),
        plan("加急方案", fast),
        paragraph("完工不含打样和运输，请另行确认到货时间。", 20, "9C602A"),
        heading("二　试衣与渠道"),
        paragraph(
            f"本站累计　入驻商户 {m['入驻商户']}　今日试穿积分余量 {m['今日试穿积分余量']}"
        ),
        paragraph("试衣间　" + describe(m["事件次数"])),
        paragraph(
            "询单　"
            + describe({k: m["询单"].get(k, 0) for k in ("批发", "定制", "优惠")})
        ),
        paragraph(
            f"已导入订单 {m['已导入订单']}　已归因 {m['已归因']}　未归因 {m['未归因']}　净成交 {m['净成交元']:.2f} 元"
            if m["已导入订单"]
            else "尚未导入授权渠道订单，无法判断成交金额与归因。"
        ),
        paragraph("回放和商品点击不计作支付。", 20, "687972"),
        heading("三　待办"),
        paragraph("采购核实各色到料。版师核实样衣。销售另行确认到货时间。"),
    ]
    if m["来源"]:
        lines.append(heading("附　来源明细"))
        lines.extend(
            paragraph(f"{key}　{describe(row)}") for key, row in m["来源"].items()
        )
    xml = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + "".join(lines)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1280" w:bottom="1280" '
        'w:left="1320" w:right="1320" w:header="600" w:footer="600" w:gutter="0"/></w:sectPr></w:body></w:document>'
    )
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as doc:
        doc.writestr("[Content_Types].xml", TYPES)
        doc.writestr("_rels/.rels", RELS)
        doc.writestr("word/document.xml", xml)
    return target.getvalue()
