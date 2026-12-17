"""工艺草稿的回归：看图填表换成假的，不联网、不花额度；设计和询单都是编的。"""
import json, os, secrets, subprocess, tempfile

os.environ.setdefault("ORDOS_DATA", tempfile.mkdtemp())
os.environ["ORDOS_DIY_KEY"] = "regression"
from services import craft, diy, erp, magic, store

answer = {}


async def ask(messages, tools=None, must=False):
    assert tools[0]["function"]["name"] == "craft_sheet" and must
    return {"tool_calls": [{"function": {"name": "craft_sheet", "arguments": json.dumps(answer)}}]}


diy.ask = ask
plain = dict(开合="套头", 领型="圆领", 针法="平针", 图案="无", 衣长="常规", 版型="合体", 袖长="长袖", 厚薄="中", parts=[], note="")


def design(kind="羊绒衫", colors=(("燕麦", "#d3c3aa"),), flat=None):
    ident = secrets.token_hex(8)
    diy.DIR.mkdir(parents=True, exist_ok=True)
    look = dict(id=ident, n=1, label="回归款", line="", kind=kind, match="", points=["圆领"], colors=[dict(name=n, hex=h) for n, h in colors], file=ident + ".jpg", flat="", prompt="")
    paint = lambda name, hue: subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=0xf4f3f0:s=360x480,drawbox=90:110:180:260:0x{hue[1:]}:fill", "-frames:v", "1", str(diy.DIR / name)], check=True)
    paint(ident + ".jpg", "#999999")
    if flat:
        look["flat"] = ident[::-1] + ".jpg"
        paint(look["flat"], flat)
    (diy.DIR / (ident + ".json")).write_text(json.dumps(look))
    lead = secrets.token_hex(16)
    with store.db() as c:
        c.execute("insert into leads(id,kind,summary,status) values(?,?,?,?)", (lead, "定制", f"DIY 新设计：回归款，看图 http://127.0.0.1:18765/look/{ident}", "待跟进"))
    return lead


def make(lead, **change):
    answer.clear()
    answer.update(dict(plain, **change))
    return craft.make(lead, True)


# 和底款一模一样的，尺寸、克数、工时都该等于底款，不多不少。
base = erp.style("C01")
x = make(design())
assert x["base"].startswith("C01-V1") and x["size"] == {"规格": "M", "衣长": 62, "半胸宽": 56, "袖长": 48} and not x["changes"] and not x["todo"], x
assert x["plan"]["grams"] == 250 and x["plan"]["yarn"] == 270 and x["plan"]["minutes"] == base["minutes"], x["plan"]
assert x["yarns"][0]["code"] == "MN04" and x["yarns"][0]["gap"] == 0 and x["plan"]["ready"]
# 加长、宽松、绞花、高领：照片打版尺寸不准，尺寸照底款，方向列成要版师量的；针法和领子照系数涨用纱和工时。
y = make(design(), 衣长="中长", 版型="宽松", 针法="绞花", 领型="高领")
assert y["size"] == x["size"] and len(y["changes"]) == 2 and y["todo"] == [
    "衣长看图是中长，衣长比底款长，具体多少按实物样衣或顾客尺寸量",
    "版型看图是宽松，半胸宽比底款宽，具体多少按实物样衣或顾客尺寸量",
    "底款是圆领，高领要版师另开领口",
], y
assert y["plan"]["grams"] == round(250 * 1.25 + 35) and y["plan"]["minutes"]["织片"] == 48
# 排针单：底款的 M 码和版次单「小工艺」页算的一样；没有试片密度标明是模板；领子、花型另排。
pin = lambda x, piece, label: next(r["values"]["M"] for p in x["knit"]["pieces"] if p["name"] == piece for r in p["rows"] if r["label"] == label)
assert x["knit"]["ok"] and x["knit"]["density"]["demo"] and len(x["knit"]["rest"]) == 1 and "先按落肩排" in x["knit"]["rest"][0] and pin(x, "后片", "起针（含缝耗）") == "338 针" and pin(x, "后片", "总转数") == "248 转"
assert len(y["knit"]["rest"]) == 3 and "高领的领子另排" in y["knit"]["rest"][0] and "绞花" in y["knit"]["rest"][1]
for shape, change in (("开衫", dict(开合="开襟")), ("半拉链立领", dict(开合="半拉链", 领型="立领")), ("落肩V领套头", dict(领型="V领")), ("蝙蝠袖", dict(parts=["蝙蝠袖"]))):
    k = make(design(), **change)["knit"]
    assert k["shape"] == shape and not k["pieces"] and "小工艺师傅排" in k["warn"][0], k
# 量了实物就用量的：只重算不再看图；围度折半；面积、克数、工时、针数跟着变；量过的不再列进要补的；腰围小就收腰。
lead = design()
make(lead, 衣长="中长", 版型="宽松")
answer.clear()
m = craft.make(lead, given={"衣长": "68", "胸围": "120", "腰围": "108", "横密": "62", "纵密": "42", "肩宽": ""})
assert m["size"] == {"规格": "M", "衣长": 68, "半胸宽": 60, "袖长": 48, "半腰宽": 54} and not m["todo"] and m["sheet"]["衣长"] == "中长", m
ratio = (2 * 680 * 600 + 2 * 480 * 300) / (2 * 620 * 560 + 2 * 480 * 300)
assert m["plan"]["grams"] == round(250 * ratio) and m["plan"]["minutes"]["织片"] == round(30 * ratio) and "衣长按实物量 68 cm（底款 62）" in m["changes"]
assert not m["knit"]["density"]["demo"] and pin(m, "后片", "起针（含缝耗）") == f"{round(60 * 6.2) + 2} 针" and pin(m, "后片", "收腰（两边各）")
assert craft.make(lead)["given"] == m["given"] == {"衣长": 68, "胸围": 120, "腰围": 108, "横密": 62, "纵密": 42}
assert make(lead)["size"]["衣长"] == 68, "重新看图时量好的尺寸不该丢"
assert craft.make(lead, given={})["size"]["衣长"] == 62, "清空就回到底款"
for bad, word in (({"衣长": "680"}, "核对单位"), ({"胸围": "大"}, "要填数字"), ({"横密": "60"}, "一起填"), ({"款式标记": "随便"}, "没有这种")):
    try:
        craft.make(lead, given=bad)
        raise SystemExit("该拒绝 " + str(bad))
    except ValueError as exc:
        assert word in str(exc), exc
