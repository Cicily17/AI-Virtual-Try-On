"""从本机制作库和 ERP 审核单导出明确选中的同版小样。只写入新建的私有目录。"""

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

from . import content, erp, review_links, store


def export(target, tickets, origin):
    if not re.fullmatch(r"https://[a-z0-9.-]+", origin):
        raise ValueError("须填写 HTTPS 看片站域名")
    rows = {
        x["ticket"]: x for x in erp.call("ops_tickets", role="review") if not x["test"]
    }
    approved = {}
    for ticket in tickets:
        match = review_links.TICKET.fullmatch(ticket)
        if not match or ticket not in rows:
            raise ValueError("没有对应审核单")
        ep = content.get("episodes", match[1])
        row = dict(rows[ticket])
        review_links.attach(row, ep)
        if not row["linked"]:
            raise ValueError(row["reason"])
        record = review_links.version(ep, row["version"])
        digest = record.get("digest") or record.get("submittedDigest")
        if not digest or digest not in row["brief"].splitlines():
            raise ValueError("送审时没有同版视频摘要")
        approved[ticket] = {
            "version": row["version"],
            "stage": row["stage"],
            "title": record["title"],
            "digest": digest,
            "briefHash": hashlib.sha256(row["brief"].encode()).hexdigest(),
        }
    if not approved:
        raise ValueError("请选择需要开放的单号")
    target.mkdir(mode=0o700)
    try:
        folder = target / "clips"
        folder.mkdir()
        for ticket, item in approved.items():
            _, ident, version, _ = ticket.split("-")
            video = store.DATA / "episodes" / ident / version / "成片/preview.mp4"
            dest = folder / (item["digest"] + ".mp4")
            shutil.copyfile(video, dest)
            if not review_links.media_matches(dest, item["digest"]):
                raise ValueError("小样与审核单摘要不符")
        (folder / "tickets.json").write_text(json.dumps(approved, ensure_ascii=False))
        config = {
            "origin": origin,
            "tickets": {k: x["digest"] for k, x in approved.items()},
        }
        (target / "review_access.json").write_text(json.dumps(config))
    except BaseException:
        shutil.rmtree(target)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("origin")
    parser.add_argument("tickets", nargs="+")
    args = parser.parse_args()
    export(args.folder, args.tickets, args.origin)
