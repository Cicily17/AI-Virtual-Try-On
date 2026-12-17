"""AI 魔镜的服务端回归。看图、对话和出图都换成假的，不联网、不花额度；照片是假数据，不是真人。"""
import base64, json, math, os, pathlib, tempfile, time

os.environ.setdefault("ORDOS_DATA", tempfile.mkdtemp())
os.environ["ORDOS_DIY_KEY"] = "regression"
os.environ.pop("ORDOS_ROOM_CODE", None)
from starlette.testclient import TestClient
from services import diy, magic, server, store

JPEG = b"\xff\xd8\xff" + b"0" * 64
PHOTO = "data:image/jpeg;base64,AAAA"
SID = "ab" * 16
answers, painted, asked = [], [], []
DRAWN = diy.used()  # 全套回归里 tests.diy 先用过同一个数据目录
STORED = {f.name for f in magic.DIR.iterdir()} if magic.DIR.is_dir() else set()

# 一件围巾（两色，一色有大图）、一件女大衣，都是假图
folder = store.DATA / "listings"
folder.mkdir(parents=True, exist_ok=True)


def stock(title, kind, gender, variants, text):
    ident = store.list_add(text, title=title, kind=kind)["id"]
    pack = pathlib.Path(tempfile.mkdtemp())
    names = ["g1.jpg"] + [f"v{i}.jpg" for i in range(len(variants))]
    for n in names:
        (pack / n).write_bytes(JPEG + n.encode())
    info = dict(
        source="https://v.douyin.com/x/", collected="2026-12-16", gender=gender, params=[["面料", "山羊绒 100%"], ["细节", "翻领 · 同色腰带"]] if "大衣" in title else [["面料", "山羊绒 100%"]],
        services=[], gallery=[dict(file="g1.jpg", label="平铺")], variants=variants, **{"try": "g1.jpg"},
    )
    (pack / "info.json").write_text(json.dumps(info))
    store.list_info(ident, str(pack))
    return ident


scarf = stock("回归围巾", "羊绒围巾", "男女", [dict(name="焦糖", file="v0.jpg", photo="g1.jpg"), dict(name="藏蓝", file="v1.jpg")], "【回归 | RG0001回归围巾】https://v.douyin.com/aaaa1/ 长按复制")
coat = stock("回归羊绒女大衣", "羊绒外套", "女", [], "【回归 | RG0002回归羊绒女大衣】https://v.douyin.com/bbbb2/ 长按复制")


async def ask(messages, tools=None, must=False):
    asked.append((messages, tools[0]["function"]["name"], must))
    got = answers.pop(0)
    if isinstance(got, Exception):
        raise got
    return got


async def paint(prompt, refs, size):
    painted.append((prompt, refs, size))
    if len(painted) in broken:
        raise diy.Refused(500)
    return JPEG


broken = set()
diy.ask, diy.paint = ask, paint
web = TestClient(server.app, base_url="http://127.0.0.1")
post = lambda path, body: web.post("/api/magic/" + path, json=body, headers={"Origin": "http://127.0.0.1"})
call = lambda name, **args: {"tool_calls": [{"function": {"name": name, "arguments": json.dumps(args)}}]}


def seen(**change):
    row = dict(
        people=1, adult="成年", face="清楚", view="全身", light="正常", filtered=False, depth="中", hair=True, white=[50, 900],
        body=dict(clear=True, facts=["肩比胯略宽", "腿有点粗"], goals=["收出腰线", "乱写的"]),
    )
    return call("photo_report", **dict(row, **change))


def dress(**change):
    row = dict(
        picks=[1], partner=[dict(part="内搭", what="米白细针圆领衫"), dict(part="下装", what="深灰直筒裤"), dict(part="帽子", what="不该有")],
        title="回归一套", color="颜色同一暖调", shape="腰带收出腰线", scene="适合见客户", keep=["不穿黑色"], next=["大衣换颜色", "内搭换高领"], reply="先试这套。",
    )
    return call("dress", **dict(row, **change))


good = lambda **change: call("verdict", **dict(dict(face=True, body=True, goods=True, clean=True, issue=""), **change))
look = lambda **change: post("read", dict(dict(session=SID, photo=PHOTO, want="女", scene="通勤见客户", consent=True), **change))
WARM = dict(cheeks=[[226, 180, 138], [224, 178, 136]], forehead=[228, 184, 142], hair=[40, 32, 28], white=[240, 240, 240])
TINTS = {scarf + "/焦糖": "#875835", scarf + "/藏蓝": "#242b3e", coat + "/": "#1a1a1a", "不认识/": "#ffffff", scarf + "/坏": "red"}

