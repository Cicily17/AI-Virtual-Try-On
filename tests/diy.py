"""DIY 定制的服务端回归。对话模型和图像模型都换成假的，不联网、不花额度。"""
import asyncio, base64, json, math, os, tempfile

os.environ.setdefault("ORDOS_DATA", tempfile.mkdtemp())
os.environ["ORDOS_DIY_KEY"] = "regression"
os.environ.pop("ORDOS_ROOM_CODE", None)
import httpx
from starlette.testclient import TestClient
from services import diy, server

JPEG = b"\xff\xd8\xff" + b"0" * 64
PATTERN = "data:image/jpeg;base64,AAAA"
SID = "ab" * 16
answers, painted = [], []


async def ask(messages):
    return answers.pop(0)


async def paint(prompt, refs, size):
    painted.append((prompt, refs, size))
    if "出不来" in prompt:
        raise diy.Refused(500)
    return JPEG


def design(count=1, **args):
    one = dict(title="回归围巾", line="低调耐看,百搭", prompt="藏青格纹围巾", match="灰大衣", points=["细格纹", "长流苏"], colors=[{"name": "藏青", "hex": "#1F2A44"}, {"name": "坏", "hex": "red"}])
    one.update({k: args.pop(k) for k in list(args) if k in one})
    spec = dict(kind="羊绒围巾", base=0, options=[dict(one, title=one["title"] + (str(i) if i else "")) for i in range(count)], keep=["别太花"], next=["流苏短一点"], reply="按格纹出图。")
    return {"tool_calls": [{"function": {"name": "generate_design", "arguments": json.dumps(dict(spec, **args))}}]}


# 中转接口会丢 system 消息：说明并进第一条消息，带图的、以模型的话开头的都不丢
told = {"role": "system", "content": "回归说明"}
assert [m["role"] for m in diy.folded([told, {"role": "user", "content": "你好"}])] == ["user"] and "回归说明" in diy.folded([told, {"role": "user", "content": "你好"}])[0]["content"]
assert diy.folded([told, {"role": "user", "content": [{"type": "image_url"}]}])[0]["content"][1] == {"type": "image_url"}
assert [m["role"] for m in diy.folded([told, {"role": "assistant", "content": "好"}, {"role": "user", "content": "换"}])] == ["user", "assistant", "user"]
diy.ask, diy.paint = ask, paint
web = TestClient(server.app, base_url="http://127.0.0.1")
post = lambda path, body: web.post("/api/diy/" + path, json=body, headers={"Origin": "http://127.0.0.1"})
base = diy.used()

# 只收本页面发来的请求；会话号、内容不对就拒绝
assert web.post("/api/diy/status", json={}).status_code == 403
assert post("status", {}).json() == {"live": True, "code": False}
assert post("chat", {"session": "x", "text": "围巾"}).status_code == 400
assert post("chat", {"session": SID, "text": ""}).status_code == 400
assert post("chat", {"session": SID, "text": "围巾", "images": ["http://example.com/a.png"]}).status_code == 400

# 信息不够时模型只追问，不出图
answers.append({"content": "想做哪一类？"})
assert post("chat", {"session": SID, "text": "想定制"}).json() == {"text": "想做哪一类？"}

