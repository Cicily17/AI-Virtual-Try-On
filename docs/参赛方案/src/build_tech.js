// 生成 ../../技术亮点.pptx，几页技术点，配色和字体跟绒序-参赛方案.pptx 一样，可以直接并进去。运行：NODE_PATH=<装了 pptxgenjs 的 node_modules> node build_tech.js
// 改文字就改这个文件再跑一遍；主题色和字体集中在 THEME。
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const SKILL = process.env.PPTX_SKILL || "";
const OUT = path.resolve(__dirname, "..", "..", "技术亮点.pptx");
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
pres.title = "绒序 · 技术亮点";
pres.author = "绒序团队";
const C = pres.SchemeColor;
const INK = C.text1, DEEP = C.text2, WHITE = C.background1, TINT = C.background2;
const CAMEL = C.accent1, OK = C.accent2, LCAMEL = C.accent3, MUTE = C.accent4, TODO = C.accent5, LINE = C.accent6;

let n = 0;
const nm = (k) => `${k}-${++n}`;

// ---------- 版式 ----------
const footer = (color) => ({ text: { text: "绒序 · 技术亮点", options: { x: 0.6, y: 7.02, w: 8, h: 0.3, fontSize: 10, color, margin: 0 } } });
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


const img = (s, f, x, y, w, h, alt) => s.addImage({ path: IMG(f), x, y, w, h, altText: alt, objectName: nm("img") });
const cap = (s, t, x, y, w, o) => text(s, t, Object.assign({ x, y, w, h: 0.3, fontSize: 12, color: MUTE }, o));
const src = (s, t, color) => text(s, t, { x: 0.6, y: 6.58, w: 12.1, h: 0.32, fontSize: 12, color: color || MUTE, valign: "middle" });
pres.addSection({ title: "技术亮点" });
const SEC = "技术亮点";

// ---------- 1 总览 ----------
{
  const s = slide("DARK", SEC, "模型负责画和写，程序负责量和算", "常见的 AI 换装到出一张好看的图为止。我们往后多做三步：量一量画得准不准，挑一挑适不适合你，再把图变成版师能接着做的草稿，最后算出哪天能做完。模型只做画图、看图、写稿；颜色、尺寸、克数、日期一律由程序算；关键的几步由人拍板。内容生成和 ERP 也照这条规矩做。");
  const steps = [["准", "看得准", "上身图逐件验色，画偏了当场校回来"], ["衬", "穿得对", "先扣掉灯光的偏色，再替顾客挑颜色"], ["做", "做得出", "看中的效果图，变成版师的工艺草稿"], ["期", "排得出", "完工日、补纱量、成本由程序一次算出"]];
  s.addShape(pres.shapes.LINE, { x: 1.2, y: 2.35, w: 9.2, h: 0, line: { color: LCAMEL, width: 3 }, objectName: "thread" });
  steps.forEach(([c, t, d], i) => {
    const x = 0.6 + i * 3.1;
    disc(s, x, 1.85, 1.0, WHITE, c, DEEP, 26);
    text(s, t, { x, y: 3.1, w: 2.8, h: 0.5, fontSize: 24, bold: true, color: WHITE, fontFace: THEME.headFontFace });
    text(s, d, { x, y: 3.65, w: 2.7, h: 0.8, fontSize: 16, color: LINE });
  });
  [["内容生成", "选题来自同行视频统计，口播每句标依据，过审才送成片"], ["智能体 ERP", "智能体进 ERP 查单、写报告、提申请，动单据要人批准"]].forEach(([t, d], i) => {
    const x = 0.6 + i * 6.2;
    box(s, { x, y: 4.95, w: 5.9, h: 1.35, fill: { color: WHITE, transparency: 90 } });
    text(s, t, { x: x + 0.3, y: 5.12, w: 5.3, h: 0.4, fontSize: 18, bold: true, color: LCAMEL });
    text(s, d, { x: x + 0.3, y: 5.55, w: 5.3, h: 0.65, fontSize: 14, color: WHITE });
  });
}

