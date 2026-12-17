"""专家在 ERP 表单播放当前审核单对应的私有小样。"""

import hashlib
import json
import re
from pathlib import Path

import frappe
from werkzeug.utils import send_file
from werkzeug.wrappers import Response


@frappe.whitelist(methods=["GET", "HEAD"])
def preview(ticket: str):
    if (
        frappe.local.site != "c01-ordos-7b29.lab.localhost"
        or "Ordos Expert" not in frappe.get_roles()
    ):
        frappe.throw("仅审核专家可看", frappe.PermissionError)
    match = re.fullmatch(r"RV-([0-9a-f]{12})-([1-9]\d{0,8})-([SPV])", ticket)
    if not match:
        return Response(status=404)
    doc = frappe.get_doc("Ordos Review", ticket)
    doc.check_permission("read")
    root = Path(frappe.get_site_path("private", "review_media")).resolve()
    try:
        item = json.loads((root / "tickets.json").read_text())[ticket]
        digest = item["digest"]
        if (
            not re.fullmatch(r"[0-9a-f]{64}", digest)
            or doc.stage != item["stage"]
            or int(match[2]) != item["version"]
            or hashlib.sha256(doc.brief.encode()).hexdigest() != item["briefHash"]
            or digest not in doc.brief.splitlines()
        ):
            return Response(status=409)
        path = root / (digest + ".mp4")
        if path.is_symlink() or not path.is_file():
            return Response(status=404)
        checksum = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                checksum.update(chunk)
        if checksum.hexdigest() != digest:
            return Response(status=409)
    except (OSError, KeyError, ValueError):
        return Response(status=404)
    result = send_file(
        path,
        frappe.request.environ,
        mimetype="video/mp4",
        conditional=True,
        download_name=ticket + ".mp4",
    )
    result.headers.update(
        {
            "Cache-Control": "private, no-store",
            "Cross-Origin-Resource-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
        }
    )
    return result