# 首轮给四个方向，编号连着排；上传的花纹作为参考图，试穿图是有搭配、没有模特的正面图
answers.append(design(4, uploads="花纹"))
reply = post("chat", {"session": SID, "text": "用这个花纹做围巾", "images": [PATTERN]}).json()
assert reply["text"] == "按格纹出图。" and reply["keep"] == ["别太花"] and reply["next"] == ["流苏短一点"], reply
assert [(j["n"], j["kind"]) for j in reply["jobs"]] == [(n, "羊绒围巾") for n in (1, 2, 3, 4)], reply
job = reply["jobs"][0]["job"]
first = post("render", {"session": SID, "job": job}).json()
assert first["label"] == "回归围巾" and first["n"] == 1 and first["src"].startswith("/diy/") and not first["flat"], first
# 汉字后面的半角逗号换成全角；不成样子的色值不要
assert first["line"] == "低调耐看，百搭" and first["colors"] == [{"name": "藏青", "hex": "#1f2a44"}], first
prompt, refs, size = painted[-1]
assert refs == [PATTERN] and size == "1728x2304" and "图 1只取图案花纹" in prompt and "灰大衣" in prompt, painted[-1]
assert "隐形模特" in prompt and "正面平视" in prompt and "平光" in prompt, prompt
got = web.get(first["src"])
assert got.status_code == 200 and got.content == JPEG and got.headers["content-type"] == "image/jpeg"
# 出好的图再来要，给回同一张，不重画、不再算额度；不认识的请求号不给
again = post("render", {"session": SID, "job": job})
assert again.status_code == 200 and again.json() == first and len(painted) == 1, again.text
assert diy.used() == base + 1
assert post("render", {"session": SID, "job": "0" * 16}).status_code == 404
assert post("render", {"session": "cd" * 16, "job": job}).status_code == 404
assert web.get("/diy/../store.db").status_code == 404 and web.get("/diy/" + "0" * 16 + ".jpg").status_code == 404

# 在指定的那一版上改：那一版的图作参考；模型看得到有哪些版、顾客在看哪一版、一直要遵守的要求
answers.append(design(base=1, title="酒红围巾", prompt="改成酒红色"))
seen = []
diy.ask = lambda messages: (seen.append(messages), ask(messages))[1]
reply = post("chat", {"session": SID, "text": "改成酒红色", "seen": 1}).json()
system = seen[0][0]["content"]
assert "第 1 版「回归围巾」" in system and "正在看第 1 版" in system and "别太花" in system, system[-300:]
assert seen[0][-1]["content"] == "改成酒红色", seen[0]
second = post("render", {"session": SID, "job": reply["jobs"][0]["job"]}).json()
prompt, refs, size = painted[-1]
assert refs == ["data:image/jpeg;base64," + base64.b64encode(JPEG).decode()] and "只改这一处" in prompt, painted[-1]
assert second["id"] != first["id"] and second["n"] == 5

# 模型报的版号没出成时，改顾客正在看的那一版，不会当成新设计
answers.append(design(base=3, prompt="加长"))
reply = post("chat", {"session": SID, "text": "加长一点", "seen": 1}).json()
assert diy.sessions[SID]["jobs"][reply["jobs"][0]["job"]]["base"] == 1

# 单品图：拿那一版的试穿图当参考，同一版只出一张；看图页和文字资料都能打开
card = post("card", {"session": SID, "n": 1}).json()
assert post("card", {"session": SID, "n": 1}).json() == card and post("card", {"session": SID, "n": 99}).status_code == 404
flat = post("render", {"session": SID, "job": card["job"]}).json()
prompt, refs, size = painted[-1]
assert flat["id"] == first["id"] and flat["flat"].startswith("/diy/") and flat["flat"] != flat["src"], flat
assert len(refs) == 1 and "单品图" in prompt and "搭配的其他衣服都不要" in prompt, prompt
assert web.get("/diy/" + first["id"] + ".json").json() == flat
assert "/fit/card.js" in web.get("/look/" + first["id"]).text
assert web.get("/look/" + "0" * 16).status_code == 404 and web.get("/look/..%2f..%2fusage").status_code == 404

# 工厂只做三类：品类对不上就不出图，把模型的话转给顾客
answers.append(design(kind="羊绒帽子", reply="工厂只做羊绒衫、外套和围巾。"))
assert post("chat", {"session": SID, "text": "做顶帽子"}).json() == {"text": "工厂只做羊绒衫、外套和围巾。"}
base += 1

