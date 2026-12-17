"""小工艺排针单（基础版）：按版次尺寸和洗后密度，给落肩圆领套头衫排后片、前片、袖片。

照纸质工艺单的写法：起针多少、罗纹几转、平摇几转到夹位记号、领口中留几针、两边怎么收、肩几针平收。
收放针写成「2-1-6」：每 2 转收（放）1 针，收 6 次。两边永远对称着收放（厂里调研：减针要两侧联动，
不能从中间抽针）。

只排结构最简单的一种：平肩、平顶袖、纯色平针，腰围比胸围小就两边对称收腰。花型、装袖袖山、开衫门襟交给小工艺师傅。
档差、缝耗、领口留针比例和缺省部位尺寸是模拟规则（knit_rules.json），拿到厂里的尺码针数标准换掉。
这里不碰 frappe，宿主机上也能直接算。结果是给小工艺师傅核对的草稿，不是上机文件。
"""
import json
import math
from pathlib import Path

RULES = json.loads(Path(__file__).with_name("knit_rules.json").read_text())
BASE = "落肩圆领套头"
# 版次单上能填的厂里量法尺寸（样衣码，毫米）；空着按模板缺省。
FIELDS = ("waist_mm", "shoulder_mm", "neck_width_mm", "neck_drop_mm", "hem_rib_mm", "cuff_mm", "cuff_rib_mm")
# 输入表：键、名称。夹位高度和后领深不在版次单上，分别按袖顶宽和模板算。
INPUTS = [
    ("length_mm", "衣长（领口到底边罗纹）"),
    ("width_mm", "半胸宽"),
    ("waist_mm", "半腰宽"),
    ("shoulder_mm", "肩宽"),
    ("armhole_mm", "夹位高度"),
    ("neck_width_mm", "领宽"),
    ("neck_drop_mm", "前领深"),
    ("back_drop_mm", "后领深"),
    ("hem_rib_mm", "下摆罗纹"),
    ("sleeve_mm", "袖长"),
    ("top_mm", "袖顶宽"),
    ("cuff_mm", "袖口宽"),
    ("cuff_rib_mm", "袖口罗纹"),
]


def rnd(x):
    return int(math.floor(x + 0.5))


def order(size):
    return RULES["order"].index(size) if size in RULES["order"] else len(RULES["order"])


def even(n, like, exact):
    """n 和 like 的奇偶要一样，两边才能各收一样多；差一针时取离理论值近的那边。"""
    if (n - like) % 2 == 0:
        return n
    return min((n - 1, n + 1), key=lambda c: (abs(c - exact), -c))


def spread(n, courses, fast_first=True):
    """n 针在 courses 转里收（放）完，两边各算一份。返回 [(每几转, 每次几针, 几次)]。

    先看一次收 1 针排不排得下，排不下就一次收 2 针、3 针。次数在转数里尽量摊匀：
    余下的几次多隔 1 转。领口先快后慢（fast_first），袖子先慢后快。排不下返回 None。
    """
    if n <= 0:
        return []
    if courses <= 0:
        return None
    per = 1
    while n > per * courses:
        per += 1
        if per > RULES["max_per"]:
            return None
    times = math.ceil(n / per)
    big = n - (per - 1) * times
    gap, extra = divmod(courses, times)
    gaps = [gap] * (times - extra) + [gap + 1] * extra
    each = [per] * big + [per - 1] * (times - big)
    if not fast_first:
        gaps.reverse()
        each.reverse()
    out = []
    for g, p in zip(gaps, each):
        if out and out[-1][0] == g and out[-1][1] == p:
            out[-1][2] += 1
        else:
            out.append([g, p, 1])
    return [tuple(x) for x in out]


def fmt(segs):
    return "、".join(f"{g}-{p}-{t}" for g, p, t in segs)


def shape_of(shape, style_name):
    """款式标记：版次单填了就用；没填按款名猜；都没有按落肩圆领套头。"""
    if shape:
        return shape, "版次单"
    for word, guess in RULES["guess"].items():
        if word in (style_name or ""):
            return guess, f"按款名「{style_name}」推定"
    return BASE, "没填，按基础款"


def measures(spec, sizes, sample):
    """样衣码的尺寸（版次单 → 模板缺省 → 推算），再按档差推到各码。返回（各码尺寸, 来源）。"""
    base, origin = {}, {}
    for key in ("length_mm", "width_mm", "sleeve_mm", "top_mm") + FIELDS + ("back_drop_mm",):
        if spec.get(key):
            base[key], origin[key] = float(spec[key]), "版次单"
        elif key == "shoulder_mm":
            base[key], origin[key] = float(spec["width_mm"]), "空着，落肩按半胸宽"
        elif key == "waist_mm":
            base[key], origin[key] = float(spec["width_mm"]), "空着，不收腰"
        else:
            base[key], origin[key] = float(RULES["defaults"][key]), "模板缺省"
    origin["armhole_mm"] = "袖顶宽 ÷ 2（落肩）"
    out = {}
    for size in sizes:
        k = order(size) - order(sample)
        m = {key: v + k * RULES["grade"].get(key, 0) for key, v in base.items()}
        m["armhole_mm"] = m["top_mm"] / 2
        out[size] = m
    return out, origin


