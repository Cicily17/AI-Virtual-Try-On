// 生成 ../绒序-参赛方案.pptx。运行：NODE_PATH=<装了 pptxgenjs 的 node_modules> node build_deck.js
// 改文字就改这个文件再跑一遍；主题色和字体集中在 THEME。
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const SKILL = process.env.PPTX_SKILL || "";
const OUT = path.resolve(__dirname, "..", "绒序-参赛方案.pptx");
const IMG = (f) => path.resolve(__dirname, "..", "img", f);

const THEME = {
  name: "Rongxu",
  // 用中文本地名：本机只有 LibreOffice，它按「宋体-简」「苹方-简」找字体；Windows 上缺字时按 GB2312 字符集回退到宋体或雅黑。
  headFontFace: "宋体-简",
  bodyFontFace: "苹方-简",
  colors: {
    dk1: "1D2B27", lt1: "FFFFFF", dk2: "183C34", lt2: "F1F3EF",
    accent1: "A8733F", accent2: "2F6B4F", accent3: "E4B47E", accent4: "5A6762",
    accent5: "9A5A2A", accent6: "DFE2DC", hlink: "A8733F", folHlink: "5A6762",
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "绒序 · 参赛方案讲解";
pres.author = "绒序团队";
const C = pres.SchemeColor;
const INK = C.text1, DEEP = C.text2, WHITE = C.background1, TINT = C.background2;
const CAMEL = C.accent1, OK = C.accent2, LCAMEL = C.accent3, MUTE = C.accent4, TODO = C.accent5, LINE = C.accent6;

let n = 0;
const nm = (k) => `${k}-${++n}`;

// ---------- 版式 ----------
const footer = (color) => ({ text: { text: "绒序 · 参赛方案讲解 · 讲解稿，命题公布后会改", options: { x: 0.6, y: 7.02, w: 8, h: 0.3, fontSize: 10, color, margin: 0 } } });
const titlePh = (color) => ({ placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.42, w: 12.1, h: 0.95, fontSize: 36, bold: true, color, align: "left", valign: "middle", margin: 0 }, text: "" } });

pres.defineSlideMaster({
  title: "COVER",
  background: { color: DEEP },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.05, w: 11.6, h: 2.0, fontSize: 44, bold: true, color: WHITE, align: "left", valign: "top", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 4.25, w: 10.8, h: 0.9, fontSize: 20, color: LINE, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({ title: "DARK", background: { color: DEEP }, objects: [titlePh(WHITE), footer(LINE)], slideNumber: { x: 12.25, y: 7.02, w: 0.5, h: 0.3, fontSize: 10, color: LINE } });
pres.defineSlideMaster({ title: "LIGHT", background: { color: WHITE }, objects: [titlePh(DEEP), footer(MUTE)], slideNumber: { x: 12.25, y: 7.02, w: 0.5, h: 0.3, fontSize: 10, color: MUTE } });
pres.defineSlideMaster({ title: "TINT", background: { color: TINT }, objects: [titlePh(DEEP), footer(MUTE)], slideNumber: { x: 12.25, y: 7.02, w: 0.5, h: 0.3, fontSize: 10, color: MUTE } });

// ---------- 小工具 ----------
function text(s, t, o) { s.addText(t, Object.assign({ isTextBox: true, margin: 0, valign: "top", objectName: nm("text") }, o)); }
function box(s, o) { s.addShape(pres.shapes.ROUNDED_RECTANGLE, Object.assign({ rectRadius: 0.08, line: { type: "none" }, objectName: nm("box") }, o)); }
function disc(s, x, y, d, fill, label, color, size) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { type: "none" }, objectName: nm("disc") });
  if (label) text(s, label, { x, y, w: d, h: d, align: "center", valign: "middle", fontSize: size || 18, bold: true, color, fontFace: THEME.headFontFace });
}
function slide(master, section, title, notes) {
  const s = pres.addSlide({ masterName: master, sectionTitle: section });
  if (title) s.addText(title, { placeholder: "title" });
  if (notes) s.addNotes(notes);
  return s;
}

