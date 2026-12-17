"""工艺草稿的评测。python -m evals.craft 结果.json

T 开头的 28 条是编的设计说明，标准答案写用例时就定好；P 开头的 8 条是店里在售款的真实商品图，答案是人看图标的。
填表要调看图模型（不出图）；配色和排针单是程序算的，另外用成批的数检查。
"""
import asyncio, itertools, json, random, re, sys
from pathlib import Path

from services import craft, diy, magic, store

HERE = Path(__file__).parent
U = craft.UNSEEN
# 主模型不通时程序会换备用的，记下实际是谁答的。
served, upstream = {}, diy.upstream


async def noted(path, body, timeout):
    data = await upstream(path, body, timeout)
    served[body["model"]] = served.get(body["model"], 0) + 1
    return data


diy.upstream = noted


def ledger():
    """排针单自己对账：一批尺寸和密度逐个排出来，把纸上写的针数、转数重新加一遍，再和要的尺寸比。"""
    num = lambda t: int(re.search(r"\d+", t).group())
    segs = lambda t: [tuple(map(int, x.split("-"))) for x in re.findall(r"\d+-\d+-\d+", t or "")]
    pins, turns = lambda t: sum(p * n for _, p, n in segs(t)), lambda t: sum(g * n for g, _, n in segs(t))
    good, off_w, off_l, refused, n = [], 0, 0, 0, 0
    for length, width, waist, shoulder, sleeve, (w, c) in itertools.product(
        (540, 620, 700, 780), (480, 560, 640), (0, 40, 80), (0, 80), (420, 480, 560), ((50, 32), (60, 40), (72, 50), (84, 60))
    ):
        n += 1
        spec = dict(length_mm=length, width_mm=width, waist_mm=width - waist, shoulder_mm=width - shoulder, sleeve_mm=sleeve, top_mm=400)
        x = craft.knit.sheet(spec, dict(gauge="", wales=w, courses=c), ["M"], "M")
        if not x["ok"]:
            refused += 1
            continue
        for p in x["pieces"]:
            r = {k["label"]: k["values"]["M"] for k in p["rows"]}
            total = num(r["总转数"])
            if p["name"] == "袖片":
                good.append(num(r["起针（含缝耗）"]) + 2 * pins(r["放针（两边各）"]) == num(r["袖顶平收"]))
                good.append(num(r["袖口罗纹"]) + turns(r["放针（两边各）"]) + num(r["放完平摇"]) == total)
                want = (400, sleeve)
            else:
                neck = "后领" if p["name"] == "后片" else "前领"
                cast = r["收夹（两边各）"]
                off = (num(cast) if "平收" in cast else 0) + pins(cast)
                good.append(num(r["起针（含缝耗）"]) - 2 * off == 2 * num(r["肩（两边各）"]) + num(r[f"{neck}中留平收"]) + 2 * pins(r[f"{neck}两边各收"]))
                good.append(pins(r.get("收腰（两边各）")) == pins(r.get("放回（两边各）")))
                part = num(r["下摆罗纹"]) + turns(r.get("收腰（两边各）")) + num(r.get("腰位平摇", "0")) + turns(r.get("放回（两边各）")) + num(r["平摇到夹位记号"])
                good.append(part + num(r[f"夹位记号到{neck}"]) + turns(r[f"{neck}两边各收"]) + num(r.get("前领收完平摇", "0")) == total)
                want = (width, length)
            a, b = map(float, re.findall(r"[\d.]+", r["折合宽 × 长"]))
            off_w, off_l = max(off_w, abs(a * 10 - want[0])), max(off_l, abs(b * 10 - want[1]))
    return {"组合": n, "排不下照实说": refused, "针数转数对得上": f"{sum(good)}/{len(good)}", "折合宽最多差毫米": round(off_w, 1), "折合长最多差毫米": round(off_l, 1)}


async def one(x, gate):
    look = dict(x, kind="羊绒衫")
    photo = None
    if x.get("photo"):
        photo = magic.encode(store.DATA / "listings" / x["photo"])
    async with gate:
        for _ in range(3):
            try:
                return await craft.sheet(look, photo)
            except Exception as exc:
                print(x["id"], type(exc).__name__, file=sys.stderr)
                await asyncio.sleep(3)
    return None


async def main():
    cases, gate = json.loads((HERE / "工艺用例.json").read_text()), asyncio.Semaphore(3)
    got = await asyncio.gather(*(one(x, gate) for x in cases))
    out = dict(实际作答的模型=served, 用例=[])
    for x, g in zip(cases, got):
        out["用例"].append(dict(id=x["id"], want=x["want"], got=g and {k: g[k] for k in x["want"]}))
    done = [r for r in out["用例"] if r["got"]]
    ok = lambda r, k: r["got"][k] in r["want"][k].split("|")
    rate = lambda rows: f"{sum(rows)}/{len(rows)}"
    for name, head in (("编的说明", "T"), ("真实商品图", "P")):
        rows = [r for r in done if r["id"][0] == head]
        out[name] = {"总": rate([ok(r, k) for r in rows for k in r["want"]])} | {k: rate([ok(r, k) for r in rows if k in r["want"]]) for k in craft.FIELDS if any(k in r["want"] for r in rows)}
    blank = [(r, k) for r in done for k, v in r["want"].items() if U in v.split("|")]
    out["缺项没瞎填"] = rate([r["got"][k] == U for r, k in blank])
    every = [(r, k) for r in done for k in r["want"]]
    # 填错比没填严重：看不出的会列进「要版师补的」，填错的要靠版师自己发现。
    out["填错"], out["该填没填"] = rate([not ok(r, k) and r["got"][k] != U for r, k in every]), rate([not ok(r, k) and r["got"][k] == U for r, k in every])
    out["没跑成"] = len(cases) - len(done)
    # 配色：每种纱的颜色加上一点拍照误差，看还配不配得回自己。
    rng = random.Random(1218)
    for size in (2, 4):
        hit = []
        for y in craft.RULES["yarn"]["list"]:
            for _ in range(25):
                L, a, b = magic.parts(y["hex"])
                hit.append(craft.match((L + rng.uniform(-size, size), a + rng.uniform(-size / 2, size / 2), b + rng.uniform(-size / 2, size / 2)))[0]["code"] == y["code"])
        out[f"配色抖动{size}"] = rate(hit)
    # 排针单该排还是该交给师傅：照填出来的表判断，和照标准答案判断比。
    judge = lambda x, got: craft.needles(x, dict(got, parts=got.get("parts", [])), craft.erp.style("C01")["measure"], {})["shape"]
    full = [(x, r["got"]) for x, r in zip(cases, out["用例"]) if r["got"] and U not in x["want"]["开合"] + x["want"]["领型"] and x["want"].get("袖长") != "无袖"]
    out["排针款式判断"] = rate([judge(x, g) == (x.get("shape") or judge(x, {k: v.split("|")[0] for k, v in x["want"].items()})) for x, g in full])
    out["排针对账"] = ledger()
    Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "用例"}, ensure_ascii=False, indent=1))
    for r in done:
        bad = {k: (r["want"][k], r["got"][k]) for k in r["want"] if not ok(r, k)}
        if bad:
            print(r["id"], bad)


asyncio.run(main())
