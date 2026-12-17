"""商品上架命令：在服务器上经 ssh 跑，直接写这台机器的数据目录，不经网页、不要口令。

  python3 -m services.goods add [商品图路径] < 分享文字    认出抖音口令、微信小店链接，上架；同一口令在售时不重复上，
                                                           只把这次多出的渠道补进去（added）
  python3 -m services.goods add --to <编号> < 分享文字      把这段文字里的渠道补到（或换到）已上架的那件，
                                                           用于只有微信小店链接、认不出商品名的时候
  python3 -m services.goods image <编号> <商品图路径>       补图或换图
  python3 -m services.goods info <编号> <目录>              存采来的资料：目录里一份 info.json 加图片（多张主图、颜色款式图），
                                                           整份替换这件原来的资料，字段见 .claude/skills/shop-listing/SKILL.md
  python3 -m services.goods parse < 分享文字                一次贴了好几件时按商品拆开，只看不写；一键上架用它认链接
  python3 -m services.goods mark <编号> [--pick|--unpick] [--offer "4 折"]
                                                           设推荐位、加微信好友的优惠；--offer "" 取消优惠
  python3 -m services.goods price <编号> <价格>             只改价格，数字；"" 是不写价格
  python3 -m services.goods list                           在售和已下架的都列出来
  python3 -m services.goods off <编号> / on <编号>          下架、重新上架

分享文字走标准输入，不拼进命令行，免得引号和 # 被 shell 吃掉。商品图要 JPG、PNG 或 WebP，3 MB 以内。
输出一行 JSON，给人或智能体核对。
"""
import base64, json, sys
from . import store


def picture(path):
    raw = open(path, "rb").read()
    kind = "png" if raw[:8] == b"\x89PNG\r\n\x1a\n" else "webp" if raw[8:12] == b"WEBP" else "jpeg"
    return f"data:image/{kind};base64," + base64.b64encode(raw).decode()


def main(args):
    cmd = args[0] if args else "list"
    if cmd == "add":
        to = None
        if "--to" in args:
            at = args.index("--to")
            to = args[at + 1]
            args = args[:at] + args[at + 2 :]
        text = sys.stdin.read()
        result = store.list_add(text, image=picture(args[1]) if len(args) > 1 else None, to=to)
        row = store.listed(result["id"], every=True)
        result.update(
            brand=row["brand"], article=row["article"], kind=row["kind"], shop=row["shop"],
            channels=[ch for ch, key in (("抖音", "douyin"), ("微信小店", "wechat")) if row[key]],
            image=bool(row["image"]),
        )
    elif cmd == "image":
        result = store.list_image(args[1], picture(args[2]))
    elif cmd == "info":
        result = store.list_info(args[1], args[2])
    elif cmd == "parse":
        result = store.split(sys.stdin.read())
    elif cmd == "mark":
        pick = True if "--pick" in args else False if "--unpick" in args else None
        offer = args[args.index("--offer") + 1] if "--offer" in args else None
        result = store.list_mark(args[1], pick, offer)
    elif cmd == "price":
        result = store.list_price(args[1], args[2])
    elif cmd in ("off", "on"):
        result = store.list_off(args[1], cmd == "off")
    elif cmd == "list":
        result = store.listings(every=True)
    else:
        raise SystemExit(__doc__)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (ValueError, IndexError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"error": str(exc) or "参数不对，见 python3 -m services.goods -h"}, ensure_ascii=False))
        sys.exit(1)