// ---------- 1 封面 ----------
pres.addSection({ title: "开场" });
{
  const s = pres.addSlide({ masterName: "COVER", sectionTitle: "开场" });
  text(s, "绒　序", { x: 0.8, y: 0.8, w: 4, h: 0.6, fontSize: 28, bold: true, color: LCAMEL, fontFace: THEME.headFontFace });
  s.addText("让绒都的真货，变成普通人卖得动的内容、接得住的订单", { placeholder: "title" });
  s.addText("组织者搭台，系统按真数据起稿、当场算交期，专家把关，商户接单", { placeholder: "body" });
  // 一根绒线：贯穿全片的母题
  s.addShape(pres.shapes.CUSTOM_GEOMETRY, {
    x: 0, y: 5.45, w: 13.333, h: 0.9, line: { color: LCAMEL, width: 5 }, fill: { type: "none" }, objectName: "thread-cover",
    points: [{ x: 0, y: 0.6 }, { x: 4.4, y: 0.15, curve: { type: "cubic", x1: 1.6, y1: 0.6, x2: 2.8, y2: 0.15 } },
      { x: 8.9, y: 0.75, curve: { type: "cubic", x1: 6.0, y1: 0.15, x2: 7.3, y2: 0.75 } },
      { x: 13.333, y: 0.3, curve: { type: "cubic", x1: 10.5, y1: 0.75, x2: 11.8, y2: 0.3 } }],
  });
  text(s, "2026 EAD 黑客松 · 鄂尔多斯站 · 赛道三「绒都 · 一绒一世界」", { x: 0.8, y: 6.55, w: 8.5, h: 0.35, fontSize: 14, color: LINE });
  text(s, "讲解稿 · 2026 年 12 月 14 日，命题公布前", { x: 7.4, y: 6.55, w: 5.15, h: 0.35, fontSize: 14, color: LINE, align: "right" });
  s.addNotes("我们是绒序。一句话：让绒都的真货，变成普通人卖得动的内容、接得住的订单。组织者把真素材、专家和产能放上来，系统按真数据起稿、当场试算，AI 助手只能提请，专家把关，商户接单。这是命题公布前的讲解稿，15 日下午拿到命题后会按调研设计里的对照表调整主线。");
}

// ---------- 2 绒都有世界级的绒 ----------
pres.addSection({ title: "问题" });
{
  const s = slide("LIGHT", "问题", "绒都有世界级的绒", "先立住产区的底子。三个数字都有出处：产量约占世界 15%，据人民网 2026 年 9 月报道；第 11 届 Loro Piana 年度羊绒奖一等奖来自鄂托克旗，12.89 微米，LVMH 官网可查；羊绒是鄂尔多斯的四个世界级产业之一。但好绒到了终端的小商户手里，多数只能搬爆款、拼价格。");
  const stats = [
    ["约 15%", "鄂尔多斯羊绒产量占世界的比重", "据人民网 2026 年 9 月报道"],
    ["12.89 微米", "第 11 届 Loro Piana 年度羊绒奖一等奖，鄂托克旗牧民", "LVMH 官网，2026 年 11 月"],
    ["四个世界级产业", "羊绒和能源、现代煤化工、新能源装备并列", "人民日报，2025 年 12 月"],
  ];
  stats.forEach(([big, label, src], i) => {
    const x = 0.6 + i * 4.1;
    text(s, big, { x, y: 1.85, w: 3.9, h: 1.0, fontSize: i === 2 ? 36 : 48, bold: true, color: CAMEL, fontFace: THEME.headFontFace, valign: "bottom" });
    text(s, label, { x, y: 3.0, w: 3.75, h: 0.85, fontSize: 16, color: INK });
    text(s, src, { x, y: 3.9, w: 3.75, h: 0.3, fontSize: 11, color: MUTE });
  });
  box(s, { x: 0.6, y: 4.75, w: 12.1, h: 1.65, fill: { color: DEEP } });
  text(s, "但好绒到了终端，多数小商户只能搬爆款、拼价格", { x: 1.0, y: 5.05, w: 11.3, h: 0.55, fontSize: 24, bold: true, color: WHITE, fontFace: THEME.headFontFace });
  text(s, "羊绒是高客单价的东西：一张质感不对的 AI 图、一句没依据的话，伤的是整个产区的信誉。", { x: 1.0, y: 5.7, w: 11.3, h: 0.45, fontSize: 16, color: LINE });
}

// ---------- 3 小商户卡在三处 ----------
{
  const s = slide("TINT", "问题", "小商户卡在三处", "这三处是我们的判断，不是调研结论，入企时逐条验证，对应调研设计里的 Q2。第一，手里没有牧场、纱线、工艺的真素材，只能模仿爆款或用 AI 图冒充实拍。第二，客户问 240 件几号能交、多少钱，要挨个问厂，常常隔天才回。第三，讲不清这件衫凭什么值这个价，只能拼价格。");
  const cards = [
    ["拍", "拍不出真东西", "手里没有牧场、纱线、工艺的素材，只能模仿爆款，或者用 AI 图冒充实拍。"],
    ["单", "接不住批发单", "客户问 240 件几号能交、多少钱，要挨个问厂，常常隔天才回，单子就走了。"],
    ["信", "说不清值不值", "讲不出这件衫的绒从哪来、凭什么卖这个价，最后只能拼价格。"],
  ];
  cards.forEach(([g, h, b], i) => {
    const x = 0.6 + i * 4.1;
    box(s, { x, y: 1.7, w: 3.9, h: 4.3, fill: { color: WHITE } });
    disc(s, x + 0.4, 2.1, 1.0, CAMEL, g, WHITE, 30);
    text(s, h, { x: x + 0.4, y: 3.35, w: 3.1, h: 0.55, fontSize: 24, bold: true, color: DEEP, fontFace: THEME.headFontFace });
    text(s, b, { x: x + 0.4, y: 4.0, w: 3.1, h: 1.8, fontSize: 16, color: INK, paraSpaceAfter: 4 });
  });
  text(s, "以上是判断，入企时逐条验证（调研设计 Q2）", { x: 0.6, y: 6.3, w: 12.1, h: 0.35, fontSize: 13, color: MUTE });
}