// ---------- 2 看得准 ----------
{
  const s = slide("LIGHT", SEC, "看得准：AI 画的衣服，逐件验色", "左边是店里这条围巾的商品图，米色。中间是出图模型画的，成了鹅黄，色差 10.3。右边是程序校回来的，色差 1.6，毛衣也一起校了，脸没动。做法是：从商品图量颜色，在上身图里认出每件衣服的范围，算色差，偏一些就地校，偏太多就重画。结果写成验真卡给顾客看。18 组 28 件里，合格的从 15 件到 28 件。要说明：这批图也用来调过代码；5 以内算合格是我们定的线；只和商品图比，没和实物比。");
  [["tech-goods.jpg", "商品图", "米色", "店里在售的这条羊绒围巾，商品图"], ["tech-raw.jpg", "AI 画出来", "色差 10.3", "出图模型画的上身图，围巾成了鹅黄色"], ["tech-fixed.jpg", "程序校回来", "色差 1.6", "校色后的上身图，围巾回到米色"]].forEach(([f, t, d, alt], i) => {
    const x = 0.6 + i * 2.75;
    img(s, f, x, 1.6, 2.55, 3.4, alt);
    text(s, t, { x, y: 5.12, w: 2.55, h: 0.35, fontSize: 16, bold: true, color: DEEP });
    text(s, d, { x, y: 5.48, w: 2.55, h: 0.35, fontSize: 14, color: i === 1 ? TODO : i === 2 ? OK : MUTE });
  });
  text(s, "28 件里颜色合格的", { x: 9.1, y: 1.6, w: 3.6, h: 0.35, fontSize: 16, color: MUTE });
  text(s, [{ text: "15 → ", options: { color: MUTE } }, { text: "28", options: { color: CAMEL } }], { x: 9.1, y: 1.95, w: 3.6, h: 1.1, fontSize: 60, bold: true, fontFace: THEME.headFontFace, valign: "middle" });
  [["平均色差 4.7 → 2.4", "校色只动衣服，脸上 0 个像素变化"], ["故意认错 60 次", "换成别的颜色的商品，60 次都报了出来"], ["写给顾客看", "验真卡并排摆两种颜色，校不准就写明"]].forEach(([t, d], i) => {
    text(s, t, { x: 9.1, y: 3.3 + i * 0.88, w: 3.65, h: 0.35, fontSize: 16, bold: true, color: DEEP });
    text(s, d, { x: 9.1, y: 3.66 + i * 0.88, w: 3.65, h: 0.35, fontSize: 14, color: INK });
  });
  src(s, "18 组换装，也用来调过代码。人物由 AI 生成，商品为店里在售款。色差用 CIEDE2000，5 以内算合格是我们定的线");
}

// ---------- 3 穿得对 ----------
{
  const s = slide("TINT", SEC, "穿得对：镜子先看灯光，再挑颜色", "同一张脸，在暖黄的店里和窗边量出来的肤色不一样，直接配色，换盏灯就换一套答案。我们先在画面里找一块白色当参照，把灯光的偏色扣掉，再按冷暖、深浅、鲜柔给每件羊绒打分，把最衬的几件依次穿到镜子里。右图是同一个人加上五种灯光后，挑出的前三件有几件和正常光一样，满分 3。偏蓝的光下找参照反而差一点，这个也照实放着。挑颜色只上传 213 字节的颜色数值，不传画面，不花模型费。实时试穿的画面仍会传给第三方。");
  [["脸", "量肤色", "在浏览器里找脸，量脸颊、额头和头发"], ["白", "找白色", "白墙、白衣领当参照，扣掉灯光偏色"], ["分", "打分试穿", "每件羊绒打分，最衬的几件自动换上身"]].forEach(([c, t, d], i) => {
    const y = 1.75 + i * 1.25;
    disc(s, 0.6, y, 0.85, DEEP, c, WHITE, 22);
    text(s, t, { x: 1.7, y: y + 0.02, w: 3.4, h: 0.38, fontSize: 18, bold: true, color: DEEP });
    text(s, d, { x: 1.7, y: y + 0.42, w: 3.5, h: 0.62, fontSize: 14, color: INK });
  });
  text(s, "213 字节", { x: 0.6, y: 5.45, w: 2.3, h: 0.6, fontSize: 28, bold: true, color: CAMEL, fontFace: THEME.headFontFace, valign: "middle" });
  text(s, "挑颜色只传颜色数值，不传画面，也不调模型", { x: 2.9, y: 5.45, w: 2.4, h: 0.6, fontSize: 14, color: INK, valign: "middle" });
  box(s, { x: 5.7, y: 1.6, w: 7.0, h: 4.75, fill: { color: WHITE } });
  const lights = ["偏黄", "很黄", "又黄又暗", "偏暗", "偏蓝"];
  s.addChart(pres.charts.BAR, [{ name: "找白色参照", labels: lights, values: [3.0, 2.4, 2.6, 3.0, 2.4] }, { name: "不找参照", labels: lights, values: [0.2, 0.0, 0.0, 2.8, 3.0] }], {
    x: 5.85, y: 1.7, w: 6.7, h: 4.55, barDir: "col", barGapWidthPct: 60, chartColors: [CAMEL, MUTE], showTitle: true, title: "换了灯光，挑出的前三件有几件没变（满分 3）", titleFontSize: 14, titleColor: INK, titleFontFace: "+mn-lt",
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", dataLabelFontSize: 12, dataLabelColor: INK, dataLabelFontFace: "+mn-lt",
    catAxisLabelFontSize: 14, catAxisLabelColor: INK, catAxisLabelFontFace: "+mn-lt", valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 3.5, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "b", legendFontSize: 14, legendColor: INK, legendFontFace: "+mn-lt", altText: "五种灯光下，找白色参照和不找参照时，挑出的前三件和正常光重合的件数",
  });
  src(s, "6 位 AI 生成的人物，1 位没找到脸，没算在内。灯光由程序加上，人物都穿白 T 恤，真实顾客会更难");
}