# ---------- 颜色 ----------
# 暖肤色落在暖的色型，粉调肤色落在冷的；焦糖更衬暖，藏蓝更衬冷
warm = magic.gauge(WARM, "正常")
cool = magic.gauge(dict(WARM, cheeks=[[225, 185, 175]] * 2, forehead=[226, 186, 176]), "正常")
assert warm["warm"] > 0.5 and warm["first"][1] in "春秋" and cool["warm"] < -0.5 and cool["first"][1] in "夏冬", (warm, cool)
assert magic.suit(warm, "#875835") > magic.suit(warm, "#242b3e") + 10 and magic.suit(cool, "#242b3e") > magic.suit(cool, "#875835") + 10
# 同一张脸在黄灯下，有白墙参照就校正回来；没有参照时往中间收，也不说自己有把握
lit = lambda c: [min(255, c[0] * 1.06), c[1], c[2] * 0.82]
yellow = dict(cheeks=[lit([225, 185, 175])] * 2, forehead=lit([226, 186, 176]), hair=[40, 32, 25], white=lit([235, 235, 235]))
assert magic.gauge(yellow, "偏黄")["warm"] < -0.2 and not magic.gauge(yellow, "偏黄")["sure"], magic.gauge(yellow, "偏黄")
assert abs(magic.gauge(dict(yellow, white=None), "偏黄")["warm"]) < 0.45
# 室内拍得暗：同一张脸深浅判断不跟着变，浅肤色不会被说成偏深（12 月 16 日真出过这个错）
dim = {k: [[v * 0.72 for v in c] for c in x] if k == "cheeks" else [v * 0.72 for v in x] for k, x in WARM.items()}
assert abs(magic.gauge(dim)["light"] - warm["light"]) < 0.1, (magic.gauge(dim), warm)
indoor = dict(cheeks=[[186, 150, 142], [174, 139, 128]], forehead=[190, 161, 148], hair=[15, 14, 16], white=[202, 197, 185])
assert magic.gauge(indoor, "偏黄", "浅")["light"] > 0.3 and magic.gauge(dict(indoor, white=None), "偏黄", "浅")["light"] > 0.3
# 米色毛衣被当成白色参照：没有皮肤亮，不拿它校色
assert magic.gauge(dict(WARM, white=[178, 160, 142])) == magic.gauge(dict(WARM, white=None))
# 没登记颜色的衣服按量到的叫，不让模型编
assert [magic.called(x) for x in ("#171c1d", "#808080", "#385475", "#f4f2ee", "#1b2234", "#14181f", "#e3dacb", "#f1c8be")] == ["黑色", "中灰", "蓝色", "白色", "接近黑的深蓝色", "接近黑的深蓝色", "米白色", "浅粉色"]
# 登记名是大白话又对得上就照着叫，对不上的按量到的叫；格子量的是平均色，也照登记的
assert [magic.called(c, n) for c, n in (("#b59b81", "本青"), ("#12211d", "墨绿色"), ("#242425", "深灰色"), ("#736a65", "驼色格"), ("#e3dacb", "白色"), ("#1b2234", "芷兰"), ("#090b12", "深铁蓝"), ("#1c1e2a", ""))] == ["驼色", "墨绿色", "深灰色", "驼色格", "白色", "接近黑的深蓝色", "深铁蓝", "接近黑的深蓝色"]
# 不像肤色的、没有取到的不硬猜
assert magic.gauge(dict(WARM, cheeks=[[90, 120, 200]] * 2, forehead=[90, 120, 200]), "正常") is None
assert magic.gauge({}, "正常") is None and magic.gauge(None, "正常") is None and magic.gauge(dict(cheeks=[["a", 1, 2]]), "正常") is None

# 色差公式对得上 Sharma 2005 公布的对照数据（明暗不打折时）；量到的色差按纺织品的习惯打折
for one, two, want in (
    ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425), ((50, 3.1571, -77.2803), (50, 0, -82.7485), 2.8615), ((50, -1.3802, -84.2814), (50, 0, -82.7485), 1.0),
    ((50, 0, 0), (50, -1, 2), 2.3669), ((50, 2.5, 0), (73, 25, -18), 27.1492), ((50, 2.5, 0), (61, -5, 29), 22.8977), ((50, 2.5, 0), (56, -27, -3), 31.9030),
    ((50, 2.5, 0), (58, 24, 15), 19.4535), ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
):
    assert abs(magic.apart(one, two, 1) - want) < 1e-4 and abs(magic.apart(two, one, 1) - want) < 1e-4, (one, two, magic.apart(one, two, 1))
