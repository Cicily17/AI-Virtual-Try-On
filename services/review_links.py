"""按 ERP 单号、制作编号、版本、环节核对送审记录。只读 ERP，不改变审核结论。"""

import hashlib
import json
import os
import re
from pathlib import Path

from . import content, erp, store

TICKET = re.compile(r"RV-([a-f0-9]{12})-([1-9]\d{0,8})-([SVP])")
STAGES = {"S": "脚本", "V": "成片", "P": "工艺"}
MARK = "制作版本校验 "


def watch_url(ticket, item):
    """仅对显式获准、且与送审摘要一致的版本生成观看入口。"""
    try:
        config = json.loads((store.DATA / "review_access.json").read_text())
        link = config["origin"]
        digest = item.get("submittedDigest") or item.get("digest")
        if (
            digest
            and config["tickets"].get(ticket) == digest
            and re.fullmatch(r"https://[a-z0-9.-]+", link)
            and TICKET.fullmatch(ticket)
        ):
            return link + "/expert/?ticket=" + ticket
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return ""


def fingerprint(record, ticket):
    """覆盖提交时的稿件内容。制作预览可晚于脚本送审生成，成片单额外核对视频摘要。"""
    fields = {
        k: record.get(k, "")
        for k in ("version", "revision", "title", "script", "notes")
    }
    if ticket.endswith("-V"):
        fields["digest"] = record.get("digest", "")
    data = json.dumps(
        [ticket, fields], ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(data.encode()).hexdigest()


def version(ep, n):
    if ep.get("version") == n:
        return ep
    return next((x for x in ep.get("archive", []) if x["version"] == n), None)


def update_state(ep):
    active = [r for r in ep["reviews"] if r["version"] == ep.get("version")]
    ep["state"] = (
        "退回修改"
        if any(r["state"] == "退回修改" for r in active)
        else "待专家审核"
        if any(r["state"] == "待专家审核" for r in active)
        else "、".join(r["stage"] + "通过" for r in active if r["state"] == "专家通过")
        or ("小样待审" if ep.get("digest") else "草稿已保存")
    )


def legacy_matches(record, brief):
    digest = record.get("digest") or record.get("submittedDigest")
    if not digest or digest not in brief.splitlines():
        return False
    lines = [record["title"], *record["script"], record.get("notes", ""), "依据"]
    return brief.splitlines()[: len(lines)] == lines


def mismatch(row, record, existing):
    if not record:
        return "缺少送审版本"
    if row["revision"] != record.get("revision"):
        return "款版不一致"
    brief = row.get("brief", "")
    if not brief:
        return "缺少送审内容"
    last = brief.splitlines()[-1]
    if last.startswith(MARK):
        return (
            ""
            if last == MARK + fingerprint(record, row["ticket"])
            else "送审内容校验不符"
        )
    if legacy_matches(record, brief):
        return ""
    # 旧版逐句送审单没有新校验值，只信同版本原有的双向记录并核对标题。
    if (
        existing
        and brief.splitlines()[0] == " ".join(record["title"].split())
        and "口播逐句与依据" in brief
    ):
        return ""
    return "旧单缺少匹配凭据"


def attach(row, ep):
    """仅在版本、环节、内容一致时写回。旧版退回不会覆盖新版状态。"""
    match = TICKET.fullmatch(row["ticket"])
    row.update(linked=False, episode="", version=None, reason="")
    if not match:
        return
    ident, v, stage = match.groups()
    v = int(v)
    row.update(episode=ident, version=v)
    if not ep:
        row["reason"] = "缺少本站制作稿"
        return
    review = next((x for x in ep["reviews"] if x["ticket"] == row["ticket"]), None)
    record = version(ep, v)
    if (
        ep["id"] != ident
        or row["stage"] != STAGES[stage]
        or (review and (review["version"] != v or review["stage"] != row["stage"]))
    ):
        row["reason"] = "单号与版本或环节不符"
        return
    row["reason"] = mismatch(row, record, review)
    if row["reason"]:
        return
    if not review:
        review = {"ticket": row["ticket"], "version": v, "stage": row["stage"]}
        ep["reviews"].append(review)
    for key in ("state", "opinion", "by", "todo"):
        if key in row:
            review[key] = row[key]
    row.update(
        linked=True,
        watch=watch_url(row["ticket"], record),
        currentVersion=ep.get("version"),
        legacy=bool(record.get("submittedDigest")),
    )
    update_state(ep)


def merge(db, rows, include_test=False):
    result = []
    for original in rows:
        if original["test"] and not include_test:
            continue
        row = dict(original)
        match = TICKET.fullmatch(row["ticket"])
        saved = (
            db.execute("select body from episodes where id=?", (match[1],)).fetchone()
            if match
            else None
        )
        ep = json.loads(saved[0]) if saved else None
        attach(row, ep)
        if row["linked"] and content.dump(ep) != saved[0]:
            db.execute(
                "update episodes set body=? where id=?", (content.dump(ep), ep["id"])
            )
        row.pop("brief", None)
        row.pop("by", None)
        if row["linked"]:
            row["submitted"] = (
                row.get("submitted") or version(ep, row["version"])["title"]
            )
        row["title"] = row.get("submitted") or (
            "未命名稿件" if match else f"{row['revision']} 款版工艺"
        )
        result.append(row)
    return result


def reconcile(ident=None, expected=None):
    """与另存新版和送审互斥。ERP 读取失败时不改本地。"""
    from .production import lock

    content.init()
    with lock:
        include_test = bool(ident and os.getenv("ORDOS_DATA"))
        if ident:
            current = content.get("episodes", ident)
            if expected is not None and expected != current.get("version", 0):
                raise ValueError("版本已更新，请重新打开制作单")
        rows = erp.call("ops_tickets", role="review", include_test=include_test)
        if ident:
            rows = [r for r in rows if r["ticket"].startswith(f"RV-{ident}-")]
        with store.db() as db:
            db.execute("begin immediate")
            results = merge(db, rows, include_test)
            if ident:
                matched = {r["ticket"] for r in results if r["linked"]}
                conflicts = [r["reason"] for r in results if not r["linked"]]
                if conflicts:
                    raise ValueError("审核关联异常，" + conflicts[0])
                if any(r["ticket"] not in matched for r in current["reviews"]):
                    raise ValueError("ERP 未返回对应审核单，请核对审核编号")
        return content.get("episodes", ident) if ident else results


def media_matches(path, digest):
    if not digest:
        return False
    try:
        checksum = hashlib.sha256()
        with path.open("rb") as src:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                checksum.update(chunk)
        return checksum.hexdigest() == digest
    except OSError:
        return False


def snapshot(ticket):
    """只返回送审时的这一版，不返回内部路径、完整 ERP 原文或无关版本。"""
    match = TICKET.fullmatch(str(ticket))
    if not match:
        raise ValueError("审核编号格式不正确")
    ep = content.get("episodes", match[1])
    n = int(match[2])
    item = version(ep, n)
    review = next(
        (
            r
            for r in ep["reviews"]
            if r["ticket"] == ticket
            and r["version"] == n
            and r["stage"] == STAGES[match[3]]
        ),
        None,
    )
    if not item or not review:
        raise ValueError("此审核单没有匹配的送审版本，请在组织者台核对")
    media = store.DATA / "episodes" / ep["id"] / str(n) / "成片/preview.mp4"
    digest = item.get("digest") or item.get("submittedDigest")
    preview = media_matches(media, digest)
    return {
        "id": ep["id"],
        "version": n,
        "currentVersion": ep["version"],
        "title": item["title"],
        "script": item["script"],
        "notes": item.get("notes", ""),
        "revision": item.get("revision"),
        "review": {
            k: review.get(k, "") for k in ("ticket", "stage", "state", "opinion")
        },
        "preview": preview,
        "watch": watch_url(ticket, item),
        "hasDigest": bool(digest),
        "historical": bool(item.get("submittedDigest")),
    }


def restore(manifest, apply=False):
    """仅供运维定向恢复早期送审稿。清单只含核对信息，原句来自本站 ERP。"""
    content.init()
    rows = erp.call("ops_tickets", role="review")
    index = {r["ticket"]: r for r in rows if not r["test"]}
    grouped = {}
    for item in manifest:
        ticket = item["ticket"]
        match = TICKET.fullmatch(ticket)
        row = index.get(ticket)
        if (
            not match
            or not row
            or match[3] not in STAGES
            or STAGES[match[3]] != row["stage"]
        ):
            raise ValueError("缺少原审核单或环节不符")
        brief = row["brief"]
        if hashlib.sha256(brief.encode()).hexdigest() != item["briefHash"]:
            raise ValueError("送审快照已变化")
        ident = match[1]
        n = int(match[2])
        lines = brief.splitlines()
        end = item["lines"] + 1
        if lines[end + 1] != "依据" or not re.fullmatch("[a-f0-9]{64}", item["digest"]):
            raise ValueError("无法确认历史稿件结构")
        # 不拷贝整库、原片、服务器路径、素材库或其他未送审草稿。
        rec = {
            "title": lines[0],
            "script": lines[1:end],
            "notes": lines[end],
            "revision": row["revision"],
            "version": n,
            "submittedDigest": item["digest"],
            "originalStudy": item.get("study", ""),
        }
        if (
            not legacy_matches(rec, brief)
            or fingerprint(rec, ticket) != item["fingerprint"]
        ):
            raise ValueError("与本机原件不符")
        group = grouped.setdefault(ident, {"at": item["at"], "records": {}})
        if n in group["records"] and group["records"][n] != rec:
            raise ValueError("同一版本出现冲突")
        group["records"][n] = rec
    with store.db() as db:
        db.execute("begin immediate")
        for ident, group in grouped.items():
            saved = db.execute(
                "select body from episodes where id=?", (ident,)
            ).fetchone()
            records = group["records"]
            if saved:
                ep = json.loads(saved[0])
            else:
                ep = dict(
                    id=ident,
                    study="",
                    tag="历史送审",
                    refs=[],
                    reviews=[],
                    archive=[],
                    at=group["at"],
                    **records[max(records)],
                )
            for n, rec in sorted(records.items()):
                current = version(ep, n)
                if current:
                    if (
                        any(
                            current.get(k) != rec[k]
                            for k in ("revision", "script", "title", "notes")
                        )
                        or (current.get("digest") or current.get("submittedDigest"))
                        != rec["submittedDigest"]
                    ):
                        raise ValueError("版本冲突，已停止恢复")
                elif n < ep["version"]:
                    ep.setdefault("archive", []).append(rec)
                else:
                    raise ValueError("不覆盖当前版本")
            if saved:
                db.execute(
                    "update episodes set body=? where id=?", (content.dump(ep), ident)
                )
            else:
                db.execute(
                    "insert into episodes values(?,?,?)", (ident, "", content.dump(ep))
                )
        linked = merge(db, [index[x["ticket"]] for x in manifest])
        if not all(x["linked"] for x in linked):
            raise ValueError("存在未匹配的审核单，已回滚")
        if not apply:
            db.rollback()
    return {
        "episodes": len(grouped),
        "versions": sum(len(x["records"]) for x in grouped.values()),
        "tickets": len(linked),
        "applied": apply,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(restore(json.loads(args.manifest.read_text()), args.apply))