// ---------- 4 别的产业带 ----------
{
  const s = slide("LIGHT", "问题", "别的产业带：组织者把重活做成公共能力", "清河把横机做成共享产能：2000 台，服务 360 家企业，年产能 1800 万件，新华网 7 月报道。白沟有团队做了 12 个工具组成的智能体矩阵，覆盖设计、电商、质检和专利，研发效率提升 4 到 5 倍。共同点是组织者把重活做成公共能力，中小企业按需接入。鄂尔多斯缺的就是这一层：把产区的真东西翻译成内容和订单的工具。");
  const cases = [
    ["河北清河 · 共享智造", "2000 台", "共享横机，服务 360 家企业，年产能 1800 万件", "新华网，2026 年 7 月"],
    ["河北白沟 · 箱包", "12 个", "工具组成的智能体矩阵，覆盖设计、电商、质检、专利，研发效率提升 4–5 倍", "中国经济网转载"],
  ];
  cases.forEach(([k, big, b, src], i) => {
    const x = 0.6 + i * 3.85;
    box(s, { x, y: 1.7, w: 3.65, h: 4.7, fill: { color: TINT } });
    text(s, k, { x: x + 0.35, y: 2.0, w: 3.0, h: 0.4, fontSize: 15, bold: true, color: CAMEL });
    text(s, big, { x: x + 0.35, y: 2.5, w: 3.0, h: 1.0, fontSize: 48, bold: true, color: CAMEL, fontFace: THEME.headFontFace });
    text(s, b, { x: x + 0.35, y: 3.65, w: 2.95, h: 1.9, fontSize: 16, color: INK });
    text(s, src, { x: x + 0.35, y: 5.85, w: 3.0, h: 0.3, fontSize: 11, color: MUTE });
  });
  box(s, { x: 8.4, y: 1.7, w: 4.3, h: 4.7, fill: { color: DEEP } });
  text(s, "共同点", { x: 8.8, y: 2.0, w: 3.5, h: 0.4, fontSize: 15, bold: true, color: LCAMEL });
  text(s, "组织者把重活做成公共能力，中小企业按需接入", { x: 8.8, y: 2.45, w: 3.55, h: 1.3, fontSize: 21, bold: true, color: WHITE, fontFace: THEME.headFontFace });
  text(s, "鄂尔多斯缺的", { x: 8.8, y: 4.0, w: 3.5, h: 0.4, fontSize: 15, bold: true, color: LCAMEL });
  text(s, "把产区的真东西翻译成内容和订单的那一层工具", { x: 8.8, y: 4.45, w: 3.55, h: 1.3, fontSize: 21, bold: true, color: WHITE, fontFace: THEME.headFontFace });
}