def _body(m, d, s, back):
    """后片或前片。返回（各行, 总转数, 折合宽, 折合长, 问题）。"""
    W, C, R = d["wales"], d["courses"], d["rib"]
    warn = []
    start = rnd(m["width_mm"] * W / 100) + 2 * s
    exact = m["shoulder_mm"] * W / 100 + 2 * s
    top = even(rnd(exact), start, exact)
    if top > start:
        warn.append("肩宽比半胸宽还宽，按直身排")
        top = start
    dec = (start - top) // 2
    rib = rnd(m["hem_rib_mm"] * R / 100)
    body = rnd((m["length_mm"] - m["hem_rib_mm"]) * C / 100)
    arm = rnd(m["armhole_mm"] * C / 100)
    neck_exact = m["neck_width_mm"] * W / 100
    neck = even(rnd(neck_exact), top, neck_exact)
    keep_exact = neck * RULES["neck"]["back_keep" if back else "front_keep"]
    keep = even(rnd(keep_exact), neck, keep_exact)
    take_off = (neck - keep) // 2
    drop = rnd(m["back_drop_mm" if back else "neck_drop_mm"] * C / 100)
    flat = 0 if back else rnd(RULES["neck"]["front_top_mm"] * C / 100)
    neck_segs = spread(take_off, drop - flat, fast_first=True)
    rows = {"起针（含缝耗）": f"{start} 针", "下摆罗纹": f"{rib} 转"}
    side = body - arm
    waist_exact = m["waist_mm"] * W / 100 + 2 * s
    cut = (start - even(rnd(waist_exact), start, waist_exact)) // 2
    if m["waist_mm"] > m["width_mm"]:
        warn.append("腰围比胸围还大，按直身排")
    elif cut:
        r = RULES["waist"]
        down, mid, up = rnd(side * r["down"]), rnd(r["flat_mm"] * C / 100), rnd(side * r["up"])
        take, back_out = spread(cut, down), spread(cut, up, fast_first=False)
        if take is None or back_out is None or down + mid + up > side:
            warn.append(f"腰两边各收 {cut} 针，排不下")
        else:
            rows |= {"收腰（两边各）": fmt(take), "腰位平摇": f"{mid} 转", "放回（两边各）": fmt(back_out)}
            side -= down + mid + up
    rows["平摇到夹位记号"] = f"{side} 转"
    if dec:
        cast = rnd(dec * RULES["armhole"]["cast_off"])
        span = rnd(arm * RULES["armhole"]["span"])
        segs = spread(dec - cast, span - 1, fast_first=True)
        if segs is None or span > arm - drop:
            warn.append("收夹在夹位里排不下")
        rows["收夹（两边各）"] = f"平收 {cast} 针" + (f"，{fmt(segs)}" if segs else "")
    else:
        rows["收夹（两边各）"] = "不收（落肩）"
    name = "后领" if back else "前领"
    if arm - drop < 0:
        warn.append(f"{name}深比夹位还深")
    rows[f"夹位记号到{name}"] = f"{arm - drop} 转"
    rows[f"{name}中留平收"] = f"{keep} 针"
    if neck_segs is None:
        warn.append(f"{name}两边要收 {take_off} 针，{drop - flat} 转里排不下")
    rows[f"{name}两边各收"] = fmt(neck_segs) if neck_segs else "不收" if neck_segs == [] else "排不下"
    if not back:
        rows["前领收完平摇"] = f"{flat} 转"
    rows["肩（两边各）"] = f"{(top - neck) // 2} 针平收"
    total = rib + body
    width = (start - 2 * s) * 10 / W
    length = rib * 10 / R + body * 10 / C
    return rows, total, width, length, warn