assert magic.apart((50, 0, 0), (60, 0, 0)) < magic.apart((50, 0, 0), (60, 0, 0), 1)
assert magic.drift("#385475", "#23282f") == "偏暗、偏灰、偏黄", magic.drift("#385475", "#23282f")
# 试衣镜「帮我挑」：只收数值，按肤色给每件打分；没量到颜色的不打分，光线不行照实说
r = post("match", dict(skin=WARM, tints=["#875835", "#242b3e", ""])).json()
assert r["type"] == warm["first"] and r["scores"][0] > r["scores"][1] and r["scores"][2] is None and not asked, r
assert post("match", dict(skin={}, tints=["#875835"])).status_code == 422 and post("match", dict(skin=WARM)).status_code == 400
assert web.post("/api/magic/match", json=dict(skin=WARM, tints=[])).status_code == 403

# ---------- 照片 ----------
assert web.post("/api/magic/status", json={}).status_code == 403
state = post("status", {}).json()
assert state["live"] and state["wants"] == ["女", "男"] and set(state["probe"]) == {scarf + "/焦糖", scarf + "/藏蓝", coat + "/"}, state
assert look(photo="http://example.com/a.jpg").status_code == 400 and look(want="").status_code == 400 and look(session="x").status_code == 400
# 没同意就不看，也不花额度
assert look(consent=False).status_code == 403 and not asked
for change, word in [(dict(people=2), "一个人"), (dict(adult="可能未满 18 岁"), "18"), (dict(face="看不清"), "脸")]:
    answers.append(seen(**change))
    r = look()
    assert r.status_code == 422 and word in r.json()["error"] and SID not in magic.sessions, r.text
answers.append(seen())
r = look().json()
assert r == dict(spots=dict(hair=True, white=[50, 900])), r
assert asked[-1][1:] == ("photo_report", True) and asked[-1][0][1]["content"][1]["image_url"]["url"] == PHOTO
# 评价身材的话不留；清单以外的目标不留；原照片不落盘
assert magic.sessions[SID]["read"]["body"] == dict(clear=True, facts=["肩比胯略宽"], goals=["收出腰线"])
assert not magic.DIR.exists() or not any(f.suffix in (".jpg", ".png") for f in magic.DIR.iterdir())

# ---------- 挑一套 ----------
answers.append(dress(picks=[1, 99, 3]))
got = post("chat", dict(session=SID, text="", skin=WARM, tints=TINTS)).json()
system = asked[-1][0][0]["content"]
rows = {r["key"]: r for r in magic.sessions[SID]["ranked"]}
# 分数：焦糖比藏蓝衬；大衣有腰带，版型和场合都对得上
assert rows[scarf + "/焦糖"]["part"]["色彩"] > rows[scarf + "/藏蓝"]["part"]["色彩"], rows
assert rows[coat + "/"]["part"]["版型"] == 100 and rows[coat + "/"]["part"]["场合"] == 100 and rows[scarf + "/焦糖"]["part"]["版型"] == 50
assert "黑色，不冷不暖，只有这一个颜色" in system, system[-900:]
# 颜色名看不出深浅：清单里带上量到的颜色（12 月 17 日「换浅一点」真挑成了更深的芷兰）
assert "藏蓝（偏冷）" in system and "焦糖（实际是棕色，偏暖）" in system, system[-900:]
assert "穿衣目标：收出腰线" in system and "场合：通勤见客户" in system and "腿" not in system, system[-900:]
# 顾客看到的分析；同类只留一件，不认识的序号和部位不要；给顾客的内容里不带分数和本机路径
assert got["profile"]["color"]["name"] == warm["first"] and got["profile"]["body"]["goals"] == ["收出腰线"], got["profile"]
one = got["look"]
assert [p["part"] for p in one["partner"]] == ["内搭", "下装"] and len({g["kind"] for g in one["goods"]}) == len(one["goods"]) and [w["k"] for w in one["why"]] == ["色彩", "版型", "场合"], one
assert "score" not in json.dumps(got) and str(store.DATA) not in json.dumps(got) and got["keep"] == ["不穿黑色"] and got["next"] == ["围巾换浅一点", "围巾换亮一点", "内搭换高领"], got["next"]