// ---------- 5 怎么运转（流程图） ----------
pres.addSection({ title: "方案" });
{
  const s = slide("DARK", "方案", "绒序怎么运转", "沿着这根线讲一遍：产区的真素材，牧场、纱线、工艺、质检，每条都有编号；系统按 ERP 里的工序、工时、用纱起稿，每句标素材编号，不交给大模型自由写；产区专家审，夸大就退回；商户发到抖音、视频号和私域；顾客用手机试穿看款，填件数和交期；系统当场试算完工日和毛利，已封样的款一键落到工厂。前三步是组织者搭的台，中间两步是商户的事，最后一步工厂照旧用自己的系统。");
  const zones = [["组织者搭台", 0.6, 5.75], ["商户接单", 6.5, 4.0], ["工厂落单", 10.62, 2.11]];
  zones.forEach(([t, x, w]) => {
    box(s, { x, y: 1.6, w, h: 4.55, fill: { color: WHITE, transparency: 93 } });
    text(s, t, { x: x + 0.25, y: 1.78, w: w - 0.5, h: 0.4, fontSize: 15, bold: true, color: LCAMEL });
  });
  const top = 3.0, bot = 4.55, d = 1.15;
  const st = [
    [1.9, top, "真素材", "牧场、纱线、工艺、质检"],
    [3.55, bot, "数据起稿", "每句话标出素材编号"],
    [5.2, top, "专家审", "夸大就退回，改完再审"],
    [7.6, bot, "商户发", "抖音、视频号、私域"],
    [9.45, top, "看款询单", "手机试穿，填件数交期"],
    [11.65, bot, "试算落单", "完工日、毛利、工单"],
  ];
  // 绒线：经过每个站点中心
  const pts = [{ x: 0, y: 3.8 }];
  let px = 0, py = 3.8;
  st.forEach(([x, y]) => {
    const cy = y + d / 2;
    pts.push({ x, y: cy, curve: { type: "cubic", x1: px + (x - px) * 0.45, y1: py, x2: px + (x - px) * 0.55, y2: cy } });
    px = x; py = cy;
  });
  pts.push({ x: 13.333, y: 4.6, curve: { type: "cubic", x1: px + 0.7, y1: py, x2: 12.9, y2: 4.6 } });
  s.addShape(pres.shapes.CUSTOM_GEOMETRY, { x: 0, y: 0, w: 13.333, h: 7.5, line: { color: LCAMEL, width: 5 }, fill: { type: "none" }, points: pts, objectName: "thread-flow" });
  st.forEach(([x, y, label, cap]) => {
    disc(s, x - d / 2, y, d, WHITE, label, DEEP, label.length > 3 ? 16 : 18);
    const cy = y === top ? y - 0.55 : y + d + 0.15;
    text(s, cap, { x: x - 1.15, y: cy, w: 2.3, h: 0.4, fontSize: 13, color: LINE, align: "center" });
  });
  text(s, "系统起稿、试算，AI 助手只能提请；审核、封样、批准都由人点。", { x: 0.6, y: 6.35, w: 12.1, h: 0.45, fontSize: 18, bold: true, color: WHITE });
}

// ---------- 6 三层分工 ----------
{
  const s = slide("LIGHT", "方案", "三层分工，关口都由人点", "组织者台给产业服务中心、龙头企业或一人公司社区用：素材库、审核队列、各商户的数据、询单分给哪家厂、待批事项。AI 助手在这里只能提请跟催和交接，等人批。商户这一层，系统按产区真数据起稿、当场试算，起稿套的是 ERP 里的工序、工时和用纱，不调大模型；AI 用在实时试穿看款。工厂自己的系统不动：有 ERP 的对接 ERPNext，没有的按一张产能表接入。封样要在 ERP 的版次单上过六关：改款、制版出图、用纱与工序、工艺审核、打样实测、封样；AI 只出图纸预览和用纱草稿，确认图纸、提交用纱清单、专家通过、封样，以及下工单、采购审批，都由人点。");
  const rows = [
    ["组织者台", "产业服务中心、龙头企业、一人公司社区", "素材库、审核队列、各商户的访问试穿询单、询单分给哪家厂、待批事项", [["人", "专家审稿、负责人批准"], ["AI", "助手提请跟催与交接，等人批"]]],
    ["商户", "小商户、主播、一人公司", "填店名、勾选款，拿到自己的试衣间链接；发内容，接询单", [["系统", "按真数据起稿，每句带编号"], ["系统", "当场试算完工日和毛利"], ["AI", "实时试穿看款"]]],
    ["工厂", "有 ERP 的对接 ERPNext，没有的按产能表接入", "接分来的询单；已封样的款一键落成销售订单、工单草稿和补纱申请", [["人", "确认图纸、工艺审核、封样"], ["人", "下达工单、采购审批"], ["AI", "出图预览、用纱草稿"]]],
  ];
  rows.forEach(([h, who, what, chips], i) => {
    const y = 1.65 + i * 1.65;
    box(s, { x: 0.6, y, w: 12.1, h: 1.45, fill: { color: TINT } });
    text(s, h, { x: 0.95, y: y + 0.25, w: 2.6, h: 0.5, fontSize: 22, bold: true, color: DEEP, fontFace: THEME.headFontFace });
    text(s, who, { x: 0.95, y: y + 0.78, w: 2.75, h: 0.6, fontSize: 12, color: MUTE });
    text(s, what, { x: 3.95, y: y + 0.28, w: 4.6, h: 1.0, fontSize: 16, color: INK });
    chips.forEach(([k, t], j) => {
      const step = chips.length > 2 ? 0.4 : 0.5, cy = y + (chips.length > 2 ? 0.18 : 0.28) + j * step;
      box(s, { x: 8.85, y: cy, w: 0.7, h: 0.34, rectRadius: 0.17, fill: { color: k === "AI" ? CAMEL : k === "人" ? OK : MUTE } });
      text(s, k, { x: 8.85, y: cy, w: 0.7, h: 0.34, fontSize: 12, bold: true, color: WHITE, align: "center", valign: "middle" });
      text(s, t, { x: 9.7, y: cy - 0.03, w: 3.0, h: 0.4, fontSize: 14, color: INK, valign: "middle" });
    });
  });
}

