"""故事片的服务端回归：对话、出图、视频、配音都接到本机的假接口，不联网、不花额度；合成是真的跑 ffmpeg。

  python -m tests.film               跑回归
  python -m tests.film serve 18799   只起假接口，配合页面手动看（ORDOS_DIY_BASE 指过来）
"""
import base64, io, json, os, socket, subprocess, sys, tempfile, threading, time, wave

os.environ.setdefault("ORDOS_DATA", tempfile.mkdtemp())
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 0
if not PORT:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        PORT = s.getsockname()[1]
os.environ.update(ORDOS_DIY_KEY="regression", ORDOS_DIY_BASE=f"http://127.0.0.1:{PORT}", ORDOS_FILM_DAILY="3", ORDOS_FILM_BUDGET="7")
import uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

calls = dict(chat=[], image=[], video=[], voice=[])
broken, queue = set(), []


def ffmpeg(*args):
    return subprocess.run(["ffmpeg", "-v", "error", *args], capture_output=True, check=True).stdout


def shot(n, **more):
    return dict(dict(scene=f"第 {n} 个画面，玄关挂钩上的围巾", motion="固定机位，流苏轻轻晃一下", say=["他总说，自己不怕冷。", "第二天，围巾不见了。", "哦，在他脖子上。", "百分百山羊绒，都能围。"][n - 1], basis=["面料"] if n == 4 else ["过渡"], item=n != 2, same=n == 2), **more)


SCRIPT = dict(
    title="围巾不见了", look="浅燕麦色细绒围巾，两端长流苏", cast="妻子穿米白针织衫，丈夫穿深灰大衣", place="北方公寓玄关，清晨窗光", voice="女声",
    caption="他说不怕冷，围巾却不见了。", reply="先看第一镜，围巾要挂得好看。", shots=[shot(n) for n in (1, 2, 3, 4)],
    end=dict(say="这回，得买两条。", basis=["过渡"], product="精纺羊绒围巾", selling="山羊绒 100%，男女都能围", selling_basis=["面料"], cta="点开商品，看看十二种颜色"),
)
STORIES = dict(
    hesitation="怕买了没人戴", best=2, reply="先看第二个，矛盾最清楚。",
    stories=[dict(title=t, hook="他总说，自己不怕冷。", plot="围巾挂在门口，第二天不见了，原来在他脖子上。", why="男女都能围，回答怕闲置") for t in ("门口的空挂钩", "围巾不见了", "多出来的一条")],
)


async def talk(req):
    body = await req.json()
    names = [t["function"]["name"] for t in body["tools"]]
    last = body["messages"][-1]["content"]
    # 第一句话前面并着工作说明，只看商户说的那半段。
    text = (last if isinstance(last, str) else next(x["text"] for x in reversed(last) if x["type"] == "text")).split("下面是对话】")[-1]
    calls["chat"].append(dict(names=names, text=text, all=json.dumps(body["messages"], ensure_ascii=False)))
    if names == ["screen"]:
        got = ("screen", dict(rows=[dict(hook="挂钩很清楚", recall="一条围巾", doubt="谁戴的", barrier="尺寸不清楚", change="改成展示长度") for _ in json.loads(text)]))
    elif names == ["judge"]:
        bad = "挑毛病" in text and "挑毛病" not in broken
        broken.add("挑毛病") if bad else None
        got = ("judge", dict(ok=not bad, why="多了一只手" if bad else ""))
    elif queue:
        got = queue.pop(0)
    elif "edit_script" in names and "改" in text:
        got = ("edit_script", dict(reply="第三句改短了。", shots=[dict(n=3, say="在他脖子上呢。")]))
    elif any(x in text for x in ("就拍", "脚本", "write_script")):
        got = ("write_script", SCRIPT)
    elif "吗" in text:
        return JSONResponse(dict(choices=[dict(message=dict(content="可以，商品页写的是男女通用。"))]))
    else:
        got = ("pitch_stories", STORIES)
    call = dict(function=dict(name=got[0], arguments=json.dumps(got[1], ensure_ascii=False)))
    return JSONResponse(dict(choices=[dict(message=dict(content="", tool_calls=[call]))]))