// ---------- 4 做得出 ----------
{
  const s = slide("LIGHT", SEC, "做得出：效果图变成工艺草稿", "顾客看中一张图，以前版师拿到的是一句“做成这样”。现在模型先看图填表，领型、针法、图案这些，看不出的就填看不出。剩下的由程序算：从图上量颜色配纱线色号；把实物样衣量的衣长、胸围、腰围、袖长填进去，算出克数、工时和打样日期，再排出小工艺师傅要的排针单，起多少针、织几转、两边怎么收。2-1-6 的意思是每 2 转收 1 针，收 6 次。为什么是排针单，不是裁片图：厂里是横机成形，用不上裁片。一定要说：色卡、库存、系数、档差、打样产能现在都是模拟数据；排针只会落肩圆领套头的平针，花型和其他款式交给师傅；机器文件还是厂里的制版软件出。");
  img(s, "tech-design.jpg", 0.6, 1.6, 2.85, 3.8, "顾客在 AI 定制里做的设计图，奶白色高领麻花毛衣，下摆一圈小狗");
  cap(s, "顾客看中的设计图（AI 生成）", 0.6, 5.5, 2.85);
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 3.65, y: 3.2, w: 0.55, h: 0.45, fill: { color: CAMEL }, line: { type: "none" }, objectName: "arrow" });
  img(s, "tech-sheet.png", 4.4, 1.6, 4.55, 4.48, "工艺草稿里的小工艺排针单：后片、前片的起针、罗纹、收腰、收领、总转数，折合 54 × 64 厘米");
  cap(s, "草稿里的小工艺排针单（截图，尺寸和密度是试填的）", 4.4, 6.16, 5.05);
  text(s, "272 项里填对", { x: 9.8, y: 1.6, w: 2.9, h: 0.35, fontSize: 16, color: MUTE });
  text(s, "269", { x: 9.8, y: 1.95, w: 2.9, h: 1.1, fontSize: 60, bold: true, color: CAMEL, fontFace: THEME.headFontFace, valign: "middle" });
  [["模型只填表", "看不出就写“看不出”"], ["其余程序算", "配纱、克数、日期、针数和转数"], ["师傅来定", "草稿要人核，花型由师傅排"]].forEach(([t, d], i) => {
    text(s, t, { x: 9.8, y: 3.25 + i * 0.98, w: 2.95, h: 0.35, fontSize: 16, bold: true, color: DEEP });
    text(s, d, { x: 9.8, y: 3.6 + i * 0.98, w: 2.95, h: 0.55, fontSize: 14, color: INK });
  });
  src(s, "36 条测试：28 条编的说明，8 条真实商品图，改提示词用的也是这批。色卡、库存、系数、档差和产能都是模拟数据", TODO);
}