# 没出成的图不算额度，原请求可以再试一次
answers.append(design(prompt="出不来的图"))
reply = post("chat", {"session": SID, "text": "再来一张"}).json()
assert post("render", {"session": SID, "job": reply["jobs"][0]["job"]}).status_code == 502
assert diy.used() == base + 2
diy.paint = lambda prompt, refs, size: paint("换个说法", refs, size)
assert post("render", {"session": SID, "job": reply["jobs"][0]["job"]}).status_code == 200
assert diy.used() == base + 3
diy.paint = paint

# 同一张图最多试三次，之后要重新描述；失败的都不算额度
answers.append(design(prompt="出不来的图"))
reply = post("chat", {"session": SID, "text": "再来一张"}).json()
codes = [post("render", {"session": SID, "job": reply["jobs"][0]["job"]}).status_code for _ in range(4)]
assert codes == [502, 502, 502, 429] and diy.used() == base + 3, codes


# 连接断了重发、或者两边同时来要同一张：只画一次，拿到的是同一张
async def twice(job):
    slow = diy.paint

    async def wait(prompt, refs, size):
        await asyncio.sleep(0.05)
        return await slow(prompt, refs, size)

    diy.paint = wait
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=server.app), base_url="http://127.0.0.1"
    ) as both:
        send = lambda: both.post(
            "/api/diy/render", json={"session": SID, "job": job}, headers={"Origin": "http://127.0.0.1"}
        )
        got = await asyncio.gather(send(), send())
    diy.paint = slow
    return [r.json() for r in got]


answers.append(design())
reply = post("chat", {"session": SID, "text": "再来一张"}).json()
count = len(painted)
one, two = asyncio.run(twice(reply["jobs"][0]["job"]))
assert one == two and one["src"].startswith("/diy/") and len(painted) == count + 1, (one, two)
assert diy.used() == base + 4

# 一次对话出的图有上限
limit, diy.PER_SESSION = diy.PER_SESSION, 5
answers.append(design())
reply = post("chat", {"session": SID, "text": "再来一张"}).json()
assert post("render", {"session": SID, "job": reply["jobs"][0]["job"]}).status_code == 429
diy.PER_SESSION = limit

# 默认每天不限，张数照记；设了上限才拦，同一个请求在额度放开后还能用
assert diy.DAILY == math.inf and diy.used() == base + 4
diy.DAILY = base + 4
assert post("render", {"session": SID, "job": reply["jobs"][0]["job"]}).status_code == 429
assert diy.used() == base + 4

# 对外开放设了试衣码时，对话要带对的码
diy.CODE = "2468"
assert post("status", {}).json() == {"live": True, "code": True}
assert post("chat", {"session": SID, "text": "围巾"}).status_code == 403
assert post("chat", {"session": SID, "text": "围巾", "code": "0000"}).status_code == 403
answers.append({"content": [{"type": "text", "text": "想要什么颜色？"}]})
assert post("chat", {"session": SID, "text": "围巾", "code": "2468"}).json() == {"text": "想要什么颜色？"}
diy.CODE = ""

# 模型给的出图参数不成样子时，当作没出图，不报错
answers.append({"content": "", "tool_calls": [{"function": {"name": "generate_design", "arguments": "[]"}}]})
assert "jobs" not in post("chat", {"session": SID, "text": "围巾"}).json()

# 对话句数也有上限
turns = diy.used(what="话")
assert turns >= 5, turns
diy.DAILY = 0
assert post("chat", {"session": SID, "text": "围巾"}).status_code == 429
assert diy.used(what="话") == turns
diy.DAILY = base + 4

# 对话模型不通时照实说；没配密钥时整个功能关闭
diy.ask = lambda messages: (_ for _ in ()).throw(diy.Refused(502))
assert post("chat", {"session": SID, "text": "围巾"}).status_code == 502
diy.KEY = ""
assert post("status", {}).json() == {"live": False, "code": False}
assert post("chat", {"session": SID, "text": "围巾"}).status_code == 503
print("diy OK")