async def paint(req):
    body = await req.json()
    calls["image"].append(body)
    n = len(calls["image"])
    img = ffmpeg("-f", "lavfi", "-i", f"gradients=s=720x1280:c0=0x{(n * 2654435761) % 0xFFFFFF:06x}:c1=0xe8e0d0:d=1", "-frames:v", "1", "-f", "mjpeg", "-")
    return JSONResponse(dict(data=[dict(b64_json=base64.b64encode(img).decode())]))


async def film(req):
    body = await req.json()
    calls["video"].append(body)
    return JSONResponse(dict(id=f"job{len(calls['video'])}"))


async def state(req):
    ident = req.path_params["id"]
    if ident in broken:
        return JSONResponse(dict(status="failed", error="x"))
    return JSONResponse(dict(status="completed", video_url=f"http://127.0.0.1:{PORT}/file/{ident}.mp4"))


async def movie(req):
    with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
        ffmpeg("-y", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=24:d=4", "-pix_fmt", "yuv420p", f.name)
        return Response(open(f.name, "rb").read())


async def voice(req):
    body = await req.json()
    calls["voice"].append(body)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(24000)
        import math
        w.writeframes(b"".join(int(6000 * math.sin(i / 12)).to_bytes(2, "little", signed=True) for i in range(int(24000 * 0.2 * len(body["input"])))))
    return Response(out.getvalue(), media_type="audio/wav")


fake = Starlette(routes=[
    Route("/chat/completions", talk, methods=["POST"]), Route("/images/generations", paint, methods=["POST"]),
    Route("/videos", film, methods=["POST"]), Route("/videos/{id}", state), Route("/file/{name}", movie), Route("/audio/speech", voice, methods=["POST"]),
])


def check():
    from services import content, film, materials, production, store
    film.PAUSE = 0.1
    pics = store.DATA / "listings"
    pics.mkdir(parents=True, exist_ok=True)
    for name in ("a.jpg", "b.jpg"):
        ffmpeg("-y", "-f", "lavfi", "-i", "color=0xd8cbb8:s=600x800", "-frames:v", "1", str(pics / name))
    row = dict(id="1" * 12, title="精纺羊绒围巾", kind="羊绒围巾", gender="男女", shop="帕阑蒂", brand="帕阑蒂", cover="/listing/a.jpg", tryon="/listing/b.jpg",
               params=[["面料", "山羊绒 100%"], ["适用", "男女通用"], ["颜色", "12 色"]], services=["包邮"], collected="2026-12-16", price="399")
    store.listings = lambda every=False: [row, dict(row, id="2" * 12, cover="", tryon="")]

    def refuse(fn, *args):
        try:
            fn(*args)
        except ValueError as exc:
            return str(exc)
        raise AssertionError("本该拒绝")

    # 没图的商品不能拍；价格不进依据；给页面的清单里没有价格
    start = film.board()
    assert [g["id"] for g in start["goods"]] == ["1" * 12] and start["left"] == 3 and start["live"], start
    assert "399" not in json.dumps(film.facts(row), ensure_ascii=False)
    assert "有图" in refuse(film.chat, "", "2" * 12, "拍这个")
    assert "说一句" in refuse(film.chat, "", "1" * 12, " ")

    # 第一句就给三个故事；选一个写成脚本；说明、商品事实和商品图都带到了
    research = dict(id="cashmere", version="2026-12-17.1", topic="wrap", segment="gift")
    f = film.chat("", "1" * 12, "拍这条围巾", research)
    assert "给家人送礼" in calls["chat"][0]["all"] and f["research"]["missing"] == ["尺寸/长度"]
    assert "wrap" not in [a["id"] for a in f["facts"]]
    assert "内容已变" in refuse(film.screen, f["id"], "old")
    seen = film.screen(f["id"], f["screenKey"])
    assert len(seen["screening"]["rows"]) == 3 and "推荐" not in calls["chat"][-1]["text"]
    already = film.spent()
    assert film.screen(f["id"], f["screenKey"]) == seen and film.spent() == already
    assert len(f["stories"]) == 3 and f["best"] == 2 and not f["script"] and f["talk"][-1]["text"] == "先看第二个，矛盾最清楚。", f["talk"]
    assert "山羊绒 100%" in calls["chat"][0]["all"] and "短片编导" in calls["chat"][0]["all"] and "data:image/jpeg" in calls["chat"][0]["all"]
    ident = f["id"]
    assert "先选一个故事" in refuse(film.make, ident)
    # 超字数、依据不认识、卖点没依据、违禁词：退回去让它自己改，改好才算数
    bad = json.loads(json.dumps(SCRIPT))
    bad["shots"][0]["say"] = "他总是跟我说自己一点儿也不怕冷所以从来不戴。"
    bad["shots"][3]["basis"] = ["质检报告"]
    bad["end"].update(selling="全网第一的围巾", selling_basis=["过渡"])
    queue.append(("write_script", bad))
    f = film.chat(ident, "", "就拍第二个")
    told = calls["chat"][-1]["text"]
    assert all(x in told for x in ("第 1 句有", "质检报告", "selling 要有", "全网第一")), told
    assert not f["screening"] and f["screenKey"] != seen["screenKey"]
    assert f["version"] == 1 and f["script"]["shots"][3]["basis"] == ["面料"] and f["shots"][0]["frame"] == "", f["script"]
    assert f["adoption"]["stage"] == "脚本" and f["adoption"]["version"] == 1
    # 只提问不改东西
    assert film.chat(ident, "", "男的能戴吗")["version"] == 1

    def wait():
        for _ in range(600):
            x = film.detail(ident)
            if x["state"] not in ("排队", "制作中"):
                return x
            time.sleep(0.2)
        raise AssertionError("没做完")

    # 第三个视频任务失败：其余三镜照样做完，没花的退回；接着做只补那一镜
    whole = f["need"]
    assert 0.7 < whole < 0.75, whole
    before = film.spent()[1]
    broken.add("job3")
    assert film.make(ident)["state"] in ("排队", "制作中")
    assert "正在做" in refuse(film.make, ident) and "正在做" in refuse(film.chat, ident, "", "改一下")
    x = wait()
    assert x["state"] == "没做完" and "接着做" in x["error"] and sum(bool(s["clip"]) for s in x["shots"]) == 3, x
    assert x["need"] == film.CLIP and film.spent() == (1, round(before + whole - film.CLIP, 4)), (x["need"], film.spent())
    film.make(ident)
    x = wait()
    assert x["state"] == "做好了" and len(calls["video"]) == 5 and len(calls["image"]) == 4 and len(calls["voice"]) == 5, (x, {k: len(v) for k, v in calls.items()})
    assert x["adoption"]["stage"] == "成片" and x["adoption"]["key"] == x["screenKey"]
    assert film.spent() == (1, round(before + whole, 4)) and x["need"] == 0 and not x["film"]["stale"]
    # 参考图：第二镜没有商品、和第一镜同一个地方，只带第一镜；第三镜只带商品图
    refs = [len(b.get("image") or []) for b in calls["image"]]
    assert refs == [1, 1, 1, 1] and "前一个镜头" in "".join(b["prompt"] for b in calls["image"]), refs
    assert all(b["seconds"] == 4 and b["mute_voice"] and "不出现正脸" in b["prompt"] for b in calls["video"])
    # 成片：竖屏、有声音、时长跟着配音走
    path = film.file(ident, x["film"]["file"])
    info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height:format=duration", "-of", "json", str(path)]))
    assert [s["codec_name"] for s in info["streams"]] == ["h264", "aac"] and (info["streams"][0]["width"], info["streams"][0]["height"]) == (1080, 1920), info
    assert abs(float(info["format"]["duration"]) - x["film"]["seconds"]) < 0.2 and 12 < x["film"]["seconds"] < 18, (info, x["film"])
    assert film.file(ident, "film.json") is None and film.file("..", "item.jpg") is None

    # 只改一句口播：画面和视频都不重做，只多一条配音
    x = film.chat(ident, "", "第三句改短一点")
    assert x["version"] == 2 and x["need"] == film.VOICE and x["film"]["stale"] and "先把这一版" in refuse(film.send, ident), x["need"]
    film.make(ident)
    x = wait()
    assert x["state"] == "做好了" and len(calls["image"]) == 4 and len(calls["video"]) == 5 and len(calls["voice"]) == 6 and film.spent()[0] == 1
    # 重拍第四镜只出一张图、一段视频；核对出毛病会自己重画一次
    with film.lock:
        f = film.load(ident)
        f["script"]["shots"][3]["scene"] += "，挑毛病"
        film.keep(f)
    film.redo(ident, 4)
    x = wait()
    assert x["state"] == "做好了" and len(calls["image"]) == 6 and len(calls["video"]) == 6 and "多了一只手" in calls["image"][-1]["prompt"] and x["shots"][3]["note"] == "", x["shots"]
    assert "没有这一镜" in refuse(film.redo, ident, 9)

    # 服务重启：做到一半的片子，页面来问就接着做，提交过的视频只取结果
    f = film.load(ident)
    rows, _ = film.pieces(f["script"])
    (film.DIR / ident / rows[0]["clip"]).unlink()
    (film.DIR / ident / film.final(f["script"])).unlink()
    assert film.need(f) == 0
    film.patch(ident, state="制作中")
    x = wait()
    assert x["state"] == "做好了" and len(calls["video"]) == 6, x

    # 存成稿件：依据一起带过去，再存一次还是同一份；片子变了才出新版
    ep = content.get("episodes", film.send(ident)["episode"])
    assert ep["research"]["topic"]["id"] == "wrap" and "非商品依据" in ep["notes"]
    assert "调研采用" in ep["notes"]
    assert ep["tag"] == "故事片" and ep["version"] == 1 and ep["revision"] == "帕阑蒂 精纺羊绒围巾" and len(ep["script"]) == 6, ep
    assert film.send(ident)["episode"] == ep["id"] and content.get("episodes", ep["id"])["version"] == 1
    rows = materials.basis(ep["script"], [], None, ep["goods"]["rows"])
    assert rows[3]["ids"] == ["面料"] and "山羊绒 100%" in rows[3]["facts"][0] and "店铺商品页" in rows[3]["facts"][0], rows
    assert "故事片请回" in refuse(production.update, "pack", ep["id"], ep["script"])
    # 送审单：句句带依据，写明 AI 生成和没核对质检报告
    sent = []
    production.erp.call = lambda action, role=None, **kw: sent.append(kw) or dict(ticket=kw["request"]["ticket"], stage=kw["request"]["stage"], state="待专家审核", opinion="")
    production.update("send", ep["id"], stage="脚本")
    assert sent[0]["request"]["film"] == ident
    assert sent[0]["revision"] == "帕阑蒂 精纺羊绒围巾" and all(x in sent[0]["request"]["brief"] for x in ("〔面料〕面料：山羊绒 100%", "没有核对过质检报告", "AI 生成")), sent

    # 额度：条数到了不能再开拍，已经拍过的当天还能接着改
    for n in (2, 3):
        y = film.chat("", "1" * 12, "写脚本，就拍围巾")
        film.make(y["id"])
        ident = y["id"]
        assert wait()["state"] == "做好了"
    y = film.chat("", "1" * 12, "写脚本，就拍围巾")
    assert film.board()["left"] == 0 and "额度用完" in refuse(film.make, y["id"])
    film.BUDGET = film.spent()[1]
    assert "额度用完" in refuse(film.chat, "", "1" * 12, "拍围巾") and "额度用完" in refuse(film.redo, ident, 1)
    print("故事片：三个故事、脚本核对、分镜制作、断点续做、改一镜只重做一镜、存稿送审与每日额度 OK")


if __name__ == "__main__":
    server = uvicorn.Server(uvicorn.Config(fake, port=PORT, log_level="error"))
    if "serve" in sys.argv:
        server.run()
    else:
        threading.Thread(target=server.run, daemon=True).start()
        while not server.started:
            time.sleep(0.05)
        check()