// ---------- 5 排产 ----------
{
  const s = slide("TINT", SEC, "排得出：交期由程序算，不让模型猜", "一张 240 件的询单，两种颜色三个尺码，共用纱线和工位。程序把 6 个规格合成一张算，先扣库存和在途纱，缺的等到货，再按 5 道工序排。例子很好讲：只加急燕麦一种颜色的纱，一天也不提前，因为灰色的还没到；两种都加急才提前 4 天。钱花在哪里有用，算得出来。没有 ERP 的小厂填 7 项数，也按同一套规则算。4000 组说明两套算法口径一致，不说明和真厂交期相符。工厂数据是模拟的。排期算法是我们赛前写的。");
  text(s, "240 件，12 月 12 日起算，哪天完工", { x: 0.6, y: 1.6, w: 7.6, h: 0.4, fontSize: 18, bold: true, color: DEEP });
  [["普通到纱", 18, "12 月 30 日", MUTE], ["只加急燕麦色", 18, "12 月 30 日，一天没提前", MUTE], ["两种颜色都加急", 14, "12 月 26 日，提前 4 天", CAMEL]].forEach(([t, d, e, c], i) => {
    const y = 2.25 + i * 1.3;
    text(s, t, { x: 0.6, y, w: 4, h: 0.35, fontSize: 16, color: INK });
    s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y: y + 0.42, w: d * 0.26, h: 0.5, fill: { color: c }, line: { type: "none" }, objectName: nm("bar") });
    text(s, e, { x: 0.6 + d * 0.26 + 0.2, y: y + 0.42, w: 2.9, h: 0.5, fontSize: 14, bold: i === 2, color: i === 2 ? TODO : INK, valign: "middle" });
  });
  box(s, { x: 8.7, y: 1.6, w: 4.0, h: 4.7, fill: { color: WHITE } });
  text(s, "两套算法随机比", { x: 9.0, y: 1.8, w: 3.5, h: 0.35, fontSize: 16, color: MUTE });
  text(s, "4000 组", { x: 9.0, y: 2.15, w: 3.5, h: 0.8, fontSize: 40, bold: true, color: CAMEL, fontFace: THEME.headFontFace, valign: "middle" });
  text(s, "ERP 和产能表算出的完工日、补纱量、工序日期全部一致", { x: 9.0, y: 2.98, w: 3.45, h: 0.6, fontSize: 14, color: INK });
  [["小厂也能比", "没有 ERP，填 7 项数就行"], ["前面的单先占产能", "已经分出去的单先扣掉"], ["人点了才落单", "没封样的款，接不了单"]].forEach(([t, d], i) => {
    text(s, t, { x: 9.0, y: 3.8 + i * 0.82, w: 3.45, h: 0.35, fontSize: 16, bold: true, color: DEEP });
    text(s, d, { x: 9.0, y: 4.14 + i * 0.82, w: 3.45, h: 0.35, fontSize: 14, color: INK });
  });
  src(s, "工厂、订单、库存和工时都是模拟数据。没算法定节假日、打样和运输，还没和真厂的完工日对过");
}

