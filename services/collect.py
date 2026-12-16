"""参考优先的付费采集。补上游命令没有的两件事：按“半年内最热”搜已经跑出来的成熟内容；
按参考价值排补数顺序（上游默认先补带货的）。词表和顺序都读 assets/采集方案.json。

默认只估价，不调用接口；加 --go 才花钱，并且必须给 --max-spend（美元）。

  python3 -B -m services.collect search [词 ...] [--within half_year|week|day]
  python3 -B -m services.collect enrich [--top 3] [--vid 12 34]
  python3 -B -m services.collect expand 账号名 [账号名 ...]
  python3 -B -m services.collect watch [--vid 12 34]

之后的步骤用上游命令：打标签 label export/import，取口播和评论 teardown queue/fetch。
"""

import argparse
import json

from . import library, media


def session(cap):
    library.upstream()
    from workbench import api, db, discover

    conn = db.connect(media.DATA)
    niche = db.get_niche(conn, media.NICHE)
    return conn, niche, api.Client(conn, data=media.DATA, run_cap=cap), api, db, discover


def search(words, within, go, cap):
    """每个词按热门搜一页。不给词就搜采集方案里全部在用的词。"""
    conn, niche, client, api, db, discover = session(cap)
    rows = conn.execute(
        "select * from keywords where niche_id=? and status in ('active','candidate') order by id",
        (niche["id"],),
    ).fetchall()
    rows = [r for r in rows if not words or r["word"] in words]
    out = dict(planned=[r["word"] for r in rows], estimate=round(len(rows) * api.PRICES[api.SEARCH], 2), hits={})
    for r in rows if go else []:
        if not client.affords(api.SEARCH, niche["id"]):
            out["stopped"] = "预算用完"
            break
        body = client.call(
            api.SEARCH,
            {"query": r["word"], "sort": "popular", "published_within": within, "view": "full"},
            niche_id=niche["id"],
            step="check",
        )
        out["hits"][r["word"]] = len(discover.ingest_search(conn, body, niche["id"], r["id"], "popular", within))
        conn.execute("update keywords set checked_at=coalesce(checked_at,?) where id=?", (db.iso(), r["id"]))
        conn.commit()
    return dict(out, spent=round(client.spent, 4))


def picks(conn, niche, db, discover, top, only):
    """待补数的视频：判为相关、搜索给的取数凭证还没过期、每个没展开过的账号一条，参考内容排前面。"""
    order = library.plan()["补数顺序"]
    with library.reading() as (ro, n):
        rows = {x["vid"]: x for x in library.collect(ro, n)}
    pooled = {
        r["name"]
        for r in conn.execute(
            "select a.name from accounts a join niche_accounts na on na.account_id=a.id where na.niche_id=?",
            (niche["id"],),
        )
    }
    now, found = db.iso(), []
    for v in conn.execute("select * from videos where wx_id is null and export_id is not null"):
        x = rows.get(v["vid"])
        if not x or (db.hours_between(v["export_at"], now) or 99) > discover.EXPORT_ID_TTL_H:
            continue
        if only:
            if v["vid"] in only:
                found.append((0, 0, v["vid"], v, x))
            continue
        if x["relevant"] != "是" or x["kind"] not in order["内容类型"] or v["account_name"] in pooled:
            continue
        score = order["内容类型"][x["kind"]] + order["账号类型"].get(x["account_type"], 1)
        if score <= top:
            found.append((score, -len(x["text"] or ""), v["vid"], v, x))
    out, names, texts = [], set(), set()
    for score, _, _, v, x in sorted(found, key=lambda f: f[:3]):
        tail = (x["text"] or "")[-60:]  # 多家转发的同一条稿子只补一次
        if not only and (v["account_name"] in names or tail in texts):
            continue
        names.add(v["account_name"])
        texts.add(tail)
        out.append((score, v, x))
    return out


def enrich(top, only, go, cap):
    """取详情：拿到账号、四项互动和播放地址。"""
    conn, niche, client, api, db, discover = session(cap)
    jobs = picks(conn, niche, db, discover, top, set(only or []))
    out = dict(
        planned=[dict(vid=v["vid"], account=v["account_name"], kind=x["kind"], order=s) for s, v, x in jobs],
        estimate=round(len(jobs) * api.PRICES[api.VIDEO], 2),
        done=0,
        gone=0,
    )
    for _, v, _ in jobs if go else []:
        if not client.affords(api.VIDEO, niche["id"]):
            out["stopped"] = "预算用完"
            break
        try:
            body = client.call(
                api.VIDEO, {"export_id": v["export_id"], "view": "full"}, niche_id=niche["id"], step="enrich"
            )
        except api.NotFound:
            conn.execute("update videos set export_id=null, gone_at=? where vid=?", (db.iso(), v["vid"]))
            conn.commit()
            out["gone"] += 1
            continue
        discover.ingest_video(conn, body, niche["id"], "enrich")
        out["done"] += 1
    return dict(out, spent=round(client.spent, 4))


