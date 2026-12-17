"""商户素材归属、私存授权、模型选片、换片与 FFmpeg 直剪。全程在隔离库运行。"""
import asyncio, hashlib, json, os, tempfile, wave
from pathlib import Path
from unittest.mock import patch, AsyncMock
from copy import deepcopy

work = tempfile.TemporaryDirectory()
os.environ["ORDOS_DATA"] = work.name
from tests.film import SCRIPT, ffmpeg
from services import footage as lib, film, store, desk, content
from starlette.testclient import TestClient

root = Path(work.name)
lib.ACCOUNTS = root / "accounts"
a, b = "1" * 12, "2" * 12
user = ("merchant", "example-test")
other = ("other", "different-test")
lib.ACCOUNTS.write_text(
    json.dumps(
        {
            name: dict(digest=hashlib.sha256(pw.encode()).hexdigest(), goods=[sku])
            for (name, pw), sku in [(user, a), (other, b)]
        }
    )
)
base = "https://127.0.0.1"
client = TestClient(desk.app, base_url=base, headers={"origin": lib.HOST})
pics = root / "listings"
pics.mkdir()


def pic(name, color):
    ffmpeg(
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s=320x320",
        "-frames:v",
        "1",
        str(pics / name),
    )
    return (pics / name).read_bytes()


red = pic("x.jpg", "red")
blue = pic("y.png", "blue")
white = pic("z.webp", "white")
with store.db() as db:
    for goods in [a, b]:
        db.execute(
            "insert into listings(id,title,kind,shop,brand,image,info) values(?,?,?,?,?,?,?)",
            (
                goods,
                "圆领",
                "羊绒衫",
                "店铺",
                "测试",
                "x.jpg",
                json.dumps(dict(params=[["面料", "山羊绒100%"]])),
            ),
        )
ffmpeg(
    "-y",
    "-f",
    "lavfi",
    "-i",
    "color=c=green:s=320x320:r=24",
    "-f",
    "lavfi",
    "-i",
    "sine=frequency=480",
    "-t",
    "2",
    "-c:v",
    "libx264",
    "-c:a",
    "aac",
    str(root / "video.mp4"),
)
video = (root / "video.mp4").read_bytes()


def upload(data, kind="洗标原图", goods=a, auth=user, start=0):
    return client.post(
        "/footage/upload",
        params=dict(goods=goods, kind=kind, start=start),
        content=data,
        auth=auth,
    )


def access(ident, yes=True, goods=a, auth=user):
    return client.post(
        "/footage/access",
        params=dict(id=ident, goods=goods, use="yes" if yes else "no"),
        auth=auth,
    )


assert client.get("/footage/").status_code == 401
assert client.get("/footage/", auth=user).status_code == 200
assert (
    client.post(
        "/footage/list", headers={"origin": "https://invalid.example"}, auth=user
    ).status_code
    == 403
)
assert upload(red, goods=b).status_code == 400
assert upload(b"not a real image").status_code == 400
assert upload(video, start=6).status_code == 400


def add(data, kind, **kw):
    r = upload(data, kind, **kw)
    assert r.status_code == 200, r.text
    return r.json()["id"]


label = add(red, "洗标原图")
assert upload(red).json() == {"id": label, "duplicate": True}
assert (
    client.get(
        "/footage/preview", params=dict(id=label, file="thumb.jpg"), auth=other
    ).status_code
    == 404
)
assert (
    client.get(
        "/footage/preview", params=dict(id=label, file="original"), auth=user
    ).status_code
    == 404
)
assert client.get("/cutaway/" + label + "/clip.mp4").status_code == 404
assert not lib.available(a)
assert access(label, auth=other, goods=b).status_code == 400
front = add(video, "整件外观", start=0.4)
fabric = add(blue, "成分标")
expense = add(white, "洗护费用依据")
for ident in [label, front, fabric, expense]:
    assert access(ident).status_code == 200
assert (
    client.get(
        "/cutaway/" + label + "/clip.mp4", headers={"Range": "bytes=0-55"}
    ).status_code
    == 206
)
assert not json.loads(
    lib.tool(
        "ffprobe",
        "-select_streams",
        "a",
        "-show_entries",
        "stream=index",
        "-of",
        "json",
        lib.ROOT / front / "clip.mp4",
    )
)["streams"]
assert len(lib.available(a)) == 4 and not lib.available(b)
assert label not in film.brief(film.start(b))
x = film.start(a)
s = deepcopy(SCRIPT)
for t, say in zip(
    s["shots"],
    ["头回洗，先别急。", "先看同款洗标。", "洗护要花多少？", "百分百山羊绒。"],
):
    t.update(say=say, item=True)