// ---------- 6 内容 ----------
{
  const s = slide("LIGHT", SEC, "内容生成：说法要有出处", "选题不是拍脑袋。我们采了 806 条同行视频，其中羊绒相关、有互动数的 336 条。模型给每条标顾客在犹豫什么，程序算中位数。讲怕洗坏的 17 条，互动中位数 1415，全部样本是 95。互动不代表销量。口播每句标依据，比如画面里这句“不合适能退”，依据是商品页的 7 天无理由退货。不含事实的标过渡，真实这条五句里有四句是过渡。漏标就送不了审，脚本没过审，成片也送不了审。程序只查编号在不在，话对不对由专家看。故事片真实拍过一条，14 秒，估算 0.92 美元，还没上线。");
  img(s, "tech-film.jpg", 0.6, 1.6, 2.62, 4.66, "故事片第二镜：女儿帮母亲打开装羊绒衫的快递盒");
  text(s, "口播", { x: 3.6, y: 1.65, w: 4.3, h: 0.35, fontSize: 14, color: MUTE });
  text(s, "“我说，不合适能退。”", { x: 3.6, y: 2.0, w: 4.4, h: 0.5, fontSize: 22, bold: true, color: DEEP, fontFace: THEME.headFontFace });
  text(s, "依据", { x: 3.6, y: 2.75, w: 4.3, h: 0.35, fontSize: 14, color: MUTE });
  text(s, "商品页：7 天无理由退货、包邮", { x: 3.6, y: 3.1, w: 4.4, h: 0.4, fontSize: 16, color: INK });
  [["标", "每句标依据", "漏标或编号不对，送不了审"], ["审", "专家看原句", "脚本没过审，成片送不了审"], ["续", "断了接着做", "没改的镜头复用，每天最多 7 美元"]].forEach(([c, t, d], i) => {
    const y = 3.9 + i * 0.82;
    disc(s, 3.6, y, 0.62, DEEP, c, WHITE, 16);
    text(s, t, { x: 4.45, y: y - 0.04, w: 3.6, h: 0.35, fontSize: 16, bold: true, color: DEEP });
    text(s, d, { x: 4.45, y: y + 0.3, w: 3.7, h: 0.35, fontSize: 14, color: INK });
  });
  box(s, { x: 8.7, y: 1.6, w: 4.0, h: 4.66, fill: { color: TINT } });
  text(s, "选题：顾客最怕什么", { x: 9.0, y: 1.8, w: 3.5, h: 0.35, fontSize: 16, color: MUTE });
  text(s, "14.9 倍", { x: 9.0, y: 2.15, w: 3.5, h: 0.95, fontSize: 48, bold: true, color: CAMEL, fontFace: THEME.headFontFace, valign: "middle" });
  text(s, "讲“怕洗坏、缩水变形”的 17 条视频，互动中位数是全部样本的 14.9 倍（1415 对 95）", { x: 9.0, y: 3.2, w: 3.45, h: 1.0, fontSize: 14, color: INK });
  text(s, "336 条视频，104 个账号", { x: 9.0, y: 4.45, w: 3.45, h: 0.35, fontSize: 16, bold: true, color: DEEP });
  text(s, "不到 10 条、不到 4 个账号的选题不进建议，免得被一个大号带偏", { x: 9.0, y: 4.8, w: 3.45, h: 0.9, fontSize: 14, color: INK });
  src(s, "只采了视频号，互动不代表销量。画面由 AI 生成，真实拍过一条，14 秒，估算 0.92 美元，还没上线");
}

