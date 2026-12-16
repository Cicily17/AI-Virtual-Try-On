"""DIY 定制的服务端回归。对话模型和图像模型都换成假的，不联网、不花额度。"""
import asyncio, json, os, tempfile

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


def design(**args):
    spec = dict(kind="羊绒围巾", title="回归围巾", prompt="藏青格纹围巾", reply="按格纹出图。")
    return {"tool_calls": [{"function": {"name": "generate_design", "arguments": json.dumps(dict(spec, **args))}}]}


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

# 带图案出图：图案作为参考图传给图像模型，图片落在本机并能取回
answers.append(design(use_uploads=True))
reply = post("chat", {"session": SID, "text": "用这个花纹做围巾", "images": [PATTERN]}).json()
assert reply["text"] == "按格纹出图。" and reply["kind"] == "羊绒围巾", reply
first = post("render", {"session": SID, "job": reply["job"]}).json()
assert first["label"] == "回归围巾" and first["src"].startswith("/diy/"), first
prompt, refs, size = painted[-1]
assert refs == [PATTERN] and size == "2048x2048" and "没有模特" in prompt, painted[-1]
got = web.get(first["src"])
assert got.status_code == 200 and got.content == JPEG and got.headers["content-type"] == "image/jpeg"
# 出好的图再来要，给回同一张，不重画、不再算额度；不认识的请求号不给
again = post("render", {"session": SID, "job": reply["job"]})
assert again.status_code == 200 and again.json() == first and len(painted) == 1, again.text
assert diy.used() == base + 1
assert post("render", {"session": SID, "job": "0" * 16}).status_code == 404
assert post("render", {"session": "cd" * 16, "job": reply["job"]}).status_code == 404
assert web.get("/diy/../store.db").status_code == 404 and web.get("/diy/" + "0" * 16 + ".jpg").status_code == 404

# 在上一张上修改：上一张设计稿作为参考图；模型看得到“上一张是什么”
answers.append(design(edit_last=True, title="酒红围巾", prompt="改成酒红色"))
seen = []
diy.ask = lambda messages: (seen.append(messages), ask(messages))[1]
reply = post("chat", {"session": SID, "text": "改成酒红色"}).json()
assert "回归围巾" in seen[0][0]["content"] and seen[0][-1]["content"] == "改成酒红色", seen[0]
second = post("render", {"session": SID, "job": reply["job"]}).json()
prompt, refs, size = painted[-1]
assert len(refs) == 1 and refs[0].startswith("data:image/jpeg;base64,") and "其余保持不变" in prompt, painted[-1]
assert second["id"] != first["id"]

# 没出成的图不算额度，原请求可以再试一次
answers.append(design(prompt="出不来的图"))
reply = post("chat", {"session": SID, "text": "再来一张"}).json()
assert post("render", {"session": SID, "job": reply["job"]}).status_code == 502
assert diy.used() == base + 2
diy.paint = lambda prompt, refs, size: paint("换个说法", refs, size)
assert post("render", {"session": SID, "job": reply["job"]}).status_code == 200
assert diy.used() == base + 3
diy.paint = paint

# 同一张图最多试三次，之后要重新描述；失败的都不算额度
answers.append(design(prompt="出不来的图"))
reply = post("chat", {"session": SID, "text": "再来一张"}).json()
codes = [post("render", {"session": SID, "job": reply["job"]}).status_code for _ in range(4)]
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
one, two = asyncio.run(twice(reply["job"]))
assert one == two and one["src"].startswith("/diy/") and len(painted) == count + 1, (one, two)
assert diy.used() == base + 4

# 一次对话出的图有上限
limit, diy.PER_SESSION = diy.PER_SESSION, 4
answers.append(design())
reply = post("chat", {"session": SID, "text": "再来一张"}).json()
assert post("render", {"session": SID, "job": reply["job"]}).status_code == 429
diy.PER_SESSION = limit

# 每天的出图张数有上限；同一个请求在额度放开后还能用
diy.DAILY = base + 4
assert post("render", {"session": SID, "job": reply["job"]}).status_code == 429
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
assert "job" not in post("chat", {"session": SID, "text": "围巾"}).json()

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