# 12 月 18 日以前存的草稿按照片加减过尺寸，打开就重出。
path = craft.DIR / (craft.design(lead)["id"] + ".json")
path.write_text(json.dumps({k: v for k, v in m.items() if k not in ("knit", "given")} | {"svg": "<svg/>"}))
answer.update(plain)
assert "svg" not in craft.make(lead) and craft.make(lead)["knit"]["ok"]
assert make(design(), 袖长="短袖")["todo"] == ["袖长看图是短袖，袖长比底款短，具体多少按实物样衣或顾客尺寸量"]
# 看不出的不猜：照底款，并列进要补的；模型给了表外的值也当看不出。
z = make(design(), 衣长="看不出", 领型="荷叶领", 袖长="无袖")
assert z["sheet"]["领型"] == "看不出" and z["plan"] is None and z["knit"] is None and len(z["todo"]) == 3 and z["size"]["衣长"] == 62, z
assert make(design(), 开合="开襟", 领型="V领")["base"].startswith("C03") and make(design(), 开合="半拉链", 领型="立领")["base"].startswith("C02")
# 大身按单品图上量到的颜色配，和设计稿写的不一样要提醒；色卡里没有接近的写明打色样，并且等纱。
w = make(design(colors=(("雾蓝", "#8fa4b7"), ("奶白", "#ece4d4")), flat="#2f4f8f"))
assert [r["code"] for r in w["yarns"]] == ["MN20", "MN02"] and w["yarns"][0]["off"] > 10 and "按图配纱" in w["todo"][0], w["yarns"]
assert abs(sum(r["share"] for r in w["yarns"]) - 1) < 0.01 and abs(sum(r["need"] for r in w["yarns"]) * 1000 - w["plan"]["yarn"]) < 3
assert "哪一段换纱" in w["knit"]["rest"][0] and "雾蓝、奶白" in w["knit"]["rest"][0]
# 图上画偏了、色卡里又没有接近的纱：设计稿写的颜色有纱就先按它配，别把燕麦色配成烟粉（12 月 18 日线上示例单）。
o = make(design(colors=(("燕麦色", "#d8c9b1"), ("深咖色", "#5a3a2a")), flat="#a28a7d"))
assert [r["code"] for r in o["yarns"]] == ["MN04", "MN09"] and o["yarns"][0]["ok"] and o["plan"]["ready"] and "色卡里没有接近的纱" in o["todo"][0] and "先按设计稿配 MN04 燕麦" in o["todo"][0], o["yarns"]
v = make(design(colors=(("荧光绿", "#39ff14"),)))
assert not v["yarns"][0]["ok"] and "要打色样" in v["todo"][0] and not v["plan"]["ready"] and v["plan"]["finish"] > x["plan"]["finish"]
# 围巾没有纸样但能估；外套不硬估。
assert make(design("羊绒围巾"))["plan"]["grams"] == round(1.8 * 0.3 * 210)
coat = make(design("羊绒外套"))
assert coat["plan"] is None and coat["size"] is None and "没有底款纸样" in coat["todo"][0] and coat["yarns"] and coat["knit"] is None
# 每种纱拿自己的颜色去配，配到的都是自己；色卡里没有两种看不出区别的。
assert all(craft.match(magic.parts(r["hex"])) == (r, 0.0) for r in craft.RULES["yarn"]["list"])
assert min(magic.apart(magic.parts(p["hex"]), magic.parts(q["hex"])) for p in craft.RULES["yarn"]["list"] for q in craft.RULES["yarn"]["list"] if p is not q) > 1.5
# 没带设计图的询单说清楚；出过的直接给回去；交给版师时跟一句话版。
lead = design()
with store.db() as c:
    c.execute("insert into leads(id,kind,summary,status) values('f','定制','给设计师留言','待跟进')")
    said = c.execute("select summary from leads where id=?", (lead,)).fetchone()[0]
assert craft.brief(said) == "" == craft.brief(None)
try:
    craft.make("f")
    raise SystemExit("该报错")
except ValueError as exc:
    assert "没有带设计图" in str(exc)
make(lead)
answer.clear()
assert craft.make(lead)["label"] == "回归款" and "底款 C01-V1" in craft.brief(said) and "待版师确认" in craft.brief(said) and "排针" not in craft.brief(said)
craft.make(lead, given={"衣长": "66", "横密": "60", "纵密": "40"})
assert "实物量 衣长 66 cm" in craft.brief(said) and "排针 M 码 后片起针 338 针" in craft.brief(said) and "每 10 厘米 60 针、40 转" in craft.brief(said)
sent = {}
store.call = lambda action, **a: sent.update(a) or {"todo": "T1"}
store.handoff(lead)
assert sent["request"]["summary"].startswith("DIY 新设计") and "MN04 燕麦" in sent["request"]["summary"]
print("craft OK")
