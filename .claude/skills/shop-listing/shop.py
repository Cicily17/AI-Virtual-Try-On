"""整店批量上架的第一步：按销量拉一家抖音店铺的商品，采全资料，写成一键上架能直接用的草稿。

  python3 -B .claude/skills/shop-listing/shop.py <店铺名> <草稿目录> [--shop-id 店铺编号] [--word 搜索词] [--sort relevance|most_sold] [--top 20] [--go --max-spend 0.55]

顾客端网页不登录看不到店铺的商品列表，这里走项目一直在用的付费数据源 DataXAPI（每次调用 0.025 美元）：
先搜品牌词、只留这家店的，再逐件取详情。
店铺编号在这家店任意一件商品的公开页里就有（collect.mjs 存的 raw/h5.json，搜 shop_id）；不给时要多花一次详情去认。
小品牌别用 most_sold：平台会拿读音相近的大牌填满前几页（帕阑蒂试过，十件全是别家）。用 relevance，销量看详情里的数再排。默认只估价；加 --go 才花钱，并且必须给 --max-spend（美元）。
一页十件里常混着别家的：换几个搜索词（「店名」「店名 大衣」「店名 男」）各搜一页，比一个词往后翻划算；
--pages 是这个词最多搜几页，--search-only 先不取详情。同一个草稿目录里各次搜到的会合在一起算。
付过钱的原始返回都存在草稿目录的 raw/ 里，再跑不重复付费。每一轮花钱前都要先问用户预算。
跑完用同一个草稿目录接着跑 onekey.mjs（分享文字就是目录里的「店铺.txt」）。
"""
import argparse, json, re, sys
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from services import library, media, store  # noqa: E402

PRICE = 0.025
SEARCH, DETAIL = "douyin.shop.products.search", "douyin.shop.products.get"


def flat(name):
    return re.sub(r"\s|羊绒|旗舰店|官方|专卖店", "", str(name or ""))


def picture(url, path):
    """下载一张图，按内容认后缀。"""
    with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
        raw = r.read()
    ext = "webp" if raw[8:12] == b"WEBP" else "png" if raw[:4] == b"\x89PNG" else "jpg" if raw[:2] == b"\xff\xd8" else ""
    if not ext:
        raise ValueError("不是 JPG、PNG 或 WebP")
    path.with_suffix("." + ext).write_bytes(raw)
    return path.name + "." + ext


def whole(urls):
    """详情长图给的是切片，同一张的几片并回整张取。"""
    out = []
    for url in urls:
        m = re.match(r"(https://[^~]+_www(\d+)-(\d+))~(tplv-\w+-)xy:", url)
        url = f"{m[1]}~{m[4]}xy:0:0:{m[2]}:{m[3]}.jpeg" if m else url
        key = url.split("/img/")[-1]
        if key not in [u.split("/img/")[-1] for u in out]:
            out.append(url)
    return out