// ---------- 7 三条规矩 ----------
{
  const s = slide("TINT", "方案", "三条规矩，守住产区信誉", "这三条是我们和单纯做 AI 内容的区别。第一，每句话有出处：脚本逐句标素材编号，没标的不让送审。第二，试穿只看款：实时试穿帮顾客看上身效果，不当商品图，也不据此定尺码。第三，AI 只提请，人来批：审核通过、封样、工单下达、采购跟催，都要人在系统里点了才生效。底下这行是系统里已经有的约束：封样要在 ERP 的版次单上过六关，改款、制版出图、用纱与工序、工艺审核、打样实测、封样；AI 只出图纸预览和用纱草稿，确认图纸、提交用纱清单、专家通过、封样都由人点。商户台发起的工艺审核单不算封样依据。六关目前只在回归里走通，还没人在网页上点过，台上不演。AI 发起的跟催和交接只进待批队列。");
  const rules = [
    ["源", "每句话有出处", "脚本逐句标素材编号，没标的不让送审。专家看得见每句话的依据。"],
    ["看", "试穿只看款", "实时试穿帮顾客看上身效果，不当商品图，也不据此定尺码。"],
    ["批", "AI 只提请，人来批", "审核通过、封样、工单下达、采购跟催，都要人在系统里点了才生效。"],
  ];
  rules.forEach(([g, h, b], i) => {
    const x = 0.6 + i * 4.1;
    disc(s, x, 1.85, 1.3, DEEP, g, LCAMEL, 40);
    text(s, h, { x, y: 3.45, w: 3.8, h: 0.6, fontSize: 26, bold: true, color: DEEP, fontFace: THEME.headFontFace });
    text(s, b, { x, y: 4.15, w: 3.6, h: 1.6, fontSize: 16, color: INK });
  });
  box(s, { x: 0.6, y: 5.55, w: 12.1, h: 0.95, fill: { color: WHITE } });
  text(s, "系统里已有的约束：封样要在 ERP 的版次单上过六关，AI 只出预览和用纱草稿，确认图纸、专家通过、封样都由人点；AI 发起的跟催和交接只进待批队列。六关目前只在回归里走通。", { x: 0.95, y: 5.72, w: 11.4, h: 0.65, fontSize: 15, color: DEEP, valign: "middle" });
}

// ---------- 8 演示四步 ----------
{
  const s = slide("DARK", "方案", "三分钟演示：一个新人在台上开张", "四步，按时长画。第一步 30 秒，新人在商户台填店名、勾选款，拿到带自己代号的试衣间链接；没有 ERP 的工厂按一张产能表接入，这点口头讲，台上不演。第二步 60 秒，系统按 ERP 里的工序、工时、用纱起稿，九句，每句带素材编号，没编号的句子系统直接不让送审。送审后，专家在审核单里看到一句「百分之百山羊绒」引用的是还没有原件的质检报告，当场退回，改完通过。这一步由队友在 ERP 网页上现场点，AI 不代做。第三步 45 秒，评委扫码进试衣间，在弹出的试衣镜里试穿，再到「批发询价」填 240 件，大屏 5 秒内弹出这条询单，点「试算交期」出表，能接的厂一家一行，给完工日、补纱、成本和毛利；除青川样厂外的两家是演示数据，只讲可以接多家，不念它们的日期。第四步 45 秒，组织者台看各商户的访问、试穿、询单，审核退回几条，每张询单分给了哪家厂，最后是试点邀请。");
  const steps = [
    [30, "入驻", "在商户台填店名、勾选款，拿到带自己代号的试衣间链接"],
    [60, "真素材出内容", "系统按 ERP 的工序、工时、用纱起稿，每句带编号，没编号的送不了审；专家退回一句引用了无原件质检报告的话，改完通过"],
    [45, "看款和询单", "评委扫码试穿，在「批发询价」填 240 件；大屏 5 秒内弹出询单，点「试算交期」出表，能接的厂一家一行"],
    [45, "组织者总览", "各商户的访问、试穿、询单，审核退回几条，询单分给哪家厂；最后是试点邀请"],
  ];
  const gap = 0.12, W = 12.1 - gap * 3;
  let x = 0.6;
  steps.forEach(([sec, h, b], i) => {
    const w = (W * sec) / 180;
    box(s, { x, y: 1.75, w, h: 0.5, rectRadius: 0.06, fill: { color: i % 2 ? CAMEL : LCAMEL } });
    text(s, sec + " 秒", { x, y: 1.75, w, h: 0.5, fontSize: 16, bold: true, color: DEEP, align: "center", valign: "middle" });
    box(s, { x, y: 2.45, w, h: 3.6, fill: { color: WHITE, transparency: 92 } });
    text(s, h, { x: x + 0.22, y: 2.7, w: w - 0.44, h: 0.95, fontSize: 21, bold: true, color: WHITE, fontFace: THEME.headFontFace });
    text(s, b, { x: x + 0.22, y: 3.7, w: w - 0.44, h: 2.2, fontSize: 15, color: LINE });
    x += w + gap;
  });
  text(s, "第二步的退回和通过，由队友在 ERP 网页上现场点，不由 AI 代做。", { x: 0.6, y: 6.3, w: 12.1, h: 0.4, fontSize: 15, color: LCAMEL });
}