s["shots"][1]["asset"] = label
s["end"]["cta"] = "先问这件的洗标"
assert label in film.brief(x)
bad = deepcopy(s)
bad["shots"][0]["asset"] = "unknown"
assert film.settle(x, bad, True)[1]
assert film.settle(film.start(b), s, True)[1]
bad["shots"][0]["asset"] = label
assert film.settle(x, bad, True)[1]
assert lib.task_kind("维护方法") == "洗标原图" and lib.task_kind("面料") == "成分标"
with patch.object(
    film,
    "think",
    AsyncMock(
        return_value={
            "tool_calls": [
                dict(
                    function=dict(
                        name="write_script", arguments=json.dumps(s, ensure_ascii=False)
                    )
                )
            ]
        }
    ),
):
    for i in range(2):
        first = film.chat("", a, "直接写脚本")
        assert [q["source"]["id"] for q in first["script"]["shots"]] == [
            front,
            label,
            expense,
            fabric,
        ]
        assert film.need(film.load(first["id"])) == round(film.VOICE * 5, 4)
z = film.attach(first["id"], 1, "", first["screenKey"])
assert z["need"] > first["need"] and z["version"] == 2
z = film.attach(z["id"], 1, front, z["screenKey"])
assert z["version"] == 3 and not z["screening"]
assert access(label, False).status_code == 200
try:
    film.make(z["id"])
except ValueError as exc:
    assert "停用" in str(exc)
else:
    raise AssertionError("已停用素材仍能开拍")
assert access(label).status_code == 200


async def silence(f, voice, text, name):
    with wave.open(str(film.DIR / f["id"] / name), "wb") as fh:
        fh.setparams((1, 2, 16000, 0, "NONE", ""))
        fh.writeframes(b"\0\0" * 16000)


def forbidden(*args):
    raise AssertionError("实拍镜头不应调用出图或视频模型")


with patch.object(film, "frame", forbidden), patch.object(
    film, "clip", forbidden
), patch.object(film, "speak", silence):
    asyncio.run(film.produce(film.load(z["id"])))
result = film.detail(z["id"])
assert result["state"] == "做好了" and len(result["film"]["sources"]) == 4
assert result["shots"][1]["clip"] == f"/cutaway/{label}/clip.mp4"
copied = film.pieces(result["script"])[0][1]["clip"]
assert (film.DIR / z["id"] / copied).is_file()
assert client.get(f"/film/{z['id']}/{copied}").status_code == 404
assert access(label, False).status_code == 200
assert client.get(f"/cutaway/{label}/clip.mp4").status_code == 404
assert not film.detail(z["id"])["shots"][1]["clip"]
try:
    film.send(z["id"])
except ValueError as exc:
    assert "停用" in str(exc)
else:
    raise AssertionError("停用后仍可存为审核稿")
assert access(label).status_code == 200
movie = film.DIR / z["id"] / result["film"]["file"]
for time, channel in [(1, 1), (3.5, 0), (6, 3), (9, 2)]:
    pixel = ffmpeg(
        "-ss",
        str(time),
        "-i",
        str(movie),
        "-frames:v",
        "1",
        "-vf",
        "crop=100:100:490:880,scale=1:1",
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "-",
    )
    assert (
        min(pixel) > 220
        if channel == 3
        else pixel[channel] > 100 and sum(pixel) - pixel[channel] < 50
    ), pixel
ep = content.get("episodes", film.send(z["id"])["episode"])
assert "商户素材" in ep["kind"] and "画面与配音为 AI 生成" not in ep["kind"]
assert label in ep["notes"] and [r["id"] for r in ep["goods"]["sources"]] == [
    front,
    label,
    expense,
    fabric,
]
with store.db() as db:
    db.execute("update listings set off=1 where id=?", (a,))
assert not lib.available(a)
assert client.get(f"/cutaway/{label}/clip.mp4").status_code == 404
print(
    "权限、去重、图片及有声视频、商品隔离、跨稿复用、停用与改稿、真实 FFmpeg 合成逐镜像素和送审来源 OK"
)
