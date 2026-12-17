// 把一份中文 markdown 排成能打印、能手填的 Word。只认标题、段落、**粗体**、编号和圆点列表、表格。
// 运行：NODE_PATH=<装了 docx 的 node_modules> node md2docx.js ../../工艺对接记录.md ../../工艺对接记录.docx
const fs = require("fs");
const { AlignmentType, BorderStyle, Document, Footer, HeightRule, LevelFormat, Packer, PageNumber, Paragraph, ShadingType, Table, TableCell, TableRow, TextRun, VerticalAlign, WidthType } = require("docx");
const [from, to] = process.argv.slice(2);
const FONT = { ascii: "Calibri", hAnsi: "Calibri", eastAsia: "Microsoft YaHei", cs: "Calibri" };
const WIDE = 11906 - 2 * 1134; // A4，页边 2 厘米
const runs = (t, o = {}) => t.split(/(\*\*[^*]+\*\*)/).filter(Boolean).map((x) => new TextRun(x.startsWith("**") ? { text: x.slice(2, -2), bold: true, ...o } : { text: x, ...o }));
const cells = (line) => line.trim().replace(/^\||\|$/g, "").split("|").map((x) => x.trim());
const len = (t) => [...t.replace(/\*\*/g, "")].reduce((n, c) => n + (c.charCodeAt(0) > 255 ? 1 : 0.55), 0);
const line = { style: BorderStyle.SINGLE, size: 4, color: "B9C1BB" };
const borders = { top: line, bottom: line, left: line, right: line };

function table(rows) {
  const head = rows[0], body = rows.slice(1), n = head.length;
  const blank = head.map((_, i) => body.every((r) => !r[i]));
  const fill = blank.some(Boolean), all = blank.every(Boolean);
  const want = head.map((h, i) => (blank[i] && !all ? 12 : Math.min(30, Math.max(6, len(h), ...body.map((r) => len(r[i]) * 0.8)))));
  if (fill && n === 3) want.splice(0, 3, 40, 34, 26); // 几张对数的表上下对齐
  const sum = want.reduce((a, b) => a + b, 0), width = want.map((w) => Math.floor((w / sum) * WIDE));
  width[n - 1] += WIDE - width.reduce((a, b) => a + b, 0);
  const row = (r, top) => new TableRow({
    tableHeader: top, cantSplit: true, ...(fill && !top ? { height: { value: all ? 794 : 454, rule: HeightRule.ATLEAST } } : {}),
    children: r.map((t, i) => new TableCell({
      width: { size: width[i], type: WidthType.DXA }, borders, verticalAlign: VerticalAlign.CENTER, margins: { top: 60, bottom: 60, left: 110, right: 110 },
      ...(top ? { shading: { type: ShadingType.CLEAR, fill: "E8EDE9" } } : {}),
      children: [new Paragraph({ spacing: { after: 0, line: 288 }, children: runs(t, { size: 21, ...(top ? { bold: true } : {}) }) })],
    })),
  });
  return [new Table({ width: { size: WIDE, type: WidthType.DXA }, columnWidths: width, rows: [row(head, true), ...body.map((r) => row(r))] }), new Paragraph({ spacing: { after: 120 }, children: [] })];
}

const out = [], src = fs.readFileSync(from, "utf8").split("\n");
let list = 0;
for (let i = 0; i < src.length; i++) {
  const t = src[i];
  if (!t.trim()) continue;
  const h = t.match(/^(#{1,2}) (.*)/), num = t.match(/^\d+\. (.*)/), dot = t.match(/^- (.*)/);
  if (t.startsWith("|")) {
    const rows = [];
    for (; i < src.length && src[i].startsWith("|"); i++) if (!/^\|[-| ]+\|$/.test(src[i]) || /[^-| ]/.test(src[i]) || !src[i].includes("-")) rows.push(cells(src[i]));
    out.push(...table(rows));
  } else if (h) {
    out.push(new Paragraph({ heading: h[1].length === 1 ? "Title" : "Heading1", children: [new TextRun(h[2])] }));
    list++;
  } else if (num) out.push(new Paragraph({ numbering: { reference: "num", level: 0, instance: list }, spacing: { after: 80 }, children: runs(num[1]) }));
  else if (dot) out.push(new Paragraph({ numbering: { reference: "dot", level: 0 }, spacing: { after: 80 }, children: runs(dot[1]) }));
  else out.push(new Paragraph({ keepNext: (src[i + 2] || "").startsWith("|"), children: runs(t) }));
}
const level = (format, text) => [{ level: 0, format, text, alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 420, hanging: 420 } } } }];
const doc = new Document({
  creator: "绒序", title: (src[0] || "").replace(/^# /, ""),
  styles: { default: {
    document: { run: { font: FONT, size: 22, color: "1D2B27" }, paragraph: { spacing: { after: 120, line: 320 } } },
    title: { run: { font: FONT, size: 36, bold: true, color: "183C34" }, paragraph: { spacing: { before: 0, after: 160 }, keepNext: true } },
    heading1: { run: { font: FONT, size: 28, bold: true, color: "183C34" }, paragraph: { spacing: { before: 320, after: 120 }, keepNext: true } },
  } },
  numbering: { config: [{ reference: "num", levels: level(LevelFormat.DECIMAL, "%1.") }, { reference: "dot", levels: level(LevelFormat.BULLET, "•") }] },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT, " / ", PageNumber.TOTAL_PAGES], size: 18, color: "5A6762" })] })] }) },
    children: out,
  }],
});
Packer.toBuffer(doc).then((b) => { fs.writeFileSync(to, b); console.log("written", to); });
