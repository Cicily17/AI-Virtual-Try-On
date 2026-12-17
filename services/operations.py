"""组织者的只读看板。各来源独立读取，外部服务故障不影响本地业务。"""

import json
import os
import sqlite3
from datetime import date, timedelta

import httpx

from . import erp, factories, film, industry, industry_study, library, review_links, store


def leads(filters):
    """先过滤和分页，再取联系方式。只用于受保护的组织者台。"""
    terms, args = [], []
    for key in ("status", "kind", "merchant", "id"):
        if filters.get(key):
            terms.append(f"l.{key}=?")
            args.append(str(filters[key]))
    query = str(filters.get("query") or "").strip()[:80]
    if query:
        # 号码打码时也不能按号码搜，不然一位一位就试出来了。
        fields = ("l.id", "l.summary", "m.name", "l.source") + (("l.phone",) if store.masked("13800000000") == "13800000000" else ())
        terms.append("(" + " OR ".join(f"instr({f},?)>0" for f in fields) + ")")
        args.extend([query] * len(fields))
    where = " where " + " and ".join(terms) if terms else ""
    src = " from leads l left join merchants m on m.code=l.merchant" + where
    names = {x["id"]: x["name"] for x in factories.every()}
    with store.db() as db:
        db.row_factory = sqlite3.Row
        db.execute("begin")
        n = db.execute("select count(*)" + src, args).fetchone()[0]
        size = 12
        page = max(1, min(int(filters.get("page") or 1), (n + size - 1) // size))
        rows = db.execute(
            """select l.id,l.kind,l.summary,l.status,l.source,l.phone,l.need_by,l.factory,
               m.name merchant, datetime(l.created,'+8 hours') created,
               exists(select 1 from demand d where d.id=l.id) as matrix"""
            + src
            + " order by l.rowid desc limit ? offset ?",
            [*args, size, (page - 1) * size],
        )
        items = [dict(r) for r in rows]
    for r in items:
        r["factory"], r["phone"] = names.get(r["factory"], ""), store.masked(r["phone"])
    return {"items": items, "n": n, "page": page, "size": size}


def summary():
    today = date.fromisoformat(erp.clock())
    days = {(today - timedelta(days=i)).isoformat(): {} for i in reversed(range(30))}
    with store.db() as db:
        db.execute("begin")
        for day, kind, count in db.execute(
            """select date(created,'+8 hours'),kind,count(*) from events
               where created>=datetime(?,'-8 hours') group by 1,2""",
            (next(iter(days)),),
        ):
            if day in days:
                days[day][kind] = count
        statuses = dict(db.execute("select status,count(*) from leads group by status"))
        pending = dict(
            db.execute(
                "select kind,count(*) from leads where status='待跟进' group by kind"
            )
        )
        latest = [
            {"id": i, "summary": text, "kind": k, "status": s, "created": t}
            for i, text, k, s, t in db.execute(
                "select id,summary,kind,status,datetime(created,'+8 hours') from leads order by rowid desc limit 5"
            )
        ]
        approvals = [
            {
                "id": i,
                "action": a,
                "target": t,
                "note": note,
                "status": s,
                "result": r,
                "created": d,
            }
            for i, a, t, note, s, r, d in db.execute(
                """select id,action,target,note,status,result,datetime(created,'+8 hours') from approvals
               where status in ('待批','执行中') or id in (select id from approvals order by id desc limit 20)
               order by id desc"""
            )
        ]
    for row in approvals:
        if row["status"] == "执行中" and store.stale(row["result"]):
            row.update(status="待批", result="")
    return {
        "m": store.metrics(),
        "statuses": statuses,
        "pending": pending,
        "latest": latest,
        "days": days,
        "approvals": approvals,
        "merchants": store.merchants(),
        "plants": [
            factories.label(f) + (" · ERP 实算" if f.get("erp") else " · 按表估算")
            for f in factories.every()
        ],
        "erpUrl": os.getenv(
            "ORDOS_ERP_URL",
            ""
            if os.getenv("ORDOS_PUBLIC_HOST") or os.getenv("ORDOS_DESK_PASSWORD")
            else "http://" + erp.SITE + ":8190",
        ).rstrip("/"),
        "craft": (erp.ROOT / "services/craft.py").is_file(),
    }


def reviews():
    return review_links.reconcile()


def pipeline():
    """不同环节各自计数，不把素材数、作品数或互动折算为订单。"""
    packs = industry.packs()
    outcomes = industry.outcomes()
    with store.db() as db:
        drafts, tagged = db.execute(
            "select count(*),count(json_extract(body,'$.research.id')) from episodes"
        ).fetchone()
        posts = db.execute(
            "select count(*) from (select 1 from signals group by channel,account,post)"
        ).fetchone()[0]
        refs = list(
            db.execute(
                """select json_extract(body,'$.research.id'),json_extract(body,'$.research.version'),count(*)
                               from episodes group by 1,2"""
            )
        )
    films = errors = screened = used = 0
    for path in film.DIR.glob("*/film.json"):
        try:
            f = json.loads(path.read_text())
            films += 1
            used += int(bool(f.get("research")))
            screened += int(bool(f.get("screenings")))
        except (OSError, ValueError, AttributeError):
            errors += 1
    research = industry_study.status()
    return {
        "episodes": drafts,
        "tagged": tagged,
        "posts": posts,
        "attributed": len(outcomes),
        "films": films,
        "used": used,
        "screened": screened,
        "errors": errors,
        "atypica": research["enabled"],
        "atypicaStatus": research,
        "studyUrl": industry_study.PORTAL + "#study" if industry_study.protected() else "/industry-admin.html#study",
        "packs": [
            {
                "name": p["name"],
                "id": p["id"],
                "version": p["version"],
                "date": p["date"],
                "topics": len(p["topics"]),
                "sources": len(p["sources"]),
                "segments": len(p["segments"]),
                "episodes": sum(
                    n for i, v, n in refs if i == p["id"] and v == p["version"]
                ),
                "posts": sum(
                    x["id"] == p["id"] and x["version"] == p["version"]
                    for x in outcomes
                ),
            }
            for p in packs
        ],
    }


def catalog():
    """只访问同机试衣间配置端口，不接受浏览器传入的地址。"""
    host = "http://127.0.0.1:" + str(int(os.getenv("ORDOS_PORT", "18765")))
    expected = {x["id"] for x in store.listings() if x["cover"]}
    studio = {x["id"] for x in film.goods()}
    try:
        r = httpx.post(
            host + "/api/catalog",
            headers={"Origin": host},
            json={},
            timeout=5,
            trust_env=False,
        )
        r.raise_for_status()
        shown = {x["id"] for x in r.json()["listings"]}
    except (httpx.HTTPError, LookupError, TypeError, ValueError):
        raise ValueError("试衣间目录暂时无法读取，请检查试衣间服务")
    return {
        "shown": len(shown),
        "studio": len(studio),
        "expected": len(expected),
        "diff": len(shown ^ expected),
        "unmatched": len(studio ^ shown),
    }


def evidence():
    refs = {
        vid
        for pack in industry.packs()
        for item in pack["sources"]
        for vid in item["videos"]
    }
    rows = library.library()["rows"]
    found = refs.intersection(int(row["vid"]) for row in rows)
    return {"total": len(rows), "refs": len(refs), "found": len(found)}