def expand(names, go, cap):
    """展开账号近期作品：进候选池，算出平时水平。是否当对标由人定。"""
    conn, niche, client, api, db, discover = session(cap)
    out = dict(planned=names, estimate=round(len(names) * api.PRICES[api.ACCOUNT_VIDEOS], 2), accounts=[])
    for name in names if go else []:
        acc = conn.execute("select * from accounts where name=?", (name,)).fetchone()
        if not acc:
            out["accounts"].append(dict(name=name, error="库里没有这个账号，先补数"))
            continue
        if not client.affords(api.ACCOUNT_VIDEOS, niche["id"]):
            out["stopped"] = "预算用完"
            break
        body = client.call(api.ACCOUNT_VIDEOS, {"id": acc["id"], "view": "full"}, niche_id=niche["id"], step="expand")
        res = discover.ingest_account_list(conn, body, niche["id"], acc["id"])
        db.add_niche_account(conn, niche["id"], acc["id"], "candidate", "search")
        conn.commit()
        base = conn.execute("select baseline, baseline_n from accounts where id=?", (acc["id"],)).fetchone()
        out["accounts"].append(
            dict(name=name, returned=res["returned"], new=res["new"], baseline=base["baseline"], samples=base["baseline_n"])
        )
    return dict(out, spent=round(client.spent, 4))


def watch(only, go, cap):
    """给值得参考、但缺封面或播放地址的内容取一次详情。账号展开来的内容只有文案和互动数，没有这两样。"""
    conn, niche, client, api, db, discover = session(cap)
    with library.reading() as (ro, n):
        rows = [x for x in library.collect(ro, n) if (x["vid"] in only if only else x["ref"])]
    jobs = []
    for x in rows:
        v = conn.execute("select vid, wx_id, type, account_name from videos where vid=?", (x["vid"],)).fetchone()
        short = not x["has"]["cover"] or (v["type"] == "video" and not x["has"]["video"])
        if v["wx_id"] and short:
            jobs.append(v)
    out = dict(
        planned=[dict(vid=v["vid"], account=v["account_name"]) for v in jobs],
        estimate=round(len(jobs) * api.PRICES[api.VIDEO], 2),
        done=0,
        gone=0,
    )
    for v in jobs if go else []:
        if not client.affords(api.VIDEO, niche["id"]):
            out["stopped"] = "预算用完"
            break
        try:
            body = client.call(api.VIDEO, {"id": v["wx_id"], "view": "full"}, niche_id=niche["id"], step="watch")
        except api.NotFound:
            conn.execute("update videos set gone_at=? where vid=?", (db.iso(), v["vid"]))
            conn.commit()
            out["gone"] += 1
            continue
        discover.ingest_video(conn, body, None, "watch")
        out["done"] += 1
    return dict(out, spent=round(client.spent, 4))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="参考优先的付费采集；不加 --go 只估价")
    p.add_argument("step", choices=["search", "enrich", "expand", "watch"])
    p.add_argument("names", nargs="*", help="search 的词，或 expand 的账号名")
    p.add_argument("--within", default="half_year", choices=["day", "week", "half_year"])
    p.add_argument("--top", type=int, default=3, help="enrich：补到第几档，数字见采集方案的补数顺序")
    p.add_argument("--vid", type=int, nargs="*", help="enrich、watch：只取这几条")
    p.add_argument("--go", action="store_true")
    p.add_argument("--max-spend", type=float)
    a = p.parse_args()
    if a.go and a.max_spend is None:
        p.error("--go 必须同时给 --max-spend")
    cap = a.max_spend if a.go else 0
    if a.step == "search":
        res = search(a.names, a.within, a.go, cap)
    elif a.step == "enrich":
        res = enrich(a.top, a.vid, a.go, cap)
    elif a.step == "watch":
        res = watch(set(a.vid or []), a.go, cap)
    else:
        if not a.names:
            p.error("expand 要给账号名")
        res = expand(a.names, a.go, cap)
    print(json.dumps(res, ensure_ascii=False, indent=1))