# ---------- 两张图 ----------
base = diy.used(what="镜图")
jobs = one["jobs"]
assert post("render", dict(session=SID, job=jobs["studio"])).status_code == 409
answers.append(good())
flat = post("render", dict(session=SID, job=jobs["flat"])).json()
prompt, refs, size = painted[-1]
assert flat["light"] == "flat" and flat["checked"] and refs[0] == PHOTO and size == "1728x2304", flat
assert "平光" in prompt and "不瘦身" in prompt and "米白细针圆领衫" in prompt and "从头顶到鞋" in prompt and "图 2" in prompt, prompt
assert asked[-1][1] == "verdict" and web.get(flat["src"]).content == JPEG and web.get(flat["src"]).headers["cache-control"] == "no-store"
# 商品特点写进出图和核对，带腰带的大衣不能画没了
assert "衣长、领型、门襟、有没有腰带都不能改" in prompt and "同色腰带" in prompt and "同色腰带" in asked[-1][0][1]["content"][0]["text"], prompt
assert "颜色是黑色，约 #1a1a1a" in prompt and flat["note"] == "", prompt
# 出好的再来要，原样给回，不再画
assert post("render", dict(session=SID, job=jobs["flat"])).json() == flat and diy.used(what="镜图") == base + 1
# 验色：差得少就放行；差一些由页面校回来，校好的图换上去；差太多带着偏差方向重画一次，只重画一次
proof = lambda seen, **more: post("proof", dict(session=SID, job=jobs["flat"], seen=seen, **more))
assert "颜色另有程序来量" in asked[-1][0][1]["content"][0]["text"]
near = proof({coat + "/": "#1c1c1e"}).json()
assert near["act"] == "" and near["items"][0]["gap"] < magic.NEAR and near["items"][0]["name"] == "外套" and near["shape"] == {"衣长": True, "领型": True, "门襟腰带": True, "花纹": True}, near
some = proof({coat + "/": "#2b2531"}).json()
assert some["act"] == "tune" and some["keys"] == [coat + "/"] and magic.NEAR < some["items"][0]["gap"] <= magic.FAR, some
fixed = proof({coat + "/": "#1b1b1c"}, image="data:image/jpeg;base64," + base64.b64encode(JPEG + b"fixed").decode()).json()
assert fixed["act"] == "" and fixed["items"][0]["before"] == some["items"][0]["gap"] > fixed["items"][0]["gap"], fixed
again = post("render", dict(session=SID, job=jobs["flat"])).json()
assert again["src"] != flat["src"] and web.get(again["src"]).content == JPEG + b"fixed", again
much = proof({coat + "/": "#b04a3c"}).json()
assert much["act"] == "redo" and much["items"][0]["gap"] > magic.FAR, much
answers.append(good())
flat = post("render", dict(session=SID, job=jobs["flat"])).json()
assert "外套的颜色画得偏亮、偏鲜艳、偏黄、偏红，画成了 #b04a3c，应该是 #1a1a1a" in painted[-1][0] and diy.used(what="镜图") == base + 2, painted[-1][0][-200:]
assert proof({coat + "/": "#b04a3c"}).json()["act"] == ""
# 被挡住没量到的不猜；不认识的、坏的不收；摄影光不验
assert proof({coat + "/": None, "不认识/": "#ffffff"}).json()["items"] == [dict(key=coat + "/", name="外套", want="#1a1a1a", got="", gap=None)]
assert proof("x").status_code == 400 and proof({}, image="data:image/png;base64,AAAA").status_code == 400
assert post("proof", dict(session=SID, job=jobs["studio"], seen={})).status_code == 404
base += 1
# 摄影光拿平光那张当第一参考；核对没通过就带着问题重画一次
answers += [good(goods=False, issue="大衣少了腰带"), good()]
studio = post("render", dict(session=SID, job=jobs["studio"])).json()
assert "不用核对羊绒单品" in asked[-1][0][1]["content"][0]["text"]
assert studio["light"] == "studio" and "45 度" in painted[-1][0] and "大衣少了腰带" in painted[-1][0] and "大衣少了腰带" not in painted[-2][0], painted[-1][0]
assert painted[-1][1][1] == PHOTO and len(painted[-1][1]) == 2 and diy.used(what="镜图") == base + 3