// ---------- 7 ERP ----------
{
  const s = slide("LIGHT", SEC, "智能体进 ERP 干活，拍板的是人", "ERP 底座是开源的 ERPNext，我们做的是羊绒工艺六关、岗位分权、待批队列和对外工具。里面有采购跟催智能体，用采购岗的账号运行，改数据前停下等人点。外面的智能体通过通用协议 MCP 接进来，24 个工具，17 个只读，跟催和转交只进待批队列，没有一个能直接改报价、订单、工单、采购单。该拦的由 ERP 拦，不靠提示词。38 项验收里，15 项专测该拒绝的拒绝了。现场只演“今日跟催”按钮。别说 ERP 是我们自己写的。");
  const card = (x, y, w, h, t, d, fill, tc, dc) => { box(s, { x, y, w, h, fill: { color: fill } }); text(s, t, { x: x + 0.25, y: y + 0.16, w: w - 0.5, h: 0.38, fontSize: 16, bold: true, color: tc }); text(s, d, { x: x + 0.25, y: y + 0.56, w: w - 0.5, h: h - 0.66, fontSize: 14, color: dc }); };
  const arrow = (x, y, w, h) => s.addShape(pres.shapes.LINE, { x, y, w, h: h || 0, line: { color: CAMEL, width: 2, endArrowType: "triangle" }, objectName: nm("arrow") });
  card(0.6, 1.65, 3.0, 1.35, "外部智能体", "Codex 等，用通用协议 MCP 接入", TINT, DEEP, INK);
  card(4.3, 1.65, 3.3, 1.35, "24 个对外工具", "17 个只读，0 个能直接改单", TINT, DEEP, INK);
  card(0.6, 4.85, 3.0, 1.35, "内部跟催智能体", "采购岗账号，查台账、写催货报告", TINT, DEEP, INK);
  card(4.3, 3.25, 3.3, 1.35, "待批队列", "跟催、转交排在这里，等人批准", TODO, WHITE, WHITE);
  box(s, { x: 8.3, y: 1.65, w: 1.5, h: 4.55, fill: { color: DEEP } });
  text(s, "ERP", { x: 8.3, y: 3.4, w: 1.5, h: 0.5, fontSize: 22, bold: true, color: WHITE, align: "center" });
  text(s, "岗位分权\n封样六关", { x: 8.3, y: 3.95, w: 1.5, h: 0.7, fontSize: 14, color: LINE, align: "center" });
  arrow(3.65, 2.32, 0.6); arrow(7.65, 2.32, 0.6); arrow(5.95, 3.02, 0, 0.2); arrow(7.65, 3.92, 0.6); arrow(3.65, 5.52, 4.6);
  text(s, "只读", { x: 7.62, y: 1.95, w: 0.65, h: 0.3, fontSize: 12, color: MUTE, align: "center" });
  text(s, "人批准", { x: 7.62, y: 3.55, w: 0.65, h: 0.3, fontSize: 12, color: TODO, align: "center" });
  text(s, "改数据前停下，等人点", { x: 4.3, y: 5.15, w: 3.3, h: 0.3, fontSize: 12, color: MUTE, align: "center" });
  text(s, "38 项验收里", { x: 10.2, y: 1.65, w: 2.5, h: 0.35, fontSize: 16, color: MUTE });
  text(s, "15 项", { x: 10.2, y: 2.0, w: 2.5, h: 0.95, fontSize: 48, bold: true, color: CAMEL, fontFace: THEME.headFontFace, valign: "middle" });
  text(s, "专测“该拒绝的拒绝了”", { x: 10.2, y: 3.0, w: 2.5, h: 0.35, fontSize: 14, color: INK });
  text(s, "规则写在 ERP 里", { x: 10.2, y: 3.85, w: 2.5, h: 0.35, fontSize: 16, bold: true, color: DEEP });
  text(s, "没封样的款，订单和工单都提交不了，不靠提示词去约束模型", { x: 10.2, y: 4.2, w: 2.5, h: 1.1, fontSize: 14, color: INK });
  src(s, "底座是开源 ERPNext，内置助手 Flow 是框架自带的。工艺六关、分权、待批队列、对外工具是我们做的");
}

// ---------- 8 测试集与边界 ----------
{
  const s = slide("LIGHT", SEC, "有测试集，也说清还差什么", "这一页给技术问答用。测试集和评测脚本都在仓库的 evals 目录，验色这一项用存好的图就能重算，不花钱，也不用密钥。人物全是 AI 生成的，没有用真人或顾客的照片。最右一列是还没做到的，评委问起来照着说。");
  const head = ["做什么", "测试集", "结果", "还差什么"].map((t) => ({ text: t, options: { bold: true, color: WHITE, fill: { color: DEEP } } }));
  const rows = [
    ["上身图验色", "18 组换装，28 件", "合格 15 → 28 件", "和实物、标准光源比"],
    ["灯光下挑颜色", "6 位人物 × 5 种灯光", "偏黄时，前三件都没变", "真人、真灯光"],
    ["工艺草稿", "36 条，272 项", "填对 269 项", "和厂里纸质工艺单对针数"],
    ["排产", "随机 4000 组", "两套算法全部一致", "真厂的实际完工日"],
    ["内容送审", "漏标依据的脚本", "送不了审", "专家在真实稿件上用起来"],
    ["ERP 关口", "38 项验收", "15 项专测拒绝，都拦住了", "给外部智能体分开登录身份"],
  ].map((r) => r.map((t, i) => ({ text: t, options: { bold: i === 0, color: i === 3 ? TODO : i === 0 ? DEEP : INK } })));
  s.addTable([head, ...rows], { x: 0.6, y: 1.6, w: 12.1, colW: [2.3, 3.1, 3.4, 3.3], rowH: 0.62, fontSize: 16, valign: "middle", border: { type: "solid", pt: 0.75, color: LINE }, margin: [0.04, 0.15, 0.04, 0.15], objectName: "table-evals" });
  src(s, "人物由 AI 生成。验色和工艺两项的测试集也用来调过代码和提示词，成绩会偏好看");
}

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