def _sleeve(m, d, s):
    W, C, R = d["wales"], d["courses"], d["rib"]
    warn = []
    start = rnd(2 * m["cuff_mm"] * W / 100) + 2 * s
    exact = m["top_mm"] * W / 100 + 2 * s
    top = even(rnd(exact), start, exact)
    inc = (top - start) // 2
    rib = rnd(m["cuff_rib_mm"] * R / 100)
    body = rnd((m["sleeve_mm"] - m["cuff_rib_mm"]) * C / 100)
    flat = rnd(RULES["sleeve_top_mm"] * C / 100)
    segs = spread(inc, body - flat, fast_first=False)
    if inc < 0:
        warn.append("袖口比袖顶宽，基础版不排")
    elif segs is None:
        warn.append(f"袖子两边要放 {inc} 针，{body - flat} 转里排不下")
    rows = {
        "起针（含缝耗）": f"{start} 针",
        "袖口罗纹": f"{rib} 转",
        "放针（两边各）": fmt(segs) if segs else "不放" if segs == [] else "排不下",
        "放完平摇": f"{flat} 转",
        "袖顶平收": f"{top} 针",
    }
    total = rib + body
    width = (top - 2 * s) * 10 / W
    length = rib * 10 / R + body * 10 / C
    return rows, total, width, length, warn


def sheet(spec, density, sizes, sample, shape=None, style_name=""):
    """spec：版次单上的尺寸（毫米），density：gauge、wales（针/10cm）、courses（转/10cm）、rib（罗纹转/10cm，可空）。"""
    shape, shape_from = shape_of(shape, style_name)
    sizes = sorted(set(sizes or []) | {sample}, key=order)
    demo = not (density.get("wales") and density.get("courses"))
    d = dict(RULES["demo_density"]) if demo else dict(gauge=density.get("gauge") or "", wales=float(density["wales"]), courses=float(density["courses"]))
    rib_from = "版次单" if density.get("rib") and not demo else "同大身纵密（没单测罗纹）"
    d["rib"] = float(density["rib"]) if density.get("rib") and not demo else d["courses"]
    out = dict(
        ok=False, shape=shape, shape_from=shape_from, sample=sample, sizes=sizes,
        density=dict(d, demo=demo, rib_from=rib_from), inputs=[], pieces=[], warn=[], summary="",
        notes=[
            "收放针写法：2-1-6 = 每 2 转收（放）1 针，收 6 次；两边对称。领口中留平收后两边分开织。",
            f"起针、袖顶含套口缝耗每边 {RULES['seam']} 针；折合宽、长按密度倒算，和目标尺寸差的是取整误差。",
            "只排平肩、平顶袖的纯色平针；收腰两边对称。领条、花型、装袖袖山、开衫门襟要小工艺师傅排。",
            RULES["note"],
        ],
    )
    if shape != BASE:
        out["warn"].append(f"基础版只排{BASE}；{shape}要小工艺师傅排")
        return out
    if not all(spec.get(k) for k in ("length_mm", "width_mm", "sleeve_mm", "top_mm")):
        out["warn"].append("版次单的衣长、半胸宽、袖长、袖顶宽没填全")
        return out
    ms, origin = measures(spec, sizes, sample)
    out["inputs"] = [
        dict(label=label, values={z: round(ms[z][key] / 10, 1) for z in sizes}, origin=origin[key]) for key, label in INPUTS
    ]
    pieces = {"后片": {}, "前片": {}, "袖片": {}}
    labels = {k: [] for k in pieces}
    warn = []
    for z in sizes:
        for name, (rows, total, width, length, w) in (
            ("后片", _body(ms[z], d, RULES["seam"], True)),
            ("前片", _body(ms[z], d, RULES["seam"], False)),
            ("袖片", _sleeve(ms[z], d, RULES["seam"])),
        ):
            rows["总转数"] = f"{total} 转"
            rows["折合宽 × 长"] = f"{width:.1f} × {length:.1f} cm"
            for label, text in rows.items():
                pieces[name].setdefault(label, {})[z] = text
                if label not in labels[name]:
                    labels[name].append(label)
            warn += [f"{z} 码{name}：{x}" for x in w]
    out["pieces"] = [
        dict(name=name, count=2 if name == "袖片" else 1, rows=[dict(label=l, values=pieces[name][l]) for l in labels[name]])
        for name in pieces
    ]
    out["warn"] = warn
    out["ok"] = not warn
    if ms[sample]["shoulder_mm"] < ms[sample]["width_mm"]:
        out["notes"].insert(0, "肩宽比半胸宽窄，衣身排了收夹；袖子仍按平顶排，装袖的袖山要小工艺师傅排。")
    pick = lambda name, label: pieces[name][label][sample]
    out["summary"] = (
        f"{sample} 码 "
        + "；".join(f"{name}起针 {pick(name, '起针（含缝耗）')}、共 {pick(name, '总转数')}" for name in pieces)
        + f"；前领中留 {pick('前片', '前领中留平收')}，两边各收 {pick('前片', '前领两边各收')}"
        + f"；袖子两边各放 {pick('袖片', '放针（两边各）')}"
    )
    return out