// ---------- 9 已经跑通的 ----------
pres.addSection({ title: "进度" });
{
  const s = slide("LIGHT", "进度", "已经跑通的", "左边是实时试穿：同一路镜头换一件衣服约 1.6 秒，首次出画约 20 秒。要说明画面是数字人片段经虚拟摄像头输入，真手机还没测，入企第二天补。截图右上角的反字是测试用的数字人旧片自带的水印，页面自己的角标是正的。这张是 12 月 14 日的旧版界面：试衣间 15 到 16 日改了版，顶部分成 AI 试穿、批发询价、DIY 定制三栏，实时试穿在弹窗里打开，界面定稿后换新截图。右边是审核流程：这组审核单是回归脚本用复核岗账号跑出来的，第一版退回、第二版通过，意见是测试文字，图里看得见「测试」两个字。真人还没在 ERP 里点过，入企前请复核岗点一次再换图。逐句列出原句和素材编号的新审核单，代码已有、离线验过，还没真送进 ERP。另外：商户台能发带商户代号的试衣间链接；素材库 11 条，8 条取自 ERP 工艺数据，3 条企业原件是演示占位；起稿每句带编号；试算表一家厂一行；询单能一键落成销售订单、工单草稿和补纱申请；组织者台能看到各商户的数据和每张询单分给了哪家厂。这些都跑在虚构样厂的数据上，12 月 16 日回归 38 项样厂验收、65 项联调检查全过。封样已改成六关，改款、制版出图、用纱与工序、工艺审核、打样实测、封样，只在回归里走通，网页上还没人点过。");
  const h = 3.85;
  s.addImage({ path: IMG("tryon.jpg"), x: 0.6, y: 1.6, w: h / 0.5893, h, altText: "实时试衣镜截图：模特穿上燕麦圆领羊绒衫，右侧是衣柜和试穿状态", objectName: "shot-tryon" });
  const rw = h / 0.8705;
  s.addImage({ path: IMG("review.jpg"), x: 12.7 - rw, y: 1.6, w: rw, h, altText: "回归脚本跑出的审核记录：第 1 版退回，第 2 版通过，意见是测试文字", objectName: "shot-review" });
  text(s, "实时试穿（12 月 14 日旧版界面）：换一件约 1.6 秒，首次出画约 20 秒。画面是数字人旧片经虚拟摄像头输入，右上角反字是原片水印；真手机还没测。", { x: 0.6, y: 5.55, w: 6.53, h: 0.7, fontSize: 12, color: MUTE });
  text(s, "审核流程：回归脚本用复核岗账号走通了退回和通过，图中意见是测试文字；真人还没点过。", { x: 12.7 - rw, y: 5.55, w: rw, h: 0.7, fontSize: 12, color: MUTE });
  text(s, "还有：商户台发带代号的试衣间链接；素材库 11 条，起稿每句带编号；试算表一家厂一行；询单一键落成销售订单和工单草稿。虚构样厂数据，12 月 16 日回归 38 项样厂验收、65 项联调检查全过。", { x: 0.6, y: 6.25, w: 12.1, h: 0.6, fontSize: 14, color: INK });
}