def draft(item, folder, rank, day):
    """一件商品的详情 → collected.json 加图片，字段和 collect.mjs 一样。"""
    folder.mkdir(parents=True, exist_ok=True)
    ext = item.get("ext") or {}
    gallery, detail, lost = [], [], 0
    for kind, urls, out in (("g", item.get("images") or [], gallery), ("d", whole(ext.get("detail_images") or []), detail)):
        for i, url in enumerate(urls, 1):
            try:
                out.append(picture(url, folder / f"{kind}{i}"))
            except (OSError, ValueError):
                lost += 1
    if not gallery:
        raise ValueError("主图一张都没下下来")
    whole_set = len(gallery) == len(item.get("images") or [])
    params = [[p["name"], p["value"]] for p in ext.get("properties") or [] if p.get("name") and p.get("value")]
    colors = next((g["options"] for g in ext.get("variants") or [] if "颜色" in (g.get("name") or "") and g.get("options")), [])
    # 颜色是按主图的位置配的，主图缺一张就会整排错位：缺图时不配，留给人补。
    colors = colors if whole_set else []
    for group in ext.get("variants") or []:
        if group.get("options"):
            params.append([group["name"], "、".join(group["options"])])
    collected = dict(
        source=item["url"], product=item["id"], collected=day, title=item["title"], shop=(item.get("shop") or {}).get("name", ""),
        price=str(item.get("price") or ""), price_shown=str(item.get("price") or ""), sold=(item.get("metrics") or {}).get("sold"), rank=rank,
        services=ext.get("assurances") or [], logistics=[x for x in (ext.get("dispatch_shown"), ext.get("shipping_shown")) if x],
        params=params, colors=colors, gallery=gallery, detail=detail, video=0, lost=lost,
    )
    (folder / "collected.json").write_text(json.dumps(collected, ensure_ascii=False, indent=1), encoding="utf-8")
    return collected


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("shop")
    a.add_argument("folder", type=Path)
    a.add_argument("--shop-id", default="")
    a.add_argument("--word")
    a.add_argument("--sort", default="relevance", choices=("relevance", "most_sold"))
    a.add_argument("--top", type=int, default=20)
    a.add_argument("--pages", type=int, default=0, help="最多搜几页，不给就按预算")
    a.add_argument("--search-only", action="store_true")
    a.add_argument("--skip", default="", help="不取的商品编号，逗号隔开（已经上架、资料更全的）")
    a.add_argument("--go", action="store_true")
    a.add_argument("--max-spend", type=float)
    a = a.parse_args()
    raw = a.folder / "raw"
    # 换了搜索词或排序就是另一串结果，游标不能混用，分开存。
    tag = re.sub(r"[^\w]", "", f"{a.sort}_{a.word or a.shop}")
    pages = sorted(raw.glob(f"search-{tag}-*.json"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
    if not a.go:
        owed = max(0, a.top - len(list(raw.glob("item-*.json"))))
        guess = (a.top + 9) // 10 if not pages else 0
        return print(json.dumps(dict(估价=f"约 ${(guess + owed) * PRICE:.2f}（搜索至少 {guess} 页、详情 {owed} 件，每次 ${PRICE}）；搜索结果里混着别家的，可能要多翻几页",
                                     说明="没有花钱。加 --go --max-spend <美元> 才采"), ensure_ascii=False, indent=1))
    if not a.max_spend:
        raise SystemExit("--go 必须带 --max-spend（美元）")
    raw.mkdir(parents=True, exist_ok=True)
    library.upstream()
    from workbench import api, db

    client = api.Client(db.connect(media.DATA), data=media.DATA, run_cap=a.max_spend)
    call = lambda cap, params: client.call(cap, params, step="shop", max_price=PRICE)
    room = lambda: client.run_cap - client.spent + 1e-9
    load = lambda paths: [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    bodies = load(pages)
    others = load(sorted(set(raw.glob("search-*.json")) - set(pages), key=lambda p: p.stat().st_mtime))
    # 搜索结果只给店铺编号不给店名：取第一件品牌对得上的看详情，记下这家店的编号。
    shop, found, notes = a.shop_id or None, [], []

    def detail(ident):
        path = raw / f"item-{ident}.json"
        if not path.exists():
            path.write_text(json.dumps(call(DETAIL, {"id": ident, "view": "full"}), ensure_ascii=False), encoding="utf-8")
        return json.loads(path.read_text(encoding="utf-8"))["data"]["item"]

    def sift():
        nonlocal shop
        rows = [x for b in others + bodies for x in b["data"]["items"]]
        if not shop:
            for x in rows:
                if flat(a.shop) in flat(x["title"]):
                    got = detail(x["id"]).get("shop") or {}
                    if flat(a.shop) in flat(got.get("name")):
                        shop = (x.get("shop") or {}).get("id") or got.get("id")
                        break
        seen = {}
        for x in rows:
            if shop and (x.get("shop") or {}).get("id") == shop and x["id"] not in a.skip.split(","):
                seen.setdefault(x["id"], x)
        return list(seen.values())

    try:
        if bodies or others:
            found = sift()
        while len(found) < a.top and (not a.pages or len(bodies) < a.pages):
            cursor = bodies[-1].get("page", {}).get("next_cursor") if bodies else None
            if bodies and not bodies[-1].get("page", {}).get("has_more"):
                notes.append("搜索结果翻完了")
                break
            # 给已经找到的留够取详情的钱，再决定要不要多翻一页。
            owed = 0 if a.search_only else sum(not (raw / f"item-{x['id']}.json").exists() for x in found)
            if room() < (owed + 1) * PRICE:
                notes.append("预算要留给详情，没有再往后翻")
                break
            body = call(SEARCH, {"query": a.word or a.shop, "sort": a.sort, "view": "full", "cursor": cursor})
            (raw / f"search-{tag}-{len(bodies) + 1}.json").write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
            bodies.append(body)
            found = sift()
    except (api.ApiError, api.BudgetExceeded) as exc:
        notes.append("停下：" + str(exc))
    lines, rows = [], []
    if a.search_only:
        return print(json.dumps(dict(这次花了=round(client.spent, 4), 找到这家店的=len(found), 商品=[f"{x['id']} ¥{x.get('price')} {x['title']}" for x in found], 备注=notes), ensure_ascii=False, indent=1))
    for rank, x in enumerate(found[: a.top], 1):
        folder = a.folder / x["id"]
        try:
            kept = folder / "collected.json"
            got = json.loads(kept.read_text(encoding="utf-8")) if kept.exists() else None
            # 简版的（没有销量）这次有预算就补成全的。
            if not got or got["sold"] is None:
                item = detail(x["id"])
                got = draft(dict(item, url=item.get("url") or x["url"]), folder, rank, db.iso()[:10])
        except (api.ApiError, api.BudgetExceeded, ValueError, KeyError) as exc:
            # 详情没取成（多半是预算用完）：搜索结果里有封面、价格和链接，先出一份简版，以后补详情再换。
            try:
                got = got or draft(x, folder, rank, db.iso()[:10])
            except (ValueError, KeyError):
                rows.append(dict(名次=rank, 商品=x["title"], 没成=str(exc)))
                continue
        lines.append(f"【{got['title']}】 {got['source']}")
        rows.append(dict(名次=rank, 商品=got["title"], 销量=got["sold"], 价格=got["price"], 主图=len(got["gallery"]), 详情图=len(got["detail"]), 参数=len(got["params"]), **({"简版": "只有封面和价格"} if got["sold"] is None else {}), **({"没下到的图": got["lost"]} if got.get("lost") else {})))
    # 卖得多的排前面，上架后也在前面。
    rows.sort(key=lambda x: -(x.get("销量") or 0))
    order = {x["商品"]: i for i, x in enumerate(rows)}
    lines.sort(key=lambda x: order.get(re.match("【(.*)】 ", x)[1], 999))
    for i, x in enumerate(rows, 1):
        x["名次"] = i
    (a.folder / "店铺.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(dict(店铺=a.shop, 这次花了=round(client.spent, 4), 搜了几页=len(bodies), 商品=rows, 备注=notes, 分享文字=str(a.folder / "店铺.txt")), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
