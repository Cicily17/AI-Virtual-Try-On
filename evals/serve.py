"""评测用的试衣间：跑的是同一套程序，数据放在临时目录里的副本，不碰正式数据，商品照片按原样拷一份。

python -m evals.serve 数据目录 --free        不调任何付费模型，出的图是现成的一张（--shot 指定）
python -m evals.serve 数据目录 --images 24   真出图，最多这么多张，用完就停

评测要固定「谁穿哪件」，所以魔镜挑衣服那一步由 数据目录/plan.json 指定（{"keys": [商品 key]}），其余照旧。
"""
import argparse, json, shutil, sqlite3, sys
from pathlib import Path

from services import store

ap = argparse.ArgumentParser()
ap.add_argument("home", type=Path)
ap.add_argument("--free", action="store_true")
ap.add_argument("--shot", type=Path)
ap.add_argument("--images", type=int, default=0)
ap.add_argument("--port", type=int, default=18775)
opt = ap.parse_args()

real, home = store.DATA, opt.home.resolve()
assert real.resolve() not in (home, *home.parents), "数据目录不能放在正式数据里面"
home.mkdir(parents=True, exist_ok=True)
if not (home / "shop.db").exists():
    shutil.copytree(real / "listings", home / "listings")
    # 只带在售商品，询单、手机号这些不拷。
    with sqlite3.connect(f"file:{real / 'shop.db'}?mode=ro", uri=True) as old:
        ddl = old.execute("select sql from sqlite_master where name='listings'").fetchone()[0]
        rows = old.execute("select * from listings").fetchall()
    with sqlite3.connect(home / "shop.db") as new:
        new.execute(ddl)
        new.executemany(f"insert into listings values({','.join('?' * len(rows[0]))})", rows)
store.DATA = home

from services import diy, magic, server  # noqa: E402  数据目录换好了才能加载

assert diy.DIR.parent == magic.DIR.parent == home
diy.CODE = ""
magic.DAILY = opt.images
asking, read = diy.ask, {}


async def ask(messages, tools=diy.TOOLS, must=False):
    name = tools[0]["function"]["name"]
    if name == "dress":
        keys = json.loads((home / "plan.json").read_text())["keys"]
        picks = [r["no"] for r in magic.goods({}) if r["key"] in keys]
        args = dict(
            picks=picks, partner=[dict(part="内搭", what="米白细针圆领衫"), dict(part="下装", what="深灰直筒裤"), dict(part="鞋", what="黑色皮鞋")],
            title="评测", color="", shape="", scene="", keep=[], next=[], reply="评测用的一套。",
        )
        return {"tool_calls": [{"function": {"name": name, "arguments": json.dumps(args)}}]}
    if not opt.free:
        # 中转接口时好时坏：评测里多试几次；同一张人物照片的判断记下来，不重复问。
        key = name + str(hash(json.dumps(messages))) if name == "photo_report" else None
        if key in read:
            return read[key]
        for left in (2, 1, 0):
            try:
                got = await asking(messages, tools, must)
                break
            except Exception:
                if not left:
                    raise
        if key:
            read[key] = got
        return got
    args = dict(
        people=1, adult="成年", face="清楚", view="半身", light="正常", filtered=False, depth="中", hair=True, body=dict(clear=False, facts=[], goals=[]),
    ) if name == "photo_report" else dict(face=True, body=True, goods=True, clean=True, wrong=[], issue="")
    return {"tool_calls": [{"function": {"name": name, "arguments": json.dumps(args)}}]}


diy.ask = ask
# 评测挑哪件就穿哪件，不按「第一套要带外套」补件。
compose = magic.compose


def only(s, args, aim=None, said=""):
    look = compose(s, args, aim, said)
    look["rows"] = [r for r in look["rows"] if r["no"] in args["picks"]]
    kinds = [r["kind"] for r in look["rows"]]
    look["partner"] = [p for p in look["partner"] if not (p["part"] == "内搭" and "羊绒衫" in kinds)]
    return look


magic.compose = only
if opt.free:
    diy.KEY, magic.DAILY = "free", 999

    async def paint(prompt, refs, size):
        return opt.shot.read_bytes()

    diy.paint = paint

if __name__ == "__main__":
    import uvicorn

    print("评测试衣间", opt.port, "免费" if opt.free else f"最多出 {opt.images} 张图", file=sys.stderr)
    uvicorn.run(server.app, host="127.0.0.1", port=opt.port, log_level="warning")