# ---------- 接着说 ----------
# 只是问问题：直接回答，不出图。之后的清单是全部商品，方便点名
answers.append({"content": "羊绒平铺晾干就好。"})
assert post("chat", dict(session=SID, text="怎么洗")).json()["text"] == "羊绒平铺晾干就好。"
assert post("chat", dict(session=SID, text="")).status_code == 400
answers.append(dress(picks=[next(r["no"] for r in rows.values() if r["key"] == scarf + "/藏蓝")], title="换条围巾", shape="显得腿不粗"))
two = post("chat", dict(session=SID, text="只要藏蓝那条围巾")).json()["look"]
assert "羊绒外套是 1 号，店里这一类只有这一件" in asked[-1][0][0]["content"]
assert two["n"] == 2 and two["goods"][0]["color"] == "藏蓝" and [w["k"] for w in two["why"]] == ["色彩", "场合"], two
assert "顾客一直要遵守的要求：不穿黑色" in asked[-1][0][0]["content"] and "「回归一套」" in asked[-1][0][0]["content"]
# 只有小图的颜色：颜色和款式分两张参考；两次都走样就不给看，画过的照算额度；没画出来的不算
before = diy.used(what="镜图")
answers += [good(face=False, issue="脸变了"), good(face=False, issue="脸还是不对")]
assert post("render", dict(session=SID, job=two["jobs"]["flat"])).status_code == 502
assert len(painted[-1][1]) == 3 and "颜色照图 2，款式照图 3" in painted[-1][0] and diy.used(what="镜图") == before + 2
broken.add(len(painted) + 1)
assert post("render", dict(session=SID, job=two["jobs"]["flat"])).status_code == 502 and diy.used(what="镜图") == before + 2
# 核对那一步自己断了：图照给，标明没核对成
answers.append(RuntimeError())
third = post("render", dict(session=SID, job=two["jobs"]["flat"])).json()
assert third["checked"] is False and third["note"] == "", third
# 挑的是藏蓝，嘴上说成焦糖：说错的话不给顾客看，换成照实的一句
assert magic.astray(magic.sessions[SID], magic.sessions[SID]["looks"][2], "换成焦糖围巾") and not magic.astray(magic.sessions[SID], magic.sessions[SID]["looks"][2], "深蓝色围巾更利落")
# 核对模型推说不比对身份：不算画错，不重画，标明没核对成
import asyncio
answers.append(good(face=False, issue="没有判断图中人物是谁，也没有比对人物身份"))
assert asyncio.run(magic.inspect(magic.sessions[SID], magic.sessions[SID]["looks"][2], "flat", JPEG)) == (None, True)
# 换浅换深由程序比好；已经最深的照实说。挑来挑去还是同一套时只回话，不重画
answers.append(dress(picks=[rows[scarf + "/藏蓝"]["no"]], reply="店里没有更深的了。"))
r = post("chat", dict(session=SID, text="再深一点")).json()
told = asked[-1][0][0]["content"]
assert f"浅一点：只能从 {rows[scarf + '/焦糖']['no']} 号 里挑；要它深一点：店里没有了，照实说；要它亮一点：只能从 {rows[scarf + '/焦糖']['no']} 号 里挑" in told, told[-400:]
assert "look" not in r and r["text"] == "店里没有更深的了。" and len(magic.sessions[SID]["looks"]) == 2, r
# 只说换围巾，没提到的大衣留着；说了只要围巾（上面第 2 套）才去掉
keep = dict(magic.sessions[SID]["looks"])
magic.sessions[SID]["looks"] = {1: keep[1]}
assert [r["kind"] for r in magic.compose(magic.sessions[SID], dict(picks=[rows[scarf + "/焦糖"]["no"]]), None, "换条围巾")["rows"]] == ["羊绒外套", "羊绒围巾"]
# 点名要的那类没挑：按说的深浅补上
magic.sessions[SID]["looks"] = {1: dict(keep[1], rows=[r for r in keep[1]["rows"] if r["kind"] == "羊绒外套"])}
assert [r["color"] for r in magic.compose(magic.sessions[SID], dict(picks=[1]), None, "加条深色围巾")["rows"]] == ["", "藏蓝"]
magic.sessions[SID]["looks"] = keep
# 明明有更浅的：必须换，挑错了由程序换成对的
answers.append(dress(picks=[1, rows[scarf + "/藏蓝"]["no"]], reply="换成藏蓝更浅。"))
r = post("chat", dict(session=SID, text="太深了，围巾浅一点")).json()
assert asked[-1][2] is True and [g["color"] for g in r["look"]["goods"] if g["kind"] == "羊绒围巾"] == ["焦糖"] and "棕色羊绒围巾" in r["text"], r
assert magic.aimed(magic.sessions[SID], "内搭亮一点") is None and magic.aimed(magic.sessions[SID], "大衣浅一点") is None
# 两次都只是衣服有出入、人没走样：图照给，写明以商品图为准，不让画面空着；第二次连人也走样就给第一次那张
for second in (good(goods=False, issue="颜色还是浅"), good(face=False, issue="脸变了"), None):
    answers.append(dress(partner=[dict(part="内搭", what=f"第 {len(painted)} 件")]))
    job = post("chat", dict(session=SID, text="再换")).json()["look"]["jobs"]["flat"]
    answers.append(good(goods=False, issue="颜色浅了"))
    if second:
        answers.append(second)
    else:
        broken.add(len(painted) + 2)
    r = post("render", dict(session=SID, job=job))
    assert r.status_code == 200 and "以商品图为准" in r.json()["note"], r.text