// ---------- 10 这五天要补的 ----------
{
  const s = slide("TINT", "进度", "这五天要补的", "坦白讲还缺什么。15 日命题公布，两小时内定主线，入企先要素材和产能数。素材库、逐句编号、多厂试算、商户台和组织者台已经做完，剩下的是把演示数据换成真的：16 日用企业原件替换 3 条占位素材，同时实测真手机试穿；17 日拿到真厂产能数替换两家演示厂，拿不到就只讲可接多家；同时请复核岗在 ERP 里看一遍新审核单，真点一次退回和通过，换掉测试截图。商户台手机页面和商户登录放到可缓。18 日要有一条授权干净、能发布的成片，界面定稿后换试衣间新截图，并按新脚本排练两遍。19 日路演。");
  const days = [
    ["12-15", "命题公布", "两小时内定主线；入企要素材和产能数"],
    ["12-16", "真素材与真机", "用企业原件替换 3 条占位素材；真手机试穿实测"],
    ["12-17", "真厂与审核单", "拿到真厂产能数替换两家演示厂；复核岗在 ERP 里真点一次退回和通过"],
    ["12-18", "成片与排练", "一条授权干净、能发布的成片；界面定稿后换新截图；按新脚本排练两遍"],
    ["12-19", "路演", "现场演示四步，存档后上台，下台还原"],
  ];
  s.addShape(pres.shapes.LINE, { x: 1.1, y: 2.35, w: 11.1, h: 0, line: { color: CAMEL, width: 2 }, objectName: "timeline" });
  days.forEach(([d, h, b], i) => {
    const x = 0.6 + i * 2.45;
    disc(s, x + 0.1, 1.9, 0.9, i === 4 ? DEEP : CAMEL, d, WHITE, 13);
    text(s, h, { x, y: 3.05, w: 2.25, h: 0.55, fontSize: 20, bold: true, color: DEEP, fontFace: THEME.headFontFace });
    text(s, b, { x, y: 3.65, w: 2.2, h: 2.3, fontSize: 15, color: INK });
  });
  text(s, "每次改动后全量回归；专家通过和版师封样只由人点。", { x: 0.6, y: 6.3, w: 12.1, h: 0.4, fontSize: 13, color: MUTE });
}

// ---------- 11 收费与试点 ----------
pres.addSection({ title: "商业" });
{
  const s = slide("LIGHT", "商业", "组织者付年费，商户按条或按单", "价格都是建议值，入企拿到真实数字后校准。先免费试两周：一个组织者、十个商户、一到三家工厂、一位产区专家。组织者版建议每年 9.8 万元，含 50 个商户名额和 3 家工厂接入。商户入驻免费，组织者从两种计费里选一种：过审内容每条 29 元，或经系统询单成交的批发额 2%。政府补贴不计入报价，可以作为组织者付费的来源之一。右边是试点怎么算成。");
  const hdr = (t) => ({ text: t, options: { bold: true, color: MUTE, fontSize: 12 } });
  const rows = [
    [hdr("方案"), hdr("价格"), hdr("包含")],
    ["两周试点", "0 元", "1 个组织者、10 个商户、1–3 家工厂、1 位专家"],
    ["组织者版", "9.8 万元／年", "组织者台、素材库与审核、50 个商户名额、3 家工厂接入、实施培训"],
    ["扩容", "3 万元／50 商户／年", "工厂每增加 1 家 5,000 元／年"],
    ["商户", "入驻免费", "二选一：过审内容 29 元／条，或询单成交批发额 2%"],
    ["单厂版", "2,980 元／月", "命题是单一工厂时用"],
  ];
  s.addTable(rows, { x: 0.6, y: 1.65, w: 7.6, colW: [1.35, 2.05, 4.2], fontSize: 13, color: INK, valign: "middle", border: { type: "solid", pt: 0.75, color: "DFE2DC" }, rowH: 0.62, margin: 0.08, objectName: "price-table" });
  text(s, "建议值，入企后校准。政府补贴不计入报价。", { x: 0.6, y: 5.6, w: 7.6, h: 0.35, fontSize: 12, color: MUTE });
  box(s, { x: 8.6, y: 1.65, w: 4.1, h: 4.75, fill: { color: TINT } });
  text(s, "试点怎么算成", { x: 8.95, y: 1.9, w: 3.5, h: 0.4, fontSize: 15, bold: true, color: CAMEL });
  const ms = [["≤ 1 天", "入驻到第一条过审内容"], ["100%", "过审内容逐句有出处"], ["≥ 10 条", "真实询单，至少 1 条落到工单"], ["0 起", "因内容不实被投诉"]];
  ms.forEach(([b, t], i) => {
    const y = 2.4 + i * 0.95;
    text(s, b, { x: 8.95, y, w: 1.6, h: 0.6, fontSize: 24, bold: true, color: DEEP, fontFace: THEME.headFontFace, valign: "middle" });
    text(s, t, { x: 10.6, y, w: 1.95, h: 0.6, fontSize: 13, color: INK, valign: "middle" });
  });
}

