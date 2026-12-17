"""小工艺排针单（基础版）的回归：纯计算，不连 ERP。

    python3 -B -m tests.knit

查的是工艺单自己要对得上的账：收放针加起来等于要收放的针数、用掉的转数等于留的转数、
两肩加领口等于肩线针数、两边对称；再查分码、缺密度、款式不对和排不下时怎么说。
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/cashmere_hub"))
from cashmere_hub import knit  # noqa: E402

C01 = dict(length_mm=620, width_mm=560, sleeve_mm=480, top_mm=400)
D = dict(gauge="12G", wales=60, courses=40)
num = lambda text: int(re.match(r"平收 (\d+)|(\d+)", text).group(1) or re.match(r"(\d+)", text).group(1))
segs = lambda text: [] if text in ("不收", "不放", "不收（落肩）") else [tuple(map(int, x.split("-"))) for x in re.findall(r"\d+-\d+-\d+", text)]
done = lambda text: sum(p * t for _, p, t in segs(text))
used = lambda text: sum(g * t for g, _, t in segs(text))


def table(x):
    return {p["name"]: {r["label"]: r["values"] for r in p["rows"]} for p in x["pieces"]}


# 摊收放针：针数、转数都用足，一次最多收 3 针；排不下给 None。
for n in range(0, 61):
    for courses in range(1, 50):
        got = knit.spread(n, courses)
        if n > 3 * courses:
            assert got is None
            continue
        assert sum(p * t for _, p, t in got) == n and (n == 0 or sum(g * t for g, _, t in got) == courses), (n, courses, got)
        assert all(1 <= p <= 3 and g >= 1 for g, p, _ in got)
assert knit.spread(6, 0) is None and knit.spread(0, 0) == []
assert knit.spread(12, 18, fast_first=True)[0][0] <= knit.spread(12, 18, fast_first=True)[-1][0]
assert knit.spread(12, 18, fast_first=False)[0][0] >= knit.spread(12, 18, fast_first=False)[-1][0]
assert knit.fmt([(2, 1, 6), (3, 1, 4)]) == "2-1-6、3-1-4"

# C01 M 码，12G 横密 60、纵密 40：起针 = 56 cm × 6 + 两边缝耗；总转数 = 罗纹 24 + 大身 224。
x = knit.sheet(C01, D, ["L", "S", "M"], "M", style_name="燕麦圆领")
assert x["ok"] and not x["warn"] and x["sizes"] == ["S", "M", "L"] and not x["density"]["demo"], x["warn"]
t = table(x)
back, front, sleeve = t["后片"], t["前片"], t["袖片"]
assert back["起针（含缝耗）"]["M"] == "338 针" and back["总转数"]["M"] == "248 转" and back["折合宽 × 长"]["M"] == "56.0 × 62.0 cm"
assert sleeve["起针（含缝耗）"]["M"] == "122 针" and sleeve["折合宽 × 长"]["M"] == "40.0 × 48.0 cm"
assert [p["count"] for p in x["pieces"]] == [1, 1, 2]
for z in x["sizes"]:
    for name, piece in (("后领", back), ("前领", front)):
        start = num(piece["起针（含缝耗）"][z])
        neck = num(piece[f"{name}中留平收"][z]) + 2 * done(piece[f"{name}两边各收"][z])
        shoulder = num(piece["肩（两边各）"][z])
        assert 2 * shoulder + neck == start, (z, name)  # 落肩不收夹：肩线针数就是起针
    flat = num(front["前领收完平摇"][z])
    assert back["总转数"][z] == front["总转数"][z]
    total = num(back["总转数"][z])
    assert num(back["下摆罗纹"][z]) + num(back["平摇到夹位记号"][z]) + num(back["夹位记号到后领"][z]) + used(back["后领两边各收"][z]) == total
    assert num(front["下摆罗纹"][z]) + num(front["平摇到夹位记号"][z]) + num(front["夹位记号到前领"][z]) + used(front["前领两边各收"][z]) + flat == total
    s_start, s_top = num(sleeve["起针（含缝耗）"][z]), num(sleeve["袖顶平收"][z])
    assert s_start + 2 * done(sleeve["放针（两边各）"][z]) == s_top
    assert num(sleeve["袖口罗纹"][z]) + used(sleeve["放针（两边各）"][z]) + num(sleeve["放完平摇"][z]) == num(sleeve["总转数"][z])
# 分码按档差：S < M < L；样衣码以外的尺寸写明是推出来的。
assert [num(back["起针（含缝耗）"][z]) for z in "SML"] == [326, 338, 350]
inputs = {r["label"]: r for r in x["inputs"]}
assert inputs["半胸宽"]["values"] == {"S": 54.0, "M": 56.0, "L": 58.0} and inputs["半胸宽"]["origin"] == "版次单"
assert inputs["领宽"]["origin"] == "模板缺省" and inputs["肩宽"]["origin"].startswith("空着") and inputs["夹位高度"]["values"]["M"] == 20.0
assert "M 码 后片起针 338 针" in x["summary"] and "前领中留" in x["summary"]

# 版次单填了厂里量法的尺寸就用它；肩宽比半胸宽窄就收夹，两边对称，收完正好是肩宽。
y = knit.sheet(dict(C01, shoulder_mm=500, neck_width_mm=200, hem_rib_mm=50), dict(D, rib=55), ["M"], "M")
assert y["ok"] and y["density"]["rib_from"] == "版次单", y["warn"]
b = table(y)["后片"]
cast = int(re.match(r"平收 (\d+)", b["收夹（两边各）"]["M"]).group(1))
top = 338 - 2 * (cast + done(b["收夹（两边各）"]["M"]))
assert abs(top - 2 - 50 * 6) <= 1 and b["下摆罗纹"]["M"] == f"{round(50 * 55 / 100)} 转"
assert 2 * num(b["肩（两边各）"]["M"]) + num(b["后领中留平收"]["M"]) + 2 * done(b["后领两边各收"]["M"]) == top
assert {r["label"]: r["origin"] for r in y["inputs"]}["肩宽"] == "版次单"

# 腰围比胸围小：先收后放，两边对称，放回来正好是胸围的针数；转数不多不少。腰围空着和填得比胸围大都按直身。
w = table(knit.sheet(dict(C01, waist_mm=500), D, ["S", "M", "L"], "M"))
for piece, neck in (("后片", "后领"), ("前片", "前领")):
    for z in "SML":
        p = {k: v[z] for k, v in w[piece].items()}
        assert done(p["收腰（两边各）"]) == done(p["放回（两边各）"]) == 18, p  # 6 cm × 6 针 ÷ 两边
        flat = num(p["前领收完平摇"]) if piece == "前片" else 0
        turns = [num(p["下摆罗纹"]), used(p["收腰（两边各）"]), num(p["腰位平摇"]), used(p["放回（两边各）"]), num(p["平摇到夹位记号"]), num(p[f"夹位记号到{neck}"]), used(p[f"{neck}两边各收"]), flat]
        assert sum(turns) == num(p["总转数"]), (z, turns)
assert "收腰（两边各）" not in back and inputs["半腰宽"]["origin"] == "空着，不收腰"
assert any("按直身排" in x for x in knit.sheet(dict(C01, waist_mm=600), D, ["M"], "M")["warn"])

# 没填密度：按 12G 模板密度试算，标明是模板；罗纹没单测就同大身。
z = knit.sheet(C01, dict(gauge="", wales=0, courses=0), ["S", "M", "L"], "M")
assert z["ok"] and z["density"]["demo"] and z["density"]["wales"] == 60 and "同大身" in z["density"]["rib_from"]

# 款式不是基础款：不排，说清交给谁；版次单标了基础款就照标的排。
c03 = knit.sheet(C01, D, ["S", "M", "L"], "M", style_name="驼色开衫")
assert not c03["ok"] and not c03["pieces"] and "开衫要小工艺师傅排" in c03["warn"][0] and c03["shape_from"].startswith("按款名")
assert knit.sheet(C01, D, ["M"], "M", shape="落肩圆领套头", style_name="驼色开衫")["ok"]
assert not knit.sheet(C01, D, ["M"], "M", shape="蝙蝠袖")["ok"]
# 尺寸没填全不排；样衣码不在规格里也排上；C02 这种 L 码样衣往两边推。
assert not knit.sheet(dict(C01, top_mm=0), D, ["M"], "M")["ok"]
assert knit.sheet(C01, D, [], "M")["sizes"] == ["M"]
c02 = knit.sheet(dict(length_mm=680, width_mm=600, sleeve_mm=520, top_mm=440), D, ["M", "L", "XL"], "L")
assert c02["ok"] and [r["values"] for r in c02["inputs"] if r["label"] == "衣长（领口到底边罗纹）"][0] == {"M": 66.0, "L": 68.0, "XL": 70.0}
# 领口太深、一次收 3 针都排不下时报出来，不硬排。
bad = knit.sheet(dict(C01, neck_width_mm=400, neck_drop_mm=30), D, ["M"], "M")
assert not bad["ok"] and any("排不下" in w for w in bad["warn"]), bad["warn"]
print("knit OK")