# ---------- 不提问、不停下 ----------
# 冷暖分不清、身形看不准、只拍到头像，都直接给一套和两张图；拿不准的写在分析里
OTHER = "cd" * 16
answers += [seen(view="头像", light="偏黄", white=[], body=dict(clear=True, facts=["乱写"], goals=["收出腰线"])), dress(picks=[3])]
assert look(session=OTHER, want="男", scene="").status_code == 200
r = post("chat", dict(session=OTHER, text="", skin=dict(yellow, white=None), tints=TINTS)).json()
assert r["look"]["goods"][0]["kind"] == "羊绒围巾" and set(r["look"]["jobs"]) == {"flat", "studio"} and asked[-1][2] is True, r
assert r["profile"]["body"] is None and [w["k"] for w in r["look"]["why"]] == ["色彩", "场合"] and "身形：照片里看不准" in asked[-1][0][0]["content"]
r0 = r["look"]["jobs"]
assert "光线偏黄" in r["profile"]["notes"][0] and "AI 估的" in r["profile"]["notes"][1], r["profile"]
# 光线量不准肤色：照样能挑，色彩那条理由不写
answers += [seen(), dress()]
look(session="01" * 16)
r = post("chat", dict(session="01" * 16, text="", skin={}, tints={})).json()
assert r["profile"]["color"] is None and "色彩" not in [w["k"] for w in r["look"]["why"]], r

# ---------- 删除和过期 ----------
mine = {n for one in magic.sessions[SID]["looks"].values() for n in one["files"].values()}
assert post("forget", dict(session=SID)).json() == {"ok": True}
assert web.get(flat["src"]).status_code == 404 and SID not in magic.sessions
# 校过色、重画过的，旧的那张也不能留下
assert mine and {f.name for f in magic.DIR.iterdir()} == STORED, "删了以后还有图留在盘上"
assert post("render", dict(session=SID, job=jobs["flat"])).status_code == 404 and post("chat", dict(session=SID, text="你好")).status_code == 404
answers.append(good())
kept = post("render", dict(session=OTHER, job=r0["flat"])).json()
assert "从头顶到腰部" in painted[-1][0], painted[-1][0]
path = magic.DIR / kept["src"].rsplit("/", 1)[1]
os.utime(path, (time.time() - magic.KEEP - 5,) * 2)
assert web.get(kept["src"]).status_code == 404
magic.sessions[OTHER]["seen"] -= magic.IDLE + 5
magic.sweep()
assert not path.exists() and OTHER not in magic.sessions
assert web.get("/magic/../shop.db").status_code == 404 and web.get("/magic/" + "0" * 16 + ".jpg").status_code == 404

# ---------- 额度和开关 ----------
# 默认每天不限，张数照记；设了上限才拦
assert magic.DAILY == math.inf and diy.used(what="镜图") > 0
magic.DAILY = diy.used(what="镜图")
answers += [seen(), dress()]
look(session="02" * 16)
r = post("chat", dict(session="02" * 16, text="", skin=WARM, tints=TINTS)).json()
assert post("render", dict(session="02" * 16, job=r["look"]["jobs"]["flat"])).status_code == 429
# 和 AI 定制分开算
assert diy.used() == DRAWN
diy.CODE = "2468"
assert look().status_code == 403 and look(code="0000").status_code == 403
diy.CODE, diy.KEY = "", ""
assert post("status", {}).json()["live"] is False and look().status_code == 503
assert not answers, answers
print("magic OK")
