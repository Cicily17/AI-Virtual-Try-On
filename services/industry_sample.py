"""平台调研用的只读汇总。运行 python -m services.industry_sample，复核后再编入研究版本。"""
from collections import Counter
import json
import re
from . import library, store

TERMS = {
    "洗护": "洗|缩水|变形|晾|烘干",
    "成分与鉴别": "真假|假货|纯绒|含量|成分|羊毛|掺|鉴别|辨别|检测",
    "价格与成本": "多少钱|价格|价钱|太贵|便宜|成本",
    "起球和掉毛": "起球|起毛|掉毛|毛球",
    "尺码": "尺码|码数|偏大|偏小|肩宽|裤长",
    "送礼": "礼物|送给|给妈|妈妈|爸爸|父母",
    "退换": "退货|能退|退换",
}


def sample():
    data = library.insight()
    rows = [
        x for x in library.library()["rows"] if x["relevant"] == "是" and x["metrics"]
    ]
    videos = {x["vid"] for x in rows}
    with library.reading() as (db, _):
        comments = [
            (v, t)
            for v, t in db.execute("select vid,text from comments order by vid,rank")
            if v in videos and t and t.strip()
        ]
    matches = {}
    for name, terms in TERMS.items():
        ids = [v for v, t in comments if re.search(terms, t)]
        matches[name] = dict(
            pattern=terms,
            n=len(ids),
            videos=len(set(ids)),
            top=Counter(ids).most_common(3),
        )
    products = {}
    for x in store.listings():
        group = products.setdefault(x["kind"], dict(n=0, fields=Counter()))
        group["n"] += 1
        group["fields"].update(set(k for k, v in x["params"] if v))
    return dict(
        at=data["at"],
        total=data["all"],
        videos=len(videos),
        accounts=data["accounts"],
        median=data["total"],
        tagged=sum(bool(x["pain"]) for x in rows),
        groups=[
            {k: g[k] for k in ("name", "n", "accounts", "total", "vids")}
            for g in data["dims"][0]["rows"]
            if not g["thin"]
        ],
        comment_videos=len(set(v for v, _ in comments)),
        comments=len(comments),
        by_type=Counter(x["kind"] for x in rows if x["has"]["comments"]),
        matches=matches,
        products=products,
    )


if __name__ == "__main__":
    print(json.dumps(sample(), ensure_ascii=False, indent=2))