// ---------- 12 命题对照 ----------
pres.addSection({ title: "附" });
{
  const s = slide("LIGHT", "附", "命题来了怎么接", "这页给 15 日下午用。骨架不变：组织者搭台，AI 写稿和试算，专家把关，商户接单。变的是谁当组织者、演示放大哪一步。溯源类命题放大第二步的素材编号，但不做分级算法；内容工厂类放大素材库和审核；定制试穿类放大第三步；单一企业出题时，组织者就是这家企业，商户是它的经销商和门店；主办方的一人公司口径则放大第一步。命题定了这页从路演版删掉。");
  const hdr = (t) => ({ text: t, options: { bold: true, color: MUTE, fontSize: 12 } });
  const rows = [
    [hdr("命题类型"), hdr("组织者"), hdr("商户"), hdr("演示放大哪一步")],
    ["绒源分级与溯源", "旗区农牧部门、收储企业", "牧户、梳绒户、小商户", "第二步：素材编号连到牧户和批次，不做分级算法"],
    ["羊绒 AI 内容工厂", "产业服务中心、品牌", "小商户、主播", "第二步：素材库、专家审核、发布后回流"],
    ["羊绒定制与 AI 试穿", "品牌或工厂", "门店、经销商", "第三步：试穿看款、询单、试算，定制参数结构化"],
    ["单一企业出题", "这家企业", "它的经销商、门店、代工厂", "第四步：组织者台就是总部的台"],
    ["一人公司、人才口径", "一人公司社区", "社区里的一人公司", "第一步：一个人当天开张"],
  ];
  s.addTable(rows, { x: 0.6, y: 1.65, w: 12.1, colW: [2.6, 2.6, 2.6, 4.3], fontSize: 14, color: INK, valign: "middle", border: { type: "solid", pt: 0.75, color: "DFE2DC" }, rowH: 0.72, margin: 0.1, objectName: "brief-table" });
  text(s, "完整的访谈提纲和判断规则见 docs/参赛方案/调研设计.md", { x: 0.6, y: 6.35, w: 12.1, h: 0.35, fontSize: 12, color: MUTE });
}

// ---------- 13 结尾 ----------
pres.addSection({ title: "结尾" });
{
  const s = slide("DARK", "结尾", "我们要找的", "最后是我们要找的：一个愿意搭台的组织者，一家愿意接散单的工厂，十个愿意试的商户。两周免费试点，验收看两件事：每句话有出处，每张询单当场有答复。");
  const asks = [["1", "个组织者", "出素材、出专家、拉商户"], ["1", "家工厂", "给产能数，接分来的询单"], ["10", "个商户", "两周里发内容、接询单"]];
  asks.forEach(([b, u, t], i) => {
    const x = 0.9 + i * 4.0;
    disc(s, x, 1.85, 1.9, LCAMEL, b, DEEP, 54);
    text(s, u, { x: x + 2.1, y: 2.15, w: 1.8, h: 0.6, fontSize: 24, bold: true, color: WHITE, fontFace: THEME.headFontFace });
    text(s, t, { x: x + 2.1, y: 2.8, w: 1.7, h: 0.9, fontSize: 14, color: LINE });
  });
  text(s, "两周免费试点：每句话有出处，每张询单当场有答复", { x: 0.9, y: 4.45, w: 11.6, h: 0.7, fontSize: 28, bold: true, color: WHITE, fontFace: THEME.headFontFace });
  s.addShape(pres.shapes.CUSTOM_GEOMETRY, {
    x: 0, y: 5.6, w: 13.333, h: 0.8, line: { color: LCAMEL, width: 5 }, fill: { type: "none" }, objectName: "thread-end",
    points: [{ x: 0, y: 0.2 }, { x: 4.4, y: 0.65, curve: { type: "cubic", x1: 1.6, y1: 0.2, x2: 2.8, y2: 0.65 } },
      { x: 8.9, y: 0.1, curve: { type: "cubic", x1: 6.0, y1: 0.65, x2: 7.3, y2: 0.1 } },
      { x: 13.333, y: 0.5, curve: { type: "cubic", x1: 10.5, y1: 0.1, x2: 11.8, y2: 0.5 } }],
  });
}

// ---------- 写出、套主题、补中文字体 ----------
(async () => {
  await pres.writeFile({ fileName: OUT });
  const { applyTheme } = require(path.join(SKILL, "scripts", "apply_theme.js"));
  await applyTheme(OUT, THEME);
  // pptxgenjs 只写拉丁字体；中文走 ea 和 Hans，不补的话 PowerPoint 会用等线。
  const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
  const part = "ppt/theme/theme1.xml";
  let xml = await zip.file(part).async("string");
  xml = xml.replace(/(<a:majorFont>[\s\S]*?<a:ea typeface=")[^"]*"/, `$1${THEME.headFontFace}"`)
    .replace(/(<a:minorFont>[\s\S]*?<a:ea typeface=")[^"]*"/, `$1${THEME.bodyFontFace}"`)
    .replace(/(<a:majorFont>[\s\S]*?<a:font script="Hans" typeface=")[^"]*"/, `$1${THEME.headFontFace}"`)
    .replace(/(<a:minorFont>[\s\S]*?<a:font script="Hans" typeface=")[^"]*"/, `$1${THEME.bodyFontFace}"`);
  zip.file(part, xml);
  for (const k of Object.keys(zip.files)) if (zip.files[k].dir) delete zip.files[k]; // 云端打不开带目录项的包
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("written", OUT);
})();
